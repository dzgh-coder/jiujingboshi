"""
Scraper for Open Brewery DB — fetch brewery data.
Free API, no authentication required.
API docs: https://www.openbrewerydb.org/
"""
import os
import json
import urllib.request
import urllib.error
from typing import Optional

BASE_URL = "https://api.openbrewerydb.org/v1/breweries"

# Countries/regions to scrape
COUNTRIES = ["China", "Japan", "Taiwan", "South Korea", "Singapore"]

# Brewery types to filter
TYPES = ["micro", "regional", "brewpub", "large", "nano", "contract"]

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "brewery_output")
PER_PAGE = 50


def fetch_breweries(country: str, page: int = 1) -> Optional[list[dict]]:
    url = f"{BASE_URL}?by_country={country.replace(' ', '%20')}&per_page={PER_PAGE}&page={page}"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Jiujingboshi-RAG/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"  [HTTP Error] {e.code}")
        return None
    except Exception as e:
        print(f"  [Error] {e}")
        return None


def brewery_to_markdown(brewery: dict) -> str:
    name = brewery.get("name", "Unknown")
    brewery_type = brewery.get("brewery_type", "N/A")
    street = brewery.get("street", "N/A")
    city = brewery.get("city", "N/A")
    state = brewery.get("state", "N/A")
    country = brewery.get("country", "N/A")
    postal = brewery.get("postal_code", "N/A")
    phone = brewery.get("phone", "N/A")
    website = brewery.get("website_url", "N/A")

    return f"""---
source: openbrewerydb.org
source_type: scraped
brewery_name: {name}
brewery_type: {brewery_type}
country: {country}
---

# {name}

| 属性 | 值 |
|---|---|
| 类型 | {brewery_type} |
| 地址 | {street}, {city}, {state} {postal} |
| 国家 | {country} |
| 电话 | {phone} |
| 网站 | {website} |

{name} 是一家位于{country}的{brewery_type}类型啤酒厂，位于{city}。
"""


def main():
    print("=== Open Brewery DB Scraper ===")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    total = 0

    for country in COUNTRIES:
        print(f"\nCountry: {country}")
        page = 1
        while True:
            breweries = fetch_breweries(country, page)
            if breweries is None:
                break
            if not breweries:
                break

            for brewery in breweries:
                name = brewery.get("name", "unknown")
                md = brewery_to_markdown(brewery)
                safe_name = name.replace("/", "_").replace("\\", "_")
                filepath = os.path.join(OUTPUT_DIR, f"{safe_name[:60]}.md")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(md)
                total += 1

            print(f"  Page {page}: {len(breweries)} breweries")
            page += 1

    print(f"\nDone. Total saved: {total} breweries")
    print(f"Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
