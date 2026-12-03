import logging
import os
from pathlib import Path
from typing import Any

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.messages import BaseMessage
from transformers import AutoTokenizer

logger = logging.getLogger(__name__)


class LLMTokenizer:
    def __init__(self, tokenizer_name_or_path: str | Path, max_context_length: int):
        if not tokenizer_name_or_path or not str(tokenizer_name_or_path).strip():
            raise ValueError("Provide a Hugging Face tokenizer ID or a local tokenizer directory")
        if type(max_context_length) is not int or max_context_length <= 0:
            raise ValueError("max_context_length must be a positive integer")
        self.max_context_length = max_context_length
        self.tokenizer = AutoTokenizer.from_pretrained(str(tokenizer_name_or_path))

    def get_num_tokens(self, text: Any) -> int:
        if isinstance(text, list) and text:
            # 1. List of strings
            if all(isinstance(t, str) for t in text):
                text = " ".join(text)
            # 2. List of Langchain Messages
            elif all(isinstance(t, BaseMessage) for t in text):
                text = " ".join(t.content for t in text)
        else:
            # 3. String
            text = str(text)
        encoded = self.tokenizer.encode(text)
        return len(encoded)

    def validate_context_length(self, text: list[str] | str):
        num_tokens = self.get_num_tokens(text)
        if num_tokens > self.max_context_length:
            logger.warning(
                f"Context length ({num_tokens} tokens) exceeds maximum allowed length ({self.max_context_length} tokens)"
            )


def get_langgraph_token_usage(usage_callback: UsageMetadataCallbackHandler) -> dict[str, int]:
    models_stats = usage_callback.usage_metadata.values()
    return {
        "input_tokens": sum(s["input_tokens"] for s in models_stats),
        "output_tokens": sum(s["output_tokens"] for s in models_stats),
        "total_tokens": sum(s["total_tokens"] for s in models_stats),
    }


def sum_token_usage(token_usages: list[dict[str, int]]) -> dict[str, int]:
    """Sum token usage across multiple runs."""
    total = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    for usage in token_usages:
        for key in total:
            total[key] += usage.get(key, 0)
    return total


class TracingContext:
    def __init__(self) -> None:
        self.callbacks = []
        self._client = None
        if os.getenv("LANGFUSE_TRACING", "false").strip().lower() == "true":
            try:
                from langfuse import get_client
                from langfuse.langchain import CallbackHandler
            except ModuleNotFoundError as exc:
                if exc.name != "langfuse":
                    raise
                raise RuntimeError("Install the Langfuse extra with uv sync --locked --extra langfuse") from exc
            if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
                raise ValueError("Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to enable tracing")
            self._client = get_client()
            self.callbacks.append(CallbackHandler())

    def flush(self) -> None:
        if self._client is not None:
            self._client.flush()


def merge_dicts(old: dict, new: dict) -> dict:
    """Add fields to dict: Reducer for LangGraph state updates."""
    return {**old, **new}
