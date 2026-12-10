"""Sync between the database and the static-site source files in source/."""
import json
import os
import subprocess
import sys
import tempfile
from collections import OrderedDict

from django.conf import settings

from .models import Brand, Category, Product, Review, SiteSettings

# JSON key  ->  model attribute.  Order here is the key order written to products.json.
FIELD_MAP = [
    ("Product Name", "name"),
    ("Brand/Line", "brand"),
    ("Flavor", "flavor"),
    ("Price (KES)", "price"),
    ("Original Price (KES)", "original_price"),
    ("Discount %", "discount"),
    ("Puff Count", "puff_count"),
    ("Nicotine", "nicotine"),
    ("Battery", "battery"),
    ("E-Liquid Capacity", "e_liquid_capacity"),
    ("Charging", "charging"),
    ("Category", "category"),
    ("SKU", "sku"),
    ("Image URL", "image_url"),
    ("Product URL", "source_url"),
    ("Notes", "notes"),
    ("Published", "published"),
]
# Only written when present, matching the original file
OPTIONAL_MAP = [("Flavor Options", "flavor_options"), ("Details", "details")]
TRAILING_MAP = [("Rating", "rating"), ("Rating Count", "rating_count"), ("Popularity", "popularity")]
# Text columns where products.json uses null for "empty"
NULLABLE_TEXT = {
    "Flavor", "Discount %", "Puff Count", "Nicotine", "Battery", "E-Liquid Capacity",
    "Charging", "Image URL", "Product URL", "Notes", "Category", "Brand/Line",
}
# Google title/description overrides: written to products.json only when filled in
SEO_MAP = [("SEO Title", "seo_title"), ("SEO Description", "seo_description")]
KNOWN_KEYS = {k for k, _ in FIELD_MAP + OPTIONAL_MAP + TRAILING_MAP + SEO_MAP}


def source_dir():
    return str(settings.SITE_SOURCE_DIR)


def _atomic_write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# ---------------------------------------------------------------- import ----
def product_values_from_json(item):
    values = {}
    for key, attr in FIELD_MAP + OPTIONAL_MAP + TRAILING_MAP:
        if key not in item:
            continue
        v = item[key]
        if v is None and key in NULLABLE_TEXT:
            v = ""
        if key in ("Flavor Options", "Details") and v is None:
            v = []
        if key == "Published" and v is None:
            v = True
        values[attr] = v
    for key, attr in SEO_MAP:  # always set, so clearing it in the file clears it in the database too
        values[attr] = (item.get(key) or "").strip()
    values["extra"] = {k: v for k, v in item.items() if k not in KNOWN_KEYS}
    return values


def import_products(path=None):
    """Upsert every product from products.json by SKU. Never deletes anything."""
    path = path or os.path.join(source_dir(), "products.json")
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    created = updated = 0
    for i, item in enumerate(items, start=1):
        values = product_values_from_json(item)
        sku = values.pop("sku")
        values["position"] = i
        _, was_created = Product.objects.update_or_create(sku=sku, defaults=values)
        created += was_created
        updated += not was_created
    return created, updated


def import_reviews(path=None):
    """Add reviews from reviews.json that aren't in the database yet. Never deletes."""
    import datetime

    path = path or os.path.join(source_dir(), "reviews.json")
    try:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    except FileNotFoundError:
        return 0, 0
    added = skipped = 0
    by_sku = {p.sku: p for p in Product.objects.all()}
    for r in items:
        product = by_sku.get(r.get("sku"))
        if not product:
            skipped += 1
            continue
        _, was_created = Review.objects.get_or_create(
            product=product,
            author=r["author"],
            text=r["text"],
            defaults={
                "rating": int(r["rating"]),
                "date": datetime.date.fromisoformat(r["date"]),
                "source": r.get("source", "") or "",
            },
        )
        added += was_created
        skipped += not was_created
    return added, skipped


# ---------------------------------------------------------------- export ----
def product_to_json(p):
    out = OrderedDict()
    for key, attr in FIELD_MAP:
        v = getattr(p, attr)
        if key in NULLABLE_TEXT and v == "":
            v = None
        out[key] = v
    if p.flavor_options:
        out["Flavor Options"] = p.flavor_options
    if p.details:
        out["Details"] = p.details
    for key, attr in SEO_MAP:
        if getattr(p, attr):
            out[key] = getattr(p, attr)
    for key, attr in TRAILING_MAP:
        out[key] = getattr(p, attr)
    for k, v in (p.extra or {}).items():
        out.setdefault(k, v)
    return out


def export_products(path=None):
    path = path or os.path.join(source_dir(), "products.json")
    data = [product_to_json(p) for p in Product.objects.order_by("position", "id")]
    _atomic_write_json(path, data)
    return len(data)


def export_reviews(path=None):
    path = path or os.path.join(source_dir(), "reviews.json")
    data = [
        OrderedDict([
            ("sku", r.product.sku),
            ("author", r.author),
            ("rating", r.rating),
            ("date", r.date.isoformat()),
            ("text", r.text),
            ("source", r.source),
        ])
        for r in Review.objects.filter(approved=True).select_related("product").order_by("date", "id")
    ]
    _atomic_write_json(path, data)
    return len(data)


# ----------------------------------------------- brands & site settings ----
BRAND_FIELDS = [("slug", "slug"), ("name", "name"), ("product_brands", "product_brands"), ("image", "image"), ("image_alt", "image_alt"),
                ("published", "published"), ("seo_title", "seo_title"), ("seo_description", "seo_description"),
                ("h1", "h1"), ("intro", "intro"), ("about", "about")]


def import_brands(path=None):
    """Upsert brands from brands.json by slug. Never deletes."""
    path = path or os.path.join(source_dir(), "brands.json")
    try:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    except FileNotFoundError:
        return 0, 0
    created = updated = 0
    for i, item in enumerate(items, start=1):
        values = {attr: item.get(key, [] if key == "product_brands" else ("" if key != "published" else True))
                  for key, attr in BRAND_FIELDS if key != "slug"}
        values["position"] = i
        _, was_created = Brand.objects.update_or_create(slug=item["slug"], defaults=values)
        created += was_created
        updated += not was_created
    return created, updated


def export_brands(path=None):
    path = path or os.path.join(source_dir(), "brands.json")
    data = [OrderedDict((key, getattr(b, attr)) for key, attr in BRAND_FIELDS)
            for b in Brand.objects.order_by("position", "id")]
    _atomic_write_json(path, data)
    return len(data)


CATEGORY_FIELDS = [("slug", "slug"), ("name", "name"), ("product_categories", "product_categories"), ("image", "image"),
                   ("image_alt", "image_alt"), ("published", "published"), ("seo_title", "seo_title"),
                   ("seo_description", "seo_description"), ("h1", "h1"), ("intro", "intro"), ("about", "about")]


def import_categories(path=None):
    """Upsert category pages from categories.json by slug. Never deletes."""
    path = path or os.path.join(source_dir(), "categories.json")
    try:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    except FileNotFoundError:
        return 0, 0
    created = updated = 0
    for i, item in enumerate(items, start=1):
        values = {attr: item.get(key, [] if key == "product_categories" else ("" if key != "published" else True))
                  for key, attr in CATEGORY_FIELDS if key != "slug"}
        values["position"] = i
        _, was_created = Category.objects.update_or_create(slug=item["slug"], defaults=values)
        created += was_created
        updated += not was_created
    return created, updated


def export_categories(path=None):
    path = path or os.path.join(source_dir(), "categories.json")
    data = [OrderedDict((key, getattr(c, attr)) for key, attr in CATEGORY_FIELDS)
            for c in Category.objects.order_by("position", "id")]
    _atomic_write_json(path, data)
    return len(data)


def import_site_settings(path=None):
    path = path or os.path.join(source_dir(), "site_settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return False
    hub = d.get("brands_hub") or {}
    obj = SiteSettings.load()
    obj.home_title = d.get("home_title") or ""
    obj.home_description = d.get("home_description") or ""
    obj.brands_title = hub.get("seo_title") or ""
    obj.brands_description = hub.get("seo_description") or ""
    obj.brands_h1 = hub.get("h1") or ""
    obj.brands_intro = hub.get("intro") or ""
    obj.save()
    return True


def export_site_settings(path=None):
    path = path or os.path.join(source_dir(), "site_settings.json")
    o = SiteSettings.load()
    _atomic_write_json(path, OrderedDict([
        ("home_title", o.home_title),
        ("home_description", o.home_description),
        ("brands_hub", OrderedDict([("seo_title", o.brands_title), ("seo_description", o.brands_description),
                                    ("h1", o.brands_h1), ("intro", o.brands_intro)])),
    ]))


# --------------------------------------------- automatic Google text (preview) ----
# Keep in sync with brand_defaults() / product_title_tag() in source/generate.py.
def _truncate_words(s, limit):
    if len(s) <= limit:
        return s
    return s[:limit].rsplit(" ", 1)[0].rstrip(",.;:- ")


def brand_auto_text(brand):
    names = brand.product_brands or [brand.name]
    items = list(Product.objects.filter(published=True, brand__in=names))
    prices = [p.price for p in items if p.price]
    frm = f" from KES {min(prices):,}" if prices else ""
    return {
        "title": f"Buy {brand.name} Vapes in Nairobi | 15-30 Min Delivery",
        "description": _truncate_words(
            f"Shop {len(items)} {brand.name} vapes in Nairobi{frm}. Fast 15-30 min delivery, pay on delivery. Order via WhatsApp.", 160),
    }


# --------------------------------------------------------------- rebuild ----
class RebuildError(Exception):
    pass


def rebuild_site():
    """Export DB -> source/*.json, then run source/generate_index.py to rebuild site/."""
    n_products = export_products()
    n_reviews = export_reviews()
    export_brands()
    export_categories()
    export_site_settings()
    try:
        result = subprocess.run(
            [sys.executable, "generate_index.py"],
            cwd=source_dir(), capture_output=True, text=True, timeout=300,
        )
    except subprocess.TimeoutExpired as exc:
        raise RebuildError("The site build took longer than 5 minutes and was stopped.") from exc
    if result.returncode != 0:
        raise RebuildError((result.stderr or result.stdout or "Build failed").strip()[-1500:])
    summary = (result.stdout or "").strip().splitlines()
    return n_products, n_reviews, (summary[-1] if summary else "")


def brand_choices():
    """Every brand/line already used by a product or listed on a brand page, A-Z."""
    names = {b.strip() for b in Product.objects.exclude(brand="").values_list("brand", flat=True) if b.strip()}
    for b in Brand.objects.all():
        names.update(n.strip() for n in (b.product_brands or []) if n and n.strip())
    return sorted(names, key=str.lower)


def category_choices():
    names = {c.strip() for c in Product.objects.exclude(category="").values_list("category", flat=True) if c.strip()}
    return sorted(names, key=str.lower)


def flavour_choices():
    """Every single flavour name already used, A-Z (multi-flavour summaries like 'All Flavours' are skipped)."""
    names = set()
    for flavor, options in Product.objects.values_list("flavor", "flavor_options"):
        for n in (options or []):
            if n and n.strip():
                names.add(n.strip())
        if flavor and flavor.strip() and not flavor.lower().startswith(("all flavour", "all flavor")) \
                and "options" not in flavor.lower():
            names.add(flavor.strip())
    return sorted(names, key=str.lower)
