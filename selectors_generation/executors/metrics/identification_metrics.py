from __future__ import annotations

from statistics import mean

from selectors_generation.executors.metrics.text_metrics import (
    hard_matching,
    metrics_from_tp_fp_fns,
)


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _metrics(tp_fp_fns: list[tuple[int, int, int]]) -> dict:
    """Calcualte PRF. Sum tp_fp_fns.

    Pooling gives every individual text-node decision equal weight. It is therefore used for page
    and site summaries, whereas vertical-level reporting macro-averages already computed sites.
    """
    values = tp_fp_fns or [(0, 0, 0)]
    result = metrics_from_tp_fp_fns(values)
    result["tp_fp_fn"] = list(map(sum, zip(*values)))
    return result


def _calc_page_attr_metrics(gt: list[str], artifact: dict) -> dict:
    """Evaluate one page-attribute pair.

    Raw identification measures the model response before grounding.
    Resolved grounding measures only nodes found in DOM.
    """
    raw_tp_fp_fn = hard_matching(gt, artifact["raw_texts"])
    resolved_tp_fp_fn = hard_matching(gt, artifact["resolved_texts"])
    mode = artifact["mode"]

    if mode == "text_uid":
        returned_count = len(artifact["raw_uids"])
        invalid_count = len(artifact["invalid_uids"])
        diagnostics = {
            "returned_uid_count": returned_count,
            "valid_uid_count": returned_count - invalid_count,
            "invalid_uid_count": invalid_count,
            "invalid_uid_share": _safe_ratio(invalid_count, returned_count),
        }
    else:
        match_counts = artifact["string_match_counts"]
        returned_count = len(artifact["raw_texts"])
        unresolved_count = sum(count == 0 for count in match_counts.values())
        unique_count = sum(count == 1 for count in match_counts.values())
        ambiguous_count = sum(count > 1 for count in match_counts.values())
        matched_node_count = sum(match_counts.values())
        diagnostics = {
            "returned_string_count": returned_count,
            "unresolved_string_count": unresolved_count,
            "uniquely_resolved_string_count": unique_count,
            "ambiguously_resolved_string_count": ambiguous_count,
            "matched_node_count": matched_node_count,
            "unresolved_string_share": _safe_ratio(unresolved_count, returned_count),
            "ambiguous_string_share": _safe_ratio(ambiguous_count, returned_count),
            "mean_matched_nodes_per_string": _safe_ratio(matched_node_count, returned_count),
        }

    return {
        "raw_prediction_metrics": {
            **metrics_from_tp_fp_fns([raw_tp_fp_fn]),
            "tp_fp_fn": list(raw_tp_fp_fn),
        },
        "resolved_prediction_metrics": {
            **metrics_from_tp_fp_fns([resolved_tp_fp_fn]),
            "tp_fp_fn": list(resolved_tp_fp_fn),
        },
        "diagnostics": diagnostics,
    }


def _aggregate_level(records: list[dict], mode: str) -> dict:
    """Micro-average page-attribute records into a page or site level.

    Diagnostic shares are recomputed from their numerator and denominator rather than averaged,
    preventing small records with unstable rates from receiving disproportionate weight.

    Args:
        records: list of page-attr dicts returned from ``_calc_page_attr_metrics``.
        mode: text identification mode.
    Returns:
        A dict with micro-averaged metrics.
    """
    raw = _metrics([tuple(record["raw_prediction_metrics"]["tp_fp_fn"]) for record in records])
    resolved = _metrics([tuple(record["resolved_prediction_metrics"]["tp_fp_fn"]) for record in records])

    if mode == "text_uid":
        returned = sum(record["diagnostics"]["returned_uid_count"] for record in records)
        invalid = sum(record["diagnostics"]["invalid_uid_count"] for record in records)
        diagnostics = {
            "returned_uid_count": returned,
            "valid_uid_count": returned - invalid,
            "invalid_uid_count": invalid,
            "invalid_uid_share": _safe_ratio(invalid, returned),
        }
    else:
        returned = sum(record["diagnostics"]["returned_string_count"] for record in records)
        unresolved = sum(record["diagnostics"]["unresolved_string_count"] for record in records)
        unique = sum(record["diagnostics"]["uniquely_resolved_string_count"] for record in records)
        ambiguous = sum(record["diagnostics"]["ambiguously_resolved_string_count"]for record in records)
        matched = sum(record["diagnostics"]["matched_node_count"] for record in records)
        diagnostics = {
            "returned_string_count": returned,
            "unresolved_string_count": unresolved,
            "uniquely_resolved_string_count": unique,
            "ambiguously_resolved_string_count": ambiguous,
            "matched_node_count": matched,
            "unresolved_string_share": _safe_ratio(unresolved, returned),
            "ambiguous_string_share": _safe_ratio(ambiguous, returned),
            "mean_matched_nodes_per_string": _safe_ratio(matched, returned),
        }

    return {
        "raw_prediction_metrics": raw,
        "resolved_prediction_metrics": resolved,
        "diagnostics": diagnostics,
    }


def compute_identification_ablation_metrics(
    mode: str,
    per_page_attr_to_gt: dict[str, dict[str, list[str]]],
    per_page_artifacts: dict[str, dict[str, dict]],
    efficiency: dict,
) -> dict:
    """Build the complete identification-ablation report for one site and one mode.

    The report keeps per-attribute results for error analysis, pools them within each page and site,
    and carries page-level execution efficiency (e.g., token usage and durations).

    Args:
        mode: Text identification mode.
        per_page_attr_to_gt: Page uuid -> attr -> [gt texts]
        per_page_artifacts: Page uuid -> attr -> raw and resolved identification artifacts.
        efficiency: Identification execution efficiency at per-page and site levels.

    Returns:
        Nested attribute- (per_page_attr), page- (per_page), and site- (site) level metrics.
    """
    per_page_attr = {}  # page_uuid -> attr -> metrics
    per_page = {}  # page_uuid -> metrics

    # Page averaging
    for page_uuid, attrs_artifacts in per_page_artifacts.items():
        attr_metrics = {}
        for attr, artifact in attrs_artifacts.items():
            gt = per_page_attr_to_gt[page_uuid].get(attr, [])
            attr_metrics[attr] = _calc_page_attr_metrics(gt, artifact)
        per_page_attr[page_uuid] = attr_metrics
        per_page[page_uuid] = {
            **_aggregate_level(list(attr_metrics.values()), mode),
            "efficiency": efficiency["per_page"][page_uuid],
        }

    # Site averaging
    site_records = [
        attr_metrics  # page-attr metrics
        for page_metrics in per_page_attr.values()
        for attr_metrics in page_metrics.values()
    ]
    site = _aggregate_level(site_records, mode)
    site["efficiency"] = {
        "page_count": len(per_page),
        "pages_with_predictions": sum(
            _returned_count(page["diagnostics"], mode) > 0
            for page in per_page.values()
        ),
        "attributes_with_predictions": sum(
            _returned_count(record["diagnostics"], mode) > 0
            for record in site_records
        ),
        **_aggregate_efficiency(
            [page["efficiency"] for page in per_page.values()]
        ),
        "identification_stage_duration_sec": efficiency["identification_stage_duration_sec"],
    }

    return {
        "mode": mode,
        "page_attr_level": per_page_attr,
        "page_level": per_page,
        "site_level": site,
    }


def _returned_count(diagnostics: dict, mode: str) -> int:
    """How many predictions (strings/uids) were returned for attr"""
    key = "returned_uid_count" if mode == "text_uid" else "returned_string_count"
    return diagnostics[key]


def aggregate_identification_metrics_across_sites(site_reports: list[dict]) -> dict:
    """Macro-average comparable site reports into a vertical-level ablation result.
    Args:
        site_reports: List of site reports, each produced by ``compute_identification_ablation_metrics``.

    Returns:
        A vertical summary with macro-averaged quality metrics and execution efficiency.
    """
    mode = site_reports[0]["mode"]
    sites_metrics = [report["site_level"] for report in site_reports]
    result = {
        "mode": mode,
        "site_count": len(sites_metrics),
        "raw_prediction_metrics": _mean_metric_group(  # Macro-avg
            [site["raw_prediction_metrics"] for site in sites_metrics]
        ),
        "resolved_prediction_metrics": _mean_metric_group(  # Macro-avg
            [site["resolved_prediction_metrics"] for site in sites_metrics]
        ),
    }

    # Macro-average site's diagnostic shares
    if mode == "text_uid":
        diagnostic_keys = ["invalid_uid_share"]
    else:
        diagnostic_keys = [
            "unresolved_string_share",
            "ambiguous_string_share",
            "mean_matched_nodes_per_string",
        ]
    result["diagnostics"] = {
        key: _mean_non_null([site["diagnostics"][key] for site in sites_metrics])
        for key in diagnostic_keys
    }

    all_page_efficiency = [
        page["efficiency"]
        for report in site_reports
        for page in report["page_level"].values()
    ]
    result["efficiency"] = {
        "page_count": sum(site["efficiency"]["page_count"] for site in sites_metrics),
        "pages_with_predictions": sum(
            site["efficiency"]["pages_with_predictions"] for site in sites_metrics
        ),
        "attributes_with_predictions": sum(
            site["efficiency"]["attributes_with_predictions"] for site in sites_metrics
        ),
        **_aggregate_efficiency(all_page_efficiency),
        "token_usage_avg_per_site": _average_token_usage(
            [site["efficiency"]["token_usage"] for site in sites_metrics]
        ),
        **_aggregate_site_efficiency(
            [site["efficiency"] for site in sites_metrics]
        ),
    }
    return result


def _mean_metric_group(groups: list[dict]) -> dict:
    """Average already aggregated site quality metrics while deliberately excluding raw counts.
    Currently, this func macro-average PRF among sites.
    """
    return {
        key: mean(group[key] for group in groups)
        for key in ("precision", "recall", "f1_measure")
    }


def _mean_non_null(values: list[float | None]) -> float | None:
    """Average defined rates only; a site with no returned values does not imply a zero rate."""
    present = [value for value in values if value is not None]
    return mean(present) if present else None


def _sum_token_usage(usages: list[dict]) -> dict[str, int]:
    return {
        key: sum(usage[key] for usage in usages)
        for key in ("input_tokens", "output_tokens", "total_tokens")
    }


def _average_token_usage(usages: list[dict]) -> dict[str, float]:
    return {
        key: mean(usage[key] for usage in usages) if usages else 0.0
        for key in ("input_tokens", "output_tokens", "total_tokens")
    }


def _aggregate_efficiency(per_page_efficiency: list[dict]) -> dict:
    token_usages = [efficiency["token_usage"] for efficiency in per_page_efficiency]
    chunk_counts = [efficiency["chunk_count"] for efficiency in per_page_efficiency]
    page_durations = [
        efficiency["page_duration_sec"]
        for efficiency in per_page_efficiency
    ]
    chunk_durations = [
        duration
        for efficiency in per_page_efficiency
        for duration in efficiency["chunk_durations_sec"]
    ]
    return {
        "token_usage": _sum_token_usage(token_usages),
        "token_usage_avg_per_page": _average_token_usage(token_usages),
        "chunk_count": sum(chunk_counts),
        "chunk_count_avg_per_page": mean(chunk_counts) if chunk_counts else 0.0,
        "page_duration_sec_avg": mean(page_durations) if page_durations else 0.0,
        "page_duration_sec_max": max(page_durations, default=0.0),
        "chunk_duration_sec_avg": mean(chunk_durations) if chunk_durations else 0.0,
        "chunk_duration_sec_max": max(chunk_durations, default=0.0),
    }


def _aggregate_site_efficiency(site_efficiency: list[dict]) -> dict:
    stage_durations = [
        efficiency["identification_stage_duration_sec"]
        for efficiency in site_efficiency
    ]
    return {
        "identification_stage_duration_sec_avg": mean(stage_durations),
        "identification_stage_duration_sec_max": max(stage_durations),
    }
