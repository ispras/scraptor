# Benchmark datasets

The experiment scripts use local Hugging Face Datasets directories containing HTML pages and their annotations. The commands below prepare SWDE, Extended SWDE, and NewsXLM. Run them from the repository root with [uv installed](https://docs.astral.sh/uv/getting-started/installation/).

The examples keep raw files under `datasets/raw/` and save each prepared dataset under `datasets/`. You can use absolute paths to store the data elsewhere. Each `--output` path must be a new directory.

## SWDE

Download the original [SWDE archive](https://web.archive.org/web/20210630013015/https://codeplexarchive.blob.core.windows.net/archive/projects/swde/swde.zip). Unpack the ZIP and extract the HTML and ground-truth archives from `sourceCode/` under `datasets/raw/swde/`. The builder expects the HTML folders and the ground-truth folder in this layout.

```text
datasets/raw/swde/
├── auto/
│   └── auto-aol(2000)/
│       └── 0000.htm
├── book/
├── ...
└── groundtruth/
    ├── auto/
    │   └── *.txt
    ├── book/
    └── ...
```

```sh
uv run --locked python -m selectors_generation.data.swde.build_hf \
  --html-dir datasets/raw/swde \
  --groundtruth-dir datasets/raw/swde/groundtruth \
  --output datasets/swde
```

The full dataset contains 124,291 pages.

## Extended SWDE

Build SWDE first, then download the [Expanded SWDE annotations ZIP](https://www.colinlockard.com/swde_dataset.zip). Unpack it so that `movie/`, `nbaplayer/`, and `university/` are directly under `datasets/raw/extended-swde/`. Each directory contains one JSON file per annotated site. The builder reads the HTML from the prepared SWDE dataset and joins the new annotations by page ID.

```sh
uv run --locked python -m selectors_generation.data.extended_swde.build_hf \
  --swde-hf-dir datasets/swde \
  --annotations-dir datasets/raw/extended-swde \
  --output datasets/extended-swde
```

The full build contains 27,641 pages. Vertical names are site-specific, for example `movie-allmovie`.

## NewsXLM

The builder downloads the `train` split of [NewsXLM](https://huggingface.co/datasets/ispras-crawlers/newsxlm) from Hugging Face and saves it locally. The command pins the dataset revision for reproducibility.

```sh
uv run --locked python -m selectors_generation.data.newsxlm.build_hf \
  --revision cdb623f833f94779d1425e5d1f117ef87968f9f0 \
  --output datasets/newsxlm
```

## Use a prepared dataset

Pass the saved directory as `--data-path` to the [experiment CLI](../../README.md#-run-experiments-locally). Use `--dataset swde`, `--dataset extended-swde`, or `--dataset newsxlm` to match the dataset.
