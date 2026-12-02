<p align="center">
  <img src="assets/logo.svg" alt="Scraptor logo" width="75%">
</p>
<!-- <h1 align="center">Scraptor</h1> -->

Scraptor takes a few unlabeled HTML pages that share a template and
descriptions of the fields to extract. It generates XPath selectors for
new pages that use that same template.

> **Paper artifacts.** The experiment code and artifacts are in the `experiments` branch.

## 🛠️ Install

### 1. Python 3.14 and uv

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run the following from the repository root.

```sh
uv sync --locked
```

### 2. Node.js and npm

Scraptor calls a JavaScript helper through Node.js to algorithmically generate selectors
from identified nodes in the HTML during repair loop. 

Selector generation was tested with Node.js 24.14.1 and npm 11.21.0. Install
[Node.js 24](https://nodejs.org/en/download). npm comes with Node.js.

If you use nvm and want the exact tested versions:

```sh
nvm install 24.14.1
nvm use 24.14.1
npm install --global npm@11.21.0
```

From the repository root, install the JavaScript dependencies of [`css-selector-generator`](https://github.com/fczbkk/css-selector-generator):

```sh
npm ci --prefix scraptor/css-selector-generator
```

## ⚙️ Configure the model

Copy `.env.example` to `.env` and set these variables.

- `OPENAI_BASE_URL` is the URL of a custom OpenAI-compatible endpoint. Leave it unset for OpenAI.
- `OPENAI_API_KEY` is the API key for your endpoint.
- `SCRAPTOR_MODEL` is the model name accepted by your endpoint.
- `SCRAPTOR_TOKENIZER` is a Hugging Face tokenizer ID or a local tokenizer directory. Scraptor uses it to count HTML tokens.
- `SCRAPTOR_CONTEXT_LENGTH` is the context limit in tokens supported by your endpoint.

### Optional Langfuse tracing

Install the extra below and configure tracing in `.env`.

- `LANGFUSE_TRACING=true` enables tracing.
- `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are your Langfuse project keys.
- `LANGFUSE_BASE_URL` is optional and points to a custom Langfuse endpoint.

```sh
uv sync --locked --extra langfuse
```

## 🦖 Generate selectors from the included pages

From the repository root, run:

```sh
uv run --locked python example.py
```

The example reads three synthetic vehicle information pages under `data/example/` and prints the
generated XPaths. Progress logs report page identification,
algorithmic generation, each LLM repair iteration, and voting results.

## 📄 Try with your own HTML pages

Pick a few HTML pages that share a template and describe the fields to extract.
Pass the pages to the Python API as a list of dictionaries or a Hugging Face
`datasets.Dataset`. Each page needs a unique string `uuid` and an `html`
string. If your dataset contains multiple sites or page types, select the
subset for one site and page type.

The example below shows how to call Scraptor from Python with your own pages.

```python
import os

from dotenv import load_dotenv

from scraptor import ScraptorModelWrapper

load_dotenv()
pages = [
    {"uuid": "book-1", "html": "<main><h1>River Atlas</h1></main>"},
    {"uuid": "book-2", "html": "<main><h1>Mountain Atlas</h1></main>"},
    {"uuid": "book-3", "html": "<main><h1>Forest Atlas</h1></main>"},
]
schema = {
    "description": "Book product page",
    "attributes": {"title": {"description": "Book title"}},
}
model = ScraptorModelWrapper(
    model_provider="openai",
    model_name=os.environ["SCRAPTOR_MODEL"],
    base_url_env="OPENAI_BASE_URL",
    api_key_env="OPENAI_API_KEY",
    tokenizer_name_or_path=os.environ["SCRAPTOR_TOKENIZER"],
    max_context_length=int(os.environ["SCRAPTOR_CONTEXT_LENGTH"]),
)
result = model.generate_selectors(
    vertical="book",
    vertical_schema=schema,
    site="example",
    site_generation_ds=pages,
)
print(result.selectors)
print(model.extract_page("<main><h1>Ocean Atlas</h1></main>", result.selectors))
```

If you have a Hugging Face `Dataset`, pass it as `site_generation_ds=dataset`.
The dataset needs `uuid` and `html` columns. To install Hugging Face Datasets,
run `uv sync --locked --inexact --extra datasets`. 
