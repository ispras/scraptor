import argparse
import json
import re
from pathlib import Path

from datasets import load_from_disk

from selectors_generation.data.extended_swde.schema import EXT_SWDE_ATTRS_SCHEMA


def is_extended_site(vertical: str, site: str) -> bool:
    return f"{vertical}-{site}" in EXT_SWDE_ATTRS_SCHEMA


def site_key_from_json_path(path: Path) -> str:
    return re.sub(r"\(\d+\)$", "", path.stem)


def build(swde_dir: Path, annotations_dir: Path):
    annotations_by_uuid = {}

    for json_path in sorted(annotations_dir.glob("*/*.json")):
        site_key = site_key_from_json_path(json_path)
        if site_key not in EXT_SWDE_ATTRS_SCHEMA:
            continue

        allowed_attrs = set(EXT_SWDE_ATTRS_SCHEMA[site_key]["attributes"])
        pages = json.loads(json_path.read_text(encoding="utf-8"))

        for page_name, attrs in pages.items():
            page_id = Path(page_name).stem
            uuid = f"{site_key}-{page_id}"
            annotations = []

            for attr, values in attrs.items():
                if attr not in allowed_attrs:
                    continue
                if not isinstance(values, list):
                    values = [values]
                annotations.extend({"labels": [attr], "text": value} for value in values)

            annotations_by_uuid[uuid] = annotations

    if not annotations_by_uuid:
        raise ValueError(f"No matching annotation files in {annotations_dir}")
    swde = load_from_disk(swde_dir).filter(is_extended_site, input_columns=["vertical", "site"])
    def patch_swde_row(row):
        row["vertical_general"] = row["vertical"]
        row["vertical"] = f"{row['vertical']}-{row['site']}"  # because each vertical-site has its own set of attrs in Extended SWDE
        row["annotations"] = annotations_by_uuid.get(row["uuid"], [])
        return row


    return swde.map(patch_swde_row)


def main():
    parser = argparse.ArgumentParser(description="Build Extended SWDE from local SWDE and expanded annotations.")
    parser.add_argument("--swde-hf-dir", type=Path, required=True, help="Directory containing the built Hugging Face SWDE dataset.")
    parser.add_argument("--annotations-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    dataset = build(args.swde_hf_dir, args.annotations_dir)
    dataset.save_to_disk(args.output)
    print(f"Saved {len(dataset):,} pages to {args.output}")


if __name__ == "__main__":
    main()
