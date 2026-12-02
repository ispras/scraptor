import logging
from collections import defaultdict

from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import merge_configs
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from common_utils.html_utils import extract_by_xpath

from .prompts import get_identification_task
from .prompts.scraptor import NODE_IDENTIFICATION_PROMPT
from .schemas import (
    AttrIdentification,
    AttrIdentificationArtifact,
    IdentificationOutputState,
    IdentificationState,
    PageFingerprint,
    PageIdentificationResultBase,
    build_page_identification_result_model,
)
from .utils import get_texts_f1

logger = logging.getLogger(__name__)


class NodeIdentificationChain:
    """Stage 2. Identify target values, resolve them to text UIDs, and preserve raw artifacts."""

    def __init__(self, llm: BaseChatModel):
        self.llm = llm
        self.identify_prompt = PromptTemplate.from_template(
            NODE_IDENTIFICATION_PROMPT, template_format="jinja2"
        )

        self.llm_identifier = None
        self.task = None
        self.graph = None

    def set_schema(self, vertical_description: str, attrs_schema: dict[str, dict]):
        result_model = build_page_identification_result_model(attrs_schema)
        self.llm_identifier = self.llm.with_structured_output(result_model).with_retry(stop_after_attempt=5)
        self.task = get_identification_task(vertical_description, attrs_schema)
        self.attrs_schema = attrs_schema
        self.graph = self.build_graph()

    def invoke(self, fingerprint: PageFingerprint, config: RunnableConfig | None = None) -> dict:
        if self.graph is None:
            raise RuntimeError("set_schema() must be called before invoke()")

        identification_config = {
            "run_name": f"identify_{fingerprint.page_uuid}",
            "metadata": {"page_uuid": fingerprint.page_uuid},
        }

        return self.graph.invoke(
            IdentificationState(fingerprint=fingerprint),
            config=merge_configs(config or {}, identification_config),
        )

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
        failure = None
        try:
            result: PageIdentificationResultBase | None = self.llm_identifier.invoke(message, config=config)
        except Exception as exc:
            result = None
            failure = type(exc).__name__
        if result is None:
            failure = failure or "empty structured output"
            page_uuid = config.get("metadata", {}).get("page_uuid")
            logger.warning("Scraptor identification failed for page %s: %s", page_uuid, failure)
        return {"chunk_results": [result] if result is not None else []}

    def merge_and_resolve(self, state: IdentificationState) -> dict:
        """Merge chunk results, resolve to text UIDs.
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
            identification, artifact = _resolve_uid_answers(chunk_identifications, state.fingerprint)
            identifications[attr_name] = identification
            artifacts[attr_name] = artifact.model_dump()

        return {
            "identification_result": identifications,
            "identification_artifacts": artifacts,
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
    xpath = _select_xpath(identifications, resolved_texts, fingerprint)
    return (
        AttrIdentification(text_uids=resolved_uids, xpath=xpath),
        AttrIdentificationArtifact(
            raw_uids=raw_uids,
            resolved_uids=resolved_uids,
            resolved_texts=resolved_texts,
            invalid_uids=invalid_uids,
        ),
    )
