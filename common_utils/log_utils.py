"""Write experiment artifacts to local files."""

import json
import logging
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

logger = logging.getLogger(__name__)
_artifact_directory = ContextVar("artifact_directory", default=Path("artifacts"))


@contextmanager
def use_artifact_directory(path: Path) -> Generator[None]:
    token = _artifact_directory.set(path)
    try:
        yield
    finally:
        _artifact_directory.reset(token)


def save_str(data: str, local_path: str | Path) -> None:
    path = _artifact_directory.get() / local_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


def save_json(data, local_path: str | Path) -> None:
    save_str(json.dumps(data, ensure_ascii=False, indent=4), local_path)


def log_token_usage(token_usage: dict[str, int], vertical: str, site: str | None = None) -> None:
    logger.debug("Token usage for %s/%s: %s", vertical, site or "all sites", token_usage)
