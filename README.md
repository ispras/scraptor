<p align="center">
  <img src="assets/logo.svg" alt="Scraptor logo" width="75%">
</p>
<!-- <h1 align="center">Scraptor</h1> -->

Scraptor takes a few unlabeled HTML pages that share a template and
descriptions of the fields to extract. It generates XPath selectors for
new pages that use that same template.

This branch contains the benchmark experiments and the notebooks for
reproducing the paper's results. Run the commands below from the repository root.

## 1. Install Python dependencies

Use Python 3.14 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
For the base environment, run:

```sh
uv sync --locked
```

For the full environment with the baseline methods, analysis notebooks, and
optional Langfuse tracing, run:

```sh
uv sync --locked --all-extras
```

## 2. Install Scraptor's JavaScript dependencies

Scraptor uses Node.js during algorithmic XPath repair. The tested versions
are Node.js 24.14.1 and npm 11.21.0.

```sh
npm ci --prefix selectors_generation/models/scraptor/css-selector-generator
```

## 3. Prepare the benchmark datasets

Prepare SWDE, Extended SWDE, or NewsXLM under `datasets/`.
[Dataset download and build instructions](selectors_generation/data/README.md)

## 4. Configure model access

Copy `.env.example` to `.env` and set the options for your method.

- `OPENAI_API_KEY` and `LLM_MODEL` configure the inference endpoint and model for Scraptor, AutoScraper, and XPath Agent. Set `OPENAI_BASE_URL` for a custom OpenAI-compatible endpoint.
- `LLM_TOKENIZER` and `LLM_CONTEXT_LENGTH` configure Scraptor's tokenizer and context limit. The tokenizer can be a Hugging Face ID or a local directory.
- Co-Scraper uses Qwen-HTML through vLLM or an existing OpenAI-compatible endpoint. [Co-Scraper setup](selectors_generation/models/coscraper_author/README.md)
- For optional Langfuse tracing, set `LANGFUSE_TRACING=true`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY`. Set `LANGFUSE_BASE_URL` for a custom Langfuse endpoint.

The paper uses a 131,072-token context, Gemma in instant mode, and an
8,192-token thinking budget for Qwen3.6.

## 5. Run an experiment

Run Scraptor on the `auto` vertical of SWDE with the benchmark defaults.

```sh
uv run --locked python -m selectors_generation.executors.vertical_executor \
  --generator scraptor --dataset swde --data-path datasets/swde --vertical auto
```

For the baseline methods, select `xpath-agent`, `autoscraper`, or
`co-scraper` with `--generator` and include `--extra related_work` in
`uv run`. The defaults use three disjoint sets of three seed pages and one
run per set. Evaluation uses 100 pages per site starting at index 99 for SWDE
and Extended SWDE, and 10 pages starting at index 9 for NewsXLM.
NewsXLM uses English pages with annotations for all five target attributes.

Each invocation writes to a new `experiment-*/` directory under
`--output-dir` (`artifacts/` by default). For the main Scraptor comparison,
use the reports under `voting_variants/self_agreement_f1/`.

```sh
uv run --locked python -m selectors_generation.executors.vertical_executor --help
```

## 6. Reproduce the paper tables

For the main tables, download the archived job artifacts and install the
`analytics` extra. Local datasets are needed to recompute some ablation
results. [Analysis notebooks and artifact setup](selectors_generation/analytics/README.md)
