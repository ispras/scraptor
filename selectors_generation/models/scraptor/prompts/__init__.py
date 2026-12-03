from dataclasses import dataclass

from selectors_generation.models.scraptor.prompts import scraptor


@dataclass(frozen=True)
class Prompts:
    node_identification_prompt: str
    text_node_identification_prompt: str
    feedback_prompt: str
    vote_prompt: str

PROMPTS_SCRAPTOR = Prompts(
    node_identification_prompt=scraptor.NODE_IDENTIFICATION_PROMPT,
    text_node_identification_prompt=scraptor.TEXT_NODE_IDENTIFICATION_PROMPT,
    feedback_prompt=scraptor.FEEDBACK_PROMPT,
    vote_prompt=scraptor.VOTE_PROMPT,
)

_DEFAULT_VERSION = "scraptor"


def get_prompts(version: str | None = None) -> Prompts:
    if version is None:
        version = _DEFAULT_VERSION

    if version == "scraptor":
        return PROMPTS_SCRAPTOR


def get_identification_task(
    version: str | None,
    vertical: str,
    vertical_description: str,
    attrs_schema: dict[str, dict],
) -> str:
    if version is None:
        version = _DEFAULT_VERSION

    task = (
        f"Page type: {vertical_description}.\nFind these attributes:\n"
        + "\n".join(f"- {attr}: {meta['description']}" for attr, meta in attrs_schema.items())
    )
    return task
