# Changes relative to the authors' Co-Scraper code

Authors' repository: [Ambition-0303/Co-Scraper](https://github.com/Ambition-0303/Co-Scraper), pinned at `7c7e1fbc7a413a0cd9b27cad38d835c8560c6e85`.

## Changes in author code

| File | Change | Reason |
| --- | --- | --- |
| `author_code/src/coscraper/inference.py` | Raise `ContextLengthError` without retrying when the endpoint reports that the prompt exceeds the context window. | Retrying the same prompt cannot resolve context overflow. |
| `author_code/src/coscraper/inference.py` | Call an optional `usage_callback` with `response.usage` before validating the output. | Count tokens for every received response, including responses that fail output validation. |
| `author_code/src/coscraper/pipeline.py` | Accept one to three seed pages, derive and validate source labels from the seed count, and adjust prompt wording and HTML blocks for shorter seed sets. The three-seed prompt stays byte-for-byte identical. | Support the seed counts used in the experiments while preserving the published three-seed prompt. |
| `author_code/src/coscraper/pipeline.py` | Pass `usage_callback` to both identification and code-generation calls. | Count tokens across both stages. |

## Scraptor wrapper layer

- `model_wrapper.py`
  - Adapts the authors' pipeline to the experiment interface. Builds the query and JSON Schema from `vertical_schema`, generates a reusable Python parser, and runs it on evaluation pages in the job process.
  - Aggregates endpoint-reported token usage and saves the generated parser, pipeline trace, and usage artifacts for each run.
  - Records generation and execution errors with tracebacks and returns empty extraction lists for the affected run. Context overflow gets its own error code.
  - Uses the authors' Qwen-HTML checkpoint through a local vLLM server or an external OpenAI-compatible endpoint.
- `local_server.py`
  - Starts vLLM on loopback, waits for its health check, and handles process cleanup. The wrapper reuses the process across calls. We served Qwen-HTML with vLLM inside the experiment job containers on our MLOps platform.
- [`README.md`](README.md)
  - Shows how to download the authors' [Qwen-HTML weights](https://huggingface.co/Ambition0303/Qwen-HTML) and where to put the checkpoint.
  - Documents local vLLM deployment, GPU and context settings, and configuration for an external OpenAI-compatible endpoint.
