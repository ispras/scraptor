from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean

TOKEN_KEYS = ("input_tokens", "output_tokens", "total_tokens")


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    """Return ``None`` when a rate has no grounded observations."""
    return numerator / denominator if denominator else None


def _mean_non_null(values: list[float | int | None]) -> float | None:
    """Average defined values without interpreting an absent population as zero."""
    present = [value for value in values if value is not None]
    return mean(present) if present else None


def _sum_token_usage(usages: list[dict]) -> dict[str, int]:
    """Combine provider-reported token usage from independent calls."""
    return {
        key: sum(usage.get(key, 0) for usage in usages)
        for key in TOKEN_KEYS
    }


def _page_stage_metrics(raw: dict) -> dict:
    """Derive rates and repair counts from one stage checkpoint on one page."""
    grounded = raw["grounded_attributes"]
    successful_before = raw["successful_before"]
    successful_after = raw["successful_after"]
    unverified_before = grounded - successful_before
    newly_verified = successful_after - successful_before
    return {
        **raw,
        "unverified_before": unverified_before,
        "newly_verified": newly_verified,
        "conditional_repair_rate": _safe_ratio(newly_verified, unverified_before),
        "verified_before_rate": _safe_ratio(successful_before, grounded),
        "verified_after_rate": _safe_ratio(successful_after, grounded),
        "verified_gain": _safe_ratio(newly_verified, grounded),
    }


def _site_stage_metrics(page_stages: list[dict]) -> dict:
    """Aggregate stage checkpoints so that every seed page has equal weight."""
    total_pages = len(page_stages)
    started_stages = [stage for stage in page_stages if stage["stage_started"]]
    started_pages = sum(stage["stage_started"] for stage in page_stages)
    productive_pages = sum(stage["fixed_any"] for stage in page_stages)
    token_usages = [stage["token_usage"] for stage in started_stages]
    result = {
        "total_pages": total_pages,
        "started_pages": started_pages,
        "started_pages_share": _safe_ratio(started_pages, total_pages),
        "productive_pages": productive_pages,
        "productive_pages_share": _safe_ratio(productive_pages, total_pages),
        "productive_given_started": _safe_ratio(productive_pages, started_pages),
        "duration_sec_avg_per_started_page": (
            mean(stage["duration_sec"] for stage in started_stages) if started_stages else None
        ),
        "duration_sec_max": max(
            (stage["duration_sec"] for stage in started_stages),
            default=None,
        ),
        "token_usage_total": _sum_token_usage(token_usages),
        "token_usage_avg_per_started_page": {
            key: mean(usage.get(key, 0) for usage in token_usages) if token_usages else None
            for key in TOKEN_KEYS
        },
        "token_usage_max": {
            key: max((usage.get(key, 0) for usage in token_usages), default=None)
            for key in TOKEN_KEYS
        },
    }
    for key in (
        "total_attributes",
        "grounded_attributes",
        "successful_before",
        "successful_after",
        "unverified_before",
        "newly_verified",
    ):
        result[f"mean_{key}_per_page"] = mean(stage[key] for stage in page_stages) if page_stages else None
    for key in ("verified_before_rate", "verified_after_rate", "verified_gain", "conditional_repair_rate"):
        result[f"mean_{key}"] = _mean_non_null([stage[key] for stage in page_stages])
    return result


def _page_attr_level(variant_to_attr_to_page_resolved_by: dict) -> dict:
    """Pivot final resolution methods to the page-attribute unit used for error analysis."""
    result = defaultdict(lambda: defaultdict(dict))
    for variant, attr_to_pages in variant_to_attr_to_page_resolved_by.items():
        for attr, page_to_method in attr_to_pages.items():
            for page_uuid, method in page_to_method.items():
                result[page_uuid][attr][variant] = {"final_resolved_by": method}
    return {page: {attr: dict(variants) for attr, variants in attrs.items()} for page, attrs in result.items()}


def _final_resolution_distribution(variant_to_attr_to_page_resolved_by: dict) -> dict:
    """Summarize which mechanism supplied the final page-level XPath in each variant."""
    result = {}
    for variant, attr_to_pages in variant_to_attr_to_page_resolved_by.items():
        counts = Counter(method for pages in attr_to_pages.values() for method in pages.values())
        total = sum(counts.values())
        result[variant] = {
            "total_page_attributes": total,
            "counts": dict(sorted(counts.items())),
            "shares": {method: count / total for method, count in sorted(counts.items())} if total else {},
        }
    return result


def compute_xpath_correction_metrics(
    per_page_artifacts: dict,
    variant_to_attr_to_page_resolved_by: dict,
) -> dict:
    """Build page- and site-level metrics from correction checkpoints of one site run.

    The model supplies only facts observed while each page is refined. This function derives all
    rates, aggregates pages, and incorporates the former ``refine_stats`` final-resolution view.

    Args:
        per_page_artifacts: Raw stage snapshots, feedback calls, and token usage indexed by page UUID.
        variant_to_attr_to_page_resolved_by: Final resolution mechanism for every variant and page-attribute pair.

    Returns:
        A JSON-ready report containing page-attribute, page, and site levels.
    """
    page_level = {}
    stages_to_pages = defaultdict(list)
    for page_uuid, artifact in per_page_artifacts.items():
        stages = {
            stage: _page_stage_metrics({
                **raw,
                "token_usage": artifact["stage_token_usage"].get(
                    stage,
                    {key: 0 for key in TOKEN_KEYS},
                ),
            })
            for stage, raw in artifact["stages"].items()
        }
        for stage, metrics in stages.items():
            stages_to_pages[stage].append(metrics)
        page_level[page_uuid] = {
            "stages": stages,
            "feedback_calls": artifact["feedback_calls"],
            "feedback_calls_by_branch": artifact["feedback_calls_by_branch"],
        }

    page_artifacts = list(per_page_artifacts.values())
    feedback_calls_by_branch = {
        branch: sum(artifact["feedback_calls_by_branch"].get(branch, 0) for artifact in page_artifacts)
        for branch in ("main", "no_algo")
    }
    token_usage = _sum_token_usage([
        usage
        for artifact in page_artifacts
        for usage in artifact["stage_token_usage"].values()
    ])
    page_count = len(page_artifacts)
    site_level = {
        "page_count": page_count,
        "stages": {stage: _site_stage_metrics(pages) for stage, pages in stages_to_pages.items()},
        "feedback_calls_total": sum(artifact["feedback_calls"] for artifact in page_artifacts),
        "mean_feedback_calls_per_page": _safe_ratio(
            sum(artifact["feedback_calls"] for artifact in page_artifacts), page_count
        ),
        "feedback_calls_by_branch": feedback_calls_by_branch,
        "mean_feedback_calls_per_page_by_branch": {
            branch: _safe_ratio(calls, page_count) for branch, calls in feedback_calls_by_branch.items()
        },
        "token_usage": token_usage,
        "token_usage_avg_per_page": {
            key: value / page_count if page_count else 0 for key, value in token_usage.items()
        },
        "final_resolution_distribution": _final_resolution_distribution(
            variant_to_attr_to_page_resolved_by
        ),
    }
    return {
        "page_attr_level": _page_attr_level(variant_to_attr_to_page_resolved_by),
        "page_level": page_level,
        "site_level": site_level,
    }


def aggregate_xpath_correction_metrics_across_sites(site_reports: list[dict]) -> dict:
    """Macro-average correction quality and sum workload across sites of one vertical.

    Every site has equal weight in comparative means. Counts and provider token usage remain totals
    because they describe the actual workload of the ablation run.
    """
    sites = [report["site_level"] for report in site_reports]
    if not sites:
        return {}

    stage_names = sorted({stage for site in sites for stage in site["stages"]})
    comparative_stage_keys = (
        "started_pages_share",
        "productive_pages_share",
        "productive_given_started",
        "mean_total_attributes_per_page",
        "mean_grounded_attributes_per_page",
        "mean_successful_before_per_page",
        "mean_successful_after_per_page",
        "mean_unverified_before_per_page",
        "mean_newly_verified_per_page",
        "mean_verified_before_rate",
        "mean_verified_after_rate",
        "mean_verified_gain",
        "mean_conditional_repair_rate",
        "duration_sec_avg_per_started_page",
    )
    stages = {}
    for stage in stage_names:
        stage_sites = [site["stages"][stage] for site in sites if stage in site["stages"]]
        stages[stage] = {
            "total_pages": sum(metrics["total_pages"] for metrics in stage_sites),
            "started_pages": sum(metrics["started_pages"] for metrics in stage_sites),
            "productive_pages": sum(metrics["productive_pages"] for metrics in stage_sites),
            **{
                key: _mean_non_null([metrics[key] for metrics in stage_sites])
                for key in comparative_stage_keys
            },
            "duration_sec_max": max(
                (metrics["duration_sec_max"] for metrics in stage_sites if metrics["duration_sec_max"] is not None),
                default=None,
            ),
            "token_usage_total": _sum_token_usage([
                metrics["token_usage_total"] for metrics in stage_sites
            ]),
            "token_usage_avg_per_started_page": {
                key: _mean_non_null([
                    metrics["token_usage_avg_per_started_page"][key]
                    for metrics in stage_sites
                ])
                for key in TOKEN_KEYS
            },
            "token_usage_max": {
                key: max(
                    (
                        metrics["token_usage_max"][key]
                        for metrics in stage_sites
                        if metrics["token_usage_max"][key] is not None
                    ),
                    default=None,
                )
                for key in TOKEN_KEYS
            },
        }

    page_count = sum(site["page_count"] for site in sites)
    token_usage = _sum_token_usage([site["token_usage"] for site in sites])
    branch_names = sorted({branch for site in sites for branch in site["feedback_calls_by_branch"]})
    return {
        "site_count": len(sites),
        "page_count": page_count,
        "stages": stages,
        "feedback_calls_total": sum(site["feedback_calls_total"] for site in sites),
        "mean_feedback_calls_per_site": mean(site["feedback_calls_total"] for site in sites),
        "mean_feedback_calls_per_page": _mean_non_null([
            site["mean_feedback_calls_per_page"] for site in sites
        ]),
        "feedback_calls_by_branch": {
            branch: sum(site["feedback_calls_by_branch"].get(branch, 0) for site in sites)
            for branch in branch_names
        },
        "mean_feedback_calls_per_page_by_branch": {
            branch: _mean_non_null([
                site["mean_feedback_calls_per_page_by_branch"].get(branch) for site in sites
            ])
            for branch in branch_names
        },
        "token_usage": token_usage,
        "token_usage_avg_per_site": {
            key: value / len(sites) for key, value in token_usage.items()
        },
        "token_usage_avg_per_page": {
            key: value / page_count if page_count else 0 for key, value in token_usage.items()
        },
        "final_resolution_distribution": _macro_resolution_distributions(sites),
    }


def _macro_resolution_distributions(sites: list[dict]) -> dict:
    """Macro-average final-resolution shares, treating an absent method on a site as zero."""
    variants = sorted({variant for site in sites for variant in site["final_resolution_distribution"]})
    result = {}
    for variant in variants:
        methods = sorted({
            method
            for site in sites
            for method in site["final_resolution_distribution"].get(variant, {}).get("shares", {})
        })
        result[variant] = {
            method: mean(
                site["final_resolution_distribution"].get(variant, {}).get("shares", {}).get(method, 0)
                for site in sites
            )
            for method in methods
        }
    return result
