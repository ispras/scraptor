"""
Adapted from:
    https://huggingface.co/datasets/abdo-Mansour/SWDE
    https://github.com/EZ-hwh/AutoScraper/blob/main/run_swde/task_prompt.py
"""


SWDE_ATTRS_SCHEMA = {
    "auto": {
        "description": "A webpage containing detailed information about an auto",
        "attributes": {
            "model": {
                "description": "Full name of the vehicle model",
                "metric": "hard_matching",
            },
            "price": {
                "description": "Displayed price or MSRP",
                "metric": "hard_matching",
            },
            "fuel_economy": {
                "description": "Fuel efficiency of the auto",
                "metric": "hard_matching",
            },
            "engine": {"description": "Available engine configuration(s)", "metric": "hard_matching"},
        },
    },
    "book": {
        "description": "A webpage containing detailed information about a book",
        "attributes": {
            "title": {"description": "Title of the book (without additional info)", "metric": "hard_matching"},
            "author": {
                "description": "Name(s) of author(s) of the book (without translators, photographers and other persons)",
                "metric": "hard_matching",
            },
            "publisher": {
                "description": "The publisher of the book",
                "metric": "hard_matching",
            },
            "isbn_13": {
                "description": "The 13-digit ISBN number",
                "metric": "hard_matching",
            },
            "publication_date": {
                "description": "The publication date of the book",
                "metric": "hard_matching",
            },
        }
    },
    "camera": {
        "description": "A webpage containing detailed information about a camera",
        "attributes": {
            "manufacturer": {
                "description": "The manufacturer of the camera",
                "metric": "hard_matching",
            },
            "model": {
                "description": "Full product name of the camera",
                "metric": "hard_matching",
            },
            "price": {
                "description": "The sale price of the camera",
                "metric": "hard_matching",
            },
        }
    },
    "job": {
        "description": "A webpage containing detailed information about a job",
        "attributes": {
            "title": {"description": "Role or position title", "metric": "hard_matching"},
            "company": {
                "description": "Name of the hiring company",
                "metric": "hard_matching",
            },
            "location": {"description": "Location of the job", "metric": "hard_matching"},
            "date_posted": {
                "description": "Date the job was posted",
                "metric": "hard_matching",
            },
        }
    },
    "movie": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "title": {"description": "The title of the movie", "metric": "hard_matching"},
            "genre": {
                "description": "The genre(s) of the movie",
                "metric": "hard_matching",
            },
            "director": {
                "description": "Name(s) of the director(s)",
                "metric": "hard_matching",
            },
            "mpaa_rating": {
                "description": "MPAA rating (e.g., PG-13, R)",
                "metric": "hard_matching",
            },
        }
    },
    "nbaplayer": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "name": {"description": "Player's full name", "metric": "hard_matching"},
            "height": {"description": "Player's Height", "metric": "hard_matching"},
            "weight": {"description": "Player's Weight", "metric": "hard_matching"},
            "team": {
                "description": "Name of the player's current team",
                "metric": "hard_matching",
            },
        }
    },
    "restaurant": {
        "description": "A webpage containing detailed information about a restaurant",
        "attributes": {
            "name": {"description": "The restaurant's name", "metric": "hard_matching"},
            "address": {
                "description": "The restaurant's physical address (address part per entry)",
                "metric": "hard_matching",
            },
            "cuisine": {
                "description": "The cuisine(s) that the restaurant offers",
                "metric": "hard_matching",
            },
            "phone": {
                "description": "The restaurant's contact phone number(s)",
                "metric": "hard_matching",
            },
        }
    },
    "university": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "name": {
                "description": "Official name of the university",
                "metric": "hard_matching",
            },
            "type": {
                "description": "Type of the university (e.g., Public, Private, Research)",
                "metric": "hard_matching",
            },
            "phone": {
                "description": "The university's contact phone number(s)",
                "metric": "hard_matching",
            },
            "website": {
                "description": "Main website of the university",
                "metric": "hard_matching",
            },
        }
    },
}
