from operator import add
from typing import Annotated, Literal

from lxml.etree import _ElementTree
from pydantic import BaseModel, ConfigDict, Field, create_model, field_serializer

from common_utils.html_utils import Html, get_html_from_tree
from common_utils.llm_utils import merge_dicts
from selectors_generation.models import SeedPage


def merge_nested_dicts(old: dict, new: dict) -> dict:
    """Recursively merge nested dictionaries."""
    result = {**old}
    for key, val in new.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = merge_nested_dicts(result[key], val)
        else:
            result[key] = val
    return result


# ── Stage 1: DOM Fingerprinting ───────────────────────────────────────────────

type IdentificationMode = Literal["text_uid", "text_value"]
type CorrectionVariant = Literal[
    "no_algo_no_feedback",
    "no_feedback",
    "feedback_1",
    "feedback_2",
    "feedback_3",
    "no_algo",
]


class TextNodeSignature(BaseModel):
    uid: int
    text: str  #.text without [uid]
    kind: Literal["text", "tail"]  # "text" = node.text, "tail" = node.tail

    xpath: str  # Absolute XPath to this text node
    semantic_xpath: str  # Semantic XPath prototype to this text node

    parent_xpath: str  # Absolute XPath to parent element
    parent_semantic_xpath: str  # Semantic XPath prototype to parent element
    anchor_xpath: str | None = None  # Absolute XPath to preceding sibling element (for tail)
    anchor_semantic_xpath: str | None = None  # Semantic XPath prototype to preceding sibling element (for tail)


class PageFingerprint(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    page_uuid: str
    identification_mode: IdentificationMode
    source_page: Html
    marked_dom: _ElementTree  # source_page.clean_dom with marked text-uids
    identification_chunks: list[str]
    num_tokens_identification_html: int
    num_tokens_identification_chunks: list[int]
    text_node_signatures: dict[int, TextNodeSignature]  # text-uid -> TextNodeSignature

    @field_serializer("source_page")
    def serialize_html_object(self, obj: Html) -> str:
        return obj.clean_html

    @field_serializer("marked_dom")
    def serialize_marked_dom(self, obj: _ElementTree) -> str:
        return get_html_from_tree(obj)


# ── Stage 2: LLM Node Identification + Initial XPath ────────────────────────────────

# Final schema of this step is PageIdentificationResult:
## thought ->
## attrs -> {attr: {text_uids: [], xpath: ""} }

class AttrIdentification(BaseModel):    
    text_uids: list[int] = Field(default_factory=list, description=(
        "Text uid markers pointing to text nodes that contain the attribute value. "
        "Empty list if the attribute is absent on this page."
    ))
    xpath: str = Field(default="", description=(
        "A single valid XPath that extracts exactly the text nodes identified by text_uids. "
        "Empty if no text_uids were found."
    ))


# Ablation
class TextAttrIdentification(BaseModel):
    texts: list[str] = Field(default_factory=list, description=(
        "Exact text values containing the attribute. Empty list if the attribute is absent on this page."
    ))
    xpath: str = Field(default="", description=(
        "A single valid XPath that extracts exactly the returned texts. "
        "Empty if no texts were found."
    ))


class AttrIdentificationArtifact(BaseModel):
    mode: IdentificationMode
    raw_uids: list[int] = Field(default_factory=list)
    raw_texts: list[str] = Field(default_factory=list)
    resolved_uids: list[int] = Field(default_factory=list)
    resolved_texts: list[str] = Field(default_factory=list)
    invalid_uids: list[int] = Field(default_factory=list)
    string_match_counts: dict[str, int] = Field(default_factory=dict)


class IdentifiedAttrsBase(BaseModel):
    # Created dynamically in build_identified_attrs_model()
    pass


def build_identified_attrs_model(attrs_schema: dict[str, dict]) -> type[IdentifiedAttrsBase]:
    return create_model(
        'IdentifiedAttrs',
        __base__=IdentifiedAttrsBase,
        **{attr: AttrIdentification for attr in attrs_schema}
    )


# Ablation
def build_text_identified_attrs_model(attrs_schema: dict[str, dict]) -> type[IdentifiedAttrsBase]:
    return create_model(
        'TextIdentifiedAttrs',
        __base__=IdentifiedAttrsBase,
        **{attr: TextAttrIdentification for attr in attrs_schema}
    )


class PageIdentificationResultBase(BaseModel):
    # Created dynamically in build_page_identification_result_model()
    thought: str = Field(description="Brief reasoning: where each attribute was found and which are absent on this page.")
    attrs: IdentifiedAttrsBase


def build_page_identification_result_model(attrs_schema: dict[str, dict]) -> type[IdentifiedAttrsBase]:
    # thought (str), attrs (IdentifiedAttrs)

    IdentifiedAttrs = build_identified_attrs_model(attrs_schema)  # Attr -> AttrIdentification
    return create_model(
        'PageIdentificationResult',
        __base__=PageIdentificationResultBase,
        attrs=(IdentifiedAttrs, Field(
            description="Mapping of attribute name to its identified text node uids and generated XPath."
        ))
    )


# Ablation
def build_text_page_identification_result_model(attrs_schema: dict[str, dict]) -> type[IdentifiedAttrsBase]:
    TextIdentifiedAttrs = build_text_identified_attrs_model(attrs_schema)
    return create_model(
        'TextPageIdentificationResult',
        __base__=PageIdentificationResultBase,
        attrs=(TextIdentifiedAttrs, Field(
            description="Mapping of attribute name to extracted text values and generated XPath."
        ))
    )


class IdentificationMetrics(BaseModel):
    token_usage: dict[str, int] = Field(default_factory=dict)
    chunk_count: int = 0
    page_duration_sec: float = 0.0
    chunk_durations_sec: list[float] = Field(default_factory=list)
    chunk_duration_sec_avg: float = 0.0
    chunk_duration_sec_max: float = 0.0


class IdentificationOutputState(BaseModel):
    identification_result: dict[str, AttrIdentification] = Field(default_factory=dict)  # After chunk merging and validation, attr -> AttrIdentification
    identification_artifacts: dict[str, AttrIdentificationArtifact] = Field(default_factory=dict)  # After chunk merging and validation, attr -> AttrIdentificationArtifact
    identification_metrics: IdentificationMetrics = Field(default_factory=IdentificationMetrics)


class IdentificationState(IdentificationOutputState):
    # Input
    fingerprint: PageFingerprint

    # Work
    chunk_results: Annotated[list[PageIdentificationResultBase], add] = Field(default_factory=list)
    chunk_durations_sec: Annotated[list[float], add] = Field(default_factory=list)


# ── Stage 3: Per-page XPath Refinement (all attrs at once) ───────────────────

class AttrRefinerRecord(BaseModel):
    """Attribute tracking within a page refinement run."""
    attr_description: str
    attr_identification: AttrIdentification
    condensed_html: str = None
    evaluations: list[dict] = Field(default_factory=list)
    xpath: str = ""  # best xpath so far ("" = not resolved)
    done: bool = False  # True when: xpath is verified | max attempts reached | nodes not found
    resolved_by: str = ""  # "not_found" | "initial" | "algo" | "refine_N" | "best_score"


class RefinerState(BaseModel):
    # Input
    page_uuid: str
    fingerprint: PageFingerprint
    attrs_tracker: dict[str, AttrRefinerRecord]  # attr -> record

    # Work
    attempts: int = 0
    max_attempts: int = 3
    branch: Literal["main", "no_algo"] = "main"
    checkpoints: dict[str, dict] = Field(default_factory=dict)
    stage_artifacts: dict[str, dict] = Field(default_factory=dict)
    stage_token_usage: dict[str, dict[str, int]] = Field(default_factory=dict)


class RefinerOutputState(BaseModel):
    attr_xpaths: dict[str, str] = Field(default_factory=dict)  # attr -> best xpath
    attr_resolved_by: dict[str, str] = Field(default_factory=dict)  # attr -> resolution method
    checkpoints: dict[str, dict] = Field(default_factory=dict)
    stage_artifacts: dict[str, dict] = Field(default_factory=dict)
    stage_token_usage: dict[str, dict[str, int]] = Field(default_factory=dict)


class RefinedXPathsBase(BaseModel):
    # Created dynamically in build_refined_xpaths_model()
    thought: str = Field(description=(
        "Brief reasoning about how each corrected XPath addresses previous failures."
    ))


def build_refined_xpaths_model(refined_attrs: list[str]) -> type[RefinedXPathsBase]:
    return create_model(
        'RefinedXPaths',
        __base__=RefinedXPathsBase,
        **{
            attr: (str, Field(description=f"A valid XPath that extracts {attr}. Empty if not resolved."))
            for attr in refined_attrs
        }
    )


# ── Stage 4: Cross-page Voting ───────────────────────────────────────────────

class VoteAnswer(BaseModel):
    thought: str = Field(description="Brief reasoning about which XPath produced the best extractions across pages.")
    number: int = Field(description="0-based index of the best XPath candidate.")


# ── Site state ──────────────────────────────────────────

class SiteOutputState(BaseModel):
    attr_to_winner_selector: Annotated[dict[str, str], merge_dicts] = Field(default_factory=dict)
    variant_to_attr_to_winner_selector: Annotated[dict[str, dict[str, str]], merge_nested_dicts] = Field(
        default_factory=dict
    )
    uuid_to_fingerprint: Annotated[dict[str, PageFingerprint], merge_dicts] = Field(default_factory=dict)
    identification_stage_duration_sec: float = 0.0

    # Stats
    variant_to_attr_to_page_resolved_by: Annotated[dict[str, dict[str, dict[str, str]]], merge_nested_dicts] = Field(default_factory=dict)
    uuid_to_correction_artifacts: Annotated[dict[str, dict], merge_dicts] = Field(default_factory=dict)
    variant_to_attr_voting_artifacts: Annotated[dict[str, dict[str, dict]], merge_nested_dicts] = Field(default_factory=dict)
    voting_method_to_attr_to_winner_selector: Annotated[dict[str, dict[str, str]], merge_nested_dicts] = Field(default_factory=dict)
    voting_method_to_attr_artifacts: Annotated[dict[str, dict[str, dict]], merge_nested_dicts] = Field(default_factory=dict)
    uuid_to_identification_artifacts: Annotated[dict[str, dict[str, AttrIdentificationArtifact]], merge_dicts] = Field(default_factory=dict)
    uuid_to_identification_metrics: Annotated[dict[str, IdentificationMetrics], merge_dicts] = Field(default_factory=dict)


class SiteState(SiteOutputState):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Input
    vertical: str
    vertical_description: str
    attrs_schema: dict[str, dict]
    seed_pages: list[SeedPage] = Field(min_length=1)

    # Work
    identification_stage_started_at: float = 0.0
    uuid_to_identified: Annotated[dict[str, dict[str, AttrIdentification]], merge_dicts] = Field(default_factory=dict)
    variant_to_attr_to_page_xpaths: Annotated[dict[str, dict[str, dict[str, str]]], merge_nested_dicts] = Field(default_factory=dict)

    @field_serializer("seed_pages")
    def serialize_seed_pages(self, pages: list[SeedPage]) -> list[str]:
        return [page["uuid"] for page in pages]


class ScraptorRunResult(BaseModel):
    """All reusable outputs produced by one Scraptor site run."""

    selectors: dict[str, str]
    token_usage: dict[str, int]
    variant_selectors: dict[str, dict[str, str]]
    attributed_token_usage: dict[str, dict[str, int]]
    identification_artifacts: dict
    identification_efficiency: dict
    correction_artifacts: dict
    variant_to_attr_to_page_resolved_by: dict
    voting_artifacts: dict
    voting_variant_selectors: dict[str, dict[str, str]]
    voting_variant_artifacts: dict[str, dict[str, dict]]
    voting_variant_attributed_token_usage: dict[str, dict[str, int]]
