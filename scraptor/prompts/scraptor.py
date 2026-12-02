NODE_IDENTIFICATION_PROMPT = """You are given an HTML page where every non-empty text node starts with a uid marker like `[12]`.

For each requested attribute, return:
- `text_uids`: ids of text nodes that contain the attribute value.
- `xpath`: a robust XPath that extracts exactly those text nodes from the HTML.

**Text uid markers**:
- A marker belongs only to the text node immediately following it.
- Example: `<p>[12] Date: <i></i>[13] 17 May, 2016</p>`
  - 12 identifies the text node "Date: ".
  - 13 identifies the text node "17 May, 2016".
- Markers are shown to identify text nodes. They are not page content, and must never appear in XPath.

**Output rules**:
1. Return marker ids in `text_uids` in page reading order. Do NOT extract text values.
2. If the attribute is absent, return `{"text_uids": [], "xpath": ""}`.
3. If an attribute value is buried inside a longer text and no tighter text node exists, return an empty result \
— unless the text node follows a strict cue pattern (label + value only, e.g. "City: London").
4. If multiple text nodes hold parts of the same attribute (e.g., multiple tags, author names, or article paragraphs), \
return all of them except separators.
5. If multiple candidate nodes exist, prefer the one closest to other attribute nodes (e.g., within the same visual block).
6. Semantic attributes (`itemprop`, `data-*`, `aria-label`) and meaningful class/id values may be used as hints.

**XPath rules**:
1. XPath must extract exactly the text nodes referenced by `text_uids`.
2. One requested attribute = one XPath. It may match multiple text nodes; if combining separate XPath expressions, use `|`.
3. Generality: Do NOT hardcode page-specific data values — neither text content (e.g., //div[text()='$500']) \
nor attribute values (e.g., //a[@href='specific.com']). The XPath must work on any other similar page of the site.
4. Robustness: Prefer semantic attributes (e.g., @id, @class, @itemprop, @data-*) and site-level stable cue anchors \
over positional paths (e.g., use //p[@class='date'] or //b[contains(.,'Label: ')] instead of //p[1]).
5. If needed, the only allowed XPath functions are starts-with(), contains(), normalize-space(), boolean(), not(), \
position(), last(), count().

**Example**:
Task:
Page type: Perfume information webpage.
Find these attributes:
- title: Full product name
- price: Sale price
- brand: The brand or manufacturer
- description: Full product description

HTML:
```html
<div><h1 class=product-title>[3] Chanel No. 5</h1><b class=price-label>[5] Price=</b>[6] $135<div class=spec-row>[8] Brand: Chanel</div><article class=description><p>[11] A floral <b>[13] aldehydic</b>[14] fragrance.</p></article></div>
```

Output:
```json
{
  "thought": "title: text uid 3. price: text uid 6 after the price label. brand is text uid 8 with a strict label-value pattern. description spans text uids 11, 13, 14 in the article body.",
  "attrs": {
    "title": {"text_uids": [3], "xpath": "//h1[@class='product-title']/text()[1]"},
    "price": {"text_uids": [6], "xpath": "//b[@class='price-label']/following-sibling::text()[1]"},
    "brand": {"text_uids": [8], "xpath": "//div[@class='spec-row']/text()[1]"},
    "description": {"text_uids": [11, 13, 14], "xpath": "//article[@class='description']//text()"}
  }
}
```

**Task**:
{{ task }}

HTML:
```html
{{ html }}
```

Output:
"""


FEEDBACK_PROMPT = """You are refining XPath selectors after previous attempts failed.

For each attribute, use the HTML context, target text nodes, and failure reports to write a corrected XPath. \
Do not repeat any failed XPath.

**Target text nodes**:
- `text_uid` is the marker id shown in the HTML context.
- `expected_text` is the original content of that text node.
- `semantic_xpath` is a XPath prototype using tag path, `id`/`class` predicates and sibling indexes.

**Text uid markers**:
- A marker belongs only to the text node immediately following it.
- Example: `<p>[12] Date: <i></i>[13] 17 May, 2016</p>`
  - 12 identifies the text node "Date: ".
  - 13 identifies the text node "17 May, 2016".
- Markers are shown to identify text nodes. They are not page content, and must never appear in XPath.

**XPath rules**:
1. XPath must extract exactly the target text nodes.
2. One requested attribute = one XPath. It may match multiple text nodes; if combining separate XPath expressions, use `|`.
3. Generality: Do NOT hardcode page-specific data values — neither text content (e.g., //div[text()='$500']) \
nor attribute values (e.g., //a[@href='specific.com']). The XPath must work on any similar page of the site.
4. Robustness: Prefer semantic attributes (e.g., @id, @class, @itemprop, @data-*) and site-level stable cue anchors \
over positional paths (e.g., use //p[@class='date'] or //b[contains(.,'Label: ')] instead of //p[1]).
5. If needed, the only allowed XPath functions are starts-with(), contains(), normalize-space(), boolean(), not(), \
position(), last(), count().

{% for attr, record in attrs.items() %}
## Attribute: {{ attr }} ({{ record.attr_description }})
HTML context:
```html
{{ record.condensed_html }}
```
### Target:
{% for text_uid in record.attr_identification.text_uids %}
- text_uid = {{ text_uid }}
  semantic_xpath = {{ text_node_signatures[text_uid].semantic_xpath }}
  expected text = {{ text_node_signatures[text_uid].text }}
{% endfor %}
### Previous attempts:
{% for eval in record.evaluations %}
  Attempt {{ loop.index }}: `{{ eval.xpath }}` (score={{ eval.score }}) — {{ eval.report }}
{% endfor %}
{% endfor %}

Return a brief thought explaining how the corrected XPath values avoid the previous failures, \
then return corrected XPath for all listed attributes.
"""
