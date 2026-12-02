NEWSXLM_ATTRS_SCHEMA = {
    "news": {
        "description": "News article webpage",
        "attributes": {
            "title": {
                "description": "Title of the news article",
                "metric": "string_shingle_matching",
            },
            "publication_date": {
                "description": "Publication date of the news article, including time if available",
                "metric": "date_matching",
            },
            "text": {
                "description": "Main text of the news article, excluding ads and other extraneous elements embedded within the article container",
                "metric": "string_shingle_matching",
            },
            "author": {
                "description": "Author names in dedicated byline/author section. Exclude: agencies, sources, and names mentioned within article body text.",
                "metric": "hard_matching",
            },
            "tag": {
                "description": "Explicit publisher-provided editorial tags in dedicated tag block around the article. Exclude: keywords metadata, article categories/sections, site taxonomy/navigation labels.",
                "metric": "hard_matching",
            },
        },
    },
}
