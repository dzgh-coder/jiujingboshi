"""Read all .md files from seed_data/ directory, parse frontmatter metadata,
and call the ingest pipeline to index into ES. All seed data uses source_type='prebuilt'.

Usage::

    conda run -n dev python -m backend.seed_data.seed_loader
"""

from __future__ import annotations

import asyncio
import glob
import logging
import os
import re
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

# Regex to extract YAML frontmatter between "---" markers
FRONTMATTER_RE = re.compile(
    r"^---\s*\n(.*?)\n---\s*\n",
    re.DOTALL,
)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse YAML frontmatter and return (metadata, body_without_frontmatter).

    If no valid frontmatter is found, returns an empty dict and the original text.
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    raw_yaml = match.group(1)
    try:
        metadata = yaml.safe_load(raw_yaml) or {}
    except yaml.YAMLError as exc:
        logger.warning("Failed to parse frontmatter: %s", exc)
        metadata = {}

    body = text[match.end() :]
    return metadata, body


async def load_one_seed(md_file: str) -> dict:
    """Read a single .md seed file and run it through the ingest pipeline.

    Returns the result dict from ``run_ingest_pipeline``.
    """
    from backend.pipelines.ingest.pipeline import run_ingest_pipeline

    filepath = Path(md_file)
    logger.info("Processing seed file: %s", filepath.name)

    raw_text = filepath.read_text(encoding="utf-8")
    metadata, _body = parse_frontmatter(raw_text)

    # Merge file-level metadata with sensible defaults
    pipeline_metadata = {
        "title": metadata.get("title", filepath.stem),
        "author": metadata.get("author", "酒经博士"),
        "alcohol_type": metadata.get("alcohol_type", ""),
        "category": metadata.get("category", ""),
        "keywords": metadata.get("keywords", []),
        "source_url": metadata.get("source_url", ""),
        "year": metadata.get("year", 2024),
        "status": "published",
    }

    result = await run_ingest_pipeline(
        source_path=str(filepath),
        source_type="prebuilt",
        metadata=pipeline_metadata,
    )
    logger.info(
        "Seed %s -> doc_id=%s  chunks=%d  status=%s",
        filepath.name,
        result.get("document_id", ""),
        result.get("chunk_count", 0),
        result.get("status", "unknown"),
    )
    return result


async def load_all_seeds() -> list[dict]:
    """Discover and load every .md file in the ``seed_data/`` directory."""
    seed_dir = os.path.dirname(__file__)
    pattern = os.path.join(seed_dir, "*.md")
    md_files = sorted(glob.glob(pattern))

    if not md_files:
        logger.warning("No .md files found in %s", seed_dir)
        return []

    logger.info("Found %d seed files to process", len(md_files))
    results: list[dict] = []
    for md_file in md_files:
        result = await load_one_seed(md_file)
        results.append(result)
    return results


def main() -> None:
    """Entry point for ``python -m backend.seed_data.seed_loader``."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    results = asyncio.run(load_all_seeds())

    success_count = sum(1 for r in results if r.get("status") == "ok")
    total = len(results)
    print(f"\n{'='*60}")
    print(f"Seed loading complete: {success_count}/{total} documents indexed successfully.")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
