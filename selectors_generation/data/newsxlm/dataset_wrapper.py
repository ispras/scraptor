from abc import ABC, abstractmethod
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from datasets import Dataset, load_from_disk
from pydantic import RootModel

from selectors_generation.data.newsxlm.schema import NEWSXLM_ATTRS_SCHEMA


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


class TitleDateCountFilter(DatasetFilter):
    """Selects pages with one `title` and `date` annotation."""

    def apply(self, dataset: Dataset) -> Dataset:
        def _filter(annotations: list[dict]) -> bool:
            labels = [ann["labels"][0] for ann in annotations]
            return labels.count("title") == 1 and labels.count("publication_date") == 1
        return dataset.filter(_filter, input_columns=["annotations"])


class LanguagesFilter(DatasetFilter):
    """Selects pages with passed languages."""

    def __init__(self, languages: list[str] | None = None):
        if languages is None:
            languages = ["en"]
        self.languages = languages

    def apply(self, dataset: Dataset) -> Dataset:
        def _filter(language: str) -> bool:
            return language in self.languages
        return dataset.filter(_filter, input_columns=["language"])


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


class SiteAttrCountFilter(DatasetFilter):
    """Keeps only sites where every page has >= min_count annotations."""

    def __init__(self, attrs_min_count: dict[str, int]):
        self.attrs_min_count = attrs_min_count

    def apply(self, dataset: Dataset) -> Dataset:
        site_to_pages_num: dict[str, int] = defaultdict(int)
        site_to_ok_pages_num: dict[str, int] = defaultdict(int)

        for site, annotations in zip(dataset["site"], dataset["annotations"]):
            site_to_pages_num[site] += 1
            page_attr_counts = Counter(ann["labels"][0] for ann in annotations)

            if all(page_attr_counts.get(attr, 0) >= min_count for attr, min_count in self.attrs_min_count.items()):
                site_to_ok_pages_num[site] += 1

        keep_sites = {
            site for site, num_pages in site_to_pages_num.items()
            if site_to_ok_pages_num[site] == num_pages
        }

        return dataset.filter(lambda s: s in keep_sites, input_columns=["site"])


class NewsxlmDatasetWrapper:
    def __init__(self, data_path: str | Path) -> None:
        self.data_path = str(data_path)

        self.filters = {
            "languages": LanguagesFilter,
            "title_date_count": TitleDateCountFilter,
            "sites": SiteFilter,
            "pages_per_site": PagesPerSiteFilter,
            "site_attr_count": SiteAttrCountFilter,
        }

    def get_dataset(self, requested_filters: RequestedFilters) -> dict:

        dataset = load_from_disk(self.data_path)
        print(f"DatasetLoader. Pages in original dataset: {len(dataset)}")

        for filter_name, kwargs in requested_filters.items():
            dataset = self.filters[filter_name](**kwargs).apply(dataset)  # type: ignore
        print(f"DatasetLoader. Pages in filtered dataset: {len(dataset)}")

        return {
            "dataset": dataset,
            "dataset_name": "newsxlm",
            "schema": NEWSXLM_ATTRS_SCHEMA,
        }
