import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev
from tempfile import mkdtemp

from datasets import Dataset

from common_utils.llm_utils import sum_token_usage
from common_utils.log_utils import (
    log_token_usage,
    save_json,
    save_str,
    use_artifact_directory,
)
from selectors_generation.executors.executors_utils.protocols import (
    SelectorsGenerationModel,
)
from selectors_generation.executors.executors_utils.text_extraction import (
    TextExtractionMixin,
)
from selectors_generation.executors.metrics.identification_metrics import (
    aggregate_identification_metrics_across_sites,
    compute_identification_ablation_metrics,
)
from selectors_generation.executors.metrics.selector_exec_metrics import (
    SelectorExecResult,
    get_site_selectors_exec_result,
)
from selectors_generation.executors.metrics.text_metrics import TextMetrics
from selectors_generation.executors.metrics.vertical_dataset_metrics import (
    build_site_evaluation_report,
    compute_site_ie_metrics,
    log_site_metrics,
)
from selectors_generation.executors.metrics.xpath_correction_metrics import (
    aggregate_xpath_correction_metrics_across_sites,
    compute_xpath_correction_metrics,
)


class VerticalExecutor(TextExtractionMixin):
    """Generate and optionally evaluate selectors on the sites in a vertical."""

    def __init__(self, model: SelectorsGenerationModel, output_dir: str | Path = "artifacts"):
        self.model = model
        self.output_dir = Path(output_dir).resolve()

    def execute(
        self,
        dataset: dict,
        vertical: str,
        num_pages_to_generate: int,
        num_pages_to_eval: int,
        num_seeds: int = 3,
        num_runs: int = 1,
        eval_start_index: int = 99,
        need_eval: bool = True,
        verbose_predictions: bool = True,
    ) -> list[dict]:
        """Run disjoint seed groups on pages selected by the dataset loader."""

        if num_seeds < 1:
            raise ValueError("num_seeds must be at least 1")
        if num_runs < 1:
            raise ValueError("num_runs must be at least 1")
        if num_pages_to_generate < 1:
            raise ValueError("num_pages_to_generate must be at least 1")
        if need_eval and num_pages_to_eval < 1:
            raise ValueError("num_pages_to_eval must be at least 1")
        if need_eval and num_seeds * num_pages_to_generate > eval_start_index:
            raise ValueError("Seed pages must not overlap evaluation pages")
        if vertical not in dataset["schema"]:
            raise ValueError(f"Unknown vertical: {vertical}")

        vertical_schema = dataset["schema"][vertical]
        dataset_name = dataset["dataset_name"]
        dataset = dataset["dataset"]
        if not len(dataset):
            raise ValueError(f"No pages for {vertical}")
        measured_attrs = set(vertical_schema["attributes"])

        self.output_dir.mkdir(parents=True, exist_ok=True)
        experiment_dir = Path(mkdtemp(prefix="experiment-", dir=self.output_dir))
        print(f"Experiment artifacts: {experiment_dir}", file=sys.stderr)

        experiment_results = []
        with use_artifact_directory(experiment_dir):
            for seed_index in range(num_seeds):
                for run_index in range(num_runs):
                    experiment_results.append(
                        self.execute_seed(
                            vertical=vertical,
                            vertical_schema=vertical_schema,
                            dataset=dataset,
                            dataset_name=dataset_name,
                            measured_attrs=measured_attrs,
                            num_pages_to_generate=num_pages_to_generate,
                            num_pages_to_eval=num_pages_to_eval,
                            seed_index=seed_index,
                            run_index=run_index,
                            eval_start_index=eval_start_index,
                            need_eval=need_eval,
                            verbose_predictions=verbose_predictions,
                        )
                    )

            if need_eval:
                self._save_aggregates(vertical, experiment_results)
        return experiment_results

    def execute_seed(
        self,
        vertical: str,
        vertical_schema: dict,
        dataset: Dataset,
        dataset_name: str,
        measured_attrs: set[str],
        num_pages_to_generate: int,
        num_pages_to_eval: int,
        seed_index: int,
        run_index: int,
        eval_start_index: int,
        need_eval: bool,
        verbose_predictions: bool,
    ) -> dict:
        """Run the original vertical experiment for one disjoint set of seed pages."""

        seed_name = f"seed_{seed_index + 1}"
        run_name = f"run_{run_index + 1}"
        experiment_name = f"{seed_name}_{run_name}"
        generation_start_index = seed_index * num_pages_to_generate
        generation_end_index = generation_start_index + num_pages_to_generate
        sites = set(dataset["site"])
        experiments_ie_metrics = defaultdict(list)
        experiments_exec_results = defaultdict(list)
        experiments_attributed_token_usage = defaultdict(list)
        sites_token_usage = []
        sites_identification_metrics = []
        sites_correction_metrics = []
        is_scraptor_ablation = False
        selectors_by_site = {}

        for site in sites:
            site_ds = dataset.filter(lambda s, target_site=site: s == target_site, input_columns="site")
            site_generation_ds = site_ds.select(range(generation_start_index, generation_end_index))

            generation_result = self.model.generate_selectors(
                vertical=vertical,
                site=site,
                site_generation_ds=site_generation_ds,
                dataset_name=dataset_name,
                vertical_schema=vertical_schema,
                artifact_prefix=f"{seed_name}/{run_name}",
            )
            if hasattr(generation_result, "variant_selectors"):
                is_scraptor_ablation = True

                token_usage = generation_result.token_usage  # Site total (useless in ablation)
                variant_selectors = generation_result.variant_selectors

                for variant, usage in generation_result.attributed_token_usage.items():
                    experiment = ("correction", variant)
                    experiments_attributed_token_usage[experiment].append(usage)
                    save_json(
                        usage,
                        self._run_path(
                            seed_index,
                            run_index,
                            self._variant_path(variant, f"{vertical}_{site}_attributed_token_usage.json"),
                        ),
                    )
                    save_json(
                        variant_selectors[variant],
                        self._run_path(
                            seed_index,
                            run_index,
                            self._variant_path(variant, f"{vertical}_{site}_selectors.json"),
                        ),
                    )
                    save_json(
                        generation_result.voting_artifacts[variant],
                        self._run_path(
                            seed_index,
                            run_index,
                            self._variant_path(variant, f"{vertical}_{site}_voting_artifacts.json"),
                        ),
                    )

                voting_variant_selectors = generation_result.voting_variant_selectors
                for method, usage in generation_result.voting_variant_attributed_token_usage.items():
                    experiment = ("voting", method)
                    experiments_attributed_token_usage[experiment].append(usage)
                    prefix = self._run_path(
                        seed_index,
                        run_index,
                        self._experiment_path(*experiment, ""),
                    )
                    save_json(usage, f"{prefix}{vertical}_{site}_attributed_token_usage.json")
                    save_json(
                        voting_variant_selectors[method],
                        f"{prefix}{vertical}_{site}_selectors.json",
                    )
                    save_json(
                        generation_result.voting_variant_artifacts[method],
                        f"{prefix}{vertical}_{site}_voting_artifacts.json",
                    )
            else:
                attr_to_selector, token_usage = generation_result
                variant_selectors = {"feedback_3": attr_to_selector}
                voting_variant_selectors = {}

            selectors_by_site[site] = variant_selectors["feedback_3"]
            sites_token_usage.append(token_usage)

            if is_scraptor_ablation:
                generation_gt = self.build_per_page_attr_to_gt(site_generation_ds, measured_attrs)
                identification_metrics = compute_identification_ablation_metrics(
                    mode=self.model.identification_mode,
                    per_page_attr_to_gt=generation_gt,
                    per_page_artifacts=generation_result.identification_artifacts,
                    efficiency=generation_result.identification_efficiency,
                )
                sites_identification_metrics.append(identification_metrics)
                save_json(
                    identification_metrics,
                    self._run_path(
                        seed_index,
                        run_index,
                        f"{vertical}_{site}_identification_metrics.json",
                    ),
                )

                correction_metrics = compute_xpath_correction_metrics(
                    generation_result.correction_artifacts,
                    generation_result.variant_to_attr_to_page_resolved_by,
                )
                sites_correction_metrics.append(correction_metrics)
                save_json(
                    correction_metrics,
                    self._run_path(
                        seed_index,
                        run_index,
                        f"{vertical}_{site}_xpath_correction_metrics.json",
                    ),
                )

            if need_eval:
                site_eval_ds = site_ds.select(range(eval_start_index, eval_start_index + num_pages_to_eval))
                per_page_attr_to_gt = self.build_per_page_attr_to_gt(site_eval_ds, measured_attrs)
                experiments = [("correction", variant, selectors) for variant, selectors in variant_selectors.items()]
                experiments.extend(
                    ("voting", method, selectors) for method, selectors in voting_variant_selectors.items()
                )
                evaluation_cache = {}
                for axis, variant, attr_to_selector in experiments:
                    prefix = self._run_path(
                        seed_index,
                        run_index,
                        self._experiment_path(axis, variant, "") if is_scraptor_ablation else "",
                    )
                    cache_key = json.dumps(attr_to_selector, sort_keys=True, ensure_ascii=False)
                    if cache_key not in evaluation_cache:
                        per_page_attr_to_extracted = self.model.build_per_page_attr_to_extracted(
                            site_eval_ds, attr_to_selector
                        )
                        per_page_attr_to_gt_pred = self.build_per_page_attr_to_gt_pred(
                            per_page_attr_to_gt, per_page_attr_to_extracted
                        )
                        site_ie_metrics, site_ie_tabulate_stats = compute_site_ie_metrics(
                            per_page_attr_to_gt_pred,
                            vertical_schema["attributes"],
                            verbose_predictions,
                        )
                        site_exec_results = get_site_selectors_exec_result(site_ie_metrics)
                        evaluation_cache[cache_key] = (
                            per_page_attr_to_gt_pred,
                            site_ie_metrics,
                            site_ie_tabulate_stats,
                            site_exec_results,
                        )
                    (
                        per_page_attr_to_gt_pred,
                        site_ie_metrics,
                        site_ie_tabulate_stats,
                        site_exec_results,
                    ) = evaluation_cache[cache_key]
                    save_json(per_page_attr_to_gt_pred, f"{prefix}{vertical}_{site}_gt_pred.json")

                    experiment = (axis, variant)
                    experiments_ie_metrics[experiment].append(site_ie_metrics)
                    save_json(site_ie_metrics, f"{prefix}{vertical}_{site}_ie_metrics.json")
                    if experiment == ("correction", "feedback_3"):
                        log_site_metrics(site_ie_metrics, f"{experiment_name}_{vertical}", site)

                    experiments_exec_results[experiment].append(site_exec_results)
                    save_json(site_exec_results, f"{prefix}{vertical}_{site}_exec_res.json")

                    evaluation_report = build_site_evaluation_report(
                        site_ie_metrics,
                        site_ie_tabulate_stats,
                        site_exec_results,
                        f"Metrics on {vertical}_{site}/{axis}/{variant}",
                    )
                    save_str(evaluation_report, f"{prefix}{vertical}_{site}_eval_report.txt")
                    print(evaluation_report)

        # Merge vertical results
        if need_eval:
            vertical_token_usage = sum_token_usage(sites_token_usage)
            save_json(
                vertical_token_usage,
                self._run_path(seed_index, run_index, f"_vertical_{vertical}_token_usage.json"),
            )
            log_token_usage(vertical_token_usage, f"{experiment_name}_{vertical}")

            vertical_ie_metrics_by_experiment = {}
            vertical_exec_metrics_by_experiment = {}
            for experiment, sites_ie_metrics in experiments_ie_metrics.items():
                axis, variant = experiment
                prefix = self._run_path(
                    seed_index,
                    run_index,
                    self._experiment_path(axis, variant, "") if is_scraptor_ablation else "",
                )
                vertical_ie_metrics = self.compute_vertical_ie_metrics(sites_ie_metrics, measured_attrs)
                vertical_exec_metrics = self.compute_vertical_exec_metrics(
                    experiments_exec_results[experiment], measured_attrs
                )
                vertical_ie_metrics_by_experiment[experiment] = vertical_ie_metrics
                vertical_exec_metrics_by_experiment[experiment] = vertical_exec_metrics
                save_json(vertical_ie_metrics, f"{prefix}_vertical_{vertical}_ie_metrics.json")
                save_json(vertical_exec_metrics, f"{prefix}_vertical_{vertical}_exec_metrics.json")
                if experiment == ("correction", "feedback_3"):
                    log_site_metrics(vertical_ie_metrics, f"{experiment_name}_{vertical}")
                    log_site_metrics(vertical_exec_metrics, f"{experiment_name}_{vertical}")

            for experiment, usages in experiments_attributed_token_usage.items():
                save_json(
                    sum_token_usage(usages),
                    self._run_path(
                        seed_index, run_index,
                        self._experiment_path(
                            *experiment,
                            f"_vertical_{vertical}_attributed_token_usage.json",
                        ),
                    ),
                )

        if sites_identification_metrics:
            vertical_identification_metrics = aggregate_identification_metrics_across_sites(
                sites_identification_metrics
            )
            save_json(
                vertical_identification_metrics,
                self._run_path(seed_index, run_index, f"_vertical_{vertical}_identification_metrics.json"),
            )

        if sites_correction_metrics:
            vertical_correction_metrics = aggregate_xpath_correction_metrics_across_sites(sites_correction_metrics)
            save_json(
                vertical_correction_metrics,
                self._run_path(seed_index, run_index, f"_vertical_{vertical}_xpath_correction_metrics.json"),
            )

        return {
            "selectors": selectors_by_site,
            "is_scraptor_ablation": is_scraptor_ablation,
            "ie_metrics": vertical_ie_metrics_by_experiment if need_eval else {},
            "exec_metrics": vertical_exec_metrics_by_experiment if need_eval else {},
        }

    def _save_aggregates(self, vertical: str, experiment_results: list[dict]) -> None:
        """Save mean metrics with their population std across all seed/run experiments."""
        if not experiment_results:
            return

        is_scraptor_ablation = experiment_results[0]["is_scraptor_ablation"]
        for metrics_key in ("ie_metrics", "exec_metrics"):
            experiments = experiment_results[0][metrics_key].keys()
            for experiment in experiments:
                metrics = [result[metrics_key][experiment] for result in experiment_results]
                aggregated_metrics = self._aggregate_metrics(metrics)
                axis, variant = experiment
                prefix = self._experiment_path(axis, variant, "") if is_scraptor_ablation else ""
                save_json(aggregated_metrics, f"{prefix}_vertical_{vertical}_{metrics_key}.json")
                if experiment == ("correction", "feedback_3"):
                    log_site_metrics(aggregated_metrics, vertical)

    @staticmethod
    def _aggregate_metrics(experiment_metrics: list[dict]) -> dict:
        """Add ``<metric>_std`` next to every numeric mean across experiments."""
        aggregated_metrics = {}
        for attr in experiment_metrics[0]:
            aggregated_metrics[attr] = {}
            for metric in experiment_metrics[0][attr]:
                values = [
                    metrics[attr][metric]
                    for metrics in experiment_metrics
                    if isinstance(metrics[attr][metric], (int, float))
                ]
                if values:
                    aggregated_metrics[attr][metric] = mean(values)
                    # The paper's tables compute sample SD from per-seed metrics.
                    aggregated_metrics[attr][f"{metric}_std"] = pstdev(values)
                else:
                    aggregated_metrics[attr][metric] = "-"
                    aggregated_metrics[attr][f"{metric}_std"] = "-"
        return aggregated_metrics

    @staticmethod
    def _run_path(seed_index: int, run_index: int, filename: str) -> str:
        return f"seed_{seed_index + 1}/run_{run_index + 1}/{filename}"

    @staticmethod
    def _variant_path(variant: str, filename: str) -> str:
        """Place all outputs belonging only to one ablation variant in its folder."""
        return f"variants/{variant}/{filename}"

    @staticmethod
    def _experiment_path(axis: str, variant: str, filename: str) -> str:
        """Separate correction and voting ablations while keeping their output layouts identical."""
        folder = "variants" if axis == "correction" else "voting_variants"
        return f"{folder}/{variant}/{filename}"

    def compute_vertical_exec_metrics(
            self, sites_exec_results: list[dict[str, str]], measured_attrs: set[str]
        ) -> dict:
        """Computes selector execution metrics for vertical by averaging values across sites.

        Args:
            sites_exec_results: List of vertical site's dicts: attr -> selector execution result
            measured_attrs: Set of attributes in vertical
        Returns:
            Attr -> averaged selector execution result across vertical sites
        """
        vertical_exec_metrics = {
            attr: {exec_result.value: 0 for exec_result in SelectorExecResult}
            for attr in measured_attrs.union({"_overall"})
        }
        vertical_valid_attrs_counter = {attr: 0 for attr in measured_attrs.union({"_overall"})}

        # Count selector execution results over sites
        for site_exec_results in sites_exec_results:
            for attr, exec_result in site_exec_results.items():
                if exec_result == SelectorExecResult.NO_GT_NO_PRED.value:
                    continue
                vertical_valid_attrs_counter["_overall"] += 1
                vertical_valid_attrs_counter[attr] += 1
                vertical_exec_metrics["_overall"][exec_result] += 1
                vertical_exec_metrics[attr][exec_result] += 1

        # Average
        for attr, exec_results in vertical_exec_metrics.items():
            if vertical_valid_attrs_counter[attr] > 0:
                for exec_result in exec_results:
                    vertical_exec_metrics[attr][exec_result] /= vertical_valid_attrs_counter[attr]
            else:
                vertical_exec_metrics[attr] = {exec_result: "-" for exec_result in exec_results}

        return vertical_exec_metrics

    def compute_vertical_ie_metrics(
            self, sites_ie_metrics: list[dict], measured_attrs: set[str]
        ) -> dict:
        """Computes IE metrics for vertical by averaging values across sites.

        Args:
            sites_ie_metrics: List of vertical site's dicts: attr -> metric name -> value
            measured_attrs: Set of attributes in vertical
        Returns:
            Attr -> metric name -> averaged metric value across vertical sites
        """
        vertical_ie_metrics = {
            attr: {metric.value: 0 for metric in TextMetrics}
            for attr in measured_attrs.union({"_overall"})
        }
        vertical_valid_attrs_counter = {attr: 0 for attr in measured_attrs.union({"_overall"})}

        # Sum metric over sites
        for site_ie_metrics in sites_ie_metrics:
            for attr, metrics in site_ie_metrics.items():
                if metrics["f1_measure"] == "-":
                    continue
                vertical_valid_attrs_counter["_overall"] += 1
                vertical_valid_attrs_counter[attr] += 1
                for metric_name, metric_value in metrics.items():  # f1, p, r
                    vertical_ie_metrics["_overall"][metric_name] += metric_value
                    vertical_ie_metrics[attr][metric_name] += metric_value

        # Average
        for attr, metrics in vertical_ie_metrics.items():
            if vertical_valid_attrs_counter[attr] > 0:
                for metric_name in metrics:
                    vertical_ie_metrics[attr][metric_name] /= vertical_valid_attrs_counter[attr]
            else:
                vertical_ie_metrics[attr] = {metric: "-" for metric in metrics}

        return vertical_ie_metrics
