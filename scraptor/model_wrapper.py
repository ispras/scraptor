import logging
import os
from collections.abc import Iterable
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from common_utils.html_cleaners import HtmlCleanerConfig, LxmlCleanerConfig
from common_utils.html_utils import Html, extract_by_xpath
from common_utils.llm_utils import (
    LLMTokenizer,
    TracingContext,
    get_langgraph_token_usage,
)

from .constants import DELETABLE_ELEMENTS
from .node_identification import NodeIdentificationChain
from .process_page import build_page_fingerprint
from .schemas import (
    PageFingerprint,
    ScraptorRunResult,
    SeedPage,
    SiteOutputState,
    SiteState,
)
from .utils import to_serializable
from .voting import CrossPageVoter
from .xpath_programming_graph import PageXPathRefiner

logger = logging.getLogger(__name__)


class ScraptorModelWrapper:

    def __init__(
        self,
        model_provider: str,
        model_name: str,
        base_url_env: str,
        api_key_env: str,
        identification_output_token_reserve: int = 4_000,
        llm_kwargs: dict | None = None,
        *,
        tokenizer_name_or_path: str | Path,
        max_context_length: int,
    ):
        self.name = "scraptor"
        self.tracing = TracingContext()
        self.tokenizer = LLMTokenizer(tokenizer_name_or_path, max_context_length)
        self.llm = init_chat_model(
            model_provider=model_provider,
            model=model_name,
            base_url=os.getenv(base_url_env),
            api_key=os.getenv(api_key_env),
            temperature=0,
            **(llm_kwargs or {}),
        )
        self.clean_config = HtmlCleanerConfig(
            lxml_cleaner_config=LxmlCleanerConfig(kill_tags=DELETABLE_ELEMENTS),
            tags_to_clear={"svg", "head"},
            remove_popups=True
        )
        self.site_graph = SiteGenerationGraph(
            llm=self.llm,
            tokenizer=self.tokenizer,
            clean_config=self.clean_config,
            identification_output_token_reserve=identification_output_token_reserve,
        ).graph

    def generate_selectors(
        self,
        vertical: str,
        vertical_schema: dict,
        site: str,
        site_generation_ds: Iterable[SeedPage],
    ) -> ScraptorRunResult:
        """Generate XPath selectors from HTML seed pages belonging to one site."""

        # Generate selectors and count LLM tokens.
        token_usage_cb = UsageMetadataCallbackHandler()
        state = SiteState(
            vertical=vertical,
            vertical_description=vertical_schema["description"],
            attrs_schema=vertical_schema["attributes"],
            seed_pages=list(site_generation_ds),
        )
        if len({page["uuid"] for page in state.seed_pages}) != len(state.seed_pages):
            raise ValueError("Seed page UUIDs must be unique")
        try:
            site_result_state = self.site_graph.invoke(state, config={
                "callbacks": [token_usage_cb, *self.tracing.callbacks],
                "run_name": f"scraptor_{vertical}_{site}",
            })
        finally:
            self.tracing.flush()

        return ScraptorRunResult(
            selectors=site_result_state["attr_to_winner_selector"],
            token_usage=get_langgraph_token_usage(token_usage_cb),
            identification_artifacts=to_serializable(site_result_state["uuid_to_identification_artifacts"]),
            voting_artifacts=site_result_state["attr_voting_artifacts"],
        )

    def build_per_page_attr_to_extracted(
        self, dataset: Iterable[SeedPage], attr_to_selector: dict[str, str]
    ) -> dict[str, dict]:
        """Returns: page uuid -> attr -> [extracted texts]"""
        return {
            page["uuid"]: self.extract_page(page["html"], attr_to_selector)
            for page in dataset
        }

    def extract_page(self, html: str, attr_to_xpath: dict[str, str]) -> dict[str, list]:
        """Returns: attr -> [extracted texts]"""
        return {
            attr: extract_by_xpath(Html.from_string(html, self.clean_config).clean_dom, xpath)[0] if xpath else []
            for attr, xpath in attr_to_xpath.items()
        }

class SiteGenerationGraph:
    """LangGraph orchestrator for the Scraptor pipeline.

    Stages:
        1. Fingerprint pages (fan-out per page)
        2. Identify nodes + generate XPath (fan-out per page, fan-out per chunk inside)
        3. Merge identification results (per-page → per-attr pivot)
        4. Refine XPath per (page, attr) — verify → run_algo → LLM refine
        5. Cross-page vote per attr — pick best XPath across pages
    """

    def __init__(
        self,
        llm: BaseChatModel,
        tokenizer: LLMTokenizer,
        clean_config: HtmlCleanerConfig,
        identification_output_token_reserve: int,
    ):
        self.tokenizer = tokenizer
        self.identification_output_token_reserve = identification_output_token_reserve
        self.clean_config = clean_config
        self.identification_chain = NodeIdentificationChain(llm)
        self.page_refiner = PageXPathRefiner(llm)
        self.voter = CrossPageVoter()

        builder = StateGraph(SiteState, output_schema=SiteOutputState)
        builder.add_node("fingerprint_page", self.fingerprint_page)
        builder.add_node("merge_fingerprints", lambda _: {})
        builder.add_node("identify_page_nodes", self.identify_page_nodes)
        builder.add_node("merge_identifications", lambda _: {})
        builder.add_node("refine_page_xpath", self.refine_page_xpath)
        builder.add_node("merge_page_xpaths", lambda state: state)
        builder.add_node("vote_attr", self.vote_attr)

        # Stage 1: fan-out per-page fingerprinting
        builder.add_conditional_edges(START, self.map_fingerprint_tasks, ["fingerprint_page"])
        builder.add_edge("fingerprint_page", "merge_fingerprints")

        # Stage 2: fan-out per-page identification
        builder.add_conditional_edges("merge_fingerprints", self.map_identification_tasks, ["identify_page_nodes"])
        builder.add_edge("identify_page_nodes", "merge_identifications")

        # Stage 4: fan-out per-page refinement
        builder.add_conditional_edges("merge_identifications", self.map_refine_tasks, ["refine_page_xpath"])
        builder.add_edge("refine_page_xpath", "merge_page_xpaths")

        # Stage 5: fan-out per-attr voting
        builder.add_conditional_edges("merge_page_xpaths", self.map_vote_tasks, ["vote_attr"])

        builder.add_edge("vote_attr", END)

        self.graph = builder.compile()

    # ── Stage 1: Fingerprinting (fan-out per page) ───────────────────────────

    def map_fingerprint_tasks(self, state: SiteState):
        self.identification_chain.set_schema(state.vertical_description, state.attrs_schema)
        identification_prompt_template = self.identification_chain.identify_prompt.format(
            html="", task=self.identification_chain.task
        )
        max_html_tokens = (
            self.tokenizer.max_context_length
            - self.tokenizer.get_num_tokens(identification_prompt_template)
            - self.identification_output_token_reserve
        )
        if max_html_tokens <= 0:
            raise ValueError(
                "max_context_length must leave room for HTML after the identification prompt and output reserve"
            )
        return [
            Send("fingerprint_page", {"uuid": page["uuid"], "html": page["html"], "max_html_tokens": max_html_tokens})
            for page in state.seed_pages
        ]

    def fingerprint_page(self, task: dict):
        fingerprint = build_page_fingerprint(
            page_uuid=task["uuid"],
            source_html=task["html"],
            max_html_tokens=task["max_html_tokens"],
            clean_config=self.clean_config,
            tokenizer=self.tokenizer,
        )
        return {"uuid_to_fingerprint": {task["uuid"]: fingerprint}}

    # ── Stage 2: Node Identification + Initital XPath (fan-out per page) ─────

    def map_identification_tasks(self, state: SiteState):
        return [
            Send("identify_page_nodes", fingerprint)
            for fingerprint in state.uuid_to_fingerprint.values()
        ]

    def identify_page_nodes(self, fingerprint: PageFingerprint, config: RunnableConfig):
        output = self.identification_chain.invoke(fingerprint, config=config)
        logger.info("Page %s: node identification complete", fingerprint.page_uuid)
        return {
            "uuid_to_identified": {
                fingerprint.page_uuid: output["identification_result"]
                # page_uuid -> attr -> AttrIdentification
            },
            "uuid_to_identification_artifacts": {
                fingerprint.page_uuid: output["identification_artifacts"]
                # page_uuid -> attr -> AttrIdentificationArtifact
            },
        }

    # ── Stage 3: Per-page XPath Refinement (fan-out per page) ──────────

    def map_refine_tasks(self, state: SiteState):
        tasks = []
        for page_uuid, page_identifications in state.uuid_to_identified.items():
            tasks.append(Send("refine_page_xpath", {
                "page_uuid": page_uuid,
                "fingerprint": state.uuid_to_fingerprint[page_uuid],
                "attr_schema": state.attrs_schema,
                "page_identifications": page_identifications,
            }))
        return tasks

    def refine_page_xpath(self, task: dict, config: RunnableConfig):
        output = self.page_refiner.invoke(
            page_uuid=task["page_uuid"],
            fingerprint=task["fingerprint"],
            attr_schema=task["attr_schema"],
            page_identifications=task["page_identifications"],
            config=config,
        )
        return {"uuid_to_page_xpaths": {task["page_uuid"]: output["attr_xpaths"]}}

    # ── Stage 4: Cross-page voting (fan-out per attribute) ──────────

    def map_vote_tasks(self, state: SiteState):
        tasks = []
        for attr in state.attrs_schema:
            page_xpaths = {
                page["uuid"]: state.uuid_to_page_xpaths[page["uuid"]][attr]
                for page in state.seed_pages
            }
            tasks.append(Send("vote_attr", {
                "attr": attr,
                "page_xpaths": page_xpaths,
                "uuid_to_fingerprint": state.uuid_to_fingerprint,
                "page_to_resolved_texts": {
                    uuid: state.uuid_to_identification_artifacts[uuid][attr].resolved_texts
                    for uuid in page_xpaths
                },
            }))
        return tasks

    def vote_attr(self, task: dict):
        selector, artifact = self.voter.invoke(
            task["page_xpaths"], task["uuid_to_fingerprint"], task["page_to_resolved_texts"]
        )
        logger.info("Attribute %s: voting complete, winning XPath: %r", task["attr"], selector)
        return {
            "attr_to_winner_selector": {task["attr"]: selector},
            "attr_voting_artifacts": {task["attr"]: artifact},
        }
