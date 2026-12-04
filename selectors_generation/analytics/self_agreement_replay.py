"""Rebuild self-agreement voting/evaluation caches from saved experiment artifacts without LLM calls."""
import json
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from common_utils.html_cleaners import HtmlCleanerConfig, LxmlCleanerConfig
from common_utils.html_utils import Html, extract_by_xpath
from selectors_generation.executors.metrics.selector_exec_metrics import (
    get_site_selectors_exec_result,
)
from selectors_generation.executors.metrics.vertical_dataset_metrics import (
    compute_site_ie_metrics,
)
from selectors_generation.executors.vertical_executor.executor import VerticalExecutor
from selectors_generation.models.scraptor.constants import DELETABLE_ELEMENTS
from selectors_generation.models.scraptor.voting import CrossPageVoter


def make_replay_page(data_path: Path):
    """Load HTML lazily from the local Hugging Face dataset."""
    clean_config = HtmlCleanerConfig(
        lxml_cleaner_config=LxmlCleanerConfig(kill_tags=DELETABLE_ELEMENTS),
        tags_to_clear={"svg", "head"}, remove_popups=True,
    )

    @lru_cache(maxsize=1)
    def load():
        from datasets import load_from_disk
        path = data_path.expanduser()
        if not path.is_dir():
            raise FileNotFoundError(f"Local Hugging Face dataset not found: {path}")
        data = load_from_disk(path)
        index = {uuid: i for i, uuid in enumerate(data["uuid"])}
        if len(index) != len(data):
            raise ValueError("Dataset UUIDs must be unique")
        return data, index

    @lru_cache(maxsize=128)
    def replay_page(uuid):
        data, index = load()
        return Html.from_string(data[index[uuid]]["html"], clean_config)

    return replay_page


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_replay(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def replay_voting(reports, identifications, replay_page):
    selectors, artifacts = {}, {}
    for attr, report in reports.items():
        page_candidates = report["page_candidates"]
        unique = list(dict.fromkeys(xpath for xpath in page_candidates.values() if xpath))
        fingerprints = {uuid: SimpleNamespace(source_page=replay_page(uuid)) for uuid in page_candidates}
        candidates = CrossPageVoter._build_candidates(unique, fingerprints)
        targets = {uuid: identifications[uuid][attr]["resolved_texts"] for uuid in page_candidates}
        winners, details = CrossPageVoter._select_deterministic_variants(candidates, targets)
        selectors[attr] = winners["self_agreement_f1"]
        artifacts[attr] = CrossPageVoter._artifact(
            page_candidates, unique, selectors[attr], "self_agreement_f1", False, {},
            details["self_agreement_f1"],
        )
    return selectors, artifacts


def save_metrics(output, vertical, attrs_schema, site_ie, site_exec, site_usage):
    ie = VerticalExecutor.compute_vertical_ie_metrics(None, site_ie, set(attrs_schema))
    execution = VerticalExecutor.compute_vertical_exec_metrics(None, site_exec, set(attrs_schema))
    usage = {key: sum(item[key] for item in site_usage) for key in site_usage[0]}
    for suffix, value in [("ie_metrics", ie), ("exec_metrics", execution), ("attributed_token_usage", usage)]:
        save_replay(output / f"_vertical_{vertical}_{suffix}.json", value)


def replay_run(run, output, vertical, branch, attrs_schema, replay_page):
    """Restore a complete run if its derived cache is missing or incomplete."""
    output.mkdir(parents=True, exist_ok=True)
    base = run / "variants" / branch
    metric_paths = {
        suffix: output / f"_vertical_{vertical}_{suffix}.json"
        for suffix in ("ie_metrics", "exec_metrics", "attributed_token_usage")
    }
    n_sites = read_json(run / f"_vertical_{vertical}_xpath_correction_metrics.json")["site_count"]
    if (all(path.is_file() for path in metric_paths.values())
            and len(list(output.glob(f"{vertical}_*_ie_metrics.json"))) == n_sites
            and len(list(output.glob(f"{vertical}_*_voting_artifacts.json"))) == n_sites):
        return output
    site_ie, site_exec, site_usage = [], [], []
    voting_paths = sorted(base.glob(f"{vertical}_*_voting_artifacts.json"))
    assert len(voting_paths) == read_json(run / f"_vertical_{vertical}_xpath_correction_metrics.json")["site_count"]
    for voting_path in voting_paths:
        prefix = voting_path.name.removesuffix("_voting_artifacts.json")
        identification = read_json(run / f"{prefix}_identification_artifacts.json")
        canonical = read_json(run / f"voting_variants/self_agreement_f1/{prefix}_voting_artifacts.json")
        canonical_selectors, _ = replay_voting(canonical, identification, replay_page)
        assert canonical_selectors == {attr: report["winner_selector"] for attr, report in canonical.items()}, prefix
        reports = read_json(voting_path)
        selectors, voting_artifacts = replay_voting(reports, identification, replay_page)
        original = read_json(base / f"{prefix}_gt_pred.json")
        assert original, f"No evaluation pages: {prefix}"
        check_uuid, check_values = next(iter(original.items()))
        check_predictions = {
            attr: extract_by_xpath(replay_page(check_uuid).clean_dom, report["winner_selector"])[0]
            if report["winner_selector"] else [] for attr, report in reports.items()
        }
        assert check_predictions == check_values["pred"], (prefix, branch, check_uuid)
        gt_pred = {uuid: {
            "gt": values["gt"],
            "pred": {attr: values["pred"][attr] if selectors[attr] == reports[attr]["winner_selector"]
                     else extract_by_xpath(replay_page(uuid).clean_dom, selectors[attr])[0]
                     if selectors[attr] else [] for attr in values["gt"]},
        } for uuid, values in original.items()}
        ie, _ = compute_site_ie_metrics(gt_pred, attrs_schema, verbose_predictions=False)
        execution = get_site_selectors_exec_result(ie)
        original_usage = read_json(base / f"{prefix}_attributed_token_usage.json")
        usage = {key: original_usage[key] - sum(report["token_usage"][key] for report in reports.values())
                 for key in ("input_tokens", "output_tokens", "total_tokens")}
        assert all(value >= 0 for value in usage.values()), prefix
        for suffix, value in [("selectors", selectors), ("voting_artifacts", voting_artifacts),
                              ("gt_pred", gt_pred), ("ie_metrics", ie), ("exec_res", execution),
                              ("attributed_token_usage", usage)]:
            save_replay(output / f"{prefix}_{suffix}.json", value)
        site_ie.append(ie)
        site_exec.append(execution)
        site_usage.append(usage)
    save_metrics(output, vertical, attrs_schema, site_ie, site_exec, site_usage)
    return output
