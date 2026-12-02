# Co-Scraper

- Source: [Ambition-0303/Co-Scraper](https://github.com/Ambition-0303/Co-Scraper).
- Vendored commit: `7c7e1fbc7a413a0cd9b27cad38d835c8560c6e85`.
- Weights: [Ambition0303/Qwen-HTML](https://huggingface.co/Ambition0303/Qwen-HTML), based on Qwen3-4B.

The wrapper adapts the author pipeline to `VerticalExecutor`: simplify HTML,
identify useful DOM nodes, generate a reusable `WebPageParser`, then run it on
evaluation pages. Query and JSON Schema use attribute descriptions.

Author code adaptations support 1–3 seed pages (the prompt for three is unchanged)
and report token usage for every received inference response.
Artifacts include the generated Python parser, full pipeline trace and token usage
under each seed/run prefix. Generated code executes in the job process without a
separate sandbox, with access to the job's files and environment.

## Weights

Download the complete checkpoint from Hugging Face into `hf/`. From the repo root:

```bash
hf download Ambition0303/Qwen-HTML --local-dir selectors_generation/models/coscraper_author/hf
```

Pass `model_path` to use a checkpoint in another directory.

## Local vLLM inference

When vLLM is installed in the Python environment, `local_inference=True`
starts it on loopback at the first generation call and reuses the process.
The startup timeout is 900 seconds. Call `model.close()` in `finally`
when running in a notebook.

Inference uses BF16, tensor parallel size 1, context 131072 and vLLM's native
sampler (`VLLM_USE_FLASHINFER_SAMPLER=0`). Context must fit the available GPU;
override `max_model_len` when constructing the model if needed. `model_name` is the
local API alias. Leave `prompt_version=None`.

`llm_kwargs` accepts `id_max_tokens` (8192), `code_max_tokens` (32768), `timeout`
(600 s), `max_attempts` (3) and `json_mode` (False). Output token usage includes
generated thinking tokens; both thinking and the answer consume `max_tokens`.

To use an external OpenAI-compatible endpoint, set `local_inference=False` and
specify `base_url_env` and `api_key_env` when constructing the model.
