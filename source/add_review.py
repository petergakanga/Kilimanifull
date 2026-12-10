#!/usr/bin/env python3
"""Add a REAL customer review to reviews.json (stdlib only).

Examples (run from anywhere):
    python3 source/add_review.py --list                       # show products and their SKUs
    python3 source/add_review.py --product "solobar 50" --author "Brian" --rating 5 \
        --text "Delivered in 20 minutes, flavour was great." --source WhatsApp
    python3 source/add_review.py                              # no arguments: it asks you step by step

Then rebuild the site:  python3 source/generate_index.py

Only add reviews that real customers actually gave you (a WhatsApp message, a Google review, etc.).
Invented reviews are against Google's rules and can get the whole site's rich results removed.
"""
import argparse, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCTS_FILE = os.path.join(HERE, "products.json")
REVIEWS_FILE = os.path.join(HERE, "reviews.json")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def find_product(products, query):
    q = query.strip().lower()
    exact = [p for p in products if p["SKU"].lower() == q]
    if exact:
        return exact[0]
    words = q.split()
    hits = [p for p in products if all(w in p["Product Name"].lower() for w in words)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"No product matches '{query}'. Run with --list to see names and SKUs.")
    print(f"'{query}' matches {len(hits)} products. Use the SKU or a more specific name:", file=sys.stderr)
    for p in hits:
        print(f"  {p['SKU']}  {p['Product Name']}", file=sys.stderr)
    sys.exit(2)


def ask(label, default=None):
    if not sys.stdin.isatty():
        sys.exit(f"Missing {label}. Pass it as an argument.")
    value = input(f"{label}" + (f" [{default}]" if default else "") + ": ").strip()
    return value or default


def main():
    ap = argparse.ArgumentParser(description="Add a real customer review to reviews.json")
    ap.add_argument("--product", help="product SKU, or part of its name")
    ap.add_argument("--author", help="customer's first name (as they want it shown)")
    ap.add_argument("--rating", help="1 to 5")
    ap.add_argument("--text", help="what the customer said, in their own words")
    ap.add_argument("--source", help="where it came from, e.g. WhatsApp, Google, Instagram, In store")
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--list", action="store_true", help="list products and SKUs, then exit")
    a = ap.parse_args()

    products = [p for p in load(PRODUCTS_FILE, []) if p.get("Published", True)]
    if a.list:
        for p in products:
            print(f"{p['SKU']}  {p['Product Name']}")
        return

    product = find_product(products, a.product or ask("Product (SKU or part of the name)"))
    author = (a.author or ask("Customer first name") or "").strip()
    rating_raw = a.rating or ask("Rating 1-5")
    text = (a.text or ask("What the customer said") or "").strip()
    if a.source is not None:
        source = a.source
    elif sys.stdin.isatty():
        source = ask("Source (WhatsApp/Google/Instagram/In store)", "WhatsApp") or ""
    else:
        source = ""
    date = a.date or datetime.date.today().isoformat()

    try:
        rating = int(rating_raw)
    except (TypeError, ValueError):
        sys.exit("Rating must be a whole number from 1 to 5.")
    if not 1 <= rating <= 5:
        sys.exit("Rating must be from 1 to 5.")
    if not author:
        sys.exit("Customer name is required.")
    if len(text) < 5:
        sys.exit("Review text is too short.")
    if len(text) > 1000:
        sys.exit("Review text is too long (max 1000 characters).")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit("Date must look like 2026-10-13.")

    reviews = load(REVIEWS_FILE, [])
    entry = {"sku": product["SKU"], "author": author, "rating": rating, "date": date, "text": text, "source": source.strip()}
    if any(r.get("sku") == entry["sku"] and r.get("author") == author and r.get("text") == text for r in reviews):
        sys.exit("That review is already in reviews.json - nothing added.")
    reviews.append(entry)
    with open(REVIEWS_FILE, "w", encoding="utf-8") as f:
        json.dump(reviews, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Added {rating}-star review for: {product['Product Name']}")
    print("Now rebuild:  python3 source/generate_index.py")


if __name__ == "__main__":
    main()
