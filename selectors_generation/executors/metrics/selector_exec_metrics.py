from enum import Enum


class SelectorExecResult(Enum):
    """Selector execution result types."""
    CORRECT = "correct"
    PRECISION_1 = "precision_1"
    RECALL_1 = "recall_1"
    UNEXECUTABLE = "unexecutable"
    OVERESTIMATE = "overestimate"
    NO_GT_NO_PRED = "no_gt_no_pred"
    ELSE = "else"


def get_site_selectors_exec_result(site_ie_metrics: dict[str, dict]) -> dict[str, str]:
    """Computes selector execution results on current site based on IE metrics.
    Args:
        site_ie_metrics: attr -> metric name -> metric value
    Returns:
        attr -> selector execution result (correct, precision_1, recall_1, unexecutable, overestimate, no_gt_no_pred, else)
    """
    attr_to_exec_res = {}
    for attr, metrics in site_ie_metrics.items():
        if metrics["f1_measure"] == 1:
            exec_res = SelectorExecResult.CORRECT.value
        elif metrics["precision"] == 1 and metrics["recall"] < 1:
            exec_res = SelectorExecResult.PRECISION_1.value
            # Extracted: Part of GT
        elif metrics["recall"] == 1 and metrics["precision"] < 1:
            exec_res = SelectorExecResult.RECALL_1.value
            # Extracted: Full GT + some extra
        elif metrics["recall"] == 0:
            exec_res = SelectorExecResult.UNEXECUTABLE.value
            # Extracted: Nothing, but GT is not empty
        elif metrics["precision"] == 0:
            exec_res = SelectorExecResult.OVERESTIMATE.value
            # Extracted: Something, but GT is empty
        elif metrics["f1_measure"] == "-":
            exec_res = SelectorExecResult.NO_GT_NO_PRED.value
        else:
            exec_res = SelectorExecResult.ELSE.value
        attr_to_exec_res[attr] = exec_res
    return attr_to_exec_res
