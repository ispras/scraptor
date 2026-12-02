newsxlm_prompt = {
    "meta": "It's worth noticing that the candidate attribute values are the non-empty strings contained in text nodes in the corresponding DOM tree, and one page may contain multiple distinct values that correspond to an attribute.",
    "news": {
        "meta": "Here's a webpage with a news article.",
        "title": "Please extract the title of the news article.",
        "publication_date": "Please extract the publication date of the news article, including time if available.",
        "text": "Please extract the main text of the news article, excluding ads and other extraneous elements embedded within the article container.",
        "author": "Please extract the author names from the dedicated byline/author section. Exclude: agencies, sources, and names mentioned within article body text.",
        "tag": "Please extract explicit publisher-provided editorial tags in dedicated tag block around the article. Exclude: keywords metadata, article categories/sections, site taxonomy/navigation labels.",
    },
}
