from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from datasets import Dataset, load_from_disk
from pydantic import RootModel

from selectors_generation.data.extended_swde.schema import EXT_SWDE_ATTRS_SCHEMA


class FilterParams(RootModel[dict[str, Any]], Mapping):
    """{'filter_arg': value, ...}"""
    def __getitem__(self, item):
        return self.root[item]

    def __iter__(self):
        return iter(self.root)

    def __len__(self):
        return len(self.root)


class RequestedFilters(RootModel[dict[str, FilterParams]], Mapping):
    """{'filter_name': FilterParams, ...}"""
    def __getitem__(self, item):
        return self.root[item]

    def __iter__(self):
        return iter(self.root)

    def __len__(self):
        return len(self.root)


class DatasetFilter(ABC):
    @abstractmethod
    def apply(self, dataset: Dataset) -> Dataset:
        pass


class VerticalFilter(DatasetFilter):
    """Selects pages with passed verticals."""

    def __init__(self, verticals: list[str] | None = None):
        if verticals is None:
            verticals = ["auto"]
        self.verticals = verticals

    def apply(self, dataset: Dataset) -> Dataset:
        def _filter(vertical: str) -> bool:
            return vertical in self.verticals
        return dataset.filter(_filter, input_columns=["vertical"])


class SiteFilter(DatasetFilter):
    """Select pages from the requested sites."""

    def __init__(self, sites: list[str]):
        self.sites = set(sites)

    def apply(self, dataset: Dataset) -> Dataset:
        def _filter(site: str) -> bool:
            return site in self.sites
        return dataset.filter(_filter, input_columns=["site"])


class PagesPerSiteFilter(DatasetFilter):
    """Selects exactly N pages from every site with at least N pages."""

    def __init__(self, target_pages: int = 10):
        self.target_pages = target_pages

    def apply(self, dataset: Dataset) -> Dataset:
        site_counts: dict[str, int] = defaultdict(int)
        for site in dataset["site"]:
            site_counts[site] += 1

        selected_per_site: dict[str, int] = defaultdict(int)
        final_indices = []
        for row_num, site in enumerate(dataset["site"]):
            if site_counts[site] >= self.target_pages and selected_per_site[site] < self.target_pages:
                final_indices.append(row_num)
                selected_per_site[site] += 1

        return dataset.select(final_indices)


class ExtSwdeDatasetWrapper:
    def __init__(self, data_path: str | Path) -> None:
        self.data_path = str(data_path)

        self.filters = {
            "verticals": VerticalFilter,
            "sites": SiteFilter,
            "pages_per_site": PagesPerSiteFilter,
        }

    def get_dataset(self, requested_filters: RequestedFilters) -> dict:

        dataset = load_from_disk(self.data_path)
        print(f"DatasetLoader. Pages in original dataset: {len(dataset)}")

        for filter_name, kwargs in requested_filters.items():
            dataset = self.filters[filter_name](**kwargs).apply(dataset)  # type: ignore
        print(f"DatasetLoader. Pages in filtered dataset: {len(dataset)}")

        return {
            "dataset": dataset,
            "dataset_name": "extended_swde",
            "schema": EXT_SWDE_ATTRS_SCHEMA,
        }
