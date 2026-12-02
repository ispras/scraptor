"""
Some functions are adapted from:
    https://github.com/microsoft/unilm/tree/master/markuplm/examples/fine_tuning/run_swde
    https://github.com/eavae/feilian/blob/main/feilian/etree_tools.py
"""

import html
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from urllib.parse import unquote

import htmlmin
from lxml.etree import _Element, _ElementTree
from lxml.html import defs
from lxml.html.clean import Cleaner

logger = logging.getLogger(__name__)


@dataclass
class LxmlCleanerConfig:
    """Configuration for `lxml.html.clean.Cleaner`.

    Attributes:
        style: Remove `<style>`, style-`<link>`.
        inline_style: Remove inline `style` attributes.
        meta: Remove `<meta>`.
        page_structure: Drop `<html>`, `<head>`, `<title>` tags.
        annoying_tags: Drop `<blink>`, `<marquee>` tags.
        remove_unknown_tags: Remove non-standard tags.
        safe_attrs_only: Keep only safe attributes.
        kill_tags: Remove node with content, but preserve tail.
        remove_tags: Remove the tag but keeps its content.
        safe_attrs: Safe attribute allowlist; `_uid` is added in `__post_init__`.
    """
    style: bool = True
    inline_style: bool = True
    meta: bool = False
    page_structure: bool = False
    annoying_tags: bool = False
    remove_unknown_tags: bool = False
    safe_attrs_only: bool = False
    kill_tags: set[str] | None = None
    remove_tags: set[str] | None = None
    safe_attrs: set[str] | None = field(default_factory=lambda: defs.safe_attrs)

    def __post_init__(self):
        if self.safe_attrs is not None:
            self.safe_attrs = {"_uid"} | self.safe_attrs


@dataclass
class HtmlCleanerConfig:
    """HTML cleaning options.

    Attributes:
        use_lxml_cleaner: Enable lxml cleaner.
        lxml_cleaner_config: lxml cleaner settings.
        tags_to_remove: Remove node with content and tail.
        tags_to_clear: Remove node's content.
        strip_namespace: Remove namespaces from tag names.
        reset_display_none: Remove `display: none` nodes.
        clear_img_attrs: Remove `width`, `height`, `*src*` attributes from `<img>`.
        remove_img_src: Remove `src` attribute from `<img>`.
        remove_all_empty: Remove all empty elements, including `<meta>`.
        remove_body_empty: Remove empty body elements, including `<img>` and other anchors.
        remove_wrappers: Remove wrapper/container nodes.
        remove_popups: Remove popups by role/aria-modal attribute.
        remove_js_href: Remove `javascript:` links.
        unquote_links: Decode URL attributes.
    """
    # lxml.html.clean.Cleaner settings
    use_lxml_cleaner: bool = True
    lxml_cleaner_config: LxmlCleanerConfig = field(default_factory=LxmlCleanerConfig)

    # Other tree-level strategies
    tags_to_remove: set[str] | None = None
    tags_to_clear: set[str] | None = None

    strip_namespace: bool = True
    reset_display_none: bool = False
    clear_img_attrs: bool = True
    remove_img_src: bool = False

    remove_all_empty: bool = False
    remove_body_empty: bool = False
    remove_wrappers: bool = False
    remove_popups: bool = False

    remove_js_href: bool = True
    unquote_links: bool = True


class HtmlCleaner:
    """Big clean pipeline"""

    def __init__(self, config: HtmlCleanerConfig | None = None):
        self.config = config or HtmlCleanerConfig()
        self.lxml_cleaner = Cleaner(**asdict(self.config.lxml_cleaner_config))

    def clean_lxml_cleaner(self, tree: _ElementTree) -> _ElementTree:
        return self.lxml_cleaner.clean_html(tree)

    def run_clean_pipeline(self, tree: _ElementTree) -> _ElementTree:
        if self.config.use_lxml_cleaner:
            tree = self.clean_lxml_cleaner(tree)

        nodes_to_remove = []  # Removes node (childs, texts) + tail
        nodes_to_clear = []  # Remove node's content
        nodes_to_drop_tag = []  # Drops the tag, but keeps its children, text, tail

        for node in tree.iter():  # Pre-order
            if self.config.tags_to_remove and node.tag in self.config.tags_to_remove:
                nodes_to_remove.append(node)
                continue
            if self.config.remove_all_empty and _is_empty_node(node):
                nodes_to_remove.append(node)
                continue
            if self.config.remove_body_empty and _is_node_in_body(node) and _is_empty_node(node):
                nodes_to_remove.append(node)
                continue
            if self.config.tags_to_clear and node.tag in self.config.tags_to_clear:
                nodes_to_clear.append(node)
                continue
            if self.config.remove_wrappers and _is_empty_wrapper(node):
                nodes_to_drop_tag.append(node)
                continue
            if self.config.remove_popups and _is_popup_node(node):
                nodes_to_remove.append(node)
                continue

            if node.attrib:
                if self.config.reset_display_none and _is_display_none(node):
                    nodes_to_remove.append(node)
                    continue

                if self.config.remove_img_src and node.tag == "img" and "src" in node.attrib:
                    del node.attrib["src"]

                if self.config.clear_img_attrs and node.tag == "img":
                    for key in list(node.attrib.keys()):
                        if "width" in key or "height" in key or "src" in key or "crop" in key:
                            del node.attrib[key]

                if self.config.remove_js_href and "href" in node.attrib and node.attrib["href"].startswith("javascript:"):
                    del node.attrib["href"]

                if self.config.unquote_links:
                    for key in list(node.attrib.keys()):
                        if key in ["href"] or "src" in key:
                            try:
                                node.attrib[key] = unquote(node.attrib[key])
                            except Exception:
                                pass

            if self.config.strip_namespace:
                _strip_node_namespace(node)

        for node in nodes_to_remove:
            remove_node(node)

        for node in nodes_to_clear:
            remove_node_content(node)

        for node in nodes_to_drop_tag:
            node.drop_tag()

        return tree


def remove_node(node: _Element):
    """Removes the node and all its content + tail."""
    parent = node.getparent()
    if parent is not None:
        parent.remove(node)


def remove_node_content(node):
    """Removes all children and text from the node."""
    node.text = None
    for child in list(node):
        node.remove(child)


def _is_empty_node(node: _Element) -> bool:
    # Note: Empty elements may be anchors for LLM (meaningful attrs)
    is_no_text = node.text is None or not node.text.strip()
    is_no_tail = node.tail is None or not node.tail.strip()
    is_no_children = len(node.getchildren()) == 0
    return is_no_text and is_no_tail and is_no_children


def _is_empty_wrapper(node: _Element) -> bool:
    is_no_text = node.text is None or not node.text.strip()
    has_one_child = len(node.getchildren()) == 1
    return is_no_text and has_one_child


def _is_node_in_body(node: _Element) -> bool:
    return bool(node.xpath('ancestor::body'))


def _is_popup_node(node: _Element) -> bool:
    role = node.attrib.get("role")
    if role and role in {"dialog", "alertdialog"}:
        return True
    if node.attrib.get("aria-modal") == "true":
        return True
    return False


def _is_display_none(node: _Element) -> bool:
    return "style" in node.attrib and re.search(r"display\s*:\s*none", node.attrib["style"])


def clean_spaces(text: str) -> str:
    """Cleans extra spaces."""
    return " ".join(re.split(r"\s+", text.strip()))


def clean_unicode_controls(text: str) -> str:
    """Cleans unicode control characters."""
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")
    return text


def normalize_html(text: str) -> str:
    """Applies all text cleaning functions."""
    try:
        text = htmlmin.minify(
            text,
            remove_all_empty_space=True,
            reduce_empty_attributes=False,
        )
    except Exception:
        logger.warning("Htmlmin failed because of malformed HTML, using original text.")
    text = html.unescape(text)  # htmlmin can produce string with &-charrefs
    return clean_unicode_controls(text)


def _strip_node_namespace(node: _Element) -> None:
    """Removes namespace prefixes from all element tags in the tree.

    Example: <o:p> -> <p> to prevent XPathEvalError
    (Undefined namespace prefix) on dom.xpath('//o:p')
    """
    if isinstance(node.tag, str) and ":" in node.tag:
        if cropped_tag := node.tag.split(':')[1]:  # <prefix:tag> -> <tag>
            node.tag = cropped_tag
