from copy import deepcopy
from typing import Any, Literal

from lxml.etree import _Element, _ElementTree
from pydantic import TypeAdapter

from common_utils.html_cleaners import remove_node
from common_utils.html_utils import (
    get_node_xpath,
    get_nodes_by_xpath,
    is_ancestor,
    is_descendant,
)
from common_utils.text_utils import normalize_text

from .schemas import TextNodeSignature


def build_marked_text_dom(dom_tree: _ElementTree) -> tuple[_ElementTree, dict[int, TextNodeSignature]]:
    """Text nodes marking for page fingerprinting.
    Args:
        dom_tree: Etree parsed HTML.
    Returns:
        A tuple of (DOM copy with text uid markers, text uid -> TextNodeSignature dictionary).
    Comment: Provide cleaned `dom_tree` here.
    """
    marked_dom = deepcopy(dom_tree)
    text_node_signatures = _mark_text_nodes(marked_dom)
    return marked_dom, text_node_signatures


def _mark_text_nodes(dom_tree: _ElementTree) -> dict[int, TextNodeSignature]:
    """Mark text/tail nodes in-place and return uid -> TextNodeSignature dictionary.
    Mutates `dom_tree` by prefixing non-empty text/tail nodes with `[uid]`.
    Args:
        dom_tree: Etree parsed HTML.
    Returns:
        text uid -> TextNodeSignature dictionary.
    """
    text_node_signatures: dict[int, TextNodeSignature] = {}
    counter = 0

    def _add_signature(
            text: str, kind: Literal["text", "tail"], parent: _Element, anchor: _Element | None = None
        ) -> int:
        nonlocal counter

        counter += 1
        parent_xpath = dom_tree.getpath(parent)
        parent_semantic_xpath = get_node_xpath(parent, id_rooted=False)

        if kind == "text":
            xpath = f"{parent_xpath}/text()[1]"
            semantic_xpath = f"{parent_semantic_xpath}/text()[1]"
            anchor_xpath = None
            anchor_semantic_xpath = None
        else:
            anchor_xpath = dom_tree.getpath(anchor)
            anchor_semantic_xpath = get_node_xpath(anchor, id_rooted=False)
            xpath = f"{anchor_xpath}/following-sibling::text()[1]"
            semantic_xpath = f"{anchor_semantic_xpath}/following-sibling::text()[1]"

        text_node_signatures[counter] = TextNodeSignature(
            uid=counter,
            text=text,
            kind=kind,
            xpath=xpath,
            semantic_xpath=semantic_xpath,
            parent_xpath=parent_xpath,
            parent_semantic_xpath=parent_semantic_xpath,
            anchor_xpath=anchor_xpath,
            anchor_semantic_xpath=anchor_semantic_xpath,
        )
        return counter

    def _mark_node(node: _Element) -> None:
        if node.text and node.text.strip():
            uid = _add_signature(text=node.text, kind="text", parent=node)
            node.text = f"[{uid}] {node.text}"

        for child in node:
            _mark_node(child)
            if child.tail and child.tail.strip():
                uid = _add_signature(text=child.tail, kind="tail", parent=node, anchor=child)
                child.tail = f"[{uid}] {child.tail}"

    _mark_node(dom_tree.getroot())

    return text_node_signatures


def _normalize_value(value: Any) -> str:
    return normalize_text(str(value)).lstrip("#").lower()


def hard_matching(true: list[Any], pred: list[Any]) -> tuple[int, int, int]:
    true_set = set(map(_normalize_value, true))
    pred_set = set(map(_normalize_value, pred))
    return len(true_set & pred_set), len(pred_set - true_set), len(true_set - pred_set)


def get_texts_f1(expected: list[str], extracted: list[str]) -> float:
    tp, fp, fn = hard_matching(expected, extracted)
    if fp == fn == 0:
        return 1.0
    if not tp:
        return 0.0
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    return 2 * precision * recall / (precision + recall)


def get_condensed_tree(tree: _ElementTree, include_xpaths: list[str]) -> _ElementTree:
    """Return tree containing only the preserved nodes and their ancestors.
    Args:
        tree: The original DOM tree.
        include_xpaths: A list of XPaths to preserve.
    Returns:
        Condensed tree with only preserved nodes and their ancestors.
    Explanation:
        Include: included nodes, their ancestors and descendants.
        For other nodes: if parent is included, keep them but 1) replace text, tail with "...", 2) remove childs.
    """
    condensed_tree = deepcopy(tree)
    if not include_xpaths:
        return condensed_tree

    include_nodes = []
    for xpath in include_xpaths:
        nodes, is_valid = get_nodes_by_xpath(condensed_tree, xpath)
        if is_valid:
            include_nodes.extend(nodes)

    nodes_to_remove = []
    for node in condensed_tree.iter():
        if node in nodes_to_remove:
            continue

        _is_ancestor = any(is_ancestor(ancestor_candidate=node, target_node=target) for target in include_nodes)
        _is_descendant = any(is_descendant(descendant_candidate=node, target_node=target) for target in include_nodes)
        _is_included = node in include_nodes

        if not any([_is_ancestor, _is_descendant, _is_included]):
            parent_node = node.getparent()
            _include_parent = any(is_ancestor(ancestor_candidate=parent_node, target_node=target) for target in include_nodes)
            if _include_parent:
                if node.text:
                    node.text = "..."
                if node.tail:
                    node.tail = "..."
                nodes_to_remove.extend(list(node.getchildren()))

    for node in nodes_to_remove:
        remove_node(node)

    return condensed_tree


def to_serializable(value: Any) -> Any:
    """Recursively dump Pydantic models nested in standard containers."""
    return TypeAdapter(Any).dump_python(value, mode="json")
