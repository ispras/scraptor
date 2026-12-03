"""Run a local benchmark experiment on one dataset vertical."""

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from selectors_generation.data.extended_swde import ExtSwdeDatasetWrapper
from selectors_generation.data.newsxlm import NewsxlmDatasetWrapper
from selectors_generation.data.newsxlm.schema import NEWSXLM_ATTRS_SCHEMA
from selectors_generation.data.swde import SwdeDatasetWrapper
from selectors_generation.executors.vertical_executor import VerticalExecutor

LOADERS = {
    "swde": SwdeDatasetWrapper,
    "extended-swde": ExtSwdeDatasetWrapper,
    "newsxlm": NewsxlmDatasetWrapper,
}
EVAL_SPLITS = {"swde": (99, 100), "extended-swde": (99, 100), "newsxlm": (9, 10)}
GENERATORS = ("scraptor", "xpath-agent", "autoscraper", "co-scraper")


def make_model(args):
    if args.generator == "co-scraper":
        from selectors_generation.models.coscraper_author import CoScraperAuthorModelWrapper

        if args.co_scraper_remote and not os.getenv("CO_SCRAPER_BASE_URL"):
            raise ValueError("Set CO_SCRAPER_BASE_URL for remote Co-Scraper inference.")
        return CoScraperAuthorModelWrapper(
            model_name=args.model or "qwen-html",
            local_inference=not args.co_scraper_remote,
            model_path=args.co_scraper_model_path,
            max_model_len=args.context_length or 131072,
        )

    model_name = args.model or os.getenv("LLM_MODEL")
    if not model_name or not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Set LLM_MODEL or --model, and set OPENAI_API_KEY.")
    budget = args.thinking_token_budget
    if budget is None and model_name.lower() == "qwen/qwen3.6-35b-a3b":
        # qwen3.6-35b-a3b was used as reasoning model in our experiments
        budget = 8192
    settings = {
        "model_provider": "openai",
        "model_name": model_name,
        "base_url_env": "OPENAI_BASE_URL",
        "api_key_env": "OPENAI_API_KEY",
        "llm_kwargs": {"extra_body": {"thinking_token_budget": budget}} if budget is not None else None,
    }

    if args.generator == "autoscraper":
        from selectors_generation.models.autoscraper_author import AutoscraperAuthorModelWrapper

        return AutoscraperAuthorModelWrapper(**settings)

    if args.generator == "xpath-agent":
        from selectors_generation.models.xpath_agent_author import XPathAgentAuthorModelWrapper

        return XPathAgentAuthorModelWrapper(**settings)

    tokenizer = args.tokenizer or os.getenv("LLM_TOKENIZER", "").strip()
    if not tokenizer:
        raise ValueError("Set LLM_TOKENIZER or pass --tokenizer.")
    context_length = args.context_length
    if context_length is None:
        context_length = int(os.getenv("LLM_CONTEXT_LENGTH") or "131072")
    if context_length < 1:
        raise ValueError("Set LLM_CONTEXT_LENGTH to a positive integer or pass --context-length.")
    settings["tokenizer_name_or_path"] = tokenizer
    settings["max_context_length"] = context_length

    from selectors_generation.models.scraptor import ScraptorModelWrapper

    return ScraptorModelWrapper(
        **settings, prompt_version="scraptor", identification_mode=args.identification_mode
    )


def dataset_filters(dataset_name, vertical, site, pages_per_site):
    filters = {}
    if site:
        filters["sites"] = {"sites": [site]}
    if dataset_name == "newsxlm":
        filters["languages"] = {"languages": ["en"]}
    else:
        filters["verticals"] = {"verticals": [vertical]}
    filters["pages_per_site"] = {"target_pages": pages_per_site}
    if dataset_name == "newsxlm":
        filters["site_attr_count"] = {
            "attrs_min_count": dict.fromkeys(NEWSXLM_ATTRS_SCHEMA["news"]["attributes"], 1)
        }
    return filters


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=LOADERS, required=True)
    parser.add_argument("--data-path", type=Path, required=True)
    parser.add_argument("--vertical", required=True, help="Use news for NewsXLM.")
    parser.add_argument("--site", help="Run on a single site in the selected vertical.")
    parser.add_argument("--generator", choices=GENERATORS, default="scraptor")
    parser.add_argument("--seed-pages", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--num-seeds", type=int, default=3, help="Number of disjoint seed groups.")
    parser.add_argument("--num-runs", type=int, default=1, help="Runs per seed group.")
    parser.add_argument("--eval-pages", type=int, help="Held-out pages per site. Defaults to 100 for SWDE and Extended SWDE, 10 for NewsXLM.")
    parser.add_argument("--eval-start-index", type=int, help="First held-out page index. Defaults to 99 for SWDE and Extended SWDE, 9 for NewsXLM.")
    parser.add_argument("--no-eval", action="store_true", help="Run selector generation only.")
    parser.add_argument("--identification-mode", choices=("text_uid", "text_value"), default="text_uid")
    parser.add_argument("--verbose-predictions", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"), help="Parent directory for experiment artifacts.")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--model", help="Model name on the inference endpoint.")
    parser.add_argument("--tokenizer", help="HF tokenizer ID or path for Scraptor and XPath Agent.")
    parser.add_argument("--context-length", type=int, help="Override the model context length.")
    parser.add_argument("--thinking-token-budget", type=int, help="Override the endpoint's thinking budget.")
    parser.add_argument("--co-scraper-remote", action="store_true", help="Use CO_SCRAPER_BASE_URL instead of launching vLLM.")
    parser.add_argument("--co-scraper-model-path", help="Path to a local Qwen-HTML checkpoint.")
    args = parser.parse_args()
    load_dotenv(args.env_file)

    eval_start, eval_pages = EVAL_SPLITS[args.dataset]
    if args.eval_start_index is not None:
        eval_start = args.eval_start_index
    if args.eval_pages is not None:
        eval_pages = args.eval_pages
    seed_count = args.num_seeds * args.seed_pages
    if args.num_seeds < 1 or args.num_runs < 1:
        parser.error("--num-seeds and --num-runs must be at least 1.")
    if not args.no_eval and (eval_pages < 1 or eval_start < seed_count):
        parser.error("Evaluation needs at least one held-out page and must start after the seed pages.")
    if args.context_length is not None and args.context_length < 1:
        parser.error("--context-length must be positive.")
    if args.thinking_token_budget is not None and args.thinking_token_budget < 0:
        parser.error("--thinking-token-budget must be non-negative.")
    if not args.data_path.is_dir():
        parser.error(f"Dataset directory does not exist: {args.data_path}")

    pages_per_site = seed_count if args.no_eval else eval_start + eval_pages
    filters = dataset_filters(args.dataset, args.vertical, args.site, pages_per_site)
    dataset = LOADERS[args.dataset](args.data_path).get_dataset(filters)
    try:
        model = make_model(args)
        try:
            results = VerticalExecutor(model, args.output_dir).execute(
                dataset=dataset,
                vertical=args.vertical,
                num_pages_to_generate=args.seed_pages,
                num_pages_to_eval=0 if args.no_eval else eval_pages,
                num_seeds=args.num_seeds,
                num_runs=args.num_runs,
                eval_start_index=eval_start,
                need_eval=not args.no_eval,
                verbose_predictions=args.verbose_predictions,
            )
        finally:
            if args.generator == "co-scraper":
                model.close()
    except ValueError as exc:
        parser.error(str(exc))

    selectors = [result["selectors"] for result in results]
    print(json.dumps(selectors[0] if len(selectors) == 1 else selectors, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
