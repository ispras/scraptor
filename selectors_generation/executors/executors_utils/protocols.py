from collections.abc import Iterable
from typing import Protocol

from selectors_generation.models import SeedPage
from selectors_generation.models.scraptor.schemas import ScraptorRunResult


class SelectorsGenerationModel(Protocol):
    """Protocol for models that generate selectors for a given vertical and site."""

    def generate_selectors(
        self,
        vertical: str,
        vertical_schema: dict,
        site: str,
        site_generation_ds: Iterable[SeedPage],
        dataset_name: str,
        artifact_prefix: str,
    ) -> ScraptorRunResult | tuple[dict, dict[str, int]]: ...

    def build_per_page_attr_to_extracted(
        self,
        dataset: Iterable[SeedPage],
        attr_to_selector: dict,
    ) -> dict[str, dict]: ...
