import logging

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import merge_configs

from common_utils.html_utils import extract_by_xpath
from common_utils.llm_utils import get_langgraph_token_usage
from common_utils.text_utils import normalize_text
from selectors_generation.models.scraptor.prompts import get_prompts
from selectors_generation.models.scraptor.schemas import PageFingerprint, VoteAnswer
from selectors_generation.models.scraptor.utils import get_texts_f1

logger = logging.getLogger(__name__)


class CrossPageVoter:
    """Cross-page voting: run each page's XPath on all pages, LLM picks the best."""

    def __init__(self, llm: BaseChatModel, prompt_version: str):
        """Initialize the structured LLM voter and its prompt."""
        self.llm_voter = llm.with_structured_output(VoteAnswer).with_retry(stop_after_attempt=10)
        self.vote_prompt = PromptTemplate.from_template(
            get_prompts(prompt_version).vote_prompt, template_format="jinja2"
        )

    def invoke(
            self,
            attr: str,
            attr_description: str,
            page_xpaths: dict[str, str],  # page_uuid -> refined xpath
            uuid_to_fingerprint: dict[str, PageFingerprint],
            config: RunnableConfig | None = None,
    ) -> tuple[str, dict]:
        """Select the best XPath for an attribute via cross-page voting.

        Args:
            attr: attribute name
            attr_description: attribute description
            page_xpaths: mapping page_uuid -> xpath
            uuid_to_fingerprint: mapping page_uuid -> PageFingerprint

        Returns:
            A tuple of (winner_xpath, artifact) for the llm method. The XPath
            is empty if there are no candidates or the vote fails. See
            _artifact for the artifact fields.
        """
        winners, artifacts = self.invoke_variants(
            attr=attr,
            attr_description=attr_description,
            page_xpaths=page_xpaths,
            uuid_to_fingerprint=uuid_to_fingerprint,
            page_to_resolved_texts={},
            config=config,
        )
        return winners["llm"], artifacts["llm"]

    def invoke_variants(
        self,
        attr: str,
        attr_description: str,
        page_xpaths: dict[str, str],
        uuid_to_fingerprint: dict[str, PageFingerprint],
        page_to_resolved_texts: dict[str, list[str]],
        config: RunnableConfig | None = None,
    ) -> tuple[dict[str, str], dict[str, dict]]:
        """Run all voting rules over one shared cross-page extraction matrix.

        Pages without grounded identification texts are excluded from Self-agreement F1 because they provide no
        usable self-supervision signal.

        Returns:
            A tuple of (winners, artifacts). Both dictionaries are keyed by
            method (llm, first_page, self_agreement_f1, shortest). Each winner
            is an XPath or an empty string. Each artifact has the fields
            documented in _artifact.
        """
        unique_xpaths = list(dict.fromkeys(xpath for xpath in page_xpaths.values() if xpath))
        candidates = self._build_candidates(unique_xpaths, uuid_to_fingerprint)
        deterministic, details = self._select_deterministic_variants(candidates, page_to_resolved_texts)

        llm_call_performed = len(unique_xpaths) > 1
        llm_usage = {}
        llm_winner = unique_xpaths[0] if unique_xpaths else ""
        if llm_call_performed:
            llm_winner, llm_usage = self._invoke_llm(attr, attr_description, candidates, config)

        winners = {"llm": llm_winner, **deterministic}
        artifacts = {
            method: self._artifact(
                page_xpaths,
                unique_xpaths,
                winner,
                method,
                llm_call_performed if method == "llm" else False,
                llm_usage if method == "llm" else {},
                details.get(method, {}),
            )
            for method, winner in winners.items()
        }
        return winners, artifacts

    @staticmethod
    def _build_candidates(
        unique_xpaths: list[str],
        uuid_to_fingerprint: dict[str, PageFingerprint],
    ) -> dict[int, dict]:
        """Build the extraction matrix once for all voting rules.

        Returns:
            A dictionary keyed by zero-based candidate index. Each record has
            xpath and extractions_on_pages, which maps page UUIDs to lists of
            normalized extracted texts. An invalid XPath yields an empty list
            for the page.
        """
        candidates = {}
        for idx, xpath in enumerate(unique_xpaths):
            extractions = {}
            for page_uuid, fingerprint in uuid_to_fingerprint.items():
                extracted_texts, is_valid = extract_by_xpath(fingerprint.source_page.clean_dom, xpath)
                extractions[page_uuid] = [normalize_text(text) for text in extracted_texts] if is_valid else []
            candidates[idx] = {"xpath": xpath, "extractions_on_pages": extractions}
        return candidates

    @staticmethod
    def _select_deterministic_variants(
        candidates: dict[int, dict],
        page_to_resolved_texts: dict[str, list[str]],
    ) -> tuple[dict[str, str], dict[str, dict]]:
        """Choose deterministic winners, preserving candidate order for reproducible tie-breaking.

        Returns:
            A tuple of (winners, details). Winners maps first_page,
            self_agreement_f1, and shortest to XPaths, or to empty strings
            when there are no candidates. Details has one self_agreement_f1
            entry with candidate_scores (candidate index to mean F1) and
            evaluated_pages (the number of pages with resolved texts).
        """
        if not candidates:
            empty = {method: "" for method in ("first_page", "self_agreement_f1", "shortest")}
            return empty, {"self_agreement_f1": {"candidate_scores": {}, "evaluated_pages": 0}}

        first_idx = next(iter(candidates))
        shortest_idx = min(candidates, key=lambda idx: (len(candidates[idx]["xpath"]), idx))
        eligible_pages = [page_uuid for page_uuid, texts in page_to_resolved_texts.items() if texts]
        candidate_scores = {
            idx: (
                sum(
                    get_texts_f1(
                        expected=page_to_resolved_texts[page_uuid],
                        extracted=candidate["extractions_on_pages"].get(page_uuid, []),
                    )
                    for page_uuid in eligible_pages
                ) / len(eligible_pages)
                if eligible_pages else 0.0
            )
            for idx, candidate in candidates.items()
        }
        self_agreement_idx = min(
            candidates,
            key=lambda idx: (-candidate_scores[idx], len(candidates[idx]["xpath"]), idx),
        )
        return (
            {
                "first_page": candidates[first_idx]["xpath"],
                "self_agreement_f1": candidates[self_agreement_idx]["xpath"],
                "shortest": candidates[shortest_idx]["xpath"],
            },
            {
                "self_agreement_f1": {
                    "candidate_scores": candidate_scores,
                    "evaluated_pages": len(eligible_pages),
                }
            },
        )

    def _invoke_llm(
        self,
        attr: str,
        attr_description: str,
        candidates: dict[int, dict],
        config: RunnableConfig | None,
    ) -> tuple[str, dict]:
        """Ask the LLM to choose from a previously computed extraction matrix.

        Returns:
            A tuple of (winner_xpath, token_usage). The XPath is an empty string
            if the vote fails. Token usage contains input_tokens, output_tokens,
            and total_tokens recorded by the callback.
        """

        message = self.vote_prompt.format(
            attr=attr,
            attr_description=attr_description,
            candidates=candidates,
        )
        usage_callback = UsageMetadataCallbackHandler()
        call_config = merge_configs(config or {}, {"callbacks": [usage_callback]})
        try:
            answer: VoteAnswer | None = self.llm_voter.invoke(message, config=call_config)
        except Exception as exc:
            logger.warning("Scraptor voting failed for %s: %s", attr, type(exc).__name__)
            return "", get_langgraph_token_usage(usage_callback)

        if answer is None or answer.number not in candidates:
            failure = "empty structured output" if answer is None else f"unknown candidate {answer.number}"
            logger.warning("Scraptor voting failed for %s: %s", attr, failure)
            return "", get_langgraph_token_usage(usage_callback)

        return candidates[answer.number]["xpath"], get_langgraph_token_usage(usage_callback)

    @staticmethod
    def _artifact(
        page_xpaths: dict[str, str],
        unique_xpaths: list[str],
        winner_xpath: str,
        voting_method: str,
        llm_call_performed: bool,
        token_usage: dict,
        details: dict,
    ) -> dict:
        """Build the artifact for one voting method.

        Returns:
            A dictionary with page_candidates (page UUID to XPath),
            unique_candidates (the ordered list of distinct XPaths),
            winner_selector (XPath or empty string), voting_method,
            llm_call_performed, and token_usage (input_tokens, output_tokens, and total_tokens).
            Method-specific details are included as top-level fields.
        """
        return {
            "page_candidates": page_xpaths,
            "unique_candidates": unique_xpaths,
            "winner_selector": winner_xpath,
            "voting_method": voting_method,
            "llm_call_performed": llm_call_performed,
            "token_usage": token_usage or {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            **details,
        }
