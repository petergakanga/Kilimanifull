import re
import json, html
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate import PHONE_LOCAL, PHONE_TEL, FAVICON_URL, BIZ, local_business_ld, FAVICON_TAGS, brand_logo_html, phone_nav_html, phone_footer_html, apply_reviews, BRAND_PAGES, BRANDS_CFG, SITE_SETTINGS, brand_url_path, CATEGORY_PAGES, category_url_path  # reuse the same business info / schema builder

SITE_ROOT = "https://www.kilimanivapes.co.ke"

with open("products.json") as f:
    PRODUCTS = json.load(f)
PRODUCTS = [p for p in PRODUCTS if p.get("Published", True)]
with open("slug_map.json") as f:
    SLUGS = json.load(f)

for p in PRODUCTS:
    p["slug"] = SLUGS[p["SKU"]]
    p["InStock"] = not bool(p.get("Notes") and "Out of Stock" in p["Notes"])
    p["ShortCode"] = (p.get("SKU") or "")[-6:].upper()

apply_reviews(PRODUCTS)  # star ratings on homepage cards come from reviews.json

# Popular products first. Optional manual "Popularity" number in products.json (higher = earlier),
# then category (All Time Popular, Trending, Best Selling, others), then name.
_CAT_RANK = {"All Time Popular": 0, "Trending": 1, "Best Selling": 2}
PRODUCTS.sort(key=lambda p: (-(p.get("Popularity") or 0), _CAT_RANK.get(p.get("Category"), 3), (p.get("Product Name") or "").lower()))

# Mix brands: take one product from each brand in turn (round-robin), so the first page shows every type of vape
# (Lost Mary, Elfbar, Solobar, Al Fakher, Voom, Nine Star, ...) instead of several of the same brand in a row.
# Within a brand the popularity order above is kept; brands are ordered by their most popular product.
def _mix_brands(items):
    groups, order = {}, []
    for p in items:
        b = p.get("Brand/Line") or ""
        if b not in groups:
            groups[b] = []
            order.append(b)
        groups[b].append(p)
    mixed = []
    while any(groups[b] for b in order):
        for b in order:
            if groups[b]:
                mixed.append(groups[b].pop(0))
    return mixed
PRODUCTS = _mix_brands(PRODUCTS)

def esc(s):
    return html.escape(str(s)) if s is not None else ""

FAQS = [
    ("Do I have to pay before delivery?",
     "No. Pay by cash or M-Pesa when your order arrives."),
    ("How fast is delivery in Kilimani, and does it cost anything?",
     "In-stock items arrive in 15-30 minutes. Delivery is KES 150-200, confirmed on WhatsApp before you order. Christmas offer: order 2 items and delivery around Kilimani is free; for other areas, message us on WhatsApp about Christmas offers."),
    ("Can I order a vape brand or flavor that isn't listed?",
     "Yes. Use our custom order page and we'll try to source it."),
    ("What if my order arrives defective or wrong?",
     "Message us on WhatsApp within 2 days and we'll exchange or refund it."),
]

FAQ_LD = {
    "@context": "https://schema.org/",
    "@type": "FAQPage",
    "mainEntity": [
        {
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        }
        for q, a in FAQS
    ],
}

# JSON-LD ItemList so Google understands this page indexes 40 distinct products/pages
item_list = {
    "@context": "https://schema.org/",
    "@type": "ItemList",
    "itemListElement": [
        {
            "@type": "ListItem",
            "position": i + 1,
            "url": f"{SITE_ROOT}/products/{p['slug']}.html",
            "name": p["Product Name"],
            **({"image": p["Image URL"]} if p.get("Image URL") else {}),
        }
        for i, p in enumerate(PRODUCTS)
    ],
}


# representative share image for the homepage card (best-selling / first product with an image)
_share_pick = next((p for p in PRODUCTS if p.get("Image URL")), None)
SHARE_IMAGE = _share_pick["Image URL"] if _share_pick else ""
SHARE_TITLE = "Buy Vapes in Kilimani, Nairobi | 15-30 Min Fast Delivery"
SHARE_DESC = "Buy vapes online in Kilimani, Nairobi with fast 15-30 min delivery. ✅ Pay on delivery. Shop Lost Mary, Elfbar, Solobar, Al Fakher & more — order via WhatsApp."


# =====================================================================================================
#  HOMEPAGE = mobile "category" screen: search bar, left category rail, tile sections, bottom tab bar.
#  Every size below is written in "u" units taken from the reference screenshot (720 px wide):
#  1u = 1/720 of the page width (page width is capped at 540 px), so the layout scales exactly like the
#  reference at any phone width. Text sizes have small readable minimums.
# =====================================================================================================

_home_key = lambda p: (-(p.get("Popularity") or 0), _CAT_RANK.get(p.get("Category"), 3), (p.get("Product Name") or "").lower())
# Cart index "k" = position in the popularity-sorted list. generate.py (area pages) uses the same order,
# so a cart built on any page works on every page.
for _i, _p in enumerate(sorted(PRODUCTS, key=_home_key)):
    _p["k"] = _i

SHORT_BRAND = {"Nine Star Bar Plus": "Nine Star"}
_STOP = re.compile(r"\b(puffs?|disposables?|rechargeable|vapes?|flavou?rs?|all)\b", re.I)

def brand_short(b):
    return SHORT_BRAND.get(b, b)

def base_label(p):
    """Short label for a tile: the flavour if there is a single one, otherwise a trimmed model name."""
    fl = (p.get("Flavor") or "").strip()
    if fl and not re.match(r"(all flavou?rs|multi-flavou?r|pod kit)", fl, re.I):
        return fl
    name = re.sub(r"\(.*?\)", "", p["Product Name"])
    name = name.split(" - ")[0]
    b = p.get("Brand/Line") or ""
    for cand in {b, b.replace(" ", ""), "Elf Bar"} - {""}:
        name = re.sub(r"^\s*" + re.escape(cand) + r"\b\s*", "", name, flags=re.I)
    name = re.sub(r"[,:]", " ", name)
    name = _STOP.sub(" ", name)
    name = re.sub(r"\s+", " ", name).strip(" -")
    if re.fullmatch(r"[\d,\.]+", name or ""):
        name += " Puffs"
    return name or p["Product Name"]

def tile_label(p, mixed=False):
    base = base_label(p)
    return f"{brand_short(p.get('Brand/Line') or '')} {base}".strip() if mixed else base

def section_name(p):
    b, n = p.get("Brand/Line") or "", p["Product Name"]
    nl = n.lower()
    if b == "Voom":
        if "neon ultra" in nl: return "Neon Ultra 70K"
        if "orbis" in nl: return "Orbis 15K"
        if "battery kit" in nl: return "13K Pod + Battery Kits"
        return "13K Replacement Pods"
    if b == "Vapengin":
        if "kit" in nl: return "Starter Kits"
        if "pod" in nl: return "Replacement Pods"
        if "eros" in nl: return "Eros 20K"
        if "neptune" in nl: return "Neptune 2"
        return "Jupiter"
    if b == "Nasty": return "Dura Puff D9Ki 9000" if "dura puff" in nl else "Nasty Disposables"
    if b == "Elfbar":
        if "raya" in nl: return "Raya D3 25K"
        if "ew9000" in nl: return "EW9000 Kits"
        return "E-shisha 16000"
    if b == "Solobar":
        if "challenger" in nl: return "Challenger 30K"
        if "50,000" in nl: return "50K Puffs"
        return "10K Puffs"
    if b == "Al Fakher": return "Crown Bar Mega Max 40K"
    if b == "Nine Star Bar Plus": return "Bar Plus 20K"
    return b + (" Disposables" if b in ("Bolt", "Vozol") else "")

# ---- rail: (slug, label, icon key, brands it holds) ----
RAIL = [
    ("featured", "Featured", "featured", None),
    ("all", "All Vapes", "device", None),
    ("lost-mary", "Lost Mary", "heart", ["Lost Mary"]),
    ("elfbar", "Elfbar", "leaf", ["Elfbar"]),
    ("solobar", "Solobar", "battery", ["Solobar"]),
    ("al-fakher", "Al Fakher", "crown", ["Al Fakher"]),
    ("voom", "Voom", "cloud", ["Voom"]),
    ("nine-star", "Nine Star", "star", ["Nine Star Bar Plus"]),
    ("vapengin", "Vapengin", "planet", ["Vapengin"]),
    ("nasty", "Nasty", "flame", ["Nasty"]),
    ("vozol", "Vozol", "drop", ["Vozol"]),
    ("bolt", "Bolt", "bolt", ["Bolt"]),
    ("others", "Others", "dots", ["KK Energy", "Solo X", "Oxbar"]),
]
DEFAULT_CAT = "all"
_have_brands = {p.get("Brand/Line") for p in PRODUCTS}
RAIL = [r for r in RAIL if r[3] is None or any(b in _have_brands for b in r[3])]
_known = {b for r in RAIL if r[3] for b in r[3]}
_extra = sorted(_have_brands - _known - {None, ""})
if _extra:  # any brand added to products.json later lands in "Others" automatically
    RAIL = [(s, l, i, (bs + _extra) if s == "others" else bs) for (s, l, i, bs) in RAIL]
    if not any(r[0] == "others" for r in RAIL):
        RAIL.append(("others", "Others", "dots", _extra))
BRAND_SLUG = {b: r[0] for r in RAIL if r[3] for b in r[3]}

_S = 'viewBox="0 0 32 32" fill="none" stroke="#000" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "featured": '<svg viewBox="0 0 32 32" aria-hidden="true"><rect x="3.5" y="15" width="5.5" height="11" rx="1" fill="#6b5252"/><path d="M10.5 15.5 15 7.5c1.7-.3 3 .9 2.6 2.9L16.8 14H25c1.8 0 3 1.6 2.6 3.3l-1.8 7.4c-.3 1.2-1.2 2-2.4 2H10.5z" fill="#f9a99b"/><polygon points="17.0,0.6 17.8,2.6 20.0,2.8 18.4,4.2 18.9,6.4 17.0,5.2 15.1,6.4 15.6,4.2 14.0,2.8 16.2,2.6" fill="#ffc400"/><polygon points="24.5,3.5 25.3,5.4 27.4,5.6 25.8,6.9 26.3,8.9 24.5,7.8 22.7,8.9 23.2,6.9 21.6,5.6 23.7,5.4" fill="#ffc400"/><polygon points="10.5,2.9 11.2,4.6 13.0,4.7 11.6,5.9 12.0,7.6 10.5,6.7 9.0,7.6 9.4,5.9 8.0,4.7 9.8,4.6" fill="#ffc400"/></svg>',
    "device": f'<svg {_S}><rect x="10" y="9" width="12" height="20" rx="4"/><path d="M13 9V4h6v5M10 16h12M16 21v3"/></svg>',
    "heart": f'<svg {_S}><path d="M16 27S4.500 20 4.500 12.500A6 6 0 0 1 16 9.500a6 6 0 0 1 11.500 3C27.500 20 16 27 16 27z"/></svg>',
    "leaf": f'<svg {_S}><path d="M6 26C6 14 13 6 27 5c0 14-6 21-17 21M6 26 18 14"/></svg>',
    "battery": f'<svg {_S}><rect x="3.500" y="10" width="22" height="12" rx="3"/><path d="M29 14v4M9 14v4M14 14v4"/></svg>',
    "crown": f'<svg {_S}><path d="m5 24-1-14 7 6 5-9 5 9 7-6-1 14zM5 28h22"/></svg>',
    "cloud": f'<svg {_S}><path d="M8.500 25a5.500 5.500 0 0 1-.5-11A8 8 0 0 1 23.300 12.500 6.300 6.300 0 0 1 23 25z"/></svg>',
    "star": f'<svg {_S}><path d="m16 4 3.900 8.300 9.100 1.100-6.700 6.200 1.700 9L16 24l-8 4.600 1.700-9L3 13.400l9.100-1.100z"/></svg>',
    "planet": f'<svg {_S}><circle cx="16" cy="16" r="6.500"/><ellipse cx="16" cy="16" rx="13" ry="4.500" transform="rotate(-25 16 16)"/></svg>',
    "flame": f'<svg {_S}><path d="M16 3.500c1 5.500 7.500 8.500 7.500 15.500a7.500 7.500 0 0 1-15 0c0-3 1.500-5 3.200-6.800.3 2 1.200 3 2.300 3.600C13.500 12 14.500 8 16 3.500z"/></svg>',
    "drop": f'<svg {_S}><path d="M16 3.500S7 14 7 20a9 9 0 0 0 18 0c0-6-9-16.500-9-16.500z"/></svg>',
    "bolt": f'<svg {_S}><path d="M18.500 3 7 18h8l-2 11 12.500-16h-8.500z"/></svg>',
    "dots": f'<svg {_S}><circle cx="16" cy="16" r="12"/><path d="M10.500 16h.1M16 16h.1M21.500 16h.1" stroke-width="3.400"/></svg>',
}
TAB_ICONS = {
    "home": '<svg viewBox="0 0 32 32" fill="none" stroke="#636363" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M4.500 15 16 4l11.500 11v11.500a1.500 1.500 0 0 1-1.500 1.500H6a1.500 1.500 0 0 1-1.500-1.500z"/><path d="M12 28v-7a4 4 0 0 1 8 0v7"/></svg>',
    "cat": '<svg viewBox="0 0 32 32" aria-hidden="true"><g fill="#110000"><rect x="3" y="4" width="11" height="11" rx="1.600"/><rect x="3" y="18" width="11" height="11" rx="1.600"/><rect x="18" y="18" width="11" height="11" rx="1.600"/><rect x="18.500" y="4.500" width="10" height="10" rx="1.600" transform="rotate(14 23.500 9.500)"/></g></svg>',
    "msg": '<svg viewBox="0 0 32 32" fill="none" stroke="#636363" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M16 5C9 5 3.500 9.200 3.500 14.500c0 2.800 1.500 5.200 3.900 7l-1 5 5.100-2.800c1.200.3 2.200.4 3.500.4 7 0 12.500-4.200 12.500-9.600S23 5 16 5z"/><path d="M10.500 14.500h.1M16 14.500h.1M21.500 14.500h.1" stroke-width="3"/></svg>',
    "cart": '<svg viewBox="0 0 32 32" fill="none" stroke="#636363" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M2.500 4.500h4.200l3.300 15.500h14.500l3-11.500H8"/><path d="M10.500 24.500h14"/><circle cx="12" cy="28" r="1.300" fill="#636363"/><circle cx="23" cy="28" r="1.300" fill="#636363"/></svg>',
    "call": '<svg viewBox="0 0 32 32" fill="none" stroke="#636363" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M7 4h5l2.500 6.500-3.200 2.200a15 15 0 0 0 7 7l2.200-3.200L27 19v5a3 3 0 0 1-3.200 3C13 26.400 5.600 19 5 8.200A3 3 0 0 1 7 4z"/></svg>',
}
CHEV = '<svg viewBox="0 0 8 14" aria-hidden="true"><path d="m1.500 1.500 5 5.500-5 5.500" fill="none" stroke="#a9a9a9" stroke-width="1.300" stroke-linecap="round" stroke-linejoin="round"/></svg>'
SEARCH_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="#9a9a9a" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15.500 15.500 6 6"/></svg>'

def _img(p, name):
    return (f'<img src="{esc(p["Image URL"])}" alt="{esc(name)}" width="180" height="180" loading="lazy" decoding="async" '
            f'onerror="this.style.opacity=0">') if p.get("Image URL") else ""

def price_html(p):
    pr = p.get("Price (KES)")
    if not pr:
        return ""
    o = p.get("Original Price (KES)")
    old = f'<s>KES {o:,}</s>' if o and o > pr else ""
    return f'<span class="pr">KES {pr:,}{old}</span>'

WA_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#fff" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>'

def tile_actions(p):
    from urllib.parse import quote
    pr = p.get("Price (KES)")
    fl = p.get("Flavor")
    line = "1 x " + p["Product Name"] + (" (" + fl + ")" if fl and not p.get("Flavor Options") else "") + (f" - KES {pr:,}" if pr else "")
    wa = "https://wa.me/254118174145?text=" + quote("Hi, I'd like to order:\n" + line)
    return (f'<div class="ta"><button type="button" class="ac" data-add="{p["k"]}">Add to cart</button>'
            f'<a class="aw" href="{esc(wa)}" target="_blank" rel="noopener" aria-label="Order on WhatsApp">{WA_ICON}<span>WhatsApp</span></a></div>')

def stars_html(p):
    """Star row for a card: real rating from reviews.json when there is one, otherwise empty stars."""
    r, c = p.get("Rating"), p.get("Rating Count")
    if r and c:
        return (f'<span class="rt"><span class="st" style="--r:{r}" role="img" aria-label="Rated {r} out of 5 from {c} review{"s" if c != 1 else ""}"></span>'
                f'<span class="rc">{r} ({c})</span></span>')
    return ""

def tile_html(p, label):
    nm = p["Product Name"]
    return (f'<div class="tile" data-k="{p["k"]}"><a class="tla" href="products/{esc(p["slug"])}.html">'
            f'<span class="ti">{_img(p, nm)}</span><span class="tl">{esc(nm)}</span>{stars_html(p)}{price_html(p)}</a>{tile_actions(p)}</div>')

def card_html(title, tiles, go=None, listing=None):
    if go:
        allb = f'<button type="button" class="all" data-go="{esc(go)}">All{CHEV}</button>'
    elif listing:
        ks = ",".join(str(p["k"]) for p in listing)
        allb = f'<button type="button" class="all" data-list="{ks}" data-title="{esc(title)}">All{CHEV}</button>'
    else:
        allb = ""
    return f'<section class="card"><div class="ch"><h2>{esc(title)}</h2>{allb}</div><div class="tg">{"".join(tiles)}</div></section>'

def dedupe_preview(items, n=None, mixed=False):
    """Return every product (label attached). n=None means no cap; nothing is hidden as a 'duplicate'."""
    out = [(p, tile_label(p, mixed)) for p in items]
    return out[:n] if n else out

def group_sections(brands):
    groups, order = {}, []
    for p in PRODUCTS:
        if p.get("Brand/Line") in brands:
            s = section_name(p)
            if s not in groups:
                groups[s] = []
                order.append(s)
            groups[s].append(p)
    return [(s, groups[s]) for s in order]

def panel_html(slug, brands):
    cards = []
    if slug == "featured":
        for title, cat in (("Popular 2026", "Popular 2026"), ("Best Selling", "Best Selling"), ("Trending", "Trending"),
                           ("All Time Popular", "All Time Popular"), ("Xmas Offers", "Xmas Offers")):
            items = [p for p in PRODUCTS if p.get("Category") == cat]
            if not items:
                continue
            prev = dedupe_preview(items, 6, mixed=True)
            cards.append(card_html(title, [tile_html(p, l) for p, l in prev], listing=items))
    elif slug == "all":
        for r in RAIL:
            if r[3] is None:
                continue
            items = [p for p in PRODUCTS if p.get("Brand/Line") in r[3]]
            prev = dedupe_preview(items, None, mixed=(r[0] == "others"))
            cards.append(card_html(r[1], [tile_html(p, l) for p, l in prev], go="cat:" + r[0]))
    else:
        for s, items in group_sections(brands):
            prev = dedupe_preview(items)
            cards.append(card_html(s, [tile_html(p, l) for p, l in prev], listing=items))
    hid = "" if slug == DEFAULT_CAT else " hidden"
    return f'<div class="cat" id="cat-{slug}"{hid}>{"".join(cards)}</div>'

# ---- category images: source/category_images.json = {"lost-mary": "<image URL or site path>", ...}
# Any rail category without an entry there keeps its icon. Use "auto" to borrow the first product photo of that category.
try:
    with open("category_images.json") as _f:
        CAT_IMAGES = {k: v for k, v in json.load(_f).items() if not k.startswith("_")}
except FileNotFoundError:
    CAT_IMAGES = {}

def cat_image(slug, brands):
    v = CAT_IMAGES.get(slug) or next((b.get("image") for b in BRANDS_CFG if b.get("slug") == slug and b.get("image")), None)
    if v == "auto" and brands:
        v = next((p.get("Image URL") for p in PRODUCTS if p.get("Brand/Line") in brands and p.get("Image URL")), None)
    return v or None

def _rail_item(s, l, i, b=None):
    on = s == DEFAULT_CAT
    im = cat_image(s, b)
    if im:
        ic = (f'<img class="rimg" src="{esc(im)}" alt="" width="56" height="56" loading="lazy" decoding="async" '
              f'onerror="if(!this.dataset.r&&this.getAttribute(\'src\').indexOf(\'http\')!==0){{this.dataset.r=1;this.src=\'{SITE_ROOT}/\'+this.getAttribute(\'src\')}}else{{this.nextElementSibling.style.display=\'block\';this.remove()}}">'
              f'<span style="display:none">{ICONS[i]}</span>')
        ic = ic.replace('<span style="display:none">', '<span class="rfb" style="display:none">')
    else:
        ic = ICONS[i]
    return (f'<a class="ri{" on" if on else ""}{" wi" if im else ""}" href="#{s}" data-cat="{s}"' + (' aria-current="true"' if on else '') +
            f'>{ic}<span>{esc(l)}</span></a>')
rail_html = "".join(_rail_item(s, l, i, b) for (s, l, i, b) in RAIL)
panels_html = "".join(panel_html(s, b) for (s, l, i, b) in RAIL)

# ---- product type (shown as the Disposable / Pods / Pod kits filter) ----
def product_type(name):
    if re.search(r"kit", name, re.I): return "kit"
    if re.search(r"replacement|\bpods?\b|cartridge", name, re.I): return "pod"
    return "disp"

# ---- compact data for search / results / cart ----
def _d(p):
    d = {"t": product_type(p["Product Name"]), "k": p["k"], "n": p["Product Name"], "s": p["slug"], "i": p.get("Image URL"), "p": p.get("Price (KES)"), "o": p.get("Original Price (KES)"),
         "f": p.get("Flavor"), "m": bool(p.get("Flavor Options")), "x": bool(p["InStock"]), "b": p.get("Brand/Line"),
         "l": tile_label(p), "r": p.get("Rating") or 0, "c": p.get("Rating Count") or 0,
         "q": " ".join([p.get("Product Name") or "", p.get("Brand/Line") or "", p.get("Flavor") or "", p.get("Category") or "",
                        " ".join(p.get("Flavor Options") or [])]).lower()}
    return d
data_js = json.dumps([_d(p) for p in sorted(PRODUCTS, key=lambda p: p["k"])], ensure_ascii=False, separators=(",", ":"))
brand_slug_js = json.dumps(BRAND_SLUG, ensure_ascii=False)

# ---- info cards (SEO text, delivery areas, FAQ, full product list) ----
WA_URL = "https://wa.me/254118174145?text=Hi%2C%20I%27d%20like%20to%20order%20a%20vape"
faq_html = "".join(f'<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in FAQS)
area_html = "".join(f'<li>{esc(a)}</li>' for a in BIZ["area_served"])
all_links = "".join(f'<li><a href="products/{esc(p["slug"])}.html">{esc(p["Product Name"])}</a></li>'
                    for p in sorted(PRODUCTS, key=lambda p: p["Product Name"].lower()))
brand_links_html = ""
if BRAND_PAGES:
    brand_links_html = ('<section class="card ib" id="brands"><h2>Shop by brand</h2><ul class="chips" aria-label="Vape brands">'
                        + "".join(f'<li><a href="{brand_url_path(b)}/">{esc(b["name"])}</a></li>' for b, _i in BRAND_PAGES)
                        + '</ul><p><a href="vape-brands/">See all brands &rarr;</a></p></section>')

category_links_html = ""
if CATEGORY_PAGES:
    category_links_html = ('<section class="card ib" id="categories"><h2>Shop by category</h2><ul class="chips" aria-label="Vape categories">'
                           + "".join(f'<li><a href="{category_url_path(c)}/">{esc(c["name"])}</a></li>' for c, _i in CATEGORY_PAGES)
                           + '</ul></section>')

info_html = f"""<section class="card ib"><h2>Fast Vape Delivery in Kilimani</h2>
<p>Disposable vapes, pod kits and rechargeables delivered in 15-30 minutes. Pay on delivery.</p>
<div class="btns"><a class="btn dark" href="tel:+254118174145">Call</a><a class="btn wa" href="{WA_URL}" target="_blank" rel="noopener">WhatsApp</a><a class="btn dark" href="custom-order.html">Custom order</a></div></section>
{category_links_html}{brand_links_html}<section class="card ib" id="delivery-area"><h2>Areas we deliver to</h2>
<ul class="chips" aria-label="Areas we deliver to">{area_html}</ul>
<p><a href="vape-delivery-nairobi/">See all areas &rarr;</a></p></section>
<section class="card ib" id="faq"><h2>FAQ</h2>{faq_html}</section>
<section class="card ib"><details><summary>All {len(PRODUCTS)} products</summary><ul class="plist">{all_links}</ul></details></section>
<p class="fine">&copy; Kilimani E-cigs &middot; 18+ only &middot; Contains nicotine, which is addictive.</p>"""

CSS = r"""
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
html,body{height:100%}
body{background:#fff;font-family:Roboto,"Helvetica Neue",Arial,sans-serif;color:#333;overflow:hidden;-webkit-text-size-adjust:100%}
a{color:inherit}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.app{--u:calc(min(100vw,640px)/720);width:min(100vw,540px);height:100vh;height:100dvh;margin:0 auto;background:#fff;display:flex;flex-direction:column;position:relative;overflow:hidden}
.top{flex:none;padding:u(15) u(12) u(7);background:#fff}
.search{height:u(47);background:#f1f1f1;border-radius:u(8);display:flex;align-items:center;padding-left:u(16);gap:max(8px,u(21))}
.search svg{flex:none;width:max(16px,u(19));height:max(16px,u(19))}
.search input{flex:1;min-width:0;height:100%;border:0;outline:0;background:transparent;font:inherit;font-size:max(16px,u(16));color:#333}
.search input::placeholder{color:#999;opacity:1}
.search input::-webkit-search-cancel-button{-webkit-appearance:none}
.body{flex:1;min-height:0;display:flex}
#rail{width:u(96);flex:none;overflow-y:auto;background:#fff;scrollbar-width:none}
#rail::-webkit-scrollbar{display:none}
.ri{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:max(3px,u(6));height:u(78);min-height:38px;text-decoration:none;color:#666;font-size:max(8.5px,u(8.7));line-height:1.15;text-align:center;padding:0 u(2)}
.ri svg{width:max(19px,u(28));height:max(19px,u(28));flex:none}
.ri.wi{height:u(96);min-height:52px}
.ri .rimg{width:max(36px,u(56));height:max(36px,u(56));object-fit:contain;border-radius:8px;flex:none}
.ri .rfb{display:contents}
.ri .rfb svg{display:block}
.ri.on{background:#f5f5f5;color:#333}
.ri.on:before{content:"";position:absolute;left:0;top:0;bottom:0;width:max(2px,u(4));background:#e14646}
#panel{flex:1;min-width:0;overflow-y:auto;background:#f5f5f5;padding:u(12);overscroll-behavior:contain}
.card{background:#fff;border-radius:u(8);margin-bottom:u(12);overflow:hidden}
.cat[hidden],#results[hidden],[hidden]{display:none!important}
.ch{height:u(46);display:flex;align-items:center;justify-content:space-between;padding:0 u(12) 0 u(7);border-bottom:1px solid #f2f2f2}
.ch h2{font-size:max(12.5px,u(15.5));font-weight:500;color:#333;line-height:1.2}
.all{display:flex;align-items:center;gap:max(4px,u(8));border:0;background:none;font:inherit;font-size:max(10px,u(12.5));color:#a9a9a9;cursor:pointer;padding:6px 0 6px 10px}
.all svg{width:max(6px,u(8));height:max(10px,u(14))}
.tg{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding-top:u(14)}
.tile{min-width:0;display:flex;flex-direction:column;align-items:center;padding:0 u(6) u(22);text-decoration:none;color:#333}
.ti{display:block;width:100%;aspect-ratio:1/1;background:#fafafa;overflow:hidden;flex:none}
.ti img{display:block;width:100%;height:100%;object-fit:contain}
.tl{margin-top:u(13);width:94%;font-size:max(10.5px,u(10.5));line-height:1.2;text-align:center;color:#333;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;letter-spacing:.01em}
.tla{display:flex;flex-direction:column;align-items:center;width:100%;text-decoration:none;color:inherit}
.ta{display:grid;grid-template-columns:1fr 1fr;gap:max(4px,u(6));width:94%;margin-top:u(9)}
.ac,.aw{display:flex;align-items:center;justify-content:center;gap:5px;min-width:0;height:max(32px,u(36));border:0;border-radius:3px;color:#fff;font:inherit;font-weight:600;font-size:max(10.5px,u(10.5));line-height:1;letter-spacing:.02em;white-space:nowrap;cursor:pointer;text-decoration:none;padding:0 4px}
.aw span{overflow:hidden;text-overflow:ellipsis;min-width:0}
@media(max-width:480px){.ta{grid-template-columns:minmax(0,1fr);width:92%}}
.ac{background:#0b1c30}
.ac.ok{background:#1e9e4a}
.aw{background:#25d366}
.aw svg{flex:none;width:max(14px,u(15));height:max(14px,u(15))}
.rt{display:flex;align-items:center;justify-content:center;gap:4px;margin-top:u(5);line-height:1}
.st{display:inline-block;font-size:max(13px,u(14));letter-spacing:1px;line-height:1}
.st::before{content:"\2605\2605\2605\2605\2605";background:linear-gradient(90deg,#f5a623 calc(var(--r)/5*100%),#d4d4d4 0);-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent}
.rc{font-size:max(10.5px,u(11));color:#777}
html.dark .st::before{background:linear-gradient(90deg,#f5a623 calc(var(--r)/5*100%),#555 0);-webkit-background-clip:text;background-clip:text}
html.dark .rc{color:#9a9a9a}
.pr{margin-top:u(6);font-size:max(11.5px,u(12.5));font-weight:700;color:#e14646;text-align:center;line-height:1.2}
.pr s{color:#9a9a9a;font-weight:400;font-size:.85em;margin-left:4px}
.empty{padding:u(30) u(16);text-align:center;font-size:13px;color:#777;line-height:1.5}
.empty a{color:#e14646;font-weight:500}
.ib{padding:u(16) u(16) u(14);font-size:13px;line-height:1.55;color:#555}
.ib h2{font-size:15px;font-weight:500;color:#333;line-height:1.3;margin-bottom:6px}
.ib p{margin-bottom:8px}
.ib a{color:#c93a3a}
.ib.age{background:#fff8e6}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:4px}
.btn{display:inline-block;padding:9px 14px;border-radius:999px;text-decoration:none;font-weight:500;font-size:13px;color:#fff!important}
.btn.dark{background:#0b1c30}.btn.wa{background:#25d366}
.chips{list-style:none;display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}
.chips li{border:1px solid #e5e5e5;border-radius:999px;padding:3px 10px;font-size:12px;color:#555}
details{border-bottom:1px solid #f0f0f0;padding:9px 0}
details:last-child{border-bottom:0}
summary{cursor:pointer;font-weight:500;color:#333;font-size:13.5px}
details p{margin:6px 0 0}
.plist{list-style:none;margin-top:8px;columns:1}
.plist li{padding:4px 0;font-size:12.5px}
.fine{font-size:11px;line-height:1.5;color:#999;text-align:center;padding:4px u(10) u(16)}
.bd{position:absolute;top:max(3px,u(8));left:calc(50% + max(4px,u(8)));min-width:max(15px,u(22));height:max(15px,u(22));padding:0 4px;border-radius:99px;background:#e14646;color:#fff;font-size:max(9px,u(12));font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 1.5px #fff}
.callbar{max-height:80px;overflow:hidden;transition:max-height .25s ease,padding .25s ease,opacity .2s ease}.callbar.is-hidden{max-height:0;padding-top:0;padding-bottom:0;opacity:0;pointer-events:none}
.callbar{flex:none;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:max(7px,u(8)) max(10px,u(14));background:#0b1c30;color:#fff}
.callbar a{text-decoration:none;color:#fff;font-weight:700;display:inline-flex;align-items:center;gap:7px;white-space:nowrap}
.callbar .cn{font-size:max(16px,u(18));letter-spacing:.02em}
.callbar .cw{background:#25D366;border-radius:999px;padding:6px 12px;font-size:max(12px,u(13))}
.callbar svg{width:18px;height:18px;fill:none;stroke:#fff;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.top .brand{flex:none;padding:0;background:transparent;white-space:nowrap}.top .brand span{font-size:max(15px,u(18))}
.xmas{overflow:hidden;max-height:160px;transition:max-height .25s ease,padding .25s ease,opacity .2s ease}.xmas.gone{max-height:0;padding-top:0;padding-bottom:0;opacity:0}
#types{position:sticky;top:-12px;margin:-12px -12px 10px;z-index:6;display:flex;gap:8px;overflow-x:auto;padding:10px 12px;background:#fff;border-bottom:1px solid #e3e6ea;transition:transform .25s ease}#types.gone{transform:translateY(-120%)}
.tc{flex:1 0 76px;display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 4px;border:1.5px solid #e3e6ea;border-radius:10px;background:#fff;color:#0b1c30;font:500 12px Roboto,sans-serif;cursor:pointer}
.tc img{width:44px;height:44px;object-fit:contain;background:#fafafa;border-radius:8px}.tc.on{border-color:#0b1c30;background:#eef2f7}.tc.on span{font-weight:700}
html.dark #types{background:#161616;border-color:#2a2a2a}html.dark .tc{background:#161616;color:#eee;border-color:#3a3a3a}html.dark .tc.on{border-color:#8fb0d8;background:#22303f}
.xmas{flex:none;display:flex;align-items:center;justify-content:center;gap:max(8px,u(10));padding:max(7px,u(9)) max(10px,u(14));background:linear-gradient(90deg,#b3121f,#d92b2b 50%,#0f7a3d);color:#fff;text-align:center;border-bottom:2px solid #f2c94c}
.xmas p{margin:0;font-size:max(12px,u(13.5));line-height:1.3}
.xmas b{font-weight:700;letter-spacing:.02em}
.xmas span{font-size:max(16px,u(19));line-height:1}
.brand{flex:none;display:flex;align-items:center;gap:10px;padding:max(8px,u(12)) max(12px,u(16)) 0;text-decoration:none;color:#0b1c30;background:#fff}
.brand img{width:max(30px,u(40));height:max(30px,u(40));border-radius:50%;object-fit:cover;display:block}
.brand span{font-size:max(17px,u(24));font-weight:700;letter-spacing:.01em;line-height:1}
.brand b{color:#e14646}
.top{display:flex;align-items:center;gap:calc(var(--u)*10)}
.top .search{flex:1;min-width:0}
.cartb{position:relative;flex:none;width:max(40px,u(47));height:max(40px,u(47));border:0;border-radius:u(8);background:#f1f1f1;display:flex;align-items:center;justify-content:center;cursor:pointer}
.cartb svg{width:58%;height:58%}
.cartb .bd{top:-5px;left:auto;right:-5px}
#panel{padding-bottom:110px}
.fabs{position:fixed;right:16px;bottom:calc(18px + env(safe-area-inset-bottom,0px));z-index:40;display:flex;flex-direction:column;gap:12px}
.fab{display:flex;align-items:center;justify-content:center;width:56px;height:56px;border-radius:50%;box-shadow:0 3px 10px rgba(0,0,0,.28);text-decoration:none}
.fab svg{width:52%;height:52%}
.fab-wa{background:#25d366}.fab-call{background:#0b1c30}
.fab-logo{position:fixed;left:16px;bottom:calc(18px + env(safe-area-inset-bottom,0px));z-index:40;background:#fff;overflow:hidden;border:2px solid #fff}
.fab-logo img{width:100%;height:100%;object-fit:cover;display:block}
#sheet{position:absolute;inset:0;z-index:50;display:flex;flex-direction:column;justify-content:flex-end;background:rgba(0,0,0,.45)}
.sh{background:#fff;border-radius:14px 14px 0 0;max-height:78%;display:flex;flex-direction:column;padding-bottom:env(safe-area-inset-bottom,0px)}
.shh{display:flex;justify-content:space-between;align-items:center;padding:14px 16px;border-bottom:1px solid #f2f2f2;font-size:15px;font-weight:500}
.shh button{border:0;background:none;font-size:26px;line-height:1;color:#999;cursor:pointer;padding:0 4px}
#ci{overflow-y:auto}
.ci{display:flex;align-items:center;gap:12px;padding:10px 16px;border-bottom:1px solid #f5f5f5}
.ci img{width:46px;height:46px;object-fit:contain;background:#fafafa;flex:none}
.ci div{flex:1;min-width:0;font-size:13px;line-height:1.35}
.ci b{font-weight:500;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ci span{color:#888;font-size:12px}
.ci button{border:0;background:none;color:#b33;font-size:12px;cursor:pointer;padding:8px}
#ce{padding:30px 16px;text-align:center;color:#888;font-size:13px}
#cf{padding:12px 16px 14px;border-top:1px solid #f2f2f2}
.tot{display:flex;justify-content:space-between;font-size:14px;margin-bottom:10px}
#cw{display:block;text-align:center;background:#25d366;color:#fff;text-decoration:none;font-weight:500;font-size:13px;letter-spacing:.04em;padding:12px;border-radius:8px}
.themeb{position:relative;flex:none;width:max(40px,u(47));height:max(40px,u(47));border:0;border-radius:u(8);background:#f1f1f1;display:flex;align-items:center;justify-content:center;cursor:pointer}
.themeb svg{width:54%;height:54%;fill:none;stroke:#636363;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.themeb .sun{display:none}
html.dark .themeb .sun{display:block}html.dark .themeb .moon{display:none}
html.dark{color-scheme:dark}
html.dark body,html.dark .app,html.dark .top,html.dark .brand,html.dark #rail,html.dark .card,html.dark .sh,html.dark .fab-logo{background:#161616}
html.dark #panel{background:#0c0c0c}
html.dark .ri{color:#a8a8a8}
html.dark .ri.on{background:#242424;color:#f0f0f0}
html.dark .ri svg[stroke]{stroke:#d8d8d8}
html.dark .brand{color:#f2f2f2}
html.dark .search,html.dark .cartb,html.dark .themeb{background:#262626}
html.dark .search input{color:#eee}
html.dark .search input::placeholder{color:#8a8a8a}
html.dark .cartb svg,html.dark .themeb svg{stroke:#d0d0d0}
html.dark .cartb svg [stroke]{stroke:#d0d0d0}
html.dark .cartb svg circle{fill:#d0d0d0}
html.dark .ch{border-bottom-color:#2a2a2a}
html.dark .ch h2,html.dark .tile,html.dark .tl,html.dark summary,html.dark .ib h2,html.dark .shh,html.dark .tot{color:#ececec}
html.dark .ib,html.dark .chips li,html.dark .empty,html.dark .ci span,html.dark #ce{color:#b5b5b5}
html.dark .ib a{color:#ff8a8a}
html.dark .ib.age{background:#2b2512}
html.dark .chips li{border-color:#3a3a3a}
html.dark details,html.dark .shh,html.dark .ci,html.dark #cf{border-color:#2a2a2a}
html.dark .fine{color:#8a8a8a}
html.dark .shh button{color:#aaa}
html.dark .ci img{background:#fff}
html.dark .pr s{color:#8a8a8a}
html.dark .btn.dark,html.dark .ac,html.dark .fab-call{background:#2f4a6b}
html.dark .fab-logo{border-color:#161616}
@media(min-width:541px){html.dark body{background:#161616}}
@media(min-width:541px){body{background:#fff}.app{width:100vw}.tg{grid-template-columns:repeat(auto-fill,minmax(170px,1fr))}}
"""
import re as _re
def _css(s):
    s = _re.sub(r"u\((-?[\d.]+)\)", lambda m: f"calc(var(--u)*{m.group(1)})", s)
    return s
# Text sizes in the reference screenshot are tiny (about 4-5 px on a 360 px phone), so every font-size above has a
# small readable minimum. Set EXACT_TEXT = True to drop those minimums and get the reference's text size exactly.
EXACT_TEXT = True
if EXACT_TEXT:
    CSS = _re.sub(r"font-size:max\([\d.]+px,\s*(u\([\d.]+\))\)", r"font-size:\1", CSS)
CSS = _css(CSS)

HOME_TITLE = (SITE_SETTINGS.get("home_title") or "").strip() or "Buy Vapes in Kilimani, Nairobi | 15-30 Min Fast Delivery"
HOME_DESC = (SITE_SETTINGS.get("home_description") or "").strip() or "Buy vapes online in Kilimani, Nairobi with fast 15-30 min delivery. ✅ Pay on delivery. Shop Lost Mary, Elfbar, Solobar, Al Fakher & more — order via WhatsApp."

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta content="width=device-width, initial-scale=1.0, viewport-fit=cover" name="viewport"/>
<meta name="theme-color" content="#ffffff"/>
<script>try{if(localStorage.getItem("kv-theme")==="dark")document.documentElement.classList.add("dark")}catch(e){}</script>
<title>__HOME_TITLE__</title>
<meta name="description" content="__HOME_DESC__"/>
<link rel="canonical" href="__SITE_ROOT__/index.html"/>
<meta property="og:type" content="website"/>
<meta property="og:site_name" content="Kilimani E-cigs"/>
<meta property="og:title" content="__SHARE_TITLE__"/>
<meta property="og:description" content="__SHARE_DESC__"/>
<meta property="og:url" content="__SITE_ROOT__/index.html"/>
<meta property="og:image" content="__SHARE_IMAGE__"/>
<meta property="og:image:width" content="800"/>
<meta property="og:image:height" content="800"/>
<meta name="twitter:card" content="summary_large_image"/>
<meta name="twitter:title" content="__SHARE_TITLE__"/>
<meta name="twitter:description" content="__SHARE_DESC__"/>
<meta name="twitter:image" content="__SHARE_IMAGE__"/>
<meta name="geo.region" content="KE-30"/>
<meta name="geo.placename" content="Kilimani, Nairobi"/>
<meta name="geo.position" content="__GEO_LAT__;__GEO_LNG__"/>
<meta name="ICBM" content="__GEO_LAT__, __GEO_LNG__"/>
__FAVICON_TAGS__
<script type="application/ld+json">__ITEM_LIST_JSON__</script>
<script type="application/ld+json">__LOCAL_BUSINESS_JSON__</script>
<script type="application/ld+json">__FAQ_JSON__</script>
<link rel="preconnect" href="https://fonts.googleapis.com"/><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet"/>
<style>__CSS__</style>
</head>
<body>
<div class="app">
<h1 class="sr">Buy Vapes in Kilimani, Nairobi &mdash; 15-30 Min Fast Delivery</h1>
<div class="xmas" role="note"><span aria-hidden="true">&#127876;</span><p><b>Merry Christmas!</b> Order 2, get <b>FREE delivery</b> around Kilimani. Other areas? <a href="https://wa.me/254118174145?text=Hi%2C%20I%27d%20like%20to%20ask%20about%20Christmas%20offers" target="_blank" rel="noopener" style="color:#fff;text-decoration:underline;font-weight:700">WhatsApp us for Christmas offers</a>.</p><span aria-hidden="true">&#127873;</span></div>
<div class="top"><a class="brand" id="t-brand" href="#__DEFAULT__" aria-label="Kilimani Vapes home"><span>Kilimani <b>Vapes</b></span></a><form class="search" role="search" id="sf" onsubmit="return false">__SEARCH_SVG__<input id="q" type="search" placeholder="Search..." aria-label="Search vapes by flavor or brand" autocomplete="off" enterkeyhint="search"/></form><button class="themeb" id="t-theme" type="button" aria-label="Switch to dark mode" aria-pressed="false"><svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z"/></svg><svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.500v2.500M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300l1.800 1.800M16.900 16.900l1.800 1.800M5.300 18.700l1.800-1.800M16.900 7.100l1.800-1.800"/></svg></button><button class="cartb" id="t-cart" type="button" aria-label="Open cart">__T_CART__<i class="bd" id="cb" hidden>0</i></button></div>
<div class="body">
<nav id="rail" aria-label="Categories">__RAIL__</nav>
<main id="panel">
__PANELS__
<div id="results" hidden></div>
__INFO__
</main>
</div>
<div class="fabs"><a class="fab fab-call" href="tel:+254118174145" aria-label="Call us">__T_CALL__</a><a class="fab fab-wa" href="__WA_URL__" target="_blank" rel="noopener" aria-label="Chat on WhatsApp">__WA_ICON__</a></div>
<div id="sheet" hidden><div class="sh" role="dialog" aria-label="Your cart"><div class="shh"><span>Your Cart</span><button type="button" id="cx" aria-label="Close cart">&times;</button></div><div id="ci"></div><div id="ce">Your cart is empty.</div><div id="cf" hidden><div class="tot"><span>Total</span><b id="ct">KES 0</b></div><a id="cw" href="#" target="_blank" rel="noopener">CHECKOUT VIA WHATSAPP</a></div></div></div>
</div>
<script>
(function () {
  var D = __DATA__, BRAND_SLUG = __BRAND_SLUG__, DEFAULT = "__DEFAULT__", WA = '254118174145', KEY = 'kilimani_cart';
  var byK = {}; D.forEach(function (d) { byK[d.k] = d; });
  var $ = function (id) { return document.getElementById(id); };
  var panel = $('panel'), rail = $('rail'), res = $('results'), q = $('q');
  var cats = [].slice.call(document.querySelectorAll('.cat')), items = [].slice.call(rail.querySelectorAll('.ri'));
  var cur = DEFAULT;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function money(n) { return 'KES ' + Number(n || 0).toLocaleString('en-US'); }
  function sGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function sSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  function mark(slug) {
    items.forEach(function (a) { var on = a.dataset.cat === slug; a.classList.toggle('on', on); if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
    var el = rail.querySelector('.ri.on'); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  }
  function selectCat(slug, keepHash) {
    if (!$('cat-' + slug)) slug = DEFAULT;
    cur = slug;
    cats.forEach(function (c) { c.hidden = c.id !== 'cat-' + slug; });
    res.hidden = true; res.innerHTML = '';
    mark(slug); panel.scrollTop = 0;
    if (!keepHash) { try { history.replaceState(null, '', '#' + slug); } catch (e) {} }
  }
  var WA_ICON = '__WA_ICON__';
  function stars(d) {
    if (!(d.r && d.c)) return '';
    return '<span class="rt"><span class="st" style="--r:' + d.r + '" role="img" aria-label="Rated ' + d.r + ' out of 5 from ' + d.c + ' review' + (d.c === 1 ? '' : 's') + '"></span><span class="rc">' + d.r + ' (' + d.c + ')</span></span>';
  }
  function tile(d) {
    var fl = d.f && !d.m ? ' (' + d.f + ')' : '';
    var wa = 'https://wa.me/' + WA + '?text=' + encodeURIComponent("Hi, I'd like to order:\n1 x " + d.n + fl + (d.p ? ' - ' + money(d.p) : ''));
    return '<div class="tile" data-k="' + d.k + '"><a class="tla" href="products/' + esc(d.s) + '.html"><span class="ti">' + (d.i ? '<img src="' + esc(d.i) + '" alt="' + esc(d.n) + '" width="180" height="180" loading="lazy" decoding="async" onerror="this.style.opacity=0">' : '') + '</span><span class="tl">' + esc(d.n) + '</span>' + stars(d) + (d.p ? '<span class="pr">' + money(d.p) + (d.o && d.o > d.p ? '<s>' + money(d.o) + '</s>' : '') + '</span>' : '') + '</a><div class="ta"><button type="button" class="ac" data-add="' + d.k + '">Add to cart</button><a class="aw" href="' + esc(wa) + '" target="_blank" rel="noopener" aria-label="Order on WhatsApp">' + WA_ICON + '<span>WhatsApp</span></a></div></div>';
  }
  function showList(title, list) {
    cats.forEach(function (c) { c.hidden = true; });
    items.forEach(function (a) { a.classList.remove('on'); a.removeAttribute('aria-current'); });
    var body = list.length ? '<div class="tg">' + list.map(tile).join('') + '</div>'
      : '<div class="empty">No products match your search.<br><a href="custom-order.html">Order a custom vape instead &rarr;</a></div>';
    res.innerHTML = '<section class="card"><div class="ch"><h2>' + esc(title) + '</h2></div>' + body + '</section>';
    res.hidden = false; panel.scrollTop = 0;
  }
  function search() {
    var v = q.value.toLowerCase().trim();
    if (!v) { selectCat(cur, true); return; }
    var words = v.split(/\s+/);
    var list = D.filter(function (d) { return words.every(function (w) { return d.q.indexOf(w) > -1; }); });
    showList(list.length + ' result' + (list.length === 1 ? '' : 's') + ' for “' + q.value.trim() + '”', list);
  }
  q.addEventListener('input', search);
  q.addEventListener('keydown', function (e) { if (e.key === 'Enter') q.blur(); });

  rail.addEventListener('click', function (e) {
    var a = e.target.closest('.ri'); if (!a) return;
    e.preventDefault(); q.value = ''; selectCat(a.dataset.cat);
  });
  panel.addEventListener('click', function (e) {
    var b = e.target.closest('.all'); if (!b) return;
    if (b.dataset.go) { var s = b.dataset.go.split(':')[1]; q.value = ''; selectCat(s); return; }
    if (b.dataset.list) { showList(b.dataset.title, b.dataset.list.split(',').map(function (k) { return byK[k]; }).filter(Boolean)); }
  });
  ['t-brand'].forEach(function (id) { $(id).addEventListener('click', function (e) { e.preventDefault(); q.value = ''; selectCat(DEFAULT); panel.scrollTop = 0; }); });
  window.addEventListener('hashchange', function () { var h = location.hash.slice(1); if (h && $('cat-' + h)) { q.value = ''; selectCat(h, true); } });

  /* ---------- cart (same storage key + index scheme as the area pages) ---------- */
  var cart = [];
  try { var sv = sGet(KEY); if (sv) cart = JSON.parse(sv); } catch (e) { cart = []; }
  if (!Array.isArray(cart)) cart = [];
  function total() { return cart.reduce(function (s, c) { var d = byK[c.idx]; return s + (d && d.p ? d.p * c.qty : 0); }, 0); }
  function renderCart() {
    var n = cart.reduce(function (s, c) { return s + c.qty; }, 0);
    $('cb').textContent = n; $('cb').hidden = n === 0;
    if (!cart.length) { $('ci').innerHTML = ''; $('ce').hidden = false; $('cf').hidden = true; return; }
    $('ce').hidden = true; $('cf').hidden = false;
    $('ci').innerHTML = cart.map(function (c) {
      var d = byK[c.idx]; if (!d) return '';
      return '<div class="ci">' + (d.i ? '<img src="' + esc(d.i) + '" alt="">' : '') + '<div><b>' + esc(d.n) + '</b><span>' + c.qty + ' &times; ' + (d.p ? money(d.p) + ' = ' + money(d.p * c.qty) : 'price to confirm') + '</span></div><button type="button" data-rm="' + c.idx + '">Remove</button></div>';
    }).join('');
    $('ct').textContent = money(total());
    var lines = cart.map(function (c) {
      var d = byK[c.idx]; if (!d) return '';
      var fl = d.m ? ' (flavour to be confirmed)' : (d.f ? ' (' + d.f + ')' : '');
      return c.qty + ' x ' + d.n + fl + ' - ' + (d.p ? money(d.p) + ' each' : 'price to confirm');
    }).join('\n');
    $('cw').href = 'https://wa.me/' + WA + '?text=' + encodeURIComponent("Hi, I'd like to order:\n" + lines + '\n\nTotal: ' + money(total()));
  }
  $('ci').addEventListener('click', function (e) {
    var b = e.target.closest('[data-rm]'); if (!b) return;
    var i = cart.findIndex(function (c) { return c.idx === parseInt(b.dataset.rm, 10); });
    if (i > -1) cart.splice(i, 1);
    sSet(KEY, JSON.stringify(cart)); renderCart();
  });
  $('t-cart').addEventListener('click', function () { renderCart(); $('sheet').hidden = false; });
  $('cx').addEventListener('click', function () { $('sheet').hidden = true; });
  $('sheet').addEventListener('click', function (e) { if (e.target === $('sheet')) $('sheet').hidden = true; });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') $('sheet').hidden = true; });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-add]'); if (!b) return;
    var k = parseInt(b.dataset.add, 10), c = cart.find(function (x) { return x.idx === k; });
    if (c) c.qty += 1; else cart.push({ idx: k, qty: 1 });
    sSet(KEY, JSON.stringify(cart)); renderCart();
    b.textContent = 'Added \u2713'; b.classList.add('ok');
    clearTimeout(b._t); b._t = setTimeout(function () { b.textContent = 'Add to cart'; b.classList.remove('ok'); }, 1200);
  });

  /* ---------- start state: #slug, or ?brand= from a product page breadcrumb ---------- */
  var h = location.hash.slice(1), pb = new URLSearchParams(location.search).get('brand');
  if (pb && BRAND_SLUG[pb]) selectCat(BRAND_SLUG[pb], true);
  else if (h && $('cat-' + h)) selectCat(h, true);
  renderCart();
  /* ---------- type filter (Disposable / Pods / Pod kits) + hide-on-scroll header ---------- */
  var T = 'all', TN = {disp: 'Disposable vapes', pod: 'Replacement pods', kit: 'Pod kits'};
  function typeImg(t) { for (var i = 0; i < D.length; i++) { if ((t === 'all' || D[i].t === t) && D[i].i) return D[i].i; } return ''; }
  var tb = document.createElement('div'); tb.id = 'types'; tb.setAttribute('role', 'group'); tb.setAttribute('aria-label', 'Shop by type');
  [['all', 'All types'], ['disp', 'Disposable'], ['pod', 'Pods'], ['kit', 'Pod kits']].forEach(function (x) {
    var b = document.createElement('button'); b.type = 'button'; b.className = 'tc' + (x[0] === 'all' ? ' on' : ''); b.dataset.t = x[0];
    var im = document.createElement('img'); im.src = typeImg(x[0]); im.alt = ''; im.width = 44; im.height = 44; im.onerror = function () { im.style.visibility = 'hidden'; };
    var sp = document.createElement('span'); sp.textContent = x[1]; b.appendChild(im); b.appendChild(sp); tb.appendChild(b);
  });
  panel.insertBefore(tb, panel.firstChild);
  function brandOf() { if (['featured', 'all', 'others'].indexOf(cur) > -1) return null; var a = rail.querySelector('[data-cat="' + cur + '"]'); return a ? a.textContent.trim() : null; }
  function applyType() {
    Array.prototype.forEach.call(tb.querySelectorAll('.tc'), function (b) { b.classList.toggle('on', b.dataset.t === T); b.setAttribute('aria-pressed', b.dataset.t === T); });
    q.value = '';
    if (T === 'all') { selectCat(cur, true); return; }
    var b = brandOf();
    showList(TN[T] + (b ? ' \u00b7 ' + b : ''), D.filter(function (d) { return d.t === T && (!b || d.b === b || (d.b || '').indexOf(b) === 0); }));
  }
  tb.addEventListener('click', function (e) { var b = e.target.closest('.tc'); if (!b) return; T = b.dataset.t; applyType(); });
  rail.addEventListener('click', function () { if (T !== 'all') applyType(); });
  var hideEls = document.querySelectorAll('.xmas, #types'), lastY = 0;
  panel.addEventListener('scroll', function () {
    var y = panel.scrollTop;
    if (y > lastY + 6 && y > 60) Array.prototype.forEach.call(hideEls, function (e) { e.classList.add('gone'); });
    else if (y < lastY - 6 || y < 20) Array.prototype.forEach.call(hideEls, function (e) { e.classList.remove('gone'); });
    lastY = y;
  }, { passive: true });

})();
</script>
<script>(function(){var p=document.getElementById('panel'),c=document.querySelector('.callbar');if(!p||!c)return;var h=false;
/* phone-number bar hides once you scroll down the list; comes back when you are at the very top */
p.addEventListener('scroll',function(){var t=p.scrollTop;if(!h&&t>40){h=true;c.classList.add('is-hidden');}else if(h&&t<5){h=false;c.classList.remove('is-hidden');}},{passive:true});})();</script>
<script>(function(){var b=document.getElementById('t-theme');if(!b)return;var h=document.documentElement,m=document.querySelector('meta[name="theme-color"]');
function sync(){var d=h.classList.contains('dark');b.setAttribute('aria-pressed',d?'true':'false');b.setAttribute('aria-label',d?'Switch to light mode':'Switch to dark mode');if(m)m.setAttribute('content',d?'#161616':'#ffffff');}
sync();b.addEventListener('click',function(){h.classList.toggle('dark');try{localStorage.setItem('kv-theme',h.classList.contains('dark')?'dark':'light')}catch(e){}sync();});})();</script>
</body>
</html>
"""

out = (TEMPLATE
    .replace("__CSS__", CSS).replace("PHONE_TEL_X", PHONE_TEL).replace("PHONE_LOCAL_X", PHONE_LOCAL)
    .replace("__SITE_ROOT__", SITE_ROOT)
    .replace("__ITEM_LIST_JSON__", json.dumps(item_list, ensure_ascii=False))
    .replace("__LOCAL_BUSINESS_JSON__", json.dumps(local_business_ld(SITE_ROOT), ensure_ascii=False))
    .replace("__FAQ_JSON__", json.dumps(FAQ_LD, ensure_ascii=False))
    .replace("__GEO_LAT__", str(BIZ["lat"])).replace("__GEO_LNG__", str(BIZ["lng"]))
    .replace("__HOME_TITLE__", esc(HOME_TITLE)).replace("__HOME_DESC__", esc(HOME_DESC))
    .replace("__SHARE_TITLE__", esc(SHARE_TITLE)).replace("__SHARE_DESC__", esc(SHARE_DESC)).replace("__SHARE_IMAGE__", esc(SHARE_IMAGE))
    .replace("__FAVICON_TAGS__", FAVICON_TAGS)
    .replace("__SEARCH_SVG__", SEARCH_SVG)
    .replace("__RAIL__", rail_html)
    .replace("__PANELS__", panels_html)
    .replace("__INFO__", info_html)
    .replace("__T_CART__", TAB_ICONS["cart"].replace("#636363", "#333"))
    .replace("__T_CALL__", TAB_ICONS["call"].replace("#636363", "#fff")).replace("__LOGO_URL__", FAVICON_URL)
    .replace("__WA_URL__", WA_URL)
    .replace("__WA_ICON__", WA_ICON)
    .replace("__DEFAULT__", DEFAULT_CAT)
    .replace("__BRAND_SLUG__", brand_slug_js)
    .replace("__DATA__", data_js)
)
with open("../site/index.html", "w") as f:
    f.write(out)

print("index.html written")


# ---- every page: 18+ age gate script + footer notice (also covers the hand-made pages) ----
import glob
NOTICE = '<p class="age-notice" style="text-align:center;font-size:12px;color:#777;padding:12px 16px 20px;margin:0">18+ only. Our products contain nicotine, which is addictive. Not for sale to anyone under 18, and not suitable for pregnant or breastfeeding women. Not a smoking cessation product.</p>'
for path in glob.glob("../site/**/*.html", recursive=True):
    rel = os.path.relpath(path, "../site")
    prefix = "../" * rel.count(os.sep)
    s = open(path, encoding="utf-8").read()
    s = re.sub(r'<script src="[^"]*age-gate\.js" defer></script>\n?', "", s)
    s = re.sub(r'<p class="age-notice".*?</p>\n?', "", s, flags=re.S)
    # hand-made pages that still carry the old text logo get the current one
    s = re.sub(r'<a href="([^"]*)" class="brandbar[^"]*">.*?</a>', lambda m: brand_logo_html(m.group(1)), s, flags=re.S)
    s = s.replace("</footer>", NOTICE + "\n</footer>", 1)
    open(path, "w", encoding="utf-8").write(s)


# ---- clean URLs: no ".html" in links, canonicals or the sitemap ----
import subprocess, sys
subprocess.run([sys.executable, "clean_urls.py"], check=True)

# ---- custom 404 page: homepage + recommended vapes ----
subprocess.run([sys.executable, "make_404.py"], check=True)
