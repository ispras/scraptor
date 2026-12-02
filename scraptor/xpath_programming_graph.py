import json
import logging
import subprocess
from copy import deepcopy
from pathlib import Path

from langchain.messages import HumanMessage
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

from .prompts.scraptor import FEEDBACK_PROMPT
from .schemas import (
    AttrIdentification,
    AttrRefinerRecord,
    PageFingerprint,
    RefinerOutputState,
    RefinerState,
    build_refined_xpaths_model,
)
from .utils import get_condensed_tree, get_texts_f1

logger = logging.getLogger(__name__)


class PageXPathRefiner:
    """Stage 3. Per-page XPath refinement for all attributes at once.

    Graph flow:
        Verify the initial XPath, try deterministic generation, then refine with LLM feedback.
    """

    def __init__(self, llm: BaseChatModel):
        self.llm = llm
        self.feedback_prompt = PromptTemplate.from_template(FEEDBACK_PROMPT, template_format="jinja2")
        self.selector_generator_path = Path(__file__).parent / "css-selector-generator" / "run.js"

        builder = StateGraph(RefinerState, output_schema=RefinerOutputState)
        builder.add_node("run_algo", self.run_algo)
        builder.add_node("refine_xpaths", self.refine_xpaths)
        builder.add_node("collect_results", self.collect_results)
        builder.add_conditional_edges(START, self._after_verify, ["run_algo", "collect_results"])
        builder.add_conditional_edges("run_algo", self._after_algo, ["refine_xpaths", "collect_results"])
        builder.add_conditional_edges("refine_xpaths", self._should_refine, ["refine_xpaths", "collect_results"])
        builder.add_edge("collect_results", END)
        self.graph = builder.compile()

    def invoke(
            self,
            page_uuid: str,
            fingerprint: PageFingerprint,
            attr_schema: dict[str, dict],
            page_identifications: dict[str, AttrIdentification],  # attr -> AttrIdentification
            config: RunnableConfig | None = None,
        ) -> dict:
        """Refine one page and return its final selectors."""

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

        state = state.model_copy(update=self.verify_initial_xpaths(state))
        return self.graph.invoke(
            state,
            config=merge_configs(config or {}, {"run_name": f"refine_{page_uuid}"}),
        )

    # Helpers

    def _get_pending_attrs(self, state: RefinerState) -> dict[str, AttrRefinerRecord]:
        """Attrs that still need work."""
        return {attr: rec for attr, rec in state.attrs_tracker.items() if not rec.done}

    def _all_done(self, state: RefinerState) -> bool:
        return all(rec.done for rec in state.attrs_tracker.values())

    # Graph nodes

    def verify_initial_xpaths(self, state: RefinerState) -> dict:
        """Check if xpaths from identification already work."""
        updated_attrs = dict(state.attrs_tracker)

        for attr, rec in updated_attrs.items():
            if rec.done:
                logger.info("Page %s: attribute %s not found during node identification", state.page_uuid, attr)
                continue

            initial_xpath = rec.attr_identification.xpath
            if not initial_xpath:
                continue

            updated_attrs[attr] = self._evaluate_xpath(
                attr_name=attr,
                fingerprint=state.fingerprint,
                attr_record=rec,
                xpath=initial_xpath,
                resolver="initial"
            )

        return {"attrs_tracker": updated_attrs}

    def _after_verify(self, state: RefinerState) -> str:
        return "collect_results" if self._all_done(state) else "run_algo"

    def run_algo(self, state: RefinerState) -> dict:
        """Try deterministic CSS selector for pending attrs."""
        updated_attrs = dict(state.attrs_tracker)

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

            try:
                process = subprocess.run(
                    ["node", self.selector_generator_path],
                    input=json.dumps({"html": get_html_from_tree(algo_dom), "uids": uids}),
                    capture_output=True, text=True, check=True,
                )
            except FileNotFoundError as exc:
                raise RuntimeError("Install Node.js and run npm ci for the CSS selector generator.") from exc
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(f"CSS selector generator failed: {exc.stderr.strip()}") from exc
            answer = json.loads(process.stdout)

            if "error" in answer:
                continue

            css_xpath = CSSSelector(answer["selector"]).path
            if kind == "text":
                xpath = f"{css_xpath}/text()[1]"
            else:
                xpath = f"{css_xpath}/following-sibling::text()[1]"

            updated_attrs[attr] = self._evaluate_xpath(
                attr_name=attr,
                fingerprint=state.fingerprint,
                attr_record=rec,
                xpath=xpath,
                resolver="algo"
            )

        logger.info(
            "Page %s: algorithmic generation complete (resolved attributes: %d)",
            state.page_uuid,
            sum(record.resolved_by == "algo" for record in updated_attrs.values()),
        )
        return {"attrs_tracker": updated_attrs}

    def _after_algo(self, state: RefinerState) -> str:
        return "collect_results" if self._all_done(state) else "refine_xpaths"

    def refine_xpaths(self, state: RefinerState, config: RunnableConfig) -> dict:
        """LLM refines XPaths for pending attrs."""
        pending_attrs = self._get_pending_attrs(state)  # Attr -> AttrRefinerRecord
        attempt = state.attempts + 1

        message = self.feedback_prompt.format(
            attrs=pending_attrs, text_node_signatures=state.fingerprint.text_node_signatures
        )
        feedback_task = [HumanMessage(message)]

        RefinedXPaths = build_refined_xpaths_model(list(pending_attrs.keys()))
        llm_refiner = self.llm.with_structured_output(RefinedXPaths).with_retry(stop_after_attempt=5)
        updated_attrs = dict(state.attrs_tracker)

        failure = None
        try:
            attr_to_xpath = llm_refiner.invoke(feedback_task, config=config)
        except Exception as exc:
            attr_to_xpath = None
            failure = type(exc).__name__

        if attr_to_xpath is None:
            failure = failure or "empty structured output"
            logger.warning("Page %s: LLM repair iteration %d failed (%s)", state.page_uuid, attempt, failure)
        else:
            for attr, rec in pending_attrs.items():
                updated_attrs[attr] = self._evaluate_xpath(
                    attr_name=attr,
                    fingerprint=state.fingerprint,
                    attr_record=rec,
                    xpath=getattr(attr_to_xpath, attr),
                    resolver=f"refine_{attempt}",
                )
            logger.info("Page %s: LLM repair iteration %d complete", state.page_uuid, attempt)

        return {"attrs_tracker": updated_attrs, "attempts": attempt}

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
        selectors = {}
        for attr, record in state.attrs_tracker.items():
            selector = record.xpath
            if not selector and record.evaluations:
                selector = max(record.evaluations, key=lambda item: item["score"])["xpath"]
            selectors[attr] = selector
        return {"attr_xpaths": selectors}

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
        self,
        attr_name: str,
        fingerprint: PageFingerprint,
        attr_record: AttrRefinerRecord,
        xpath: str,
        resolver: str,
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
            logger.info(
                "Page %s: attribute %s resolved by %s with XPath %r",
                fingerprint.page_uuid, attr_name, resolver, xpath,
            )
            update |= {
                "xpath": xpath,
                "done": True,
                "resolved_by": resolver,
            }

        return attr_record.model_copy(update=update)
