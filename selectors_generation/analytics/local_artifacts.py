"""Locate the archived jobs and local datasets used by the analysis notebooks."""

import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS_ROOT = REPO_ROOT / Path(os.getenv("SCRAPTOR_ARTIFACTS_DIR", "artifacts")).expanduser()


def load_jobs(dataset: str) -> list[dict]:
    jobs = json.loads(Path(__file__).with_name("job_ids.json").read_text(encoding="utf-8"))
    return [job for job in jobs if job["dataset"] == dataset]


def job_directory(job_id: int) -> Path:
    path = ARTIFACTS_ROOT / str(job_id)
    if not path.is_dir():
        raise FileNotFoundError(f"Missing job {job_id}. Extract the paper's artifact archive under {ARTIFACTS_ROOT}.")
    return path


def dataset_path(dataset: str) -> Path:
    default = f"datasets/{dataset.replace('_', '-')}"
    return REPO_ROOT / Path(os.getenv(f"SCRAPTOR_{dataset.upper()}_PATH", default)).expanduser()
