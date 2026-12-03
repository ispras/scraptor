# Adapted from
# https://github.com/scrapinghub/article-extraction-benchmark
# https://github.com/scrapinghub/product-extraction-benchmark

import os
import re
from collections import Counter
from datetime import date, datetime
from enum import Enum
from typing import Any

from dateparser.data.languages_info import language_order
from dateparser.date import DateData, DateDataParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from common_utils.text_utils import normalize_text

_TOKEN_RE = re.compile(
    r'\w+', re.UNICODE | re.MULTILINE | re.IGNORECASE | re.DOTALL)

TP_FP_FN = tuple[int, int, int]

class TextMetrics(Enum):
    F1_MEASURE = "f1_measure"
    PRECISION = "precision"
    RECALL = "recall"

def _all_shingles(texts: list[str], ngram_n: int) -> dict[tuple[str, ...], int]:
    """Counts all n-grams in text"""
    return dict(Counter(_ngrams('\n'.join(texts), ngram_n)))


def _tokenize(text: str) -> list[str]:
    """Splits string to words"""
    return _TOKEN_RE.findall(text or '')


def _ngrams(text: str, n: int) -> list[tuple[str, ...]]:
    """Converts string to list of n-grams"""
    tokens = _tokenize(text)
    result = []
    for i in range(0, max(1, len(tokens) - n + 1)):
        shingle = tuple(tokens[i: i + n])
        if shingle:
            result.append(shingle)
    return result


def string_shingle_matching(true: list[str], pred: list[str], ngram_n: int = 4) -> TP_FP_FN:
    """Counts TP_FP_FN for predicted and true texts"""
    true_shingles = _all_shingles(true, ngram_n)
    pred_shingles = _all_shingles(pred, ngram_n)
    tp = fp = fn = 0.

    for n_gram in (set(true_shingles) | set(pred_shingles)):
        true_count = true_shingles.get(n_gram, 0)
        pred_count = pred_shingles.get(n_gram, 0)
        tp += min(true_count, pred_count)
        fp += max(0, pred_count - true_count)
        fn += max(0, true_count - pred_count)
    tp_fp_fn = [tp, fp, fn]

    # Normalize metrics
    if (s := sum(tp_fp_fn)) > 0:
        tp_fp_fn = [x / s for x in tp_fp_fn]

    return tuple(tp_fp_fn)


def hard_matching(true: list[Any], pred: list[Any], one_gt_value: bool = False) -> TP_FP_FN:
    true_set = set(map(_normalize_value, true))
    pred_set = set(map(_normalize_value, pred))
    tp_set = true_set & pred_set
    fp_set = pred_set - tp_set
    fn_set = true_set - tp_set
    if one_gt_value:
        # Assume that success == predict some value from GT
        return int(bool(tp_set)), len(fp_set), 0 if tp_set else int(bool(true_set))
    return len(tp_set), len(fp_set), len(fn_set)


def _normalize_value(value: Any):
    return normalize_text(str(value)).lstrip('#').lower()


class Datetime(BaseModel, frozen=True):
    year: int | None = Field(default=None, ge=1)
    month: int | None = Field(default=None, ge=1, le=12)
    day: int | None = Field(default=None, ge=1, le=31)
    hour: int | None = Field(default=None, ge=0, le=23)
    minute: int | None = Field(default=None, ge=0, le=59)

    @classmethod
    def from_py_datetime(cls, dt: datetime | date):
        return cls(
            year=dt.year,
            month=dt.month,
            day=dt.day,
            hour=getattr(dt, 'hour', None),
            minute=getattr(dt, 'minute', None)
        )

    @classmethod
    def from_dateparser(cls, dt: DateData):
        return cls(
            year=dt.date_obj.year,
            month=dt.date_obj.month,
            day=dt.date_obj.day,
            hour=dt.date_obj.hour if dt.period == "time" else None,
            minute=dt.date_obj.minute if dt.period == "time" else None,
        )


def _llm_parse_date(text: str) -> Datetime:
    llm = ChatOpenAI(
        model="gemma3:4b",
        base_url=os.getenv("LLM_DATEPARSE_URL"),
        api_key=os.getenv("LLM_DATEPARSE_API_KEY"),
        temperature=0
    )
    system_prompt = """Parse date/datetime from text into components. Missing components must be null.
    Examples:
    Input: 10.11.2002. 01.08.07
    Output: {{"year": 2002, "month": 11, "day": 10, "hour": 1, "minute": 8}}

    Input: Nov. 13 2020 | 5 min read
    Output: {{"year": 2020, "month": 11, "day": 13, "hour": null, "minute": null}}"""
    prompt = ChatPromptTemplate([("system", system_prompt), ("human", "{input}")])
    structured_llm = llm.with_structured_output(Datetime)
    instructed_structured_llm = prompt | structured_llm
    return instructed_structured_llm.invoke(text)


def _parse_date(text: str, lang_code: str | None = None, llm_fallback: bool = False) -> set[Datetime]:
    """
    Parses a date string into one or more possible `Datetime` objects using multiple strategies:
    - Standard fromisofromat
    - dateparser with different orders
    - LLM as optional fallback to handle ambiguous or incomplete dates.
      LLM is guaranteed to return Datetime due to SO.

    Returns set of `Datetime` parsed interpretations.
    """

    languages = [lang_code[:2]] if lang_code and lang_code[:2] in language_order else None
    dp_parsers = {
        order: DateDataParser(
            languages=languages,
            settings={
                "RETURN_TIME_AS_PERIOD": True,
                "REQUIRE_PARTS": ["day", "month", "year"],
                "DATE_ORDER": order
            }
        )
        for order in ["DMY", "MDY", "YMD"]
    }

    #print(f"Input date: {text}")

    # 1. Fromisoformat
    try:
        parsed_date = date.fromisoformat(text)
        #print(f"    1. Date.fromisoformat: {parsed_date}")
        return {Datetime.from_py_datetime(parsed_date)}
    except Exception:
        try:
            parsed_date = datetime.fromisoformat(text)
            #print(f"    2. Datetime.fromisoformat: {parsed_date}")
            return {Datetime.from_py_datetime(parsed_date)}
        except Exception:
            pass

    # 2. Dateparser: other formats, non-deterministic order
    parsed_interpretations = set()
    for order in ["DMY", "MDY", "YMD"]:
        parsed_date = dp_parsers[order].get_date_data(text)
        if parsed_date and parsed_date.date_obj:
            parsed_interpretations.add(Datetime.from_dateparser(parsed_date))
    if parsed_interpretations:
        #print(f"    3. Dateparser: {parsed_interpretations}")
        return parsed_interpretations

    # 3. LLM fallback: complex/incomplete.
    if llm_fallback:
        parsed_date = _llm_parse_date(text)
        #print(f"    4. LLM: {parsed_date}")
        return {parsed_date}

    return {}


def _reset_fields(date: Datetime, fields: set[str]) -> Datetime:
    # Copy `date` since Datetime is immutable for hashing
    dt_as_dict = date.model_dump()
    for field in fields:
        dt_as_dict[field] = None
    return Datetime(**dt_as_dict)


def date_matching(true: list[str], pred: list[str], lang_code: str | None = None,
                  reset_fields: set[str] | None = None, llm_fallback: bool = False) -> TP_FP_FN:

    # This metric scores one date per page. Matching multiple date values with
    # ambiguous parses would require a pairing rule before counting TP, FP, and FN.
    if len(true) > 1 or len(pred) > 1:
        true = [set(true).pop()] if true else []
        pred = [set(pred).pop()] if pred else []

    # {Possible interpretations} or {}
    true_parsed: set[Datetime] = set().union(*(_parse_date(t_str, lang_code, llm_fallback) for t_str in true))
    pred_parsed: set[Datetime] = set().union(*(_parse_date(p_str, lang_code, llm_fallback) for p_str in pred))

    if not all((true_parsed, pred_parsed)):
        # `true` and/or `pred` wasn't parse or empty -> Cannot compare as Datetime's -> Strings hard matching
        return hard_matching(true, pred)

    for true_variant in true_parsed:

        none_fields = {field for field, value in true_variant.model_dump().items() if value is None}
        none_fields = (reset_fields or set()).union(none_fields)
        true_variant = _reset_fields(true_variant, none_fields)

        if true_variant in {_reset_fields(pred_variant, none_fields) for pred_variant in pred_parsed}:
            return (1, 0, 0)

    return (0, 1, 1)


def precision_score(tp: int, fp: int, fn: int) -> float:
    if fp == fn == 0:
        return 1.
    if tp == fp == 0:
        return 0.
    return tp / (tp + fp)


def recall_score(tp: int, fp: int, fn: int) -> float:
    if fp == fn == 0:
        return 1.
    if tp == fn == 0:
        return 0.
    return tp / (tp + fn)


def metrics_from_tp_fp_fns(tp_fp_fns: list[TP_FP_FN]) -> dict[str, float]:
    tp_fp_fn: TP_FP_FN = tuple(map(sum, zip(*tp_fp_fns)))  # type: ignore
    precision = precision_score(*tp_fp_fn)
    recall = recall_score(*tp_fp_fn)
    if precision + recall > 0:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = 0
    return {
        'f1_measure': f1,
        'precision': precision,
        'recall': recall,
    }
