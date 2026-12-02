import html
import re


def normalize_text(text: str) -> str:
    # unescape replace e.g. &amp; with &
    # re replace multiple spaces (including \t, \n, \r, non-breaking space \xa0) with single space
    text = html.unescape(text)
    return re.sub(r'\s+', " ", text).strip()
