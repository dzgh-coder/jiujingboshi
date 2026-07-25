# ============================================================================
# 爬虫: wiki_scraper.py — 中文维基百科酒类文章采集器
# ============================================================================
# 【功能】从中文维基百科抓取预定义的 45+ 个酒类相关条目。
#         每个条目存为带 YAML frontmatter 的 .md 文件。
#
# 【数据源】wikipedia-api Python 库 → zh.wikipedia.org API
#
# 【搜索范围】白酒、葡萄酒、啤酒、威士忌、清酒、烈酒、酿造工艺共 7 大类
#
# 【使用】python -m backend.seed_data.scrapers.wiki_scraper
#         输出: wiki_output/*.md
#
# 【引用】独立脚本, 不 import 到服务中
# ============================================================================

import os
import re
from typing import Optional

try:
    import wikipediaapi
except ImportError:
    wikipediaapi = None  # type: ignore


WIKI_SEARCH_TERMS = [
    # 白酒 (12)
    "白酒", "茅台酒", "五粮液", "泸州老窖", "汾酒", "洋河大曲",
    "剑南春", "古井贡酒", "郎酒", "习酒", "水井坊",
    "酱香型白酒", "浓香型白酒", "清香型白酒", "米香型白酒",
    # 葡萄酒 (7)
    "葡萄酒", "赤霞珠", "梅洛", "黑皮诺", "霞多丽", "雷司令",
    "波尔多葡萄酒", "勃艮第葡萄酒", "宁夏葡萄酒",
    # 啤酒 (4)
    "啤酒", "精酿啤酒", "青岛啤酒", "雪花啤酒",
    # 威士忌 (4)
    "威士忌", "苏格兰威士忌", "波本威士忌", "单一麦芽威士忌",
    # 清酒 (2)
    "清酒", "大吟酿",
    # 烈酒+鸡尾酒 (6)
    "白兰地", "伏特加", "金酒", "朗姆酒", "龙舌兰酒", "鸡尾酒",
    # 酿造工艺 (3)
    "酿酒", "制曲", "蒸馏酒",
]

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "wiki_output")


def sanitize_filename(name: str) -> str:
    """清理文件名 — 替换非法字符"""
    return re.sub(r'[\\/*?:"<>|]', "_", name)


def fetch_article(wiki, title: str, lang: str = "zh") -> Optional[str]:
    """从维基百科获取单篇文章的纯文本"""
    if wikipediaapi is None:
        print("[WARN] wikipediaapi not installed. Install with: pip install wikipedia-api")
        return None
    page = wiki.page(title)
    if not page.exists():
        print(f"  [SKIP] '{title}' not found on {lang}.wikipedia.org")
        return None
    return page.text


def save_article(title: str, text: str, lang: str):
    """保存文章为带 YAML frontmatter 的 .md 文件

    【格式】
      ---
      title: 茅台酒
      source: zh.wikipedia.org
      source_type: scraped
      alcohol_type: unknown
      ---
      # 茅台酒
      正文...
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_name = sanitize_filename(title)
    filepath = os.path.join(OUTPUT_DIR, f"{lang}_{safe_name}.md")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"---\n")
        f.write(f"title: {title}\n")
        f.write(f"source: {lang}.wikipedia.org\n")
        f.write(f"source_type: scraped\n")
        f.write(f"alcohol_type: unknown\n")
        f.write(f"---\n\n")
        f.write(f"# {title}\n\n")
        f.write(text)
    print(f"  [OK] Saved {len(text)} chars → {filepath}")


def main():
    """入口: python -m backend.seed_data.scrapers.wiki_scraper"""
    print("=== Wikipedia Alcohol Scraper ===")
    if wikipediaapi is None:
        print("[ERROR] wikipediaapi not installed. Run: pip install wikipedia-api")
        return

    wiki_zh = wikipediaapi.Wikipedia(
        language="zh",
        user_agent="Jiujingboshi-RAG/1.0 (https://github.com/jiujingboshi)",
    )

    saved = 0
    skipped = 0
    for term in WIKI_SEARCH_TERMS:
        print(f"Fetching: {term}")
        text = fetch_article(wiki_zh, term, "zh")
        if text is None:
            skipped += 1
            continue
        save_article(term, text, "zh")
        saved += 1

    print(f"\nDone. Saved: {saved}, Skipped: {skipped}")
    print(f"Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
