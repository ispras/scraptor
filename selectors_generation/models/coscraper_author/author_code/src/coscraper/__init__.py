"""Co-Scraper: query-aware DOM pruning and reusable scraper synthesis."""

from selectors_generation.models.coscraper_author.author_code.src.coscraper.browser import render_pages
from selectors_generation.models.coscraper_author.author_code.src.coscraper.dom import extract_main_html, simplify_html
from selectors_generation.models.coscraper_author.author_code.src.coscraper.execution import execute_generated_code
from selectors_generation.models.coscraper_author.author_code.src.coscraper.pipeline import run

__all__ = [
    "execute_generated_code",
    "extract_main_html",
    "render_pages",
    "run",
    "simplify_html",
]
__version__ = "0.1.0"
