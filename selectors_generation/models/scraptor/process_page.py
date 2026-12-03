import logging
from collections.abc import Callable

from lxml import etree, html

from common_utils.html_chunking import split_tree
from common_utils.html_cleaners import HtmlCleanerConfig
from common_utils.html_utils import Html, get_html_from_tree
from common_utils.llm_utils import LLMTokenizer
from selectors_generation.models.scraptor.schemas import (
    IdentificationMode,
    PageFingerprint,
)
from selectors_generation.models.scraptor.utils import build_marked_text_dom

logger = logging.getLogger(__name__)


def build_page_fingerprint(
    page_uuid: str,
    source_html: str,
    clean_config: HtmlCleanerConfig,
    tokenizer: LLMTokenizer,
    identification_mode: IdentificationMode,
    max_html_tokens: int,
) -> PageFingerprint:
    """Stage 1: Build fingerprint for a single page.

    Args:
        page_uuid: Unique page identifier.
        source_html: Raw HTML string.
        clean_config: Configuration for cleaning the HTML.
        tokenizer: Tokenizer for counting tokens.
        identification_mode: Mode for identification.
        max_html_tokens: Maximum number of tokens allowed for the HTML.

    Returns:
        PageFingerprint with source page, text-node signatures, marked DOM, and marked chunks.
    """
    source_page = Html.from_string(source_html, clean_config)
    marked_dom, text_node_signatures = build_marked_text_dom(source_page.clean_dom)

    identification_dom = marked_dom if identification_mode == "text_uid" else source_page.clean_dom
    identification_html = get_html_from_tree(identification_dom)
    num_tokens_identification_html = tokenizer.get_num_tokens(identification_html)

    if num_tokens_identification_html <= max_html_tokens:
        # Full HTML fits within the token budget
        identification_chunks = [identification_html]
        num_tokens_identification_chunks = [num_tokens_identification_html]
    else:
        try:
            # Attempt 1: Split the HTML tree into subtrees that fit within the token budget
            chunk_trees = split_tree(
                identification_dom,
                get_num_tokens=tokenizer.get_num_tokens,
                max_tokens_in_tree=max_html_tokens,
            )
            identification_chunks = [get_html_from_tree(tree) for tree in chunk_trees]
            num_tokens_identification_chunks = [tokenizer.get_num_tokens(chunk) for chunk in identification_chunks]
        except ValueError as exc:
            # Attempt 2: Fallback to truncation if chunking fails (unrealistic)
            logger.warning(
                "Page %s: HTML chunking failed (%s). Truncating identification HTML to at most %s tokens.",
                page_uuid,
                exc,
                max_html_tokens,
            )
            truncated_html, truncated_tokens = _truncate_html(  # Fallback
                identification_html, tokenizer.get_num_tokens, max_html_tokens
            )
            identification_chunks = [truncated_html]
            num_tokens_identification_chunks = [truncated_tokens]        

    return PageFingerprint(
        page_uuid=page_uuid,
        identification_mode=identification_mode,
        source_page=source_page,
        marked_dom=marked_dom,
        identification_chunks=identification_chunks,
        num_tokens_identification_html=num_tokens_identification_html,
        num_tokens_identification_chunks=num_tokens_identification_chunks,
        text_node_signatures=text_node_signatures,
    )


def _truncate_html(
    source_html: str, get_num_tokens: Callable[[str], int], max_html_tokens: int
) -> tuple[str, int]:
    """Fallback if split_tree chunker failed.
    Attempt 1: Truncation with closing any open tags before measuring the token budget.
    Attempt 2: Hard string truncation.
    """
    # Attempt 1
    result = None
    left = 1
    right = len(source_html) - 1
    while left <= right:
        mid = (left + right) // 2
        try:
            root = html.fromstring(source_html[:mid])
        except etree.ParserError:
            left = mid + 1
            continue
        candidate = get_html_from_tree(etree.ElementTree(root))
        tokens = get_num_tokens(candidate)
        if tokens <= max_html_tokens:
            result = candidate, tokens
            left = mid + 1
        else:
            right = mid - 1

    if result is not None:
        return result

    # Attempt 2
    prefix = source_html[:max(0, max_html_tokens)]
    tokens = get_num_tokens(prefix)
    while prefix and tokens > max_html_tokens:
        prefix = prefix[:len(prefix) // 2]
        tokens = get_num_tokens(prefix)

    return prefix, tokens
