from copy import deepcopy

from bs4 import Tag
from bs4.element import (
    Comment,
    Declaration,
    Doctype,
    PageElement,
    ProcessingInstruction,
)

from selectors_generation.models.autoscraper_author.author_code.utils.html_utils import (
    num_tokens_from_string,
)


def domlm_parse(soup: Tag, max_len: int) -> list[str]:
    """Split a BS4 tree into reverse postorder chunks, as Scraptor's split_tree does.

    Each chunk retains the selected nodes, their ancestor paths, and their
    own text and tail. The input is left untouched. Binary search assumes
    that adding nodes does not decrease the token count.
    """
    def fits(html: str) -> bool:
        return num_tokens_from_string(html, "cl100k_base") <= max_len

    full_html = str(soup)
    if fits(full_html):
        return [full_html]

    postorder = []
    nonleaf_ids = set()
    stack: list[PageElement] = [soup]
    while stack:
        node = stack.pop()
        postorder.append(node)
        if isinstance(node, Tag):
            children = [child for child in node.contents if _is_dom_node(child)]
            if children:
                nonleaf_ids.add(id(node))
                stack.extend(children)
    postorder.reverse()

    chunks = []
    end = len(postorder)
    while end:
        last_leaf_index = end - 1
        while id(postorder[last_leaf_index]) in nonleaf_ids:
            last_leaf_index -= 1
        best = _build_chunk_html(soup, postorder[last_leaf_index:end])
        if not fits(best):
            node = postorder[last_leaf_index]
            path = [node]
            while path[-1] is not soup:
                path.append(path[-1].parent)
            path.reverse()
            for index, ancestor in enumerate(path[:-1], start=1):
                if not fits(_build_chunk_html(soup, [ancestor])):
                    path = path[:index]
                    break
            location = "/" + "/".join(
                node.name if isinstance(node, Tag) else type(node).__name__ for node in path
            )
            raise ValueError(
                f"Cannot split DOM at {location} within token budget "
                f"{max_len}: its path to the root exceeds the budget"
            )

        left, right = 0, last_leaf_index
        while left < right:
            middle = (left + right) // 2
            candidate = _build_chunk_html(soup, postorder[middle:end])
            if fits(candidate):
                right = middle
                best = candidate
            else:
                left = middle + 1
        chunks.append(best)
        end = right
    return chunks


def _is_dom_node(node: PageElement) -> bool:
    return isinstance(node, (Tag, Comment, Declaration, Doctype, ProcessingInstruction))


def _build_chunk_html(soup: Tag, selected: list[PageElement]) -> str:
    # BS4 tags compare by structure, so track membership by identity.
    keep_ids = {id(soup), *(id(node) for node in selected)}
    for node in selected:
        if node is soup:
            continue
        for parent in node.parents:
            if id(parent) in keep_ids:
                break
            keep_ids.add(id(parent))

    chunk = soup.copy_self()
    stack = [(soup, chunk)]
    while stack:
        source, target = stack.pop()
        keep_child = True
        for child in source.contents:
            if _is_dom_node(child):
                keep_child = id(child) in keep_ids
            if not keep_child:
                continue
            if isinstance(child, Tag):
                copied = child.copy_self()
                target.append(copied)
                stack.append((child, copied))
            else:
                target.append(deepcopy(child))
    return str(chunk)


def domlm_parse_autoscraper_version(soup:Tag, max_len):
    # There is a bug in this implementation, it can get stuck in an infinite loop. Example:
    # html = "<html><body>" + "".join(
    #     f"<div><span>item {i} data</span></div>" for i in range(6)
    # ) + "</body></html>"
    # max_len = len(encoding.encode(html)) // 2

    subtree = []
    while True:
        delete = False
        dup_soup = deepcopy(soup)
        descendants = list(dup_soup.descendants)
        for ele in reversed(descendants):
            if isinstance(ele, Tag):
                #print(len(str(dup_soup)))
                # if len(str(dup_soup)) > max_len: 
                if num_tokens_from_string(str(dup_soup), "cl100k_base") > max_len:
                    ele.decompose()
                    delete = True
                else:
                    # print('='*50)
                    # print(dup_soup.prettify())
                    subtree.append(str(dup_soup))
                    break
        if not delete:
            break
        ancester = list(ele.parents)
        for a, b in zip(list(dup_soup.descendants), list(soup.descendants)):
            # print('a:',a)
            if ele == a:
                break
            if isinstance(b, Tag):
                # print('-'*50)
                # print(a)
                # print([a.parent == x for x in ancester])
                if a.parent in ancester:
                    pass
                else:
                    # print(b)
                    b.decompose()
    # print('=='*15)
    # print(soup)
    return subtree
