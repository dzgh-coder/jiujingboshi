"""
Scraper for OpenFoodFacts API — fetch wine/beer/spirits product data.
Free API, no authentication required.
API docs: https://world.openfoodfacts.org/api
"""
import os
import json
import time
import urllib.request
import urllib.error
from typing import Optional

# API base URL
BASE_URL = "https://world.openfoodfacts.org"

# Product categories to search (alcoholic beverages)
CATEGORIES = [
    "wines",
    "red-wines",
    "white-wines",
    "rose-wines",
    "sparkling-wines",
    "beers",
    "craft-beers",
    "whiskies",
    "vodka",
    "rums",
    "gins",
    "brandies",
    "tequila",
    "liqueurs",
    "sake",
]

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "openfoodfacts_output")
PAGE_SIZE = 20
MAX_PAGES_PER_CATEGORY = 3
REQUEST_DELAY = 1.0  # Be respectful to the API


def fetch_products(category: str, page: int = 1) -> Optional[list[dict]]:
    url = (
        f"{BASE_URL}/category/{category}.json"
        f"?page_size={PAGE_SIZE}&page={page}&json=1"
    )
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Jiujingboshi-RAG/1.0"}
        )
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
    """Convert a product entry to markdown format."""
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
        f"---",
        f"",
        f"# {name}",
        f"",
        f"| 属性 | 值 |",
        f"|---|---|",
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
                filepath = os.path.join(
                    OUTPUT_DIR, f"{safe_name}_{total_saved:04d}.md"
                )
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(md)
                total_saved += 1

            print(f"  Page {page}: saved batch ({total_saved} total so far)")
            time.sleep(REQUEST_DELAY)

    print(f"\nDone. Total saved: {total_saved} products")
    print(f"Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
