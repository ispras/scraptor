import json
import logging
import subprocess
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from langchain.messages import HumanMessage
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import merge_configs
from langgraph.graph import END, START, StateGraph
from lxml.cssselect import CSSSelector

from common_utils.html_utils import (
    extract_by_xpath,
    get_html_from_tree,
    get_nodes_by_xpath,
)
from common_utils.llm_utils import get_langgraph_token_usage
from selectors_generation.models.scraptor.prompts import get_prompts
from selectors_generation.models.scraptor.schemas import (
    AttrIdentification,
    AttrRefinerRecord,
    PageFingerprint,
    RefinerOutputState,
    RefinerState,
    build_refined_xpaths_model,
)
from selectors_generation.models.scraptor.utils import get_condensed_tree, get_texts_f1

logger = logging.getLogger(__name__)


class PageXPathRefiner:
    """Per-page XPath refinement for all attributes at once.

    Graph flow:
        verify initial once, then run the main and no-algorithm feedback branches.
    """

    def __init__(self, llm: BaseChatModel, prompt_version: str):
        self.prompt_version = prompt_version
        self.llm = llm

        self.feedback_prompt = PromptTemplate.from_template(
            get_prompts(self.prompt_version).feedback_prompt, template_format="jinja2"
        )

        self.selector_generator_path = str(Path(__file__).parent / "css-selector-generator" / "run.js")

        self.main_graph = self._build_branch_graph(include_algo=True)
        self.no_algo_graph = self._build_branch_graph(include_algo=False)

    def _build_branch_graph(self, include_algo: bool):
        builder = StateGraph(RefinerState, output_schema=RefinerOutputState)
        builder.add_node("refine_xpaths", self.refine_xpaths)
        builder.add_node("collect_results", self.collect_results)
        if include_algo:
            builder.add_node("run_algo", self.run_algo)
            builder.add_conditional_edges(START, self._after_verify, ["run_algo", "collect_results"])
            builder.add_conditional_edges("run_algo", self._after_algo, ["refine_xpaths", "collect_results"])
        else:
            builder.add_conditional_edges(START, self._after_no_algo_start, ["refine_xpaths", "collect_results"])
        builder.add_conditional_edges("refine_xpaths", self._should_refine, ["refine_xpaths", "collect_results"])
        builder.add_edge("collect_results", END)
        return builder.compile()

    def invoke(
            self,
            page_uuid: str,
            fingerprint: PageFingerprint,
            attr_schema: dict[str, dict],
            page_identifications: dict[str, AttrIdentification],  # attr -> AttrIdentification
            config: RunnableConfig | None = None,
        ) -> dict:
        """Refine one page and return selector checkpoints for every correction variant."""

        attrs_tracker = {}  # Per-attribute tracking within a page refinement run
        for attr, identification in page_identifications.items():
            attrs_tracker[attr] = AttrRefinerRecord(
                attr_description=attr_schema[attr]["description"],
                attr_identification=identification,
            )

            # No resolved nodes: mark 'done', after 'collect_results' resolved_by="not_found", XPath = "" (default)
            are_nodes_found = len(identification.text_uids) > 0
            if not are_nodes_found:
                attrs_tracker[attr].xpath = ""
                attrs_tracker[attr].done = True

        state = RefinerState(
            page_uuid=page_uuid,
            fingerprint=fingerprint,
            attrs_tracker=attrs_tracker,
        )

        # Verify initial XPaths
        initial_started_at = perf_counter()
        before_initial = deepcopy(state.attrs_tracker)
        initial_update = self.verify_initial_xpaths(state)
        initial_duration_sec = perf_counter() - initial_started_at

        verified_state = state.model_copy(update=initial_update, deep=True)
        initial_started = any(
            rec.attr_identification.text_uids and rec.attr_identification.xpath
            for rec in before_initial.values()
        )
        verified_state.checkpoints = {
            "no_algo_no_feedback": self._snapshot(verified_state.attrs_tracker),
        }
        verified_state.stage_artifacts = {
            "initial": self._stage_artifact(
                before_initial,
                verified_state.attrs_tracker,
                stage_started=initial_started,
                duration_sec=initial_duration_sec if initial_started else 0.0,
            )
        }

        main_state = verified_state.model_copy(update={"branch": "main"}, deep=True)
        no_algo_state = verified_state.model_copy(update={"branch": "no_algo"}, deep=True)
        main_output = self.main_graph.invoke(
            main_state,
            config=merge_configs(config or {}, {"run_name": f"refine_main_{page_uuid}"}),
        )
        no_algo_output = self.no_algo_graph.invoke(
            no_algo_state,
            config=merge_configs(config or {}, {"run_name": f"refine_no_algo_{page_uuid}"}),
        )

        checkpoints = {**main_output["checkpoints"], "no_algo": no_algo_output["checkpoints"]["no_algo"]}
        stages = {**main_output["stage_artifacts"], **no_algo_output["stage_artifacts"]}
        stage_token_usage = {**main_output["stage_token_usage"], **no_algo_output["stage_token_usage"]}
        feedback_calls_by_branch = {
            branch: sum(
                artifact["stage_started"]
                for stage, artifact in stages.items()
                if stage.startswith(prefix)
            )
            for branch, prefix in (("main", "feedback_"), ("no_algo", "no_algo_feedback_"))
        }
        return {
            "checkpoints": checkpoints,
            "stage_artifacts": stages,
            "stage_token_usage": stage_token_usage,
            "feedback_calls_by_branch": feedback_calls_by_branch,
            "feedback_calls": sum(feedback_calls_by_branch.values()),
        }

    # Helpers

    def _get_pending_attrs(self, state: RefinerState) -> dict[str, AttrRefinerRecord]:
        """Attrs that still need work."""
        return {attr: rec for attr, rec in state.attrs_tracker.items() if not rec.done}

    def _all_done(self, state: RefinerState) -> bool:
        return all(rec.done for rec in state.attrs_tracker.values())

    @staticmethod
    def _successful_count(attrs_tracker: dict[str, AttrRefinerRecord]) -> int:
        return sum(bool(rec.resolved_by) for rec in attrs_tracker.values())

    @staticmethod
    def _grounded_count(attrs_tracker: dict[str, AttrRefinerRecord]) -> int:
        return sum(bool(rec.attr_identification.text_uids) for rec in attrs_tracker.values())

    def _stage_artifact(
        self,
        before: dict[str, AttrRefinerRecord],
        after: dict[str, AttrRefinerRecord],
        stage_started: bool,
        duration_sec: float = 0.0,
    ) -> dict:
        successful_before = self._successful_count(before)
        successful_after = self._successful_count(after)
        return {
            "total_attributes": len(before),
            "grounded_attributes": self._grounded_count(before),
            "successful_before": successful_before,
            "successful_after": successful_after,
            "stage_started": stage_started,
            "fixed_any": successful_after > successful_before,
            "duration_sec": duration_sec,
        }

    @staticmethod
    def _snapshot(attrs_tracker: dict[str, AttrRefinerRecord]) -> dict:
        attr_xpaths = {}
        attr_resolved_by = {}
        for attr, rec in attrs_tracker.items():
            if rec.xpath:
                attr_xpaths[attr] = rec.xpath
                attr_resolved_by[attr] = rec.resolved_by
            elif rec.evaluations:
                best = max(rec.evaluations, key=lambda evaluation: evaluation["score"])
                attr_xpaths[attr] = best["xpath"]
                attr_resolved_by[attr] = "best_score"
            else:
                attr_xpaths[attr] = ""
                attr_resolved_by[attr] = "not_found"
        return {"attr_xpaths": attr_xpaths, "attr_resolved_by": attr_resolved_by}

    # Graph nodes

    def verify_initial_xpaths(self, state: RefinerState) -> dict:
        """Check if xpaths from identification already work."""
        updated_attrs = dict(state.attrs_tracker)

        for attr, rec in updated_attrs.items():
            if rec.done:  # Attr wasn't found on identification stage
                continue

            initial_xpath = rec.attr_identification.xpath
            if not initial_xpath:
                continue

            updated_attrs[attr] = self._evaluate_xpath(
                fingerprint=state.fingerprint,
                attr_record=rec,
                xpath=initial_xpath,
                resolver="initial"
            )

        return {"attrs_tracker": updated_attrs}

    def _after_verify(self, state: RefinerState) -> str:
        return "collect_results" if self._all_done(state) else "run_algo"

    def _after_no_algo_start(self, state: RefinerState) -> str:
        return "collect_results" if self._all_done(state) else "refine_xpaths"

    def run_algo(self, state: RefinerState) -> dict:
        """Try deterministic CSS selector for pending attrs."""
        started_at = perf_counter()
        before = deepcopy(state.attrs_tracker)
        updated_attrs = dict(state.attrs_tracker)
        stage_started = False

        for attr, rec in updated_attrs.items():
            if rec.done:
                continue

            text_signatures = [
                state.fingerprint.text_node_signatures[uid] 
                for uid in rec.attr_identification.text_uids
            ]

            kinds = {sig.kind for sig in text_signatures}
            if len(kinds) > 1:
                continue  # skip algo, go to LLM
            kind = kinds.pop()  # text or tail
            if kind == "text":
                node_xpaths = list({sig.parent_xpath for sig in text_signatures})
            else:
                node_xpaths = list({sig.anchor_xpath for sig in text_signatures})

            algo_dom = deepcopy(state.fingerprint.source_page.clean_dom)
            uids = []
            for idx, node_xpath in enumerate(node_xpaths):
                node = algo_dom.xpath(node_xpath)[0]
                node.set("_uid", str(idx))
                uids.append(idx)

            answer = json.loads(
                subprocess.run(
                    ["node", self.selector_generator_path],
                    input=json.dumps({"html": get_html_from_tree(algo_dom), "uids": uids}),
                    capture_output=True, text=True,
                ).stdout
            )
            stage_started = True

            if "error" in answer:
                # TODO loud failure
                continue

            css_xpath = CSSSelector(answer["selector"]).path
            if kind == "text":
                xpath = f"{css_xpath}/text()[1]"
            else:
                xpath = f"{css_xpath}/following-sibling::text()[1]"
           
            updated_attrs[attr] = self._evaluate_xpath(
                fingerprint=state.fingerprint,
                attr_record=rec,
                xpath=xpath,
                resolver="algo"
            )

        return {
            "attrs_tracker": updated_attrs,
            "checkpoints": {
                **state.checkpoints,
                "no_feedback": self._snapshot(updated_attrs),
            },
            "stage_artifacts": {
                **state.stage_artifacts,
                "algo": self._stage_artifact(
                    before,
                    updated_attrs,
                    stage_started,
                    perf_counter() - started_at if stage_started else 0.0,
                ),
            },
        }

    def _after_algo(self, state: RefinerState) -> str:
        return "collect_results" if self._all_done(state) else "refine_xpaths"

    def refine_xpaths(self, state: RefinerState, config: RunnableConfig) -> dict:
        """LLM refines XPaths for pending attrs."""
        started_at = perf_counter()
        before = deepcopy(state.attrs_tracker)
        pending_attrs = self._get_pending_attrs(state)  # Attr -> AttrRefinerRecord
        attempt = state.attempts + 1
        stage = f"feedback_{attempt}" if state.branch == "main" else f"no_algo_feedback_{attempt}"

        message = self.feedback_prompt.format(
            attrs=pending_attrs, text_node_signatures=state.fingerprint.text_node_signatures
        )
        feedback_task = [HumanMessage(message)]

        RefinedXPaths = build_refined_xpaths_model(list(pending_attrs.keys()))
        llm_refiner = self.llm.with_structured_output(RefinedXPaths).with_retry(stop_after_attempt=5)
        usage_callback = UsageMetadataCallbackHandler()
        call_config = merge_configs(config, {"callbacks": [usage_callback]})
        updated_attrs = dict(state.attrs_tracker)

        failure = None
        try:
            attr_to_xpath = llm_refiner.invoke(feedback_task, config=call_config)
        except Exception as exc:
            attr_to_xpath = None
            failure = type(exc).__name__

        if attr_to_xpath is None:
            failure = failure or "empty structured output"
            logger.warning("Scraptor refinement failed for page %s at %s: %s", state.page_uuid, stage, failure)
        else:
            for attr, rec in pending_attrs.items():
                updated_attrs[attr] = self._evaluate_xpath(
                    fingerprint=state.fingerprint,
                    attr_record=rec,
                    xpath=getattr(attr_to_xpath, attr),
                    resolver=f"refine_{attempt}",
                )

        checkpoints = dict(state.checkpoints)
        if state.branch == "main":
            checkpoints[f"feedback_{attempt}"] = self._snapshot(updated_attrs)
        return {
            "attrs_tracker": updated_attrs,
            "attempts": attempt,
            "checkpoints": checkpoints,
            "stage_artifacts": {
                **state.stage_artifacts,
                stage: self._stage_artifact(
                    before,
                    updated_attrs,
                    stage_started=True,
                    duration_sec=perf_counter() - started_at,
                ),
            },
            "stage_token_usage": {
                **state.stage_token_usage,
                stage: get_langgraph_token_usage(usage_callback),
            },
        }

    def _should_refine(self, state: RefinerState) -> str:
        if self._all_done(state) or state.attempts >= state.max_attempts:
            return "collect_results"

        if any(self._can_refine_attr(rec) for rec in state.attrs_tracker.values()):
            return "refine_xpaths"

        return "collect_results"

    def _can_refine_attr(self, rec) -> bool:
        if rec.done:
            return False

        # If last attempt was already tried before, likely LLM is stuck and we should stop.
        if not rec.evaluations:
            return True
        last_xpath = rec.evaluations[-1]["xpath"]
        tried_xpaths = [evaluation["xpath"] for evaluation in rec.evaluations]
        return tried_xpaths.count(last_xpath) == 1

    def collect_results(self, state: RefinerState) -> dict:
        """Pick best XPath for each attr and record resolution method."""
        final_snapshot = self._snapshot(state.attrs_tracker)
        checkpoints = dict(state.checkpoints)
        stages = dict(state.stage_artifacts)

        if state.branch == "main":
            previous = checkpoints["no_algo_no_feedback"]
            for variant in ("no_feedback", "feedback_1", "feedback_2"):
                previous = checkpoints.setdefault(variant, previous)
            checkpoints["feedback_3"] = final_snapshot
            previous_success = stages["initial"]["successful_after"]
            for stage in ("algo", "feedback_1", "feedback_2", "feedback_3"):
                if stage not in stages:
                    stages[stage] = {
                        "total_attributes": len(state.attrs_tracker),
                        "grounded_attributes": self._grounded_count(state.attrs_tracker),
                        "successful_before": previous_success,
                        "successful_after": previous_success,
                        "stage_started": False,
                        "fixed_any": False,
                        "duration_sec": 0.0,
                    }
                previous_success = stages[stage]["successful_after"]
        else:
            checkpoints["no_algo"] = final_snapshot
            previous_success = stages["initial"]["successful_after"]
            for stage in ("no_algo_feedback_1", "no_algo_feedback_2", "no_algo_feedback_3"):
                if stage not in stages:
                    stages[stage] = {
                        "total_attributes": len(state.attrs_tracker),
                        "grounded_attributes": self._grounded_count(state.attrs_tracker),
                        "successful_before": previous_success,
                        "successful_after": previous_success,
                        "stage_started": False,
                        "fixed_any": False,
                        "duration_sec": 0.0,
                    }
                previous_success = stages[stage]["successful_after"]

        return {
            "attr_xpaths": final_snapshot["attr_xpaths"],
            "attr_resolved_by": final_snapshot["attr_resolved_by"],
            "checkpoints": checkpoints,
            "stage_artifacts": stages,
            "stage_token_usage": state.stage_token_usage,
        }

    # Feedback

    def _get_page_feedback(
        self,
        fingerprint: PageFingerprint,
        attr_record: AttrRefinerRecord,
        xpath: str,
    ) -> dict:
        """Evaluate XPath against target nodes on a single page."""
        
        extracted_texts, xpath_validity = (
            extract_by_xpath(fingerprint.source_page.clean_dom, xpath) if xpath else ([], True)
        )

        initial_text_uids = attr_record.attr_identification.text_uids
        generated_texts = [fingerprint.text_node_signatures[uid].text for uid in initial_text_uids]

        missing = set(generated_texts) - set(extracted_texts)
        surplus = set(extracted_texts) - set(generated_texts)
        
        f1 = get_texts_f1(expected=generated_texts, extracted=extracted_texts)

        reports = [f"Extracted: {extracted_texts}"]
        if missing:
            reports.append(f"Missing: {list(missing)}")
        if surplus:
            reports.append(f"Surplus: {list(surplus)}")
        if not xpath_validity:
            reports.append(f"Invalid XPath: {xpath}")

        # Build condensed tree showing extracted + expected nodes for feedback context
        previous_fp_node_xpaths = {xpath for evaluation in attr_record.evaluations
                                   for xpath in evaluation["fp_node_xpaths"]}

        extracted_nodes, xpath_validity = (
            get_nodes_by_xpath(fingerprint.source_page.clean_dom, xpath) if xpath else ([], True)
        )
        extracted_node_xpaths = {fingerprint.source_page.clean_dom.getpath(node) for node in extracted_nodes}

        generated_node_xpaths = {
            fingerprint.text_node_signatures[uid].parent_xpath for uid in initial_text_uids
        }

        xpaths_for_snippet = previous_fp_node_xpaths | extracted_node_xpaths | generated_node_xpaths
        condensed_tree = get_condensed_tree(fingerprint.marked_dom, xpaths_for_snippet)

        return {
            "f1": f1,
            "success": xpath_validity and not missing and not surplus,
            "report": ", ".join(reports) if reports else "OK",
            "fp_node_xpaths": extracted_node_xpaths - generated_node_xpaths,
            "condensed_html": get_html_from_tree(condensed_tree),
        }

    def _evaluate_xpath(
        self, fingerprint: PageFingerprint, attr_record: AttrRefinerRecord, xpath: str, resolver: str,
    ) -> AttrRefinerRecord:
        """Evaluate XPath, update attr record with feedback and new xpath if successful."""

        feedback = self._get_page_feedback(fingerprint, attr_record, xpath)

        update = {
            "condensed_html": feedback["condensed_html"],
            "evaluations": attr_record.evaluations + [
                {
                    "resolver": resolver,
                    "xpath": xpath,
                    "score": round(feedback["f1"], 2),
                    "report": feedback["report"],
                    "fp_node_xpaths": feedback["fp_node_xpaths"],
                }
            ],
        }

        if feedback["success"]:
            update |= {
                "xpath": xpath,
                "done": True,
                "resolved_by": resolver,
            }

        return attr_record.model_copy(update=update)
