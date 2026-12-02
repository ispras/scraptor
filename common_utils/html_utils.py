import logging
import re
from copy import deepcopy
from functools import cached_property
from typing import Literal

import lxml
from lxml.etree import (
    XPathEvalError,
    XPathSyntaxError,
    _Element,
    _ElementTree,
    _ElementUnicodeResult,
)

logger = logging.getLogger(__name__)
from common_utils.html_cleaners import HtmlCleaner, HtmlCleanerConfig, normalize_html
from common_utils.text_utils import normalize_text


class Html:
    def __init__(
        self,
        source: str | _ElementTree,
        clean_config: HtmlCleanerConfig | None = None
    ):
        self._source = source
        self.clean_config = clean_config or HtmlCleanerConfig()
        self.cleaner = HtmlCleaner(self.clean_config)

    @classmethod
    def from_string(cls, source_html: str, clean_config: HtmlCleanerConfig | None = None):
        return cls(source_html, clean_config)

    @classmethod
    def from_tree(cls, source_dom: _ElementTree, clean_config: HtmlCleanerConfig | None = None):
        return cls(source_dom, clean_config)

    @cached_property
    def source_html(self) -> str:
        if isinstance(self._source, str):
            return normalize_html(self._source)
        return normalize_html(self._get_html_from_tree(self._source))

    @cached_property
    def source_dom(self) -> _ElementTree:
        if isinstance(self._source, _ElementTree):
            return self._source
        return get_tree_from_html(self.source_html)

    @cached_property
    def clean_dom(self) -> _ElementTree:
        return self.cleaner.run_clean_pipeline(deepcopy(self.source_dom))

    @cached_property
    def clean_html(self) -> str:
        return normalize_html(self._get_html_from_tree(self.clean_dom))

    def _get_html_from_tree(self, dom_tree: _ElementTree) -> str:
        return get_html_from_tree(dom_tree)


class MarkedHtml(Html):
    """Html class that marks nodes with unique _uid attributes.
    Args:
        source: HTML string or etree DOM.
        clean_config: Optional HtmlCleanerConfig.
        serialize_uids: If True, keeps _uid attributes in the output HTMLs.
        serialize_closing_uids: If True and serialize_uids is True, adds ``<!-- end:_uid=N -->`` \
            comments after each closing tag.
    """
    def __init__(
        self,
        source: str | _ElementTree,
        clean_config: HtmlCleanerConfig | None = None,
        serialize_uids: bool = False,
        serialize_closing_uids: bool = False,
    ):
        super().__init__(source, clean_config)
        self.serialize_uids = serialize_uids
        self.serialize_closing_uids = serialize_closing_uids

    @classmethod
    def from_string(cls, source_html: str, clean_config: HtmlCleanerConfig | None = None,
                    serialize_uids: bool = False, serialize_closing_uids: bool = False):
        return cls(source_html, clean_config, serialize_uids, serialize_closing_uids)

    @classmethod
    def from_tree(cls, source_dom: _ElementTree, clean_config: HtmlCleanerConfig | None = None,
                  serialize_uids: bool = False, serialize_closing_uids: bool = False):
        return cls(source_dom, clean_config, serialize_uids, serialize_closing_uids)

    @cached_property
    def source_dom(self) -> _ElementTree:
        if isinstance(self._source, _ElementTree):
            dom_tree = self._source
        else:
            dom_tree = get_tree_from_html(normalize_html(self._source))
        _mark_nodes_uids(dom_tree)
        return dom_tree

    @cached_property
    def source_html(self) -> str:
        return normalize_html(self._get_html_from_tree(self.source_dom))

    def _get_html_from_tree(self, dom_tree: _ElementTree) -> str:
        if not self.serialize_uids:
            dom_tree = deepcopy(dom_tree)
            _remove_nodes_uids(dom_tree)
        if self.serialize_uids and self.serialize_closing_uids:
            dom_tree = deepcopy(dom_tree)
            add_uid_closing_comments(dom_tree)
        return get_html_from_tree(dom_tree)


is_body_fragment = re.compile(r'^\s*<(?:body)', re.IGNORECASE).match
is_head_fragment = re.compile(r'^\s*<(?:head)', re.IGNORECASE).match
is_full_html = lxml.html._looks_like_full_html_unicode


def get_tree_from_html(html: str) -> _ElementTree:
    # html may be html or fragment (head, body, other)

    # document_fromstring always has <html> and <body> (adds if there are none!)
    html_root: _Element = lxml.html.document_fromstring(html)
    if is_full_html(html):
        return lxml.etree.ElementTree(html_root)
    if is_body_fragment(html):
        return lxml.etree.ElementTree(html_root.findall("body")[0])
    if is_head_fragment(html):
        return lxml.etree.ElementTree(html_root.findall("head")[0])

    # If it's other fragment, it wrapped in <body> by document_fromstring
    body = html_root.findall("body")[0]
    return lxml.etree.ElementTree(body[0])


def get_html_from_tree(dom_tree: _ElementTree) -> str:
    return lxml.html.tostring(
        dom_tree.getroot(),  # getroot to skip <!doctype>
        include_meta_content_type=True,
        encoding="unicode",
    )


def _mark_nodes_uids(dom_tree: _ElementTree) -> None:
    """Assigns unique '_uid' attributes to all nodes in the tree.

    If nodes already have '_uid' attributes, continues numbering from the highest existing value.
    Does not overwrite existing '_uid' values.
    """
    # Hack to make sure we do not assign a _uid twice
    latest_wtl_uid = 0
    for node in dom_tree.iter():
        if "_uid" in node.attrib:
            latest_wtl_uid = max(latest_wtl_uid, int(node.attrib["_uid"]))

    for node in dom_tree.iter():
        if not isinstance(node.attrib, lxml.etree._Attrib):
            continue
        if "_uid" not in node.attrib:
            latest_wtl_uid += 1
            node.set("_uid", str(latest_wtl_uid))


def _remove_nodes_uids(dom_tree: _ElementTree) -> None:
    for node in dom_tree.iter():
        if '_uid' in node.attrib:
            del node.attrib['_uid']


def add_uid_closing_comments(dom_tree: _ElementTree) -> None:
    """Add <!-- end:_uid=N --> comment after each element's closing tag (in-place).

    Skips the root element since it has no parent sibling slot.
    """
    root = dom_tree.getroot()
    for node in list(dom_tree.iter()):
        if node is root:
            continue
        if uid := node.attrib.get("_uid"):
            end_comment = lxml.etree.Comment(f"end:_uid={uid}")
            end_comment.tail = node.tail
            node.tail = None
            node.addnext(end_comment)


def traverse_tree_postorder(dom_tree: _ElementTree) -> list[_Element]:
    """
    Adapted from:
    leetcode.com/problems/n-ary-tree-postorder-traversal/solutions/5646242/n-ary-tree-postorder-traversal-by-leetco-dtej
    """
    root = dom_tree.getroot()
    result = []

    if root is None:
        return result

    node_stack = [root]

    while node_stack:
        current_node = node_stack.pop()
        result.append(current_node)
        for child in current_node:
            node_stack.append(child)

    result.reverse()
    return result


def evaluate_xpath(dom_tree: _ElementTree, xpath: str) -> tuple[list, bool]:
    """Evaluates an XPath expression on the DOM tree.
    Args:
        dom_tree: Etree parsed HTML.
        xpath: XPath to evaluate.
    Returns:
        A tuple of (extracted list of items, XPath validity), validity=False if XPath is invalid.
    """
    try:
        result = dom_tree.xpath(xpath)
    except (XPathEvalError, XPathSyntaxError):
        logger.exception("Invalid XPath %s", xpath)
        return [], False

    if not isinstance(result, list):
        result = [result]

    return result, True


def extract_by_xpath(
        dom_tree: _ElementTree,
        xpath: str,
        mode: Literal["direct_text_nodes", "recursive_text_nodes", "full_text_content"] = "recursive_text_nodes"
    ) -> tuple[list[str], bool]:
    """Extracts text content from DOM by XPath.
    Args:
        dom_tree: Etree parsed HTML.
        xpath: XPath to evaluate.
        mode: Extraction mode:
            - "direct_text_nodes": Extracts direct text nodes of the element (node.text + children tails).
            - "recursive_text_nodes" (default): Extracts all texts inside the node recursively.
            - "full_text_content": Extracts the full text content of the node (node.text + all children text + tails) as one string.
    Returns:
        A tuple of (extracted texts, XPath validity), validity=False if XPath is invalid.
    """
    result, is_valid = evaluate_xpath(dom_tree, xpath)

    if not is_valid:
        return [], False

    extracted_strings = []
    for item in result:
        if isinstance(item, _Element):
            value = extract_node_text(item, mode)
            extracted_strings.extend(value if isinstance(value, list) else [value])
        else:  # strings/ints from .../text(), number(...), etc.
            extracted_strings.append(str(item))

    return extracted_strings, True


def get_nodes_by_xpath(dom_tree: _ElementTree, xpath: str) -> tuple[list[_Element], bool]:
    """Extracts nodes from DOM by XPath.
    Args:
        dom_tree: Etree parsed HTML.
        xpath: XPath to evaluate.
    Returns:
        A tuple of (extracted nodes, XPath validity), validity=False if XPath is invalid.
    """
    result, is_valid = evaluate_xpath(dom_tree, xpath)

    if not is_valid:
        return [], False

    nodes: list[_Element] = []
    seen: set[int] = set()  # to deduplicate _Element-s by id
    for item in result:
        if isinstance(item, _Element):
            node = item
        elif isinstance(item, _ElementUnicodeResult):
            node = item.getparent()
            if node is None:  # unsure when this would happen
                continue
            if item.is_tail:
                # tail text -> neighboring node -> real parent node
                node = node.getparent()
                if node is None:  # maybe when DOM fragment
                    continue
        else:  # float, bool
            continue

        if id(node) not in seen:
            seen.add(id(node))
            nodes.append(node)

    return nodes, True


def extract_node_text(
        node: _Element,
        mode: Literal["direct_text_nodes", "recursive_text_nodes", "full_text_content"] = "full_text_content"
    ) -> list[str] | str:
    """Extracts text from a node based on the specified mode.
    Note: In separated modes we drop empty/whitespace strings.
    Args:
        node: DOM node to extract text from.
        mode: Extraction mode:
            - "direct_text_nodes": Extracts direct text nodes of the element (node.text + children tails).
            - "recursive_text_nodes": Extracts all texts inside the node recursively.
            - "full_text_content" (default): Extracts the full text content of the node (node.text + all children text + tails) as one string.
    Returns:
        String or list of strings (based on the mode).
    """
    if mode == "direct_text_nodes":
        return [text for text in node.xpath("text()") if text and text.strip()]
    if mode == "recursive_text_nodes":
        return [text for text in node.itertext() if text and text.strip()]
    if mode == "full_text_content":
        return node.text_content()


def get_xpath_common_ancestor(tree_or_node: _Element | _ElementTree, xpath: str) -> _Element:
    try:
        nodes = tree_or_node.xpath(xpath)
    except (XPathEvalError, XPathSyntaxError) as e:
        logger.exception(f"Invalid XPath in get_xpath_common_ancestor: {xpath} \n {e}")
        return tree_or_node if isinstance(tree_or_node, _Element) else tree_or_node.getroot()

    return get_nodes_common_ancestor(tree_or_node, nodes)


def get_nodes_common_ancestor(tree_or_node: _Element | _ElementTree, nodes: list[_Element]) -> _Element:
    nodes_ancestors = []
    for node in nodes:
        if not isinstance(node, _Element):  # If xpath selects text, get its node
            node = node.getparent()
        nodes_ancestors.append(set(node.xpath('ancestor::*')))

    common_ancestors = set.intersection(*nodes_ancestors) if nodes_ancestors else set()
    if not common_ancestors:
        return tree_or_node if isinstance(tree_or_node, _Element) else tree_or_node.getroot()

    tree = tree_or_node.getroottree() if isinstance(tree_or_node, _Element) else tree_or_node
    nearest_common_ancestor = max(common_ancestors, key=lambda node: tree.getpath(node).count('/'))
    return nearest_common_ancestor


def is_ancestor(ancestor_candidate: _Element, target_node: _Element) -> bool:
    """Returns True if `ancestor_candidate` is an ancestor of `target_node`."""
    return any(ancestor_candidate is ancestor for ancestor in target_node.iterancestors())


def is_descendant(descendant_candidate: _Element, target_node: _Element) -> bool:
    """Returns True if `descendant_candidate` is a descendant of `target_node`."""
    return any(ancestor is target_node for ancestor in descendant_candidate.iterancestors())


def get_predicates_str(node: _Element, with_id=True, with_class=True):
    """Generate an XPath predicate string for a node based on its 'id' and 'class' attributes.
    Args:
        node: Etree element node.
        with_id: Whether to include the 'id' attribute in the predicate.
        with_class: Whether to include the 'class' attribute in the predicate.
    Returns:
        A string like [@id="main" and @class="content"], or an empty string if no attributes are used.
    """
    predicates_str = ""
    if node.attrib:
        parts = []
        if with_id and "id" in node.attrib:
            parts.append(f"@id=\"{node.attrib['id']}\"")
        if with_class and "class" in node.attrib:
            parts.append(f"@class=\"{node.attrib['class']}\"")
        if parts:
            predicates_str = "[" + " and ".join(parts) + "]"
    return predicates_str


def get_node_xpath(node: _Element, id_rooted=True, with_id=True, with_class=True):
    """Generate node XPath, optionally using 'id' and 'class' attributes.
    Args:
        node: Etree element node.
        id_rooted: Whether to stop at the first encountered 'id' attribute (if with_id is True).
        with_id: Whether to include the 'id' attribute in the predicate.
        with_class: Whether to include the 'class' attribute in the predicate.
    Returns:
        Node XPath
    """
    xpath = ""
    while node is not None:
        parent = node.getparent()
        if parent is None:
            xpath = f"/{node.tag}{xpath}"
            break

        predicates_str = get_predicates_str(node, with_id=with_id, with_class=with_class)

        same_siblings_cnt = 0
        idx_in_same_siblings = 0
        for child in parent:
            child_predicates_str = get_predicates_str(child, with_id=with_id, with_class=with_class)
            is_same = (child.tag == node.tag) and (child_predicates_str == predicates_str if predicates_str else True)
            if is_same:
                same_siblings_cnt += 1
                if child == node:
                    idx_in_same_siblings = same_siblings_cnt

        if same_siblings_cnt == 1:
            xpath = f"/{node.tag}{predicates_str}{xpath}"
        else:
            xpath = f"/{node.tag}{predicates_str}[{idx_in_same_siblings}]{xpath}"

        if id_rooted and node.attrib and "id" in node.attrib:
            xpath = "/" + xpath
            break

        node = node.getparent()

    return xpath


def append_xpath_text_selector(xpath: str, text_node_index: int | None) -> str:
    """Append /text() or /text()[k] to an XPath:
        - `/text()` if `text_node_index` is None
        - `/text()[text_node_index]` if `text_node_index` >= 1
        - ValueError if `text_node_index` < 1
    """
    if text_node_index is None:
        return f"{xpath}/text()"
    if text_node_index >= 1:
        return f"{xpath}/text()[{text_node_index}]"
    raise ValueError(f"text_node_index should be >=1 or None, got {text_node_index}")


def find_text_nodes_by_text(tree: _ElementTree, searched: str) -> list[dict]:
    """Find the closest direct text-node matches for ``searched``.

    The matching behavior is shared with XPath Agent: accept substring matches,
    then retain only matches with the smallest text-length difference.
    Structural fields allow Scraptor to map a match back to a text UID without
    comparing the text a second time.
    """
    searched = normalize_text(searched)
    if not searched:
        return []

    matched_nodes = []
    for node in tree.iter():
        for text_node_idx, text_result in enumerate(node.xpath("text()"), start=1):
            text = normalize_text(str(text_result))
            if not text:
                continue
            if searched in text or text in searched:
                owner = text_result.getparent()
                parent = owner.getparent() if text_result.is_tail else owner
                matched_nodes.append({
                    # text_value identification
                    "node": node,
                    "xpath": tree.getpath(node),
                    "text_node_idx": text_node_idx,
                    "text": text,
                    # text_uid identification
                    "kind": "tail" if text_result.is_tail else "text",
                    "parent_xpath": tree.getpath(parent),
                    "anchor_xpath": tree.getpath(owner) if text_result.is_tail else None,
                })

    if not matched_nodes:
        return []

    distances = [abs(len(text_node["text"]) - len(searched)) for text_node in matched_nodes]
    min_dist = min(distances)
    matched_nodes = [text_node for i, text_node in enumerate(matched_nodes) if distances[i] == min_dist]
    return matched_nodes
