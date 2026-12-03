import logging
from collections import defaultdict
from functools import partial
from typing import Optional

import pandas
from tabulate import tabulate

from selectors_generation.executors.metrics.text_metrics import (
    date_matching,
    hard_matching,
    metrics_from_tp_fp_fns,
    string_shingle_matching,
)

logger = logging.getLogger(__name__)


METRIC_FUNCTIONS_MAPPING = {
    "non_strict_matching": partial(hard_matching, one_gt_value=True),
    "hard_matching": hard_matching,
    "string_shingle_matching": string_shingle_matching,
    "date_matching": date_matching,
}


def compute_site_ie_metrics(per_page_attr_to_gt_pred: dict, attrs_schema: dict[str, dict], verbose_predictions: bool = True):
    """per_page_attr_to_gt_pred, vertical_schema["attributes"]
    Args:
        per_page_attr_to_gt_pred: page uuid -> 'gt'/'pred' -> attr -> [text]
        attrs_schema: attr -> {"description": , "metric": }
        verbose_predictions: print info about page, gt, pred, metric for each annotation
    Returns:
        Tuple:
        - site_metrics: Attr -> metric name (precision, recall, f1_measure) -> value
        - site_tabulate_stats: List of TP-FP-FN stats for tabulate
    """
    site_attr_tpfpfns = defaultdict(list)
    site_metrics = defaultdict(list)
    site_tabulate_stats = []

    # Collect TP-FP-FNs
    for uuid, gt_pred in per_page_attr_to_gt_pred.items():

        for attr in gt_pred["gt"].keys():
            metric_name = attrs_schema[attr]["metric"]
            metric = METRIC_FUNCTIONS_MAPPING[metric_name]

            extra_kwargs = {}
            tp_fp_fn = metric(gt_pred["gt"][attr], gt_pred["pred"][attr], **extra_kwargs)

            if any(tp_fp_fn):
                site_attr_tpfpfns[attr].append(tp_fp_fn)
                if verbose_predictions:
                    print(f"{uuid}")
                    print(f'{attr=} gt={gt_pred["gt"][attr]}')
                    print(f'pred={gt_pred["pred"][attr]}')
                    print(f"{tp_fp_fn=}")

    # Compute metrics
    for attr, tp_fp_fns in site_attr_tpfpfns.items():

        # Compute TP-FP-FN attribute stat for tabulate
        tps = int(sum(tp for tp, fp, fn in tp_fp_fns))
        fps = int(sum(fp for tp, fp, fn in tp_fp_fns))
        fns = int(sum(fn for tp, fp, fn in tp_fp_fns))
        site_tabulate_stats.append((attr, tps + fns, tps, fps, fns))

        # Compute and log metrics from TP-FP-FNs
        if tp_fp_fns:
            site_metrics[attr] = metrics_from_tp_fp_fns(tp_fp_fns)
        else:
            print(f"WARNING: No examples with {attr} in site")
            site_metrics[attr] = {'f1_measure': "-", 'precision': "-", 'recall': "-", }

    return site_metrics, site_tabulate_stats


def build_site_evaluation_report(
    site_ie_metrics: dict[str, dict],
    site_ie_tabulate_stats: list[list[tuple]],
    site_exec_results: dict[str, str],
    title: str,
) -> str:
    """
    Args:
        site_ie_metrics: Attr -> metric name (precision, recall, f1_measure) -> value
        site_ie_tabulate_stats: List of TP-FP-FN stats for tabulate
        site_exec_results: Attr -> selector execution result
        title: report title
    Returns:
        String report with title, attr-wise TP-FP-FN stats, metrics
    """
    lines = []
    lines.append(f"{title}")
    lines.append(tabulate(site_ie_tabulate_stats, headers=["attribute", "total (TPs+FNs)", "matched (TPs)", "false alarms (FPs)", "missed (FNs)"]) + "\n\n")
    lines.append(pandas.DataFrame.from_dict(site_ie_metrics).T.round(2).to_string() + "\n\n")
    lines.append(pandas.DataFrame([site_exec_results]).T.to_string())

    return "\n".join(lines)


def log_site_metrics(site_metrics: dict[str, dict | str], vertical: str, site: Optional[str] = None):
    """
    Args:
        site_metrics:
        - attr -> metric name -> value
        - attr -> exec result -> value (float, it's for vertical)
        - attr -> exec result (str, it's for site)
        vertical: vertical name
        site: site name (optional)
    """
    if site is None:
        base_log_name = f"_vertical_{vertical}"
    else:
        base_log_name = f"{vertical}_{site}"

    for attr, attr_metrics in site_metrics.items():
        attr_log_name = f"{base_log_name}_{attr}"

        if isinstance(attr_metrics, dict):
            for metric, value in attr_metrics.items():
                logger.debug("%s_%s: %s", attr_log_name, metric, value)
        else:
            value = attr_metrics
            logger.debug("%s_exec_result: %s", attr_log_name, value)
