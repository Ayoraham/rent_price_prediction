"""
Python Script to scrape rental property listings from nigeriapropertycentre.com for Lagos.

Each listing is an <article>
containing:

  - price:        <span class="...tabular-nums...">₦6,500,000</span>
  - category:      <p class="...text-primary">Mini flat (room and parlour) for rent</p>
  - title:        <h3>24HR Light 1 Bedroom Residential</h3>
  - description:  <p class="...text-foreground-muted">...</p>
  - location:     <span> next to an <svg><use href="#i-map-pin"> icon
  - beds/baths/toilets/parking: each a <span> with an icon (#i-bed, #i-bath,
    #i-toilet, #i-car) immediately followed by a number
  - listing URL:  trailing <a href="/for-rent/{type}/{subtype}/{state}/
                  {area}/{sub_area}/{id}-{slug}"> overlay link

"""

import requests
from bs4 import BeautifulSoup
import re
import csv
import time
import random

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}

BASE_URL = "https://nigeriapropertycentre.com/for-rent/lagos"

# icon name -> field name
ICON_FIELD_MAP = {
    "i-bed": "bedrooms",
    "i-bath": "bathrooms",
    "i-toilet": "toilets",
    "i-car": "parking",
}


def fetch_page(page: int) -> str:
    if page == 1:
        url = BASE_URL
    else:
        url = f"{BASE_URL}?page={page}"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.text


def parse_price(price_text: str):
    """ Example: '₦6,500,000' -> 6500000. Returns None if unparseable."""
    digits = re.sub(r"[^\d]", "", price_text)
    return int(digits) if digits else None


def parse_listing_url(href: str):

    parts = href.strip("/").split("/")
    result = {
        "property_type": None,
        "property_subtype": None,
        "state": None,
        "area": None,
        "sub_area": None,
        "listing_id": None,
    }
    if len(parts) < 4 or parts[0] != "for-rent":
        return result

    id_match = re.match(r"^(\d+)-", parts[-1])
    if id_match:
        result["listing_id"] = id_match.group(1)

    result["property_type"] = parts[1]

    state_idx = None
    for i, p in enumerate(parts):
        if p == "lagos":
            state_idx = i
            break

    if state_idx is None:
        return result  

    result["state"] = parts[state_idx]

    
    if state_idx - 1 == 2:
        result["property_subtype"] = parts[2]

    
    middle = parts[state_idx + 1: -1]
    if len(middle) >= 1:
        result["area"] = middle[0]
    if len(middle) >= 2:
        result["sub_area"] = middle[1]

    return result


def extract_card_fields(card) -> dict:
    

    price_span = card.find("span", class_=re.compile(r"tabular-nums"))
    price = parse_price(price_span.get_text(strip=True)) if price_span else None

    category_p = card.find("p", class_=re.compile(r"text-primary"))
    category = category_p.get_text(strip=True) if category_p else None

    # Title
    title_tag = card.find("h3")
    title = title_tag.get_text(strip=True) if title_tag else None

    # Description
    desc_p = card.find("p", class_=re.compile(r"text-foreground-muted"))
    description = desc_p.get_text(strip=True) if desc_p else None

    # Location
    location = None
    pin_use = card.find("use", href="#i-map-pin")
    if pin_use:
        pin_span = pin_use.find_parent("span")
        if pin_span:
            location = pin_span.get_text(strip=True)

    # Beds / baths / toilets / parking
    fields = {"bedrooms": None, "bathrooms": None, "toilets": None, "parking": None}
    for icon_id, field_name in ICON_FIELD_MAP.items():
        icon_use = card.find("use", href=f"#{icon_id}")
        if icon_use:
            icon_span = icon_use.find_parent("span")
            if icon_span:
                num_match = re.search(r"\d+", icon_span.get_text(strip=True))
                if num_match:
                    fields[field_name] = int(num_match.group())

    # Listing URL 
    url_info = {
        "property_type": None, "property_subtype": None, "state": None,
        "area": None, "sub_area": None, "listing_id": None,
    }
    listing_href = None
    for a in card.find_all("a", href=re.compile(r"^/for-rent/")):
        
        listing_href = a.get("href")
        url_info = parse_listing_url(listing_href)
        break

    return {
        "listing_id": url_info["listing_id"],
        "title": title,
        "url": f"https://nigeriapropertycentre.com{listing_href}" if listing_href else None,
        "price": price,
        "price_period": "yr" if price_span and "/yr" in price_span.find_parent().get_text() else None,
        "listingType": "RENT",
        "category": category,
        "property_type": url_info["property_type"],
        "property_subtype": url_info["property_subtype"],
        "bedrooms": fields["bedrooms"],
        "bathrooms": fields["bathrooms"],
        "toilets": fields["toilets"],
        "parking": fields["parking"],
        "location_raw": location,
        "state": url_info["state"],
        "area": url_info["area"],
        "sub_area": url_info["sub_area"],
        "description": description,
    }


def extract_listings_from_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.find_all("article")

    listings = []
    seen_ids = set()
    for card in cards:
        data = extract_card_fields(card)
        if not data["listing_id"]:
            continue  
        if data["listing_id"] in seen_ids:
            continue
        seen_ids.add(data["listing_id"])
        listings.append(data)

    return listings


def save_csv(rows: list[dict], path: str, append: bool = False):
    if not rows:
        return
    mode = "a" if append else "w"
    write_header = not append
    with open(path, mode, newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def scrape_pages(start_page: int, end_page: int, out_path: str, delay_range=(1.5, 3.5)):
    total = 0
    consecutive_empty = 0
    for page in range(start_page, end_page + 1):
        try:
            html = fetch_page(page)
        except requests.RequestException as e:
            print(f"Page {page}: request failed ({e}), retrying once...")
            time.sleep(5)
            try:
                html = fetch_page(page)
            except requests.RequestException as e2:
                print(f"Page {page}: retry also failed ({e2}), skipping")
                continue

        listings = extract_listings_from_page(html)
        print(f"Page {page}: extracted {len(listings)} listings  (running total: {total + len(listings)})")

        if listings:
            save_csv(listings, out_path, append=(total > 0))
            total += len(listings)
            consecutive_empty = 0
        else:
            consecutive_empty += 1
            if consecutive_empty >= 3:
                print(f"3 consecutive empty pages at page {page}, stopping -- likely past the last real page.")
                break

        time.sleep(random.uniform(*delay_range))

    print(f"\nDone. {total} total listings saved to {out_path}")


def debug_page(page: int):
    
    html = fetch_page(page)
    with open(f"debug_page_{page}.html", "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Saved raw HTML to debug_page_{page}.html ({len(html)} chars)")

    soup = BeautifulSoup(html, "html.parser")
    all_articles = soup.find_all("article")
    print(f"Total <article> tags found: {len(all_articles)}")

    with_price = 0
    with_forrent_link = 0
    with_listing_id = 0
    dropped_examples = []

    for i, card in enumerate(all_articles):
        price_span = card.find("span", class_=re.compile(r"tabular-nums"))
        if price_span:
            with_price += 1

        forrent_links = card.find_all("a", href=re.compile(r"^/for-rent/"))
        if forrent_links:
            with_forrent_link += 1

        data = extract_card_fields(card)
        if data["listing_id"]:
            with_listing_id += 1
        else:
            snippet = card.get_text(strip=True)[:100]
            dropped_examples.append((i, snippet))

    print(f"Articles with a price span: {with_price}")
    print(f"Articles with a /for-rent/ link: {with_forrent_link}")
    print(f"Articles that passed extraction (got listing_id): {with_listing_id}")
    print(f"\nDropped articles (first 5), to see what they actually are:")
    for i, snippet in dropped_examples[:5]:
        print(f"  [{i}] {snippet}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "debug":
        debug_page(1)
    elif len(sys.argv) > 1 and sys.argv[1] == "debugurls":
        debug_urls(1)
    else:
        scrape_pages(start_page=1, end_page=520, out_path="npc_rent_lagos_full.csv")


def debug_urls(page: int):
    """Print raw /for-rent/ hrefs for ALL articles, so we can see the
    real path structure of both matched and dropped listings."""
    html = fetch_page(page)
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.find_all("article")
    for i, card in enumerate(cards):
        links = card.find_all("a", href=re.compile(r"^/for-rent/"))
        hrefs = set(a.get("href") for a in links)
        data = extract_card_fields(card)
        status = "OK" if data["listing_id"] else "DROPPED"
        print(f"[{i}] {status}")
        for h in hrefs:
            parts = h.strip("/").split("/")
            print(f"     ({len(parts)} parts) {h}")