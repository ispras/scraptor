import json
import os
import sys
from collections.abc import Iterable

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import UsageMetadataCallbackHandler

from common_utils.llm_utils import get_langgraph_token_usage
from common_utils.log_utils import log_token_usage, save_json
from selectors_generation.models import SeedPage
from selectors_generation.models.autoscraper_author.author_code.module.stepback_crawler import (
    StepbackCrawler,
)
from selectors_generation.models.autoscraper_author.author_code.run_newsxlm.task_prompt import (
    newsxlm_prompt,
)
from selectors_generation.models.autoscraper_author.author_code.run_swde.task_prompt import (
    swde_prompt,
)
from selectors_generation.models.autoscraper_author.author_code.run_swde_et.task_prompt import (
    ex_swde_prompt,
)

# Deep SWDE pages exceed the authors' 3,000 recursion limit during BeautifulSoup deepcopy under Python 3.14.
sys.setrecursionlimit(100_000)


def _prompt_for_vertical(dataset_name: str, vertical: str) -> dict[str, str]:
    if dataset_name == "swde" and vertical in swde_prompt:
        return swde_prompt[vertical]
    elif dataset_name == "extended_swde" and vertical in ex_swde_prompt:
        return ex_swde_prompt[vertical]
    elif dataset_name == "newsxlm" and vertical in newsxlm_prompt:
        return newsxlm_prompt[vertical]
    return {}


class AutoscraperAuthorModelWrapper:
    def __init__(
        self,
        model_provider: str,
        model_name: str,
        base_url_env: str,
        api_key_env: str,
        prompt_version: str | None = None,
        llm_kwargs: dict | None = None,
    ):
        self.name = "autoscraper_author"
        self.llm = init_chat_model(
            model_provider=model_provider,
            model=model_name,
            base_url=os.getenv(base_url_env),
            api_key=os.getenv(api_key_env),
            temperature=0.1,
            top_p=1,
            frequency_penalty=0.0,
            presence_penalty=0.0,
            **({"max_tokens": 512} | (llm_kwargs or {})),  # We can redefine max_tokens in llm_kwargs if needed
        ).with_retry()
        self.crawler = StepbackCrawler(api=self.call_llm)

    def call_llm(self, query: str) -> str:
        response = self.llm.invoke(query, config={"callbacks": [self.token_usage_cb]})
        return str(response.content)

    def generate_selectors(
        self,
        vertical: str,
        vertical_schema: dict,
        site: str,
        site_generation_ds: Iterable[SeedPage],
        dataset_name: str,
        artifact_prefix: str = "",
    ) -> tuple[dict[str, list[str]], dict[str, int]]:
        artifact_path_prefix = f"{artifact_prefix}/" if artifact_prefix else ""
        metric_vertical = f"{artifact_prefix.replace('/', '_')}_{vertical}" if artifact_prefix else vertical
        
        self.token_usage_cb = UsageMetadataCallbackHandler()
        seed_pages = [page["html"] for page in site_generation_ds]
        prompt = _prompt_for_vertical(dataset_name, vertical)

        selectors = {}
        for attribute in vertical_schema["attributes"]:
            selectors[attribute] = self.crawler.rule_synthesis(
                website_name=site,
                seed_html_set=seed_pages,
                instruction=f"{prompt['meta']} {prompt[attribute]} {swde_prompt['meta']}",
                max_token=14_000,
            )

        token_usage = get_langgraph_token_usage(self.token_usage_cb)
        save_json(token_usage, f"{artifact_path_prefix}{vertical}_{site}_token_usage.json")
        log_token_usage(token_usage, metric_vertical, site)

        save_json(selectors, f"{artifact_path_prefix}{vertical}_{site}_selectors.json")
        print(f"Selectors for vertical={vertical}, site={site}: \n{json.dumps(selectors, indent=4)}")

        return selectors, token_usage

    def extract_page(
        self,
        html: str,
        attr_to_action_sequence: dict[str, list[str]],
    ) -> dict[str, list[str]]:
        return {
            attribute: self.crawler.extract_with_sequence(html, sequence)
            for attribute, sequence in attr_to_action_sequence.items()
        }

    def build_per_page_attr_to_extracted(
        self,
        dataset: Iterable[SeedPage],
        attr_to_selector: dict[str, list[str]],
    ) -> dict[str, dict[str, list[str]]]:
        return {
            page["uuid"]: self.extract_page(page["html"], attr_to_selector)
            for page in dataset
        }
