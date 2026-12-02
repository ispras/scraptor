"""
Generated from AutoScraper extended SWDE task prompts.
Task prompt source: https://raw.githubusercontent.com/EZ-hwh/AutoScraper/main/run_swde_et/task_prompt.py
"""


EXT_SWDE_ATTRS_SCHEMA = {
    "movie-allmovie": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "AMG Work ID": {
                "description": "The 'AMG Work ID' of the movie",
                "metric": "hard_matching"
            },
            "Category": {
                "description": "The 'Category' of the movie",
                "metric": "hard_matching"
            },
            "Color Type": {
                "description": "The 'Color Type' of the movie",
                "metric": "hard_matching"
            },
            "Countries": {
                "description": "The 'Countries' of the movie",
                "metric": "hard_matching"
            },
            "Director": {
                "description": "The 'Director' of the movie",
                "metric": "hard_matching"
            },
            "Flags": {
                "description": "The 'Flags' of the movie",
                "metric": "hard_matching"
            },
            "Genres": {
                "description": "The 'Genres' of the movie",
                "metric": "hard_matching"
            },
            "Keywords": {
                "description": "The 'Keywords' of the movie",
                "metric": "hard_matching"
            },
            "MPAA Rating": {
                "description": "The 'MPAA Rating' of the movie",
                "metric": "hard_matching"
            },
            "Moods": {
                "description": "The 'Moods' of the movie",
                "metric": "hard_matching"
            },
            "Other Related Works | Is related to:": {
                "description": "The details about other works related to the movie",
                "metric": "hard_matching"
            },
            "Plot Synopsis": {
                "description": "The 'Plot Synopsis' of the movie",
                "metric": "hard_matching"
            },
            "Produced by": {
                "description": "Information about who produced the movie",
                "metric": "hard_matching"
            },
            "Run Time": {
                "description": "The 'Run Time' of the movie",
                "metric": "hard_matching"
            },
            "Similar Works": {
                "description": "The 'Similar Works' of the movie",
                "metric": "hard_matching"
            },
            "Themes": {
                "description": "The 'Themes' of the movie",
                "metric": "hard_matching"
            },
            "Tones": {
                "description": "The 'Tones' of the movie",
                "metric": "hard_matching"
            },
            "Types": {
                "description": "The 'Types' of the movie",
                "metric": "hard_matching"
            },
            "Year": {
                "description": "The 'Year' of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-amctv": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Category:": {
                "description": "The 'Category' of the movie",
                "metric": "hard_matching"
            },
            "Country:": {
                "description": "The 'Country' of the movie",
                "metric": "hard_matching"
            },
            "Director:": {
                "description": "The 'Director' of the movie",
                "metric": "hard_matching"
            },
            "Filmed In:": {
                "description": "The filming location details of the movie",
                "metric": "hard_matching"
            },
            "Genre/Type:": {
                "description": "The 'Genre/Type' of the movie",
                "metric": "hard_matching"
            },
            "Key Cast:": {
                "description": "The 'Key Cast' of the movie",
                "metric": "hard_matching"
            },
            "Keywords:": {
                "description": "The 'Keywords' of the movie",
                "metric": "hard_matching"
            },
            "Language:": {
                "description": "The 'Language' of the movie",
                "metric": "hard_matching"
            },
            "MPAA Rating:": {
                "description": "The 'MPAA Rating' of the movie",
                "metric": "hard_matching"
            },
            "Produced By:": {
                "description": "Information about who produced the movie",
                "metric": "hard_matching"
            },
            "Run Time:": {
                "description": "The 'Run Time' of the movie",
                "metric": "hard_matching"
            },
            "Themes:": {
                "description": "The 'Themes' of the movie",
                "metric": "hard_matching"
            },
            "Year:": {
                "description": "The 'Year' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-hollywood": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Full Cast & Crew | Art Department | Production Designer": {
                "description": "The details of the movie's full cast and crew, specifically focusing on the art department and the production designer",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Cast": {
                "description": "The list of the full cast from the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Director": {
                "description": "Information about the director of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Distribution Companies": {
                "description": "The information about the distribution Companies of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Film Camera | Cinematographer": {
                "description": "Information about the cinematographer from the film camera team of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Music | Composer (Music Score)": {
                "description": "Information about the composer of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Producers | Producer": {
                "description": "The Producers of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Wardrobe Hair Makeup | Costume Designer": {
                "description": "Information about the costume designer from the wardrobe, hair, and makeup team of the movie",
                "metric": "hard_matching"
            },
            "Full Cast & Crew | Writer | Screenwriter": {
                "description": "The Screenwriter of the movie",
                "metric": "hard_matching"
            },
            "Synopsis": {
                "description": "The 'Synopsis' of the movie",
                "metric": "hard_matching"
            },
            "Theatrical Release": {
                "description": "The 'Theatrical Release' of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-iheartmovies": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Directed by": {
                "description": "The Director of the movie",
                "metric": "hard_matching"
            },
            "Genres": {
                "description": "The 'Genres' of the movie",
                "metric": "hard_matching"
            },
            "Language": {
                "description": "The 'Language' of the movie",
                "metric": "hard_matching"
            },
            "Length": {
                "description": "The 'Length' of the movie",
                "metric": "hard_matching"
            },
            "MPAA Rating": {
                "description": "The 'MPAA Rating' of the movie",
                "metric": "hard_matching"
            },
            "Released": {
                "description": "The 'Released' of the movie",
                "metric": "hard_matching"
            },
            "Written by": {
                "description": "The writter of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-imdb": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Box Office | Budget:": {
                "description": "The Budget of the movie",
                "metric": "hard_matching"
            },
            "Box Office | Gross:": {
                "description": "The Gross of the movie",
                "metric": "hard_matching"
            },
            "Box Office | Opening Weekend:": {
                "description": "The Opening Weekend of the movie",
                "metric": "hard_matching"
            },
            "Company Credits | Production Co:": {
                "description": "The Production Co of the movie",
                "metric": "hard_matching"
            },
            "Critics:": {
                "description": "The 'Critics' of the movie",
                "metric": "hard_matching"
            },
            "Details | Also Known As:": {
                "description": "The alternative titles the movie is known by",
                "metric": "hard_matching"
            },
            "Details | Country:": {
                "description": "The Country of the movie",
                "metric": "hard_matching"
            },
            "Details | Filming Locations:": {
                "description": "The Filming Locations of the movie",
                "metric": "hard_matching"
            },
            "Details | Language:": {
                "description": "The Language of the movie",
                "metric": "hard_matching"
            },
            "Details | Release Date:": {
                "description": "The Release Date of the movie",
                "metric": "hard_matching"
            },
            "Director:": {
                "description": "The Director of the movie",
                "metric": "hard_matching"
            },
            "Full cast and crew | Cast overview, first billed only: | Cast": {
                "description": "The list of the main cast members of the movie, starting with the top-billed actors",
                "metric": "hard_matching"
            },
            "Fun Facts | Connections": {
                "description": "The Connections of the movie",
                "metric": "hard_matching"
            },
            "Fun Facts | Goofs": {
                "description": "The Goofs of the movie",
                "metric": "hard_matching"
            },
            "Fun Facts | Quotes": {
                "description": "The Quotes of the movie",
                "metric": "hard_matching"
            },
            "Fun Facts | Soundtracks": {
                "description": "The Soundtracks of the movie",
                "metric": "hard_matching"
            },
            "Fun Facts | Trivia": {
                "description": "The Trivia of the movie",
                "metric": "hard_matching"
            },
            "Genres:": {
                "description": "The 'Genres' of the movie",
                "metric": "hard_matching"
            },
            "MPAA | Motion Picture Rating": {
                "description": "The Motion Picture Rating of the movie",
                "metric": "hard_matching"
            },
            "Message Boards": {
                "description": "The Message Boards of the movie",
                "metric": "hard_matching"
            },
            "Plot Keywords:": {
                "description": "The Plot Keywords of the movie",
                "metric": "hard_matching"
            },
            "Recommendations": {
                "description": "The Recommendations of the movie",
                "metric": "hard_matching"
            },
            "Related Lists": {
                "description": "The Related Lists of the movie",
                "metric": "hard_matching"
            },
            "Related News": {
                "description": "The Related News of the movie",
                "metric": "hard_matching"
            },
            "Stars:": {
                "description": "The Stars of the movie",
                "metric": "hard_matching"
            },
            "Storyline": {
                "description": "The Storyline of the movie",
                "metric": "hard_matching"
            },
            "Taglines:": {
                "description": "The Taglines of the movie",
                "metric": "hard_matching"
            },
            "Technical Specs | Aspect Ratio:": {
                "description": "The Aspect Ratio of the movie",
                "metric": "hard_matching"
            },
            "Technical Specs | Color": {
                "description": "The Color of the movie",
                "metric": "hard_matching"
            },
            "Technical Specs | MOVIEmeter:": {
                "description": "The MOVIEmeter of the movie",
                "metric": "hard_matching"
            },
            "Technical Specs | Runtime:": {
                "description": "The Runtime of the movie",
                "metric": "hard_matching"
            },
            "Technical Specs | Sound Mix:": {
                "description": "The Sound Mix of the movie",
                "metric": "hard_matching"
            },
            "Users: (": {
                "description": "The Users of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-metacritic": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Critic Reviews | Mixed: | Mixed&&&Critic Reviews": {
                "description": "The Critic Reviews of the movie",
                "metric": "hard_matching"
            },
            "Critic Reviews | Negative: | Negative&&&Critic Reviews": {
                "description": "The Negative Critic Reviews of the movie",
                "metric": "hard_matching"
            },
            "Critic Reviews | Positive: | Positive&&&Critic Reviews": {
                "description": "The Positive Critic Reviews of the movie",
                "metric": "hard_matching"
            },
            "Director:": {
                "description": "The Director of the movie",
                "metric": "hard_matching"
            },
            "Genre(s):": {
                "description": "The Genre(s) of the movie",
                "metric": "hard_matching"
            },
            "Metascore": {
                "description": "The Metascore of the movie",
                "metric": "hard_matching"
            },
            "Rating:": {
                "description": "The Rating of the movie",
                "metric": "hard_matching"
            },
            "Release Date:": {
                "description": "The Release Date of the movie",
                "metric": "hard_matching"
            },
            "Reviewed by:": {
                "description": "The reviewer's information",
                "metric": "hard_matching"
            },
            "Runtime:": {
                "description": "The Runtime of the movie",
                "metric": "hard_matching"
            },
            "Starring:": {
                "description": "The Starring of the movie",
                "metric": "hard_matching"
            },
            "Studio:": {
                "description": "The Studio of the movie",
                "metric": "hard_matching"
            },
            "User Reviews | Mixed: | Mixed&&&User Reviews": {
                "description": "The User Reviews of the movie",
                "metric": "hard_matching"
            },
            "User Reviews | Negative: | Negative&&&User Reviews": {
                "description": "The Negative User Reviews of the movie",
                "metric": "hard_matching"
            },
            "User Reviews | Positive: | Positive&&&User Reviews": {
                "description": "The Positive User Reviews of the movie",
                "metric": "hard_matching"
            },
            "User Score": {
                "description": "The 'User Score' of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-rottentomatoes": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Cast": {
                "description": "The Cast of the movie",
                "metric": "hard_matching"
            },
            "Directed By:": {
                "description": "The Director of the movie",
                "metric": "hard_matching"
            },
            "Distributor:": {
                "description": "The Distributor of the movie",
                "metric": "hard_matching"
            },
            "Genre:": {
                "description": "The Genre of the movie",
                "metric": "hard_matching"
            },
            "In Theaters:": {
                "description": "The movie's theater release date",
                "metric": "hard_matching"
            },
            "Rated:": {
                "description": "The Rated of the movie",
                "metric": "hard_matching"
            },
            "Running Time:": {
                "description": "The Running Time of the movie",
                "metric": "hard_matching"
            },
            "Synopsis:": {
                "description": "The Synopsis of the movie",
                "metric": "hard_matching"
            },
            "Written By:": {
                "description": "The 'Writter of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "movie-yahoo": {
        "description": "A webpage containing detailed information about a movie",
        "attributes": {
            "Cast and Credits | Directed by:": {
                "description": "The Director of the movie",
                "metric": "hard_matching"
            },
            "Cast and Credits | Produced by:": {
                "description": "The Producer of the movie",
                "metric": "hard_matching"
            },
            "Cast and Credits | Starring:": {
                "description": "The Starring of the movie",
                "metric": "hard_matching"
            },
            "Genres:": {
                "description": "The Genres of the movie",
                "metric": "hard_matching"
            },
            "MPAA Rating:": {
                "description": "The MPAA Rating of the movie",
                "metric": "hard_matching"
            },
            "Release Date:": {
                "description": "The Release Date of the movie",
                "metric": "hard_matching"
            },
            "Running Time:": {
                "description": "The Running Time of the movie",
                "metric": "hard_matching"
            },
            "U.S. Box Office:": {
                "description": "The U.S. Box Office of the movie",
                "metric": "hard_matching"
            },
            "Yahoo! Users:": {
                "description": "The Yahoo Users of the movie",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the movie",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-espn": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "Age": {
                "description": "The 'Age' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birth Date": {
                "description": "The 'Birth Date' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birth Place": {
                "description": "The 'Birth Place' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Next Game:": {
                "description": "The 'Next Game' of the nbaplayer",
                "metric": "hard_matching"
            },
            "PPG": {
                "description": "The 'PPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Position": {
                "description": "The 'Position' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Salary": {
                "description": "The 'Salary' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-fanhouse": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "APG": {
                "description": "The 'APG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Age": {
                "description": "The 'Age' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birthplace": {
                "description": "The 'Birthplace' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Born": {
                "description": "The 'Born' of the nbaplayer",
                "metric": "hard_matching"
            },
            "College": {
                "description": "The 'College' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Experience": {
                "description": "The 'Experience' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Name": {
                "description": "The 'Name' of the nbaplayer",
                "metric": "hard_matching"
            },
            "PPG": {
                "description": "The 'PPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Position": {
                "description": "The 'Position' of the nbaplayer",
                "metric": "hard_matching"
            },
            "RPG": {
                "description": "The 'RPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Team": {
                "description": "The 'Team' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-foxsports": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "Age": {
                "description": "The 'Age' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Born": {
                "description": "The 'Born' of the nbaplayer",
                "metric": "hard_matching"
            },
            "College": {
                "description": "The 'College' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Ht": {
                "description": "The 'Ht' of the nbaplayer",
                "metric": "hard_matching"
            },
            "INJURY STATUS": {
                "description": "The 'INJURY STATUS' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Impact": {
                "description": "The 'Impact' of the nbaplayer",
                "metric": "hard_matching"
            },
            "News": {
                "description": "The 'News' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Source": {
                "description": "The 'Source' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Wt": {
                "description": "The 'Wt' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-msnca": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "APG": {
                "description": "The 'APG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birthplace:": {
                "description": "The 'Birthplace' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Born:": {
                "description": "The 'Born' of the nbaplayer",
                "metric": "hard_matching"
            },
            "College:": {
                "description": "The 'College' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Draft:": {
                "description": "The 'Draft' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height:": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "PPG": {
                "description": "The 'PPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Position:": {
                "description": "The 'Position' of the nbaplayer",
                "metric": "hard_matching"
            },
            "RPG": {
                "description": "The 'RPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Team:": {
                "description": "The 'Team' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight:": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-si": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "APG": {
                "description": "The 'APG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Age:": {
                "description": "The 'Age' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Born:": {
                "description": "The 'Born' of the nbaplayer",
                "metric": "hard_matching"
            },
            "College:": {
                "description": "The 'College' of the nbaplayer",
                "metric": "hard_matching"
            },
            "FG%": {
                "description": "The 'FG%' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height:": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "NBA Experience:": {
                "description": "The 'NBA Experience' of the nbaplayer",
                "metric": "hard_matching"
            },
            "PPG": {
                "description": "The 'PPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "RPG": {
                "description": "The 'RPG' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Rookie Year:": {
                "description": "The 'Rookie Year' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight:": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-slam": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "Assists/Game (APG)": {
                "description": "The 'Assists/Game (APG)' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birthdate": {
                "description": "The 'Birthdate' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Birthplace": {
                "description": "The 'Birthplace' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Blocks (BLK)": {
                "description": "The 'Blocks (BLK)' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Games": {
                "description": "The 'Games' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Points/Game (PPG)": {
                "description": "The 'Points/Game (PPG)' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Position": {
                "description": "The 'Position' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Rebounds/Game (RPG)": {
                "description": "The 'Rebounds/Game (RPG)' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Steals": {
                "description": "The 'Steals' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-usatoday": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "Age:": {
                "description": "The 'Age' of the nbaplayer",
                "metric": "hard_matching"
            },
            "DOB:": {
                "description": "The 'DOB' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height:": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight:": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "nbaplayer-yahoo": {
        "description": "A webpage containing detailed information about an NBA player",
        "attributes": {
            "Ast": {
                "description": "The 'Ast' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Born": {
                "description": "The 'Born' of the nbaplayer",
                "metric": "hard_matching"
            },
            "College": {
                "description": "The 'College' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Draft": {
                "description": "The 'Draft' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Height": {
                "description": "The 'Height' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Pts": {
                "description": "The 'Pts' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Reb": {
                "description": "The 'Reb' of the nbaplayer",
                "metric": "hard_matching"
            },
            "Weight": {
                "description": "The 'Weight' of the nbaplayer",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the nbaplayer",
                "metric": "hard_matching"
            }
        }
    },
    "university-collegeprowler": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "Academic Calendar:": {
                "description": "The 'Academic Calendar' of the university",
                "metric": "hard_matching"
            },
            "Admission Difficulty:": {
                "description": "The 'Admission Difficulty' of the university",
                "metric": "hard_matching"
            },
            "Control:": {
                "description": "The 'Control' of the university",
                "metric": "hard_matching"
            },
            "FT Undergraduates:": {
                "description": "The 'FT Undergraduates' of the university",
                "metric": "hard_matching"
            },
            "Location:": {
                "description": "The 'Location' of the university",
                "metric": "hard_matching"
            },
            "Religious Affiliation:": {
                "description": "The 'Religious Affiliation' of the university",
                "metric": "hard_matching"
            },
            "School Contact": {
                "description": "The 'School Contact' of the university",
                "metric": "hard_matching"
            },
            "School Contact | *phone": {
                "description": "The phone of the university",
                "metric": "hard_matching"
            },
            "School Contact | *street address": {
                "description": "The street address of the university",
                "metric": "hard_matching"
            },
            "School Contact | *website": {
                "description": "The website of the university",
                "metric": "hard_matching"
            },
            "Setting:": {
                "description": "The 'Setting' of the university",
                "metric": "hard_matching"
            },
            "Tuition:": {
                "description": "The 'Tuition' of the university",
                "metric": "hard_matching"
            },
            "Undergrad Student Body | Full-Time:": {
                "description": "The Undergrad Student Body about Full-Time of the university",
                "metric": "hard_matching"
            },
            "Undergrad Student Body | Part-Time:": {
                "description": "The Undergrad Student Body about Part-Time of the university",
                "metric": "hard_matching"
            },
            "Undergrad Student Body | Total Female:": {
                "description": "The Undergrad Student Body about Total Female of the university",
                "metric": "hard_matching"
            },
            "Undergrad Student Body | Total Male:": {
                "description": "The Undergrad Student Body about Total Male of the university",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the university",
                "metric": "hard_matching"
            },
            "Cost | Books and Supplies:": {
                "description": "The cost of books and supplies at the university",
                "metric": "hard_matching"
            }
        }
    },
    "university-ecampustours": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "Degree Programs: | Highest degree offered:": {
                "description": "The Highest degree offered of the university",
                "metric": "hard_matching"
            },
            "Degrees Include:": {
                "description": "The all Degrees of the university",
                "metric": "hard_matching"
            },
            "Demographics | Affiliation": {
                "description": "The Affiliation of the university",
                "metric": "hard_matching"
            },
            "Demographics | Calendar System": {
                "description": "The Calendar System of the university",
                "metric": "hard_matching"
            },
            "Demographics | Enrollment*": {
                "description": "The Enrollment of the university",
                "metric": "hard_matching"
            },
            "Demographics | Institution": {
                "description": "The Institution of the university",
                "metric": "hard_matching"
            },
            "Demographics | Private School": {
                "description": "The Private School of the university",
                "metric": "hard_matching"
            },
            "Demographics | Student Body": {
                "description": "The Student Body of the university",
                "metric": "hard_matching"
            },
            "Demographics | Tuition*": {
                "description": "The Tuition of the university",
                "metric": "hard_matching"
            },
            "Demographics | Year Established": {
                "description": "The Year Established of the university",
                "metric": "hard_matching"
            },
            "School Details | *city/state/zip": {
                "description": "The city/state/zip of the university",
                "metric": "hard_matching"
            },
            "School Details | *website": {
                "description": "The website of the university",
                "metric": "hard_matching"
            },
            "School Details | Phone:": {
                "description": "The Phone of the university",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the university",
                "metric": "hard_matching"
            }
        }
    },
    "university-embark": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "Application Information| Early Action Deadline:": {
                "description": "The Early Action Deadline of the university",
                "metric": "hard_matching"
            },
            "Application Information| Early Decision Deadline:": {
                "description": "The Early Decision Deadline of the university",
                "metric": "hard_matching"
            },
            "Application Information| Priority Application Deadline:": {
                "description": "The Priority Application Deadline of the university",
                "metric": "hard_matching"
            },
            "Application Information| Regular Application Deadline:": {
                "description": "The Regular Application Deadline of the university",
                "metric": "hard_matching"
            },
            "Cost and Financial Aid| Average Total Freshmen Need-based Aid:": {
                "description": "The Average Total Freshmen Need-based Aid of the university",
                "metric": "hard_matching"
            },
            "Cost and Financial Aid| Direct Lender:": {
                "description": "The Direct Lender of the university",
                "metric": "hard_matching"
            },
            "Cost and Financial Aid| In-State Tuition:": {
                "description": "The In-State Tuition of the university",
                "metric": "hard_matching"
            },
            "Cost and Financial Aid| Out-of-State Tuition:": {
                "description": "The Out-of-State Tuition of the university",
                "metric": "hard_matching"
            },
            "Cost and Financial Aid| Undergrads Receiving Need-based Financial Aid:": {
                "description": "The Undergrads Receiving Need-based Financial Aid of the university",
                "metric": "hard_matching"
            },
            "Phone:": {
                "description": "The Phone of the university",
                "metric": "hard_matching"
            },
            "Programs| ": {
                "description": "The Programs of the university",
                "metric": "hard_matching"
            },
            "Statistics| Average High School GPA:": {
                "description": "The Average High School GPA of the university",
                "metric": "hard_matching"
            },
            "Statistics| Average Math SAT:": {
                "description": "The Average Math SAT of the university",
                "metric": "hard_matching"
            },
            "Statistics| Average Verbal SAT:": {
                "description": "The Average Verbal SAT of the university",
                "metric": "hard_matching"
            },
            "Statistics| Degree Type:": {
                "description": "The Degree Type of the university",
                "metric": "hard_matching"
            },
            "Statistics| Enrollment:": {
                "description": "The Enrollment of the university",
                "metric": "hard_matching"
            },
            "Statistics| Most Popular Majors:": {
                "description": "The Most Popular Majors of the university",
                "metric": "hard_matching"
            },
            "Statistics| School Type:": {
                "description": "The School Type of the university",
                "metric": "hard_matching"
            },
            "Statistics| Setting:": {
                "description": "The Setting of the university",
                "metric": "hard_matching"
            },
            "Statistics| Student Faculty Ratio:": {
                "description": "The Student Faculty Ratio of the university",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The 'topic_entity_name' of the university",
                "metric": "hard_matching"
            },
            "Fax:": {
                "description": "The Fax of the university",
                "metric": "hard_matching"
            },
            "Statistics| ACT Composite Middle 50%:": {
                "description": "The 'ACT Composite Middle 50%' of the university",
                "metric": "hard_matching"
            }
        }
    },
    "university-matchcollege": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "Calendar System:": {
                "description": "The 'Calendar System' of the university",
                "metric": "hard_matching"
            },
            "Facilities and Programs Offered": {
                "description": "Information about the facilities and programs offered by the university",
                "metric": "hard_matching"
            },
            "General Phone:": {
                "description": "The General Phone of the university",
                "metric": "hard_matching"
            },
            "Highest Degree:": {
                "description": "The Highest Degree of the university",
                "metric": "hard_matching"
            },
            "Local Area:": {
                "description": "The Local Area of the university",
                "metric": "hard_matching"
            },
            "OPEID College Code:": {
                "description": "The OPEID College Code of the university",
                "metric": "hard_matching"
            },
            "Overall Student Enrollment | Total Student Enrollment:": {
                "description": "The Total Student Enrollment of the university",
                "metric": "hard_matching"
            },
            "Source:": {
                "description": "The Source of the university",
                "metric": "hard_matching"
            },
            "Student Attendance | Total Student Attendance | Full-Time: | Total Student Attendance&&&Full-Time:": {
                "description": "Details on the total number of students attending the university full-time",
                "metric": "hard_matching"
            },
            "Student Attendance | Total Student Attendance | Part-Time: | Total Student Attendance&&&Part-Time:": {
                "description": "Details on the total number of students attending the university part-time",
                "metric": "hard_matching"
            },
            "Student Gender | Total Student Gender | Female: | Total Student Gender&&&Female:": {
                "description": "Information on the total number of female students at the university",
                "metric": "hard_matching"
            },
            "Student Gender | Total Student Gender | Male: | Total Student Gender&&&Male:": {
                "description": "Information on the total number of male students at the university",
                "metric": "hard_matching"
            },
            "Type:": {
                "description": "The Type of the university",
                "metric": "hard_matching"
            },
            "Website": {
                "description": "The Website of the university",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The topic_entity_name of the university",
                "metric": "hard_matching"
            }
        }
    },
    "university-usnews": {
        "description": "A webpage containing detailed information about a university",
        "attributes": {
            "Admissions E-mail:": {
                "description": "The Admissions E-mail of the university",
                "metric": "hard_matching"
            },
            "College Category": {
                "description": "The College Category of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | 2009 Endowment:": {
                "description": "The 2009 Endowment of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Academic calendar:": {
                "description": "The  Academic calendar of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Fall Admissions | Application deadline": {
                "description": "The Application deadline of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Fall Admissions | Application fee": {
                "description": "The Application fee of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Fall Admissions | Fall 2009 acceptance rate": {
                "description": "The Fall 2009 acceptance rate of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Fall Admissions | Selectivity": {
                "description": "The Selectivity of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Institutional Control:": {
                "description": "The Institutional Control of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Mission (as provided by the school)": {
                "description": "The Mission of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Religious affiliation:": {
                "description": "The Religious affiliation of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Setting:": {
                "description": "The Setting of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Total undergraduate enrollment": {
                "description": "The Total undergraduate enrollment of the university",
                "metric": "hard_matching"
            },
            "Overview | General Information | Year founded:": {
                "description": "The Year founded of the university",
                "metric": "hard_matching"
            },
            "Rank": {
                "description": "The Rank of the university",
                "metric": "hard_matching"
            },
            "Score": {
                "description": "The Score of the university",
                "metric": "hard_matching"
            },
            "Tier": {
                "description": "The Tier of the university",
                "metric": "hard_matching"
            },
            "Web site:": {
                "description": "The Web site of the university",
                "metric": "hard_matching"
            },
            "topic_entity_name": {
                "description": "The topic_entity_name of the university",
                "metric": "hard_matching"
            }
        }
    }
}
