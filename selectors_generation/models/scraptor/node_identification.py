import logging
from collections import defaultdict
from time import perf_counter

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import merge_configs
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from common_utils.html_utils import extract_by_xpath, find_text_nodes_by_text
from common_utils.llm_utils import get_langgraph_token_usage
from selectors_generation.models.scraptor.prompts import (
    get_identification_task,
    get_prompts,
)
from selectors_generation.models.scraptor.schemas import (
    AttrIdentification,
    AttrIdentificationArtifact,
    IdentificationMetrics,
    IdentificationMode,
    IdentificationOutputState,
    IdentificationState,
    PageFingerprint,
    PageIdentificationResultBase,
    build_page_identification_result_model,
    build_text_page_identification_result_model,
)
from selectors_generation.models.scraptor.utils import get_texts_f1

logger = logging.getLogger(__name__)


class NodeIdentificationChain:
    """Identify target values, resolve them to text UIDs, and preserve raw artifacts."""

    def __init__(self, llm: BaseChatModel, prompt_version: str, identification_mode: IdentificationMode):
        self.llm = llm
        self.prompt_version = prompt_version
        self.identification_mode = identification_mode

        prompts = get_prompts(prompt_version)
        prompt = (
            prompts.node_identification_prompt
            if identification_mode == "text_uid"
            else prompts.text_node_identification_prompt
        )
        self.identify_prompt = PromptTemplate.from_template(prompt, template_format="jinja2")

        self.llm_identifier = None
        self.task = None
        self.graph = None

    def set_schema(self, vertical: str, vertical_description: str, attrs_schema: dict[str, dict]):
        result_model = (
            build_page_identification_result_model(attrs_schema)
            if self.identification_mode == "text_uid"
            else build_text_page_identification_result_model(attrs_schema)
        )
        self.llm_identifier = self.llm.with_structured_output(result_model).with_retry(stop_after_attempt=10)
        self.task = get_identification_task(self.prompt_version, vertical, vertical_description, attrs_schema)
        self.attrs_schema = attrs_schema
        self.graph = self.build_graph()

    def invoke(self, fingerprint: PageFingerprint, config: RunnableConfig | None = None) -> IdentificationOutputState:
        if self.graph is None:
            raise RuntimeError("set_schema() must be called before invoke()")

        identifier_usage_callback = UsageMetadataCallbackHandler()
        identification_config = {
            "run_name": f"identify_{self.identification_mode}_{fingerprint.page_uuid}",
            "callbacks": [identifier_usage_callback],
            "metadata": {"page_uuid": fingerprint.page_uuid},
        }

        started_at = perf_counter()
        output = self.graph.invoke(
            IdentificationState(fingerprint=fingerprint),
            config=merge_configs(config or {}, identification_config),
        )
        output["identification_metrics"].page_duration_sec = perf_counter() - started_at
        output["identification_metrics"].token_usage = get_langgraph_token_usage(identifier_usage_callback)

        return output

    def build_graph(self):
        builder = StateGraph(IdentificationState, output_schema=IdentificationOutputState)
        builder.add_node("identify_chunk", self.identify_chunk)
        builder.add_node("merge_and_resolve", self.merge_and_resolve)
        builder.add_conditional_edges(START, self.fan_out_chunks, ["identify_chunk"])
        builder.add_edge("identify_chunk", "merge_and_resolve")
        builder.add_edge("merge_and_resolve", END)
        return builder.compile()

    def fan_out_chunks(self, state: IdentificationState):
        return [Send("identify_chunk", chunk) for chunk in state.fingerprint.identification_chunks]

    def identify_chunk(self, chunk: str, config: RunnableConfig) -> dict:
        message = self.identify_prompt.format(html=chunk, task=self.task)
        started_at = perf_counter()
        failure = None
        try:
            result: PageIdentificationResultBase | None = self.llm_identifier.invoke(message, config=config)
        except Exception as exc:
            result = None
            failure = type(exc).__name__
        duration = perf_counter() - started_at
        if result is None:
            failure = failure or "empty structured output"
            page_uuid = config.get("metadata", {}).get("page_uuid")
            logger.warning("Scraptor identification failed for page %s: %s", page_uuid, failure)
        return {
            "chunk_results": [result] if result is not None else [],
            "chunk_durations_sec": [duration],
        }

    def merge_and_resolve(self, state: IdentificationState) -> dict:
        """Merge chunk results, resolve to text UIDs - with any identification mode.
        Returns attr->AttrIdentification and attr->AttrIdentificationArtifact.
        """
        attr_to_chunk_identifications = defaultdict(list)
        for result in state.chunk_results:
            for attr_name, attr_identification in dict(result.attrs).items():
                attr_to_chunk_identifications[attr_name].append(attr_identification)

        identifications = {}
        artifacts = {}
        for attr_name in self.attrs_schema:
            chunk_identifications = attr_to_chunk_identifications[attr_name]
            if self.identification_mode == "text_uid":
                identification, artifact = _resolve_uid_answers(chunk_identifications, state.fingerprint)
            else:
                identification, artifact = _resolve_text_answers(chunk_identifications, state.fingerprint)
            identifications[attr_name] = identification
            artifacts[attr_name] = artifact.model_dump()

        durations = state.chunk_durations_sec

        return {
            "identification_result": identifications,
            "identification_artifacts": artifacts,
            "identification_metrics": IdentificationMetrics(
                chunk_count=len(state.fingerprint.identification_chunks),
                chunk_durations_sec=durations,
                chunk_duration_sec_avg=sum(durations) / len(durations) if durations else 0.0,
                chunk_duration_sec_max=max(durations, default=0.0),
            ),
        }


def _select_xpath(identifications: list[AttrIdentification], expected_texts: list[str], fingerprint: PageFingerprint) -> str:
    """Select the best xpath from chunk's candidates + its union, based on F1 score against expected texts."""

    xpath_candidates = sorted({ident.xpath for ident in identifications if ident.xpath}, key=len)
    if len(xpath_candidates) > 1:
        xpath_candidates.append(" | ".join(xpath_candidates))
    if not xpath_candidates:
        return ""
    return max(
        xpath_candidates,
        key=lambda xpath: _score_xpath_candidate(xpath, expected_texts, fingerprint),
    )


def _score_xpath_candidate(xpath: str, expected_texts: list[str], fingerprint: PageFingerprint) -> float:
    extracted_texts, is_valid = extract_by_xpath(fingerprint.source_page.clean_dom, xpath)
    if not is_valid:
        return 0.0
    return get_texts_f1(expected_texts, extracted_texts)


def _resolve_uid_answers(
    identifications: list[AttrIdentification],
    fingerprint: PageFingerprint
) -> tuple[AttrIdentification, AttrIdentificationArtifact]:
    raw_uids = sorted({uid for ident in identifications for uid in ident.text_uids})
    resolved_uids = [uid for uid in raw_uids if uid in fingerprint.text_node_signatures]
    invalid_uids = [uid for uid in raw_uids if uid not in fingerprint.text_node_signatures]
    resolved_texts = [fingerprint.text_node_signatures[uid].text for uid in resolved_uids]
    raw_texts = resolved_texts + [f"__INVALID_UID_{uid}__" for uid in invalid_uids]  # For fair raw texts set matching later
    xpath = _select_xpath(identifications, resolved_texts, fingerprint)
    return (
        AttrIdentification(text_uids=resolved_uids, xpath=xpath),
        AttrIdentificationArtifact(
            mode="text_uid",
            raw_uids=raw_uids,
            raw_texts=raw_texts,
            resolved_uids=resolved_uids,
            resolved_texts=resolved_texts,
            invalid_uids=invalid_uids,
        ),
    )


def _signature_index(fingerprint: PageFingerprint) -> dict[tuple, int]:
    """Build index from (kind, parent_xpath, anchor_xpath) to text_uid.
    It's for resolving text nodes to text_uids.
    """
    index = {}
    for uid, signature in fingerprint.text_node_signatures.items():
        if signature.kind == "text":
            key = ("text", signature.parent_xpath, None)
        else:
            key = ("tail", signature.parent_xpath, signature.anchor_xpath)
        index[key] = uid
    return index


# Ablation
def _resolve_text_answers(
    identifications: list[AttrIdentification],
    fingerprint: PageFingerprint,
) -> tuple[AttrIdentification, AttrIdentificationArtifact]:
    signature_index = _signature_index(fingerprint)
    resolved_uids = set()
    string_match_counts = {}
    raw_texts = []
    for ident in identifications:  # Iterate over chunks
        for text in ident.texts:
            matches = find_text_nodes_by_text(fingerprint.source_page.clean_dom, text)
            string_match_counts[text] = len(matches)
            matched_uids = {
                signature_index[key]
                for match in matches
                if (key := (match["kind"], match["parent_xpath"], match["anchor_xpath"])) in signature_index
            }
            resolved_uids.update(matched_uids)
            raw_texts.append(text)

    ordered_uids = sorted(resolved_uids)
    resolved_texts = [fingerprint.text_node_signatures[uid].text for uid in ordered_uids]
    xpath = _select_xpath(identifications, resolved_texts, fingerprint)
    return (
        AttrIdentification(text_uids=ordered_uids, xpath=xpath),
        AttrIdentificationArtifact(
            mode="text_value",
            raw_texts=raw_texts,
            resolved_uids=ordered_uids,
            resolved_texts=resolved_texts,
            string_match_counts=string_match_counts,
        ),
    )
