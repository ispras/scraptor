import os
from collections.abc import Iterable
from pathlib import Path
from time import perf_counter
from typing import Any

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
from common_utils.log_utils import log_token_usage, save_json
from selectors_generation.models import SeedPage
from selectors_generation.models.scraptor.constants import DELETABLE_ELEMENTS
from selectors_generation.models.scraptor.node_identification import (
    NodeIdentificationChain,
)
from selectors_generation.models.scraptor.process_page import build_page_fingerprint
from selectors_generation.models.scraptor.schemas import (
    IdentificationMode,
    PageFingerprint,
    ScraptorRunResult,
    SiteOutputState,
    SiteState,
)
from selectors_generation.models.scraptor.utils import to_serializable
from selectors_generation.models.scraptor.voting import CrossPageVoter
from selectors_generation.models.scraptor.xpath_programming_graph import (
    PageXPathRefiner,
)


class ScraptorModelWrapper:

    def __init__(
        self,
        model_provider: str,
        model_name: str,
        prompt_version: str,
        base_url_env: str,
        api_key_env: str,
        identification_mode: str = "text_uid",
        identification_output_token_reserve: int = 4_000,
        llm_kwargs: dict | None = None,
        *,
        tokenizer_name_or_path: str | Path,
        max_context_length: int,
    ):
        self.name = "scraptor"
        self.identification_mode = identification_mode
        self.llm = init_chat_model(
            model_provider=model_provider,
            model=model_name,
            base_url=os.getenv(base_url_env),
            api_key=os.getenv(api_key_env),
            temperature=0,
            **(llm_kwargs or {}),
        )
        self.tracing = TracingContext()
        self.tokenizer = LLMTokenizer(tokenizer_name_or_path, max_context_length)
        self.clean_config = HtmlCleanerConfig(
            lxml_cleaner_config=LxmlCleanerConfig(kill_tags=DELETABLE_ELEMENTS),
            tags_to_clear={"svg", "head"},
            remove_popups=True
        )
        self.site_graph = SiteGenerationGraph(
            llm=self.llm,
            tokenizer=self.tokenizer,
            prompt_version=prompt_version,
            clean_config=self.clean_config,
            identification_mode=identification_mode,
            identification_output_token_reserve=identification_output_token_reserve,
        ).graph

    def generate_selectors(
        self,
        vertical: str,
        vertical_schema: dict,
        site: str,
        site_generation_ds: Iterable[SeedPage],
        dataset_name: str,
        artifact_prefix: str = "",
    ) -> ScraptorRunResult:

        # Run orchestration graph (with LangFuse and token counter)
        token_usage_cb = UsageMetadataCallbackHandler()
        state = SiteState(
            vertical=vertical,
            vertical_description=vertical_schema["description"],
            attrs_schema=vertical_schema["attributes"],
            seed_pages=list(site_generation_ds),
        )
        if len({page["uuid"] for page in state.seed_pages}) != len(state.seed_pages):
            raise ValueError("Seed page UUIDs must be unique")
        site_result_state = self.site_graph.invoke(state, config={
            "callbacks": self.tracing.callbacks + [token_usage_cb],
            "run_name": f"scraptor_{self.identification_mode}_{vertical}_{site}",
        })

        # Log identification artifacts
        identification_artifacts = to_serializable(site_result_state["uuid_to_identification_artifacts"])
        identification_efficiency = {
            "per_page": to_serializable(site_result_state["uuid_to_identification_metrics"]),
            "identification_stage_duration_sec": site_result_state["identification_stage_duration_sec"],
        }
        artifact_path_prefix = f"{artifact_prefix}/" if artifact_prefix else ""
        save_json(
            identification_artifacts,
            f"{artifact_path_prefix}{vertical}_{site}_identification_artifacts.json",
        )

        # Log total token usage
        token_usage: dict[str, int] = get_langgraph_token_usage(token_usage_cb)
        save_json(token_usage, f"{artifact_path_prefix}{vertical}_{site}_token_usage.json")
        metric_vertical = f"{artifact_prefix.replace('/', '_')}_{vertical}" if artifact_prefix else vertical
        log_token_usage(token_usage, metric_vertical, site)

        # Build results
        variant_selectors = to_serializable(site_result_state["variant_to_attr_to_winner_selector"])
        selectors = variant_selectors["feedback_3"]
        correction_artifacts = to_serializable(site_result_state["uuid_to_correction_artifacts"])
        voting_artifacts = to_serializable(site_result_state["variant_to_attr_voting_artifacts"])
        voting_variant_selectors = to_serializable(
            site_result_state["voting_method_to_attr_to_winner_selector"]
        )
        voting_variant_artifacts = to_serializable(site_result_state["voting_method_to_attr_artifacts"])
        attributed_token_usage = self._build_attributed_token_usage(  # Calc for each ablation branch
            identification_efficiency,
            correction_artifacts,
            voting_artifacts,
        )
        voting_variant_attributed_token_usage = self._build_voting_variant_token_usage(
            attributed_token_usage["feedback_3"],
            voting_artifacts["feedback_3"],
            voting_variant_artifacts,
        )

        self.tracing.flush()
        return ScraptorRunResult(
            selectors=selectors,
            token_usage=token_usage,
            variant_selectors=variant_selectors,
            attributed_token_usage=attributed_token_usage,
            identification_artifacts=identification_artifacts,
            identification_efficiency=identification_efficiency,
            correction_artifacts=correction_artifacts,
            variant_to_attr_to_page_resolved_by=to_serializable(
                site_result_state["variant_to_attr_to_page_resolved_by"]
            ),
            voting_artifacts=voting_artifacts,
            voting_variant_selectors=voting_variant_selectors,
            voting_variant_artifacts=voting_variant_artifacts,
            voting_variant_attributed_token_usage=voting_variant_attributed_token_usage,
        )

    @staticmethod
    def _build_attributed_token_usage(
        identification_efficiency: dict,
        correction_artifacts: dict,
        voting_artifacts: dict,
    ) -> dict[str, dict[str, int]]:
        identification_usage = [
            page["token_usage"] for page in identification_efficiency["per_page"].values()
        ]
        stage_usage = {
            page_uuid: artifacts["stage_token_usage"]
            for page_uuid, artifacts in correction_artifacts.items()
        }
        required_stages = {
            "no_algo_no_feedback": (),
            "no_feedback": (),
            "feedback_1": ("feedback_1",),
            "feedback_2": ("feedback_1", "feedback_2"),
            "feedback_3": ("feedback_1", "feedback_2", "feedback_3"),
            "no_algo": ("no_algo_feedback_1", "no_algo_feedback_2", "no_algo_feedback_3"),
        }
        result = {}
        for variant, stages in required_stages.items():
            usages = list(identification_usage)
            usages.extend(
                page_usage[stage]
                for page_usage in stage_usage.values()
                for stage in stages
                if stage in page_usage
            )
            usages.extend(
                artifact["token_usage"]
                for artifact in voting_artifacts.get(variant, {}).values()
            )
            result[variant] = {
                key: sum(usage.get(key, 0) for usage in usages)
                for key in ("input_tokens", "output_tokens", "total_tokens")
            }
        return result

    @staticmethod
    def _build_voting_variant_token_usage(
        feedback_3_usage: dict[str, int],
        feedback_3_voting_artifacts: dict[str, dict],
        voting_variant_artifacts: dict[str, dict[str, dict]],
    ) -> dict[str, dict[str, int]]:
        """Replace the canonical voting cost while keeping the shared feedback_3 pipeline cost."""
        keys = ("input_tokens", "output_tokens", "total_tokens")
        llm_voting_usage = {
            key: sum(artifact["token_usage"].get(key, 0) for artifact in feedback_3_voting_artifacts.values())
            for key in keys
        }
        shared_usage = {key: feedback_3_usage.get(key, 0) - llm_voting_usage[key] for key in keys}
        return {
            method: {
                key: shared_usage[key] + sum(
                    artifact["token_usage"].get(key, 0) for artifact in attr_artifacts.values()
                )
                for key in keys
            }
            for method, attr_artifacts in voting_variant_artifacts.items()
        }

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
        prompt_version: str,
        clean_config: HtmlCleanerConfig,
        identification_mode: IdentificationMode,
        identification_output_token_reserve: int,
    ):
        self.tokenizer = tokenizer
        self.identification_output_token_reserve = identification_output_token_reserve
        self.identification_mode = identification_mode
        self.clean_config = clean_config
        self.identification_chain = NodeIdentificationChain(llm, prompt_version, identification_mode)
        self.page_refiner = PageXPathRefiner(llm, prompt_version)
        self.voter = CrossPageVoter(llm, prompt_version)

        builder = StateGraph(SiteState, output_schema=SiteOutputState)
        builder.add_node("fingerprint_page", self.fingerprint_page)
        builder.add_node("merge_fingerprints", self.start_identification)
        builder.add_node("identify_page_nodes", self.identify_page_nodes)
        builder.add_node("merge_identifications", self.finish_identification)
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
        self.identification_chain.set_schema(state.vertical, state.vertical_description, state.attrs_schema)
        identification_prompt_template = self.identification_chain.identify_prompt.format(
            html="", task=self.identification_chain.task
        )
        max_html_tokens = (
            self.tokenizer.max_context_length
            - self.tokenizer.get_num_tokens(identification_prompt_template)
            - self.identification_output_token_reserve
        )
        if max_html_tokens <= 0:
            raise ValueError("max_context_length must leave room for HTML after the prompt and output reserve")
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
            identification_mode=self.identification_mode,
        )
        return {"uuid_to_fingerprint": {task["uuid"]: fingerprint}}

    # ── Stage 2: Node Identification + Initital XPath (fan-out per page) ─────

    def start_identification(self, state: SiteState):
        return {"identification_stage_started_at": perf_counter()}

    def map_identification_tasks(self, state: SiteState):
        return [
            Send("identify_page_nodes", fingerprint)
            for fingerprint in state.uuid_to_fingerprint.values()
        ]

    def identify_page_nodes(self, fingerprint: PageFingerprint, config: RunnableConfig):
        output = self.identification_chain.invoke(fingerprint, config=config)
        return {
            "uuid_to_identified": {
                fingerprint.page_uuid: output["identification_result"]  # page_uuid -> attr -> AttrIdentification
            },
            "uuid_to_identification_artifacts": {
                fingerprint.page_uuid: output["identification_artifacts"]  # page_uuid -> attr -> AttrIdentificationArtifact
            },
            "uuid_to_identification_metrics": {
                fingerprint.page_uuid: output["identification_metrics"]
            },
        }

    def finish_identification(self, state: SiteState):
        return {
            "identification_stage_duration_sec": perf_counter() - state.identification_stage_started_at,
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
        variant_to_attr_to_page_xpaths = {}
        variant_to_attr_to_page_resolved_by = {}
        for variant, checkpoint in output["checkpoints"].items():
            variant_to_attr_to_page_xpaths[variant] = {
                attr: {task["page_uuid"]: xpath}
                for attr, xpath in checkpoint["attr_xpaths"].items()
            }
            variant_to_attr_to_page_resolved_by[variant] = {
                attr: {task["page_uuid"]: resolved_by}
                for attr, resolved_by in checkpoint["attr_resolved_by"].items()
            }
        return {
            "variant_to_attr_to_page_xpaths": variant_to_attr_to_page_xpaths,
            "variant_to_attr_to_page_resolved_by": variant_to_attr_to_page_resolved_by,
            "uuid_to_correction_artifacts": {
                task["page_uuid"]: {
                    "stages": output["stage_artifacts"],
                    "stage_token_usage": output["stage_token_usage"],
                    "feedback_calls_by_branch": output["feedback_calls_by_branch"],
                    "feedback_calls": output["feedback_calls"],
                }
            },
        }

    # ── Stage 4: Cross-page Voting (fan-out per attr) ────────────────────

    def map_vote_tasks(self, state: SiteState):
        grouped_tasks = {}
        page_order = [page["uuid"] for page in state.seed_pages]
        for variant, attr_to_page_xpaths in state.variant_to_attr_to_page_xpaths.items():
            for attr, page_xpaths in attr_to_page_xpaths.items():
                ordered_page_xpaths = {
                    page_uuid: page_xpaths[page_uuid]
                    for page_uuid in page_order
                    if page_uuid in page_xpaths
                }
                ordered_page_xpaths.update(
                    (page_uuid, xpath)
                    for page_uuid, xpath in page_xpaths.items()
                    if page_uuid not in ordered_page_xpaths
                )
                key = (attr, tuple(ordered_page_xpaths.items()))  # Deduplicate tasks by attr + page_xpaths
                if key not in grouped_tasks:
                    page_to_resolved_texts = {
                        page_uuid: state.uuid_to_identification_artifacts[page_uuid][attr].resolved_texts
                        for page_uuid in ordered_page_xpaths
                        if page_uuid in state.uuid_to_identification_artifacts
                        and attr in state.uuid_to_identification_artifacts[page_uuid]
                    }
                    grouped_tasks[key] = {
                        "variants": [],
                        "attr": attr,
                        "attr_description": state.attrs_schema[attr]["description"],
                        "page_xpaths": ordered_page_xpaths,
                        "uuid_to_fingerprint": {
                            page_uuid: state.uuid_to_fingerprint[page_uuid]
                            for page_uuid in ordered_page_xpaths
                            if page_uuid in state.uuid_to_fingerprint
                        },
                        "page_to_resolved_texts": page_to_resolved_texts,
                    }
                grouped_tasks[key]["variants"].append(variant)
        return [Send("vote_attr", task) for task in grouped_tasks.values()]

    def vote_attr(self, task: dict, config: RunnableConfig):
        voting_variants = None
        if "feedback_3" in task["variants"]:
            voting_variants, voting_variant_artifacts = self.voter.invoke_variants(
                attr=task["attr"],
                attr_description=task["attr_description"],
                page_xpaths=task["page_xpaths"],
                uuid_to_fingerprint=task["uuid_to_fingerprint"],
                page_to_resolved_texts=task["page_to_resolved_texts"],
                config=config,
            )
            winner_xpath = voting_variants["llm"]
            artifact = voting_variant_artifacts["llm"]
        else:
            winner_xpath, artifact = self.voter.invoke(
                attr=task["attr"],
                attr_description=task["attr_description"],
                page_xpaths=task["page_xpaths"],
                uuid_to_fingerprint=task["uuid_to_fingerprint"],
                config=config,
            )
        output = {
            "variant_to_attr_to_winner_selector": {
                variant: {task["attr"]: winner_xpath}
                for variant in task["variants"]
            },
            "variant_to_attr_voting_artifacts": {
                variant: {task["attr"]: artifact}
                for variant in task["variants"]
            },
        }
        if voting_variants is not None:
            output["attr_to_winner_selector"] = {task["attr"]: winner_xpath}
            output["voting_method_to_attr_to_winner_selector"] = {
                method: {task["attr"]: selector}
                for method, selector in voting_variants.items()
            }
            output["voting_method_to_attr_artifacts"] = {
                method: {task["attr"]: method_artifact}
                for method, method_artifact in voting_variant_artifacts.items()
            }
        return output
