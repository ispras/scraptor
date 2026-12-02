"""Generate XPath selectors for the included SWDE pages."""
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from scraptor import ScraptorModelWrapper


def main():
    load_dotenv()
    logging.basicConfig(format="%(levelname)s %(message)s")
    logging.getLogger("scraptor").setLevel(logging.INFO)

    example_dir = Path(__file__).parent / "data" / "example"
    pages = [
        {"uuid": path.stem, "html": path.read_text(encoding="utf-8-sig").partition("\n")[2]}
        for path in sorted(example_dir.glob("*.htm"))
    ]
    schema = {
        "description": "A webpage containing detailed information about an auto",
        "attributes": {
            "model": {"description": "Full name of the vehicle model"},
            "price": {"description": "Displayed price or MSRP"},
            "fuel_economy": {"description": "Fuel efficiency of the auto"},
            "engine": {"description": "Available engine configuration(s)"},
        },
    }
    model = ScraptorModelWrapper(
        model_provider="openai",
        model_name=os.environ["SCRAPTOR_MODEL"],
        base_url_env="OPENAI_BASE_URL",
        api_key_env="OPENAI_API_KEY",
        tokenizer_name_or_path=os.environ["SCRAPTOR_TOKENIZER"],
        max_context_length=int(os.environ["SCRAPTOR_CONTEXT_LENGTH"]),
    )
    result = model.generate_selectors(
        vertical="auto",
        vertical_schema=schema,
        site="aol",
        site_generation_ds=pages,
    )
    print(json.dumps(result.selectors, indent=2))
    if not any(result.selectors.values()):
        raise SystemExit("Scraptor found no selectors for the example pages.")


if __name__ == "__main__":
    main()
