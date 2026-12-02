import re
import bs4
import tiktoken
from bs4 import BeautifulSoup
from lxml import etree


def find_common_ancestor(html_content: str, xpath: str):
    try:
        tree = etree.HTML(html_content)
        xpath = xpath.replace('::text()', '::*')
        xpath = xpath.replace('/text()', '/*')
        nodes = tree.xpath(xpath)
        ancestors_list = [set(n.xpath('ancestor::*')) for n in nodes]

        if not ancestors_list:
            return html_content
        common_ancestors = set.intersection(*ancestors_list)
        nearest_common_ancestor = max(
            common_ancestors,
            key=lambda x: x.getroottree().getpath(x).count('/'),
        )
        ancestor_string = etree.tostring(
            nearest_common_ancestor,
            pretty_print=True,
            encoding='unicode',
        )
        return ancestor_string
    except:
        return html_content


def simplify_html(html, reserve_attrs=['class']):
    try:
        soup = BeautifulSoup(html, 'html.parser')
    except Exception:
        # Added because of errors on swde / book-christianbook-0032 and others
        html_content = re.sub(r"&#(\d+)(?=[A-Fa-f])", r"&#\1;", html)
        soup = BeautifulSoup(html_content, "html.parser")

    for element in soup(text=lambda text: isinstance(text, bs4.Comment)):
        element.extract()
    [s.extract() for s in soup('script')]
    [s.extract() for s in soup('style')]
    for tag in soup.find_all():
        try:
            new_attrs = {}
            for attr in reserve_attrs:
                if attr in tag.attrs.keys():
                    new_attrs = {attr: tag.attrs[attr]}
            tag.attrs = new_attrs
        except:
            pass
    html = str(soup)
    return html


def num_tokens_from_string(string: str, encoding_name: str) -> int:
    encoding = tiktoken.get_encoding(encoding_name)
    num_tokens = len(encoding.encode(string))
    return num_tokens
