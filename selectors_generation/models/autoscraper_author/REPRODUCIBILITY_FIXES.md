# Changes relative to the authors' AutoScraper code

Authors' repository: [EZ-hwh/AutoScraper](https://github.com/EZ-hwh/AutoScraper), pinned at `3d78f8ab2c026d067be8b04b6b9247741fe207d1`.

## Changes in author code

| File | Change | Reason |
| --- | --- | --- |
| `author_code/module/stepback_crawler.py` | Repair malformed numeric entities and retry if BeautifulSoup fails to parse a page. | Some SWDE pages, such as `book-christianbook-0032`, trigger a parser error. |
| `author_code/module/stepback_crawler.py` | Keep rule generation from unlabeled seed pages and remove the ground-truth path and the cumulative synthesis helper. | The experiments generate selectors from unlabeled seed pages. |
| `author_code/utils/html_utils.py` | In `simplify_html()`, repair malformed numeric HTML entities and retry if BeautifulSoup raises a parsing error. | Malformed entities on pages such as SWDE `book-christianbook-0032` can interrupt HTML simplification before the crawler starts. |
| `author_code/utils/step.py` | Replace `domlm_parse()` with a BeautifulSoup port of Scraptor's `split_tree()`. It uses binary search to find the largest chunk within budget, returns chunks rightmost first, and preserves ancestor paths and retained text without mutating the input. It raises `ValueError` when a leaf and its ancestor path exceed the budget. The original implementation is kept as `domlm_parse_autoscraper_version()`. | The authors' implementation can loop indefinitely. |
| `author_code/run_swde_et/schema.py`, `author_code/run_swde_et/task_prompt.py` | Remove page-count suffixes such as `(2000)` from Extended SWDE site keys. | Match the experiment's dataset keys. |

## Scraptor wrapper layer

- `model_wrapper.py`
  - Adapts the crawler to the experiment interface and selects prompts for SWDE, Extended SWDE, and NewsXLM.
  - Uses LangChain's OpenAI client with the OpenAI-compatible API used across experiments. Uses the authors' inference defaults from [`utils/api.py`](https://github.com/EZ-hwh/AutoScraper/blob/3d78f8ab2c026d067be8b04b6b9247741fe207d1/utils/api.py) and [`run.sh`](https://github.com/EZ-hwh/AutoScraper/blob/3d78f8ab2c026d067be8b04b6b9247741fe207d1/run.sh).
  - Aggregates endpoint-reported input, output, and total tokens via LangChain's `UsageMetadataCallbackHandler` and saves the selectors and token usage.
  - Sets Python's recursion limit to 100,000 so BeautifulSoup can handle deeply nested SWDE pages.
- `author_code/run_newsxlm/task_prompt.py`
  - Defines extraction instructions for the NewsXLM attributes.
