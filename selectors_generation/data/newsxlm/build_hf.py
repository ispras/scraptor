import argparse
from pathlib import Path

from datasets import load_dataset


def main():
    parser = argparse.ArgumentParser(description="Download the NewsXLM HTML dataset.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--revision", default="main", help="Hugging Face tag or commit SHA.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")

    dataset = load_dataset("ispras-crawlers/newsxlm", revision=args.revision, split="train")
    dataset.save_to_disk(args.output)
    print(f"Saved {len(dataset):,} pages to {args.output}")


if __name__ == "__main__":
    main()
