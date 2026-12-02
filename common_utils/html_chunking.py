from collections.abc import Callable
from copy import deepcopy
from functools import partial

from lxml.etree import _Element, _ElementTree

from common_utils.html_utils import get_html_from_tree, traverse_tree_postorder


def split_tree(
    dom_tree: _ElementTree,
    get_num_tokens: Callable[[str], int],
    pre_serialize_dom_processor: Callable[[_ElementTree], _ElementTree] | None = None,
    max_tokens_in_tree: int = 30_000,
) -> list[_ElementTree]:
    """Split a DOM into subtrees within the token budget.

    Args:
        dom_tree: Rooted input DOM. The input tree is left unmodified.
        get_num_tokens: Function that counts tokens in an HTML string.
        pre_serialize_dom_processor: Optional callable to clean/transform tree before serialization.
            It takes a copy of the candidate and returns the DOM used to count tokens.
        max_tokens_in_tree: Maximum number of tokens allowed in the serialized subtree.

    Returns:
        DOM chunks in reverse order of their consecutive postorder blocks.
        Each selected node retains its full ancestor path to the input root.
        Each chunk is a separate tree built from copies of input nodes.

    Raises:
        ValueError: If the input has no root OR some leaf with all its ancestors
            exceeds the token budget when serialized.

    Limitations:
        - Adding nodes to a chunk must preserve or increase the measured token count. The opposite is unrealistic?
          A nonmonotonic count can cause the search to miss a feasible split.
        - * Every chunk containing a leaf must also contain all its ancestors.
          * Node = its text, tail, and attributes intact.
          If some leaf and its ancestors alone exceed the budget, the page cannot be split within the budget.
        - Positional XPath expressions may resolve differently in a chunk
          because omitted siblings change node positions.
    """

    root = dom_tree.getroot()
    if root is None:
        raise ValueError("Cannot split a DOM without a root")
    fits = partial(
        _fits_token_budget,
        get_num_tokens=get_num_tokens,
        pre_serialize_dom_processor=pre_serialize_dom_processor,
        max_tokens_in_tree=max_tokens_in_tree,
    )
    full = deepcopy(dom_tree)  # deepcopy rm namespaces declared in ancestors of dom_tree root, so copy before fits()
    if fits(full):
        return [full]
    del full

    postorder = traverse_tree_postorder(dom_tree)
    build_chunk = partial(_build_chunk, dom_tree)

    end = len(postorder)
    chunks = []
    while end:  # On current iteration we process postorder[:end]

        # First probe: rightmost leaf with its ancestors > budget => raise error (check algo limitations)
        last_leaf_index = end - 1
        while len(postorder[last_leaf_index]):
            last_leaf_index -= 1
        candidate = build_chunk(postorder[last_leaf_index:end])
        if not fits(candidate):
            node = postorder[last_leaf_index]
            nodes_in_dom = set(postorder)
            # Report the highest ancestor whose chain already > budget
            for ancestor in reversed(list(node.iterancestors())):
                if ancestor in nodes_in_dom and not fits(build_chunk([ancestor])):
                    node = ancestor
                    break
            raise ValueError(
                f"Cannot split DOM at {dom_tree.getpath(node)} within token budget "
                f"{max_tokens_in_tree}: its path to the root exceeds the budget"
            )
        longest_fitting_chunk = candidate

        # Expand suffix with binary search: Find the earliest start index such that suffix fits the budget.
        left = 0
        right = last_leaf_index  # The shortest suffix already passed the budget check
        while left < right:
            mid = (left + right) // 2
            candidate = build_chunk(postorder[mid:end])
            if fits(candidate):
                right = mid
                longest_fitting_chunk = candidate
            else:
                left = mid + 1

        chunks.append(longest_fitting_chunk)
        end = right
    return chunks


def _fits_token_budget(
    tree: _ElementTree,
    get_num_tokens: Callable[[str], int],
    pre_serialize_dom_processor: Callable[[_ElementTree], _ElementTree] | None,
    max_tokens_in_tree: int,
) -> bool:
    """Check the serialized HTML against the token budget.

    Args:
        tree: Candidate DOM to measure.
        get_num_tokens: Function that counts tokens in an HTML string.
        pre_serialize_dom_processor: Optional callable to clean/transform tree before serialization.
            It takes a copy of the candidate and returns the DOM used to count tokens.
        max_tokens_in_tree: Maximum number of tokens allowed in the serialized subtree.
    """
    if pre_serialize_dom_processor is not None:
        tree = pre_serialize_dom_processor(deepcopy(tree))
    return get_num_tokens(get_html_from_tree(tree)) <= max_tokens_in_tree


def _build_chunk(
    dom_tree: _ElementTree,
    selected: list[_Element],
) -> _ElementTree:
    """Build a new tree containing the selected nodes and their paths to the root.

    Args:
        dom_tree: Rooted input DOM. This input tree won't be modified.
        selected: Original DOM nodes to include along with all their ancestors
            It's a slice of nodes from postorder in our splitter.
    """
    root = dom_tree.getroot()
    keep = {root, *selected}
    for node in selected:
        if node is root:
            continue
        for parent in node.iterancestors():
            if parent in keep:
                break
            keep.add(parent)

    chunk_tree = deepcopy(dom_tree)
    branches_to_remove = [
        chunk_node
        for original_node, chunk_node in zip(dom_tree.iter(), chunk_tree.iter(), strict=True)
        if original_node not in keep and original_node.getparent() in keep
    ]
    for branch in branches_to_remove:
        branch.getparent().remove(branch)
    return chunk_tree
