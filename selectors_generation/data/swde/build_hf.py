import argparse
import re
from html import unescape
from pathlib import Path

from datasets import Dataset
from lxml import html as lxml_html


def extract_site(site_dir_name: str):
    return re.match(r'(\w+)-(\w+)\(\d+\)', site_dir_name).group(2)

def load_page(path: Path):
    with path.open(encoding="utf-8-sig") as page_file:
        url = lxml_html.fromstring(page_file.readline()).xpath('//base/@href')[0]
        html = page_file.read().strip()

        if html.startswith('<?xml'):
            html = html.split('?>', 1)[1].strip()

        if "studentaid" in url:
            html = re.sub(r'(<html[^>]*>\s*)</html>', r'\1', html)

        if "autoweb" in url:
            html = re.sub(r'^<!--\s*CWEB\d+\s*-->\s*', '', html)

        if "pickarestaurant" in url:
            html = re.sub(r'<tr">', '', html)

        return url, html

def collect_vertical_gt(vertical_gt_dir: Path):
    gt = {}  # site -> attribute -> page id -> values

    # We iterate over sites and attrs together (site-attr-...txt)
    for site_attr_gt_path in sorted(vertical_gt_dir.glob("*.txt")):
        with site_attr_gt_path.open(encoding="utf-8-sig") as gt_file:
            _, site, attr = gt_file.readline().lstrip('\ufeff').split()
            _ = gt_file.readline()  # skip stats
            attr_values = gt.setdefault(site, {}).setdefault(attr, {})
            for line in gt_file:
                page_id, count, *values = unescape(line).rstrip().split('\t')
                if int(count) > 0:
                    attr_values[page_id] = values
    return gt

def yield_pages(html_dir: Path, groundtruth_dir: Path):

    all_gt = {p.name: collect_vertical_gt(p) for p in sorted(groundtruth_dir.iterdir()) if p.is_dir()}
    for vertical in all_gt:
        vertical_dir = html_dir / vertical


        for site_dir in sorted(p for p in vertical_dir.iterdir() if p.is_dir()):
            site = extract_site(site_dir.name)
            site_gt = all_gt[vertical][site]  # vertical -> site -> attr -> page id -> [values]

            for page_path in sorted(site_dir.glob("*.htm*")):
                url, html = load_page(page_path)

                page_id = page_path.stem
                page_ds_uuid = f"{vertical}-{site}-{page_id}"

                annotations = [
                    {"labels": [attr], "text": value}
                    for attr, page_id_to_values in site_gt.items()
                    if page_id in page_id_to_values
                    for value in page_id_to_values[page_id]
                ]

                yield {
                    "uuid": page_ds_uuid,
                    "vertical": vertical,
                    "site": site,
                    "url": url,
                    "html": html,
                    "annotations": annotations,
                }

def main():
    parser = argparse.ArgumentParser(description="Build SWDE from the original HTML and annotations.")
    parser.add_argument("--html-dir", type=Path, required=True)
    parser.add_argument("--groundtruth-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    dataset = Dataset.from_generator(
        yield_pages, gen_kwargs={"html_dir": args.html_dir, "groundtruth_dir": args.groundtruth_dir}
    )
    dataset.save_to_disk(args.output)
    print(f"Saved {len(dataset):,} pages to {args.output}")


if __name__ == "__main__":
    main()
