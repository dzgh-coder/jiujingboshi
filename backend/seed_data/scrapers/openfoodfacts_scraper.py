# ============================================================================
# 爬虫: openfoodfacts_scraper.py — OpenFoodFacts 酒类产品数据采集器
# ============================================================================
# 【功能】从 OpenFoodFacts 全球食品数据库抓取酒类产品数据。
#         覆盖 15 个酒精饮料分类: 葡萄酒/啤酒/威士忌/伏特加/朗姆酒等。
#
# 【数据源】https://world.openfoodfacts.org/api
#         免费、无需认证的食品安全公开数据库。
#
# 【限速】REQUEST_DELAY=1.0s — 尊重 API 服务器负载。
#         MAX_PAGES_PER_CATEGORY=3 — 每个分类最多 3 页 (60 个产品)。
#
# 【使用】python -m backend.seed_data.scrapers.openfoodfacts_scraper
#         输出: openfoodfacts_output/*.md
# ============================================================================

import os
import json
import time
import urllib.request
import urllib.error
from typing import Optional

BASE_URL = "https://world.openfoodfacts.org"

CATEGORIES = [
    "wines", "red-wines", "white-wines", "rose-wines", "sparkling-wines",
    "beers", "craft-beers",
    "whiskies", "vodka", "rums", "gins", "brandies", "tequila", "liqueurs",
    "sake",
]

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "openfoodfacts_output")
PAGE_SIZE = 20
MAX_PAGES_PER_CATEGORY = 3
REQUEST_DELAY = 1.0  # 尊重 API — 请求间隔 1 秒


def fetch_products(category: str, page: int = 1) -> Optional[list[dict]]:
    """按分类和页码从 OpenFoodFacts API 获取产品列表"""
    url = (
        f"{BASE_URL}/category/{category}.json"
        f"?page_size={PAGE_SIZE}&page={page}&json=1"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Jiujingboshi-RAG/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("products", [])
    except urllib.error.HTTPError as e:
        print(f"  [HTTP Error] {e.code} for {url}")
        return None
    except Exception as e:
        print(f"  [Error] {e}")
        return None


def product_to_markdown(product: dict) -> str:
    """将产品 JSON 转为 Markdown 表格格式

    【格式】
      ---
      source: openfoodfacts.org
      product_name: {name}
      ---
      # {name}
      | 属性 | 值 |
      | 品牌 | xxx |
      ...
    """
    name = product.get("product_name", "Unknown")
    brands = product.get("brands", "N/A")
    categories = product.get("categories_tags", [])
    origins = product.get("origins", "N/A")
    alcohol_pct = product.get("alcohol_100", "N/A")
    quantity = product.get("quantity", "N/A")
    labels = product.get("labels", "N/A")
    packaging = product.get("packaging", "N/A")

    cats_clean = [c.replace("en:", "").replace("-", " ").title() for c in categories[:5]]

    lines = [
        f"---",
        f"source: openfoodfacts.org",
        f"source_type: scraped",
        f"product_name: {name}",
        f"---", f"", f"# {name}", f"",
        f"| 属性 | 值 |", f"|---|---|",
        f"| 品牌 | {brands} |",
        f"| 分类 | {', '.join(cats_clean)} |",
        f"| 产地 | {origins} |",
        f"| 酒精度 | {alcohol_pct}% |",
        f"| 规格 | {quantity} |",
        f"| 标签认证 | {labels} |",
        f"| 包装 | {packaging} |",
    ]
    return "\n".join(lines)


def main():
    """入口: python -m backend.seed_data.scrapers.openfoodfacts_scraper"""
    print("=== OpenFoodFacts Alcohol Scraper ===")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    total_saved = 0

    for category in CATEGORIES:
        print(f"\nCategory: {category}")
        for page in range(1, MAX_PAGES_PER_CATEGORY + 1):
            products = fetch_products(category, page)
            if products is None:
                break
            if not products:
                print(f"  [Done] No more products in {category}")
                break

            for product in products:
                name = product.get("product_name", "")
                if not name:
                    continue
                md = product_to_markdown(product)
                safe_name = category.replace("/", "_")
                filepath = os.path.join(OUTPUT_DIR, f"{safe_name}_{total_saved:04d}.md")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(md)
                total_saved += 1

            print(f"  Page {page}: saved batch ({total_saved} total so far)")
            time.sleep(REQUEST_DELAY)

    print(f"\nDone. Total saved: {total_saved} products")
    print(f"Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
