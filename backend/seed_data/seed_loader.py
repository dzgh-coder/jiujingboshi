# ============================================================================
# 模块: seed_data/seed_loader.py — 预置种子数据加载器
# ============================================================================
# 【功能】读取 seed_data/ 目录下所有 .md 文件，解析 YAML frontmatter，
#         调用 ingest pipeline 逐篇入库到 ES。
#
# 【YAML Frontmatter 格式】
#   ---
#   title: 白酒基础知识
#   author: 酒经博士
#   alcohol_type: baijiu
#   category: baijiu-basics
#   keywords: [白酒, 香型, 中国酒]
#   year: 2024
#   ---
#   # 正文 Markdown 内容...
#
# 【引用】独立脚本: python -m backend.seed_data.seed_loader
#         在启动服务前执行以预加载种子知识
# ============================================================================

from __future__ import annotations

import asyncio
import glob
import logging
import os
import re
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

# 正则: 匹配 YAML frontmatter (两个 --- 之间的内容)
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 YAML frontmatter → (metadata_dict, body_text)

    【原理】Markdown 文件开头的 YAML 块 (frontmatter):
      ---           ← 开始标记
      title: xxx    ← YAML 格式
      ---           ← 结束标记
      # 正文        ← body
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

    body = text[match.end():]
    return metadata, body


async def load_one_seed(md_file: str) -> dict:
    """读取单个 .md 种子文件，运行 ingest pipeline 入库"""
    from backend.pipelines.ingest.pipeline import run_ingest_pipeline

    filepath = Path(md_file)
    logger.info("Processing seed file: %s", filepath.name)

    raw_text = filepath.read_text(encoding="utf-8")
    metadata, _body = parse_frontmatter(raw_text)

    # 合并 YAML frontmatter 元数据到 pipeline 格式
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
    logger.info("Seed %s -> doc_id=%s chunks=%d status=%s",
                filepath.name, result.get("document_id", ""),
                result.get("chunk_count", 0), result.get("status", "unknown"))
    return result


async def load_all_seeds() -> list[dict]:
    """扫描 seed_data/ 目录，加载所有 .md 文件"""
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
    """入口: python -m backend.seed_data.seed_loader

    【用法】
      conda run -n dev python -m backend.seed_data.seed_loader
    """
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
