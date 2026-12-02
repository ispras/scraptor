import os
import traceback
from collections.abc import Iterable
from itertools import islice
from pathlib import Path

from common_utils.log_utils import log_token_usage, save_json, save_str
from selectors_generation.models import SeedPage
from selectors_generation.models.coscraper_author.author_code.src.coscraper import (
    pipeline,
)
from selectors_generation.models.coscraper_author.author_code.src.coscraper.execution import (
    execute_generated_code,
)
from selectors_generation.models.coscraper_author.author_code.src.coscraper.inference import (
    ContextLengthError,
)
from selectors_generation.models.coscraper_author.local_server import (
    start_server,
    stop_server,
)


def as_values(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return [item for item in value if item.strip()]
    raise ValueError(f"Expected a string or a list of strings, got {type(value).__name__}")


class CoScraperAuthorModelWrapper:
    def __init__(
        self,
        model_provider: str = "openai",
        model_name: str = "qwen-html",
        base_url_env: str = "CO_SCRAPER_BASE_URL",
        api_key_env: str = "CO_SCRAPER_API_KEY",
        prompt_version: str | None = None,
        llm_kwargs: dict | None = None,
        local_inference: bool = True,
        model_path: str | None = None,
        max_model_len: int = 131072,
        startup_timeout: float = 900,
    ):
        if model_provider != "openai" or prompt_version is not None:
            raise ValueError("Co-Scraper uses an OpenAI-compatible endpoint and the author prompt")
        self.name = "coscraper_author"
        self.model_name = model_name
        self.base_url = os.getenv(base_url_env, "")
        self.api_key = os.getenv(api_key_env, "")
        self.local_inference = local_inference
        self.model_path = model_path
        self.max_model_len = max_model_len
        self.startup_timeout = startup_timeout
        self.server = None
        self.inference_options = dict(llm_kwargs or {})
        unknown = self.inference_options.keys() - {"id_max_tokens", "code_max_tokens", "timeout", "max_attempts", "json_mode"}
        if unknown:
            raise ValueError(f"Unsupported Co-Scraper llm_kwargs: {sorted(unknown)}")

    def _ensure_server(self):
        if not self.local_inference:
            if not self.base_url:
                raise ValueError("Missing Co-Scraper endpoint URL")
            return
        if self.server is None:
            weights = (Path(self.model_path) if self.model_path is not None else Path(__file__).parent / "hf").resolve()
            bypass = ",".join(filter(None, [os.getenv("NO_PROXY"), os.getenv("no_proxy"), "127.0.0.1", "localhost"]))
            os.environ["NO_PROXY"] = os.environ["no_proxy"] = bypass
            self.server, self.base_url = start_server(
                str(weights), self.model_name, self.max_model_len, self.startup_timeout,
            )
            self.api_key = "not-required"
        elif self.server.poll() is not None:
            raise RuntimeError("Local vLLM server exited; see job logs")

    def close(self):
        if self.server is not None:
            stop_server(self.server)
            self.server = None

    def generate_selectors(
        self,
        vertical: str,
        vertical_schema: dict,
        site: str,
        site_generation_ds: Iterable[SeedPage],
        dataset_name: str,
        artifact_prefix: str = "",
    ) -> tuple[dict, dict[str, int]]:
        seed_pages = list(islice(site_generation_ds, 4))
        if not 1 <= len(seed_pages) <= 3:
            raise ValueError("Co-Scraper requires 3 (or 1, 2 for Scraptor tests) generation pages")
        sources = [page["uuid"] for page in seed_pages]
        attributes = vertical_schema["attributes"]
        schema = {
            "type": "object",
            "description": vertical_schema["description"],
            "properties": {
                attr: {"type": "array", "items": {"type": "string"}, "description": spec["description"]}
                for attr, spec in attributes.items()
            },
            "required": list(attributes),
            "additionalProperties": False,
        }
        query = "Extract the following fields from this webpage: " + "; ".join(
            f"{attr}: {spec['description']}" for attr, spec in attributes.items()
        )
        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

        def record_usage(response_usage):
            if response_usage is None:
                raise ValueError("Co-Scraper endpoint did not return token usage")
            usage["input_tokens"] += response_usage.prompt_tokens
            usage["output_tokens"] += response_usage.completion_tokens
            usage["total_tokens"] += response_usage.total_tokens

        self._ensure_server()
        try:
            result = pipeline.run(
                query, schema, [page["html"] for page in seed_pages],
                sources=sources,
                model=self.model_name, base_url=self.base_url, api_key=self.api_key,
                execute=False, usage_callback=record_usage, **self.inference_options,
            )
        except Exception as exc:
            # Parser generation failed: use empty extractions for this run
            result = {
                "generated_code": None,
                "error": "context_length_exceeded" if isinstance(exc, ContextLengthError) else "generation_failed",
                "exception_type": type(exc).__name__, "message": str(exc),
                "traceback": traceback.format_exc(),
                "stage": "generation",
                "sources": sources
            }
            print(f"Co-Scraper generation failed for {dataset_name}/{vertical}/{site}: {exc}")

        selectors = {"generated_code": result["generated_code"], "attributes": list(attributes)}

        if "error" in result:
            selectors["error"] = result["error"]

        prefix = f"{artifact_prefix}/" if artifact_prefix else ""
        stem = f"{prefix}{vertical}_{site}"
        selectors["artifact_stem"] = stem
        save_json(result, f"{stem}_co_scraper_trace.json")
        if result["generated_code"] is not None:
            save_str(result["generated_code"], f"{stem}_generated_code.py")
        save_json(selectors, f"{stem}_selectors.json")
        save_json(usage, f"{stem}_token_usage.json")
        metric_vertical = f"{artifact_prefix.replace('/', '_')}_{vertical}" if artifact_prefix else vertical
        log_token_usage(usage, metric_vertical, site)
        if result["generated_code"] is not None:
            print(f"Generated Co-Scraper parser for {dataset_name}/{vertical}/{site}")

        return selectors, usage

    def build_per_page_attr_to_extracted(
        self,
        dataset: Iterable[SeedPage],
        attr_to_selector: dict,
    ) -> dict[str, dict[str, list[str]]]:
        pages = list(dataset)
        if not attr_to_selector.get("error"):
            try:
                executions = execute_generated_code(
                    attr_to_selector["generated_code"], [page["html"] for page in pages]
                )
                return {
                    page["uuid"]: {attr: as_values(execution["result"].get(attr)) for attr in attr_to_selector["attributes"]}
                    for page, execution in zip(pages, executions, strict=True)
                }
            except Exception as exc:
                error = {
                    "error": "execution_failed",
                    "stage": "execution",
                    "exception_type": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(),
                    "sources": [page["uuid"] for page in pages],
                }
                stem = attr_to_selector.get("artifact_stem", "co_scraper")
                save_json(error, f"{stem}_co_scraper_execution_error.json")
                print(f"Co-Scraper execution failed for {stem}: {exc}")
        return {
            page["uuid"]: {attr: [] for attr in attr_to_selector["attributes"]}
            for page in pages
        }
