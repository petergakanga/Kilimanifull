import json, re, os, html

# always run relative to this folder so output lands in ../site no matter where it is launched from
os.chdir(os.path.dirname(os.path.abspath(__file__)))

SITE_ROOT = "https://www.kilimanivapes.co.ke"

def abs_img(v):
    """Image value (full URL, or a site path like images/x.webp, maybe prefixed ../) -> absolute URL."""
    v = (v or "").strip()
    if not v or v.startswith(("http://", "https://")):
        return v
    return SITE_ROOT + "/" + re.sub(r"^(\.\./)+", "", v).lstrip("/")
OUT_DIR = "../site"
PRODUCTS_DIR = os.path.join(OUT_DIR, "products")
ASSETS_DIR = os.path.join(OUT_DIR, "assets")
os.makedirs(PRODUCTS_DIR, exist_ok=True)
os.makedirs(ASSETS_DIR, exist_ok=True)


with open("products.json") as f:
    ALL_PRODUCTS = json.load(f)

# Only products marked Published: true get a page, appear in the catalog, sitemap, etc.
# Set Published: false to hide a product (e.g. while waiting for a real photo) without deleting it.
PRODUCTS = [p for p in ALL_PRODUCTS if p.get("Published", True)]
UNPUBLISHED_COUNT = len(ALL_PRODUCTS) - len(PRODUCTS)

def slugify(name):
    s = name.lower()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_-]+", "-", s).strip("-")
    return s[:70].rstrip("-") or "product"

# Clean addresses: /products/<product-name>. Only if two products have the same name does the
# second one get "-2", the third "-3" ... (no random codes).
_used_slugs = set()
for p in PRODUCTS:
    base = slugify(p["Product Name"])
    slug, n = base, 2
    while slug in _used_slugs:
        slug = f"{base}-{n}"
        n += 1
    _used_slugs.add(slug)
    p["slug"] = slug

# ---- computed fields shared across product cards, detail pages, and JS ----
for p in PRODUCTS:
    p["InStock"] = not bool(p.get("Notes") and "Out of Stock" in p["Notes"])
    p["ShortCode"] = (p.get("SKU") or "")[-6:].upper()

# ---- customer reviews (real ones only; add them with source/add_review.py or reviews.json) ----
REVIEWS_BY_SKU = {}

def apply_reviews(products):
    """Load reviews.json, remember each product's reviews, and set Rating / Rating Count from them."""
    global REVIEWS_BY_SKU
    try:
        with open("reviews.json", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = []
    by_sku = {}
    for r in data:
        try:
            rating = int(r["rating"])
            sku, author, text = r["sku"], str(r["author"]).strip(), str(r["text"]).strip()
        except (KeyError, ValueError, TypeError):
            continue
        if not (1 <= rating <= 5 and sku and author and text):
            continue
        by_sku.setdefault(sku, []).append({"rating": rating, "author": author, "text": text,
                                           "date": str(r.get("date") or ""), "source": str(r.get("source") or "")})
    for sku in by_sku:
        by_sku[sku].sort(key=lambda r: r["date"], reverse=True)
    REVIEWS_BY_SKU = by_sku
    for p in products:
        rs = by_sku.get(p["SKU"], [])
        if rs:
            p["Rating"] = round(sum(r["rating"] for r in rs) / len(rs), 1)
            p["Rating Count"] = len(rs)

apply_reviews(PRODUCTS)

# sanity check: no duplicate slugs
slugs = [p["slug"] for p in PRODUCTS]
assert len(slugs) == len(set(slugs)), "duplicate slugs found"

# ---- original per-product description paragraphs ----
# Written fresh from each product's own spec data (brand, puffs, nicotine, battery, capacity) —
# not copied from vapezone.co.ke or any other source. Templates rotate deterministically per
# product (via SKU hash) so descriptions vary across the catalog instead of reading identically.

_OPENERS = [
    "The {name} is a {puff_phrase} disposable vape from {brand}, popular with vapers across Kilimani who want {value_phrase}.",
    "Looking for {value_phrase} in Kilimani? The {name} from {brand} is built for exactly that, offering {puff_phrase} in a single device.",
    "{brand}'s {name} has become one of the go-to picks for Kilimani vapers who want {puff_phrase} without the hassle of refills.",
    "For vapers in Kilimani after {puff_phrase}, the {name} is a straightforward, no-fuss option from {brand}.",
    "Buy the {name} in Kilimani and you're getting {puff_phrase} from {brand}, delivered straight to you the same day.",
]
_DETAIL_SENTENCES = [
    "It's built around a {nicotine} nicotine salt formula for a smooth, satisfying throat hit, {battery_phrase}{capacity_phrase}.",
    "Inside, you get {nicotine} nicotine salt {battery_phrase}{capacity_phrase}, tuned for consistent flavor from first puff to last.",
    "{battery_phrase_cap}{capacity_phrase}, it's designed to hold up to daily use with {nicotine} nicotine salt for a familiar, reliable hit.",
]
_FLAVOR_SENTENCES = [
    "The {flavor} profile is one of the most requested flavors we deliver in Kilimani.",
    "{flavor} gives it a distinct character that keeps regulars coming back for more.",
]
_CLOSERS = [
    "Order via WhatsApp and it'll be with you in 15-30 minutes anywhere in Kilimani.",
    "It's in stock and ready to go — message us on WhatsApp and expect it in roughly 15-30 minutes across Kilimani.",
    "We keep it in stock for fast Kilimani delivery — WhatsApp us and it's usually at your door within 15-30 minutes.",
]
_CLOSERS_OOS = [
    "It's currently out of stock, but message us on WhatsApp and we'll let you know as soon as it's back.",
    "We're waiting on restock for this one — ask us on WhatsApp and we'll give you an honest ETA.",
]

def generate_description_parts(p):
    idx = sum(p["SKU"].encode()) if p.get("SKU") else 0
    name = p["Product Name"]
    brand = p.get("Brand/Line") or "this brand"
    puff = p.get("Puff Count")
    puff_phrase = f"up to {puff} puffs" if puff else "long-lasting performance"
    disc = p.get("Discount %")
    value_phrase = "a long-lasting, budget-friendly vape" if disc else "a reliable, well-made disposable vape"

    nicotine_raw = p.get("Nicotine") or "5%"
    nicotine = re.sub(r"\bsalt\b", "", nicotine_raw, flags=re.I).strip()
    nicotine = re.sub(r"\s{2,}", " ", nicotine)
    battery = p.get("Battery")
    battery_phrase = f"backed by a {battery} battery" if battery else "built for all-day use"
    battery_phrase_cap = battery_phrase[0].upper() + battery_phrase[1:]
    capacity = p.get("E-Liquid Capacity")
    capacity_phrase = f" and a {capacity} pod" if capacity else ""

    is_pods = "replacement" in name.lower() and "pod" in name.lower()
    if is_pods:
        sentences = [f"{name} are replacement pods for Vapengin devices" + (f", with {puff_phrase} each" if puff else "") + ".",
                     f"Each pod has {nicotine} nicotine salt.",
                     "Pods only: the device and battery are not included, so you need a matching Vapengin device to use them."]
        opts = p.get("Flavor Options") or []
        if opts:
            sentences.append(f"Choose from {len(opts)} flavours: " + ", ".join(opts) + ".")
        sentences.append(_CLOSERS[idx % len(_CLOSERS)] if p["InStock"] else _CLOSERS_OOS[idx % len(_CLOSERS_OOS)])
        return sentences

    opener = _OPENERS[idx % len(_OPENERS)].format(
        name=name, brand=brand, puff_phrase=puff_phrase, value_phrase=value_phrase
    )
    detail = _DETAIL_SENTENCES[idx % len(_DETAIL_SENTENCES)].format(
        nicotine=nicotine, battery_phrase=battery_phrase, battery_phrase_cap=battery_phrase_cap, capacity_phrase=capacity_phrase
    )
    sentences = [opener, detail]

    flavor = p.get("Flavor")
    if flavor and "options" not in flavor.lower() and "flavours" not in flavor.lower():
        sentences.append(_FLAVOR_SENTENCES[idx % len(_FLAVOR_SENTENCES)].format(flavor=flavor))

    opts = p.get("Flavor Options") or []
    if opts:
        sentences.append(f"Choose from {len(opts)} flavours: " + ", ".join(opts) + ".")

    if p["InStock"]:
        sentences.append(_CLOSERS[idx % len(_CLOSERS)])
    else:
        sentences.append(_CLOSERS_OOS[idx % len(_CLOSERS_OOS)])

    return sentences

def generate_description(p):
    return " ".join(generate_description_parts(p))

def detail_bullets(p):
    """Product page 'details' as short bullet points (never a paragraph).
    Uses the points typed in the admin (Details); otherwise builds them from the product's own data."""
    if p.get("Details"):
        return [str(x).strip() for x in p["Details"] if str(x).strip()]
    name = p["Product Name"]
    b = []
    if "replacement" in name.lower() and "pod" in name.lower():
        b.append("Replacement pods only: the device and battery are not included")
    if p.get("Puff Count"):
        b.append(f"Up to {p['Puff Count']} puffs in one device")
    if p.get("Nicotine"):
        _nic = re.sub(r"\s{2,}", " ", re.sub(r"\bsalt\b", "", p["Nicotine"], flags=re.I)).strip()
        b.append(_nic + " nicotine salt")
    if p.get("Battery"):
        b.append(f"Battery: {p['Battery']}")
    if p.get("E-Liquid Capacity"):
        b.append(f"E-liquid capacity: {p['E-Liquid Capacity']}")
    if p.get("Charging"):
        b.append(f"Charging: {p['Charging']}")
    opts = p.get("Flavor Options") or []
    fl = p.get("Flavor")
    if opts:
        b.append(f"{len(opts)} flavours to choose from")
    elif fl and "flavour" not in fl.lower() and "flavor" not in fl.lower() and "options" not in fl.lower():
        b.append(f"Flavour: {fl}")
    b.append("Fast delivery in Kilimani, usually 15-30 minutes" if p["InStock"]
             else "Currently out of stock: WhatsApp us for restock")
    return b

for p in PRODUCTS:
    p["Description"] = generate_description(p)
    p["DescriptionParts"] = generate_description_parts(p)
    if p.get("Details"):  # your own bullets also feed the Google/JSON-LD description
        _pts = [str(x).strip() for x in p["Details"] if str(x).strip()]
        p["Description"] = " ".join(x if x[-1] in ".!?" else x + "." for x in _pts)

WHATSAPP_NUMBER = "254118174145"
# Where the "Write a review" form on product pages sends reviews (the Django backend).
# "/api/reviews/submit/" works when Django serves the site. If the site is hosted somewhere else,
# set REVIEW_API_URL to the full address, e.g. https://admin.kilimanivapes.co.ke/api/reviews/submit/
REVIEW_API_URL = os.environ.get("REVIEW_API_URL", "/api/reviews/submit/")

FAVICON_URL = "https://res.cloudinary.com/dqevajg7c/image/upload/v1789069993/file_00000000272c820ea67fb3357f4e3ec0_pvgfmk.png"
FAVICON_TAGS = f"""<link rel="icon" type="image/png" href="{FAVICON_URL}"/>
<link rel="apple-touch-icon" href="{FAVICON_URL}"/>
<link rel="shortcut icon" href="{FAVICON_URL}"/>"""

# Shared styled brand wordmark: icon + two-tone "Kilimani" / "Vapes"
LOGO_CSS = """<style>
.kv-logo{display:inline-flex;align-items:center;gap:10px;text-decoration:none;line-height:1;font-family:"Hanken Grotesk","Inter",system-ui,sans-serif}
.kv-logo svg{display:block;width:40px;height:40px;flex:none}
.kv-logo .kv-name{display:flex;flex-direction:column;gap:5px}
.kv-logo .kv-top{font-weight:900;font-size:21px;letter-spacing:-.025em;color:#0b1c30;text-transform:uppercase}
.kv-logo .kv-bot{display:flex;align-items:center;gap:6px;font-weight:700;font-size:10px;letter-spacing:.46em;color:#4059aa;text-transform:uppercase}
.kv-logo .kv-bot:before,.kv-logo .kv-bot:after{content:"";height:2px;background:#4059aa;flex:1;min-width:6px;opacity:.55}
.kv-logo .kv-bot:after{display:none}
</style>"""

LOGO_MARK = (
    '<svg viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
    '<rect width="40" height="40" rx="11" fill="#0b1c30"/>'
    '<path d="M11.5 10.5v19" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/>'
    '<path d="M27 10.5 14.5 20.6" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/>'
    '<path d="M18.2 19.6 28.6 29.5" stroke="#8fa6ff" stroke-width="4.4" stroke-linecap="round"/>'
    '<circle cx="32" cy="9" r="2.3" fill="#8fa6ff"/>'
    '<circle cx="35.2" cy="5.2" r="1.4" fill="#8fa6ff" opacity=".6"/>'
    '</svg>')

def brand_logo_html(href, size="text-xl"):
    return (LOGO_CSS +
            f'<a href="{href}" aria-label="Kilimani E-cigs home" class="kv-logo">{LOGO_MARK}'
            f'<span class="kv-name"><span class="kv-top">Kilimani</span><span class="kv-bot">E-cigs</span></span></a>')

PHONE_TEL = "tel:+254118174145"
PHONE_DISPLAY = "+254 118 174 145"
PHONE_LOCAL = "0118 174 145"   # how people in Kenya read it; shown big at the top of every page

# Click-to-call snippet for the top nav bar: icon-only on mobile, icon+number on larger screens.
# Uses hardcoded hex classes (not the custom-config color names) so it renders correctly on
# every page type, including ones that only load the plain Tailwind CDN without the full config.
def phone_nav_html():
    """Click-to-call pill in the page header. The number stays visible on phones too."""
    return (f'<a href="{PHONE_TEL}" aria-label="Call {PHONE_DISPLAY}" '
            f'style="display:inline-flex;align-items:center;gap:6px;background:#0b1c30;color:#fff;font-weight:700;'
            f'font-size:14px;line-height:1;padding:8px 12px;border-radius:999px;text-decoration:none;white-space:nowrap">'
            f'<span class="material-symbols-outlined" style="font-size:18px;color:#fff">call</span>'
            f'<span>{PHONE_LOCAL}</span></a>')

# Click-to-call line for footers
def phone_footer_html():
    return (f'<a href="{PHONE_TEL}" class="flex items-center gap-1.5 hover:underline text-inherit">'
            f'<span class="material-symbols-outlined text-[16px]">call</span>'
            f'<span>{PHONE_DISPLAY}</span>'
            f'</a>')

# ---- Local SEO / business info (has a walk-in store in Kilimani + delivery) ----
# NOTE: lat/lng below is an approximate Kilimani, Nairobi centroid (near Yaya Centre).
# Replace with your actual dispatch point's coordinates for best local-search accuracy.
BIZ = {
    "name": "Kilimani E-cigs",
    "phone": "+254118174145",
    "area_served": ["Kilimani", "Kileleshwa", "Hurlingham", "Lavington", "Woodley", "Adams Arcade", "Yaya Centre area", "Westlands", "Karen"],
    "locality": "Kilimani",
    "region": "Nairobi County",
    "country": "KE",
    "lat": -1.2933,
    "lng": 36.7828,
    "opens": "09:00",
    "closes": "21:00",
    "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "delivery_time": "15-30 minutes",
    "delivery_fee_min": 150,
    "delivery_fee_max": 200,
    # Exchange/refund if the item is defective OR if the wrong product was delivered,
    # reported within this many days of delivery.
    # NOTE: assumed a 2-day reporting window given how fast delivery is (15-30 min) —
    # adjust RETURN_WINDOW_DAYS below if you want a different cutoff.
}
RETURN_WINDOW_DAYS = 2

def offer_shipping_and_returns_ld():
    """Shared shippingDetails + hasMerchantReturnPolicy block for every Product offer."""
    return {
        "shippingDetails": {
            "@type": "OfferShippingDetails",
            "shippingRate": {
                "@type": "MonetaryAmount",
                "value": str(BIZ["delivery_fee_max"]),
                "currency": "KES",
            },
            "shippingDestination": {
                "@type": "DefinedRegion",
                "addressCountry": "KE",
                "addressRegion": BIZ["region"],
            },
            "deliveryTime": {
                "@type": "ShippingDeliveryTime",
                "handlingTime": {"@type": "QuantitativeValue", "minValue": 0, "maxValue": 0, "unitCode": "DAY"},
                # Real delivery is 15-30 minutes, but Google's shipping schema only supports
                # day-level granularity for transitTime (confirmed against Google's own Merchant
                # Center examples — "MIN" is not a valid unitCode here). 0-0 days = same-day.
                "transitTime": {"@type": "QuantitativeValue", "minValue": 0, "maxValue": 0, "unitCode": "DAY"},
            },
        },
        "hasMerchantReturnPolicy": {
            "@type": "MerchantReturnPolicy",
            "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
            "merchantReturnDays": RETURN_WINDOW_DAYS,
            # schema.org's ReturnMethodEnumeration only has 4 fixed values (ReturnByMail,
            # ReturnInStore, ReturnAtKiosk, KeepProduct) — none precisely describe "our own
            # rider collects it when delivering the replacement." ReturnByMail is the closest
            # available match (merchant handles getting the item back, no store/kiosk visit
            # needed) — an imperfect fit due to a schema.org limitation, not a wrong policy.
            "returnMethod": "https://schema.org/ReturnByMail",
            "returnFees": "https://schema.org/FreeReturn",
            "refundType": ["https://schema.org/ExchangeRefund", "https://schema.org/FullRefund"],
            "applicableCountry": "KE",
        },
    }

def local_business_ld(site_root):
    return {
        "@context": "https://schema.org/",
        "@type": "Store",
        "name": BIZ["name"],
        "image": FAVICON_URL,
        "url": f"{site_root}/index.html",
        "telephone": BIZ["phone"],
        "priceRange": "KES 1500 - KES 3500",
        "address": {
            "@type": "PostalAddress",
            "addressLocality": BIZ["locality"],
            "addressRegion": BIZ["region"],
            "addressCountry": BIZ["country"],
        },
        "geo": {"@type": "GeoCoordinates", "latitude": BIZ["lat"], "longitude": BIZ["lng"]},
        "areaServed": [{"@type": "Place", "name": a} for a in BIZ["area_served"]],
        "openingHoursSpecification": {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": BIZ["days"],
            "opens": BIZ["opens"],
            "closes": BIZ["closes"],
        },
    }

def esc(s):
    return html.escape(str(s)) if s is not None else ""

def money(v):
    return f"KES {int(v):,}" if v else None

def truncate_words(s, limit):
    """Truncate at the last full word boundary at or under `limit` chars — avoids cutting mid-word."""
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:- ")

PAGE_HEAD_CSS = """
<script src="https://cdn.tailwindcss.com?plugins=forms,container-queries"></script>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@100..900&family=Inter:wght@100..900&family=JetBrains+Mono:wght@100..900&family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap" rel="stylesheet"/>
<style>
  body{background:#f8f9ff;color:#191c20;font-family:Inter,sans-serif;}
  .material-symbols-outlined{font-variation-settings:'FILL' 0,'wght' 400,'GRAD' 0,'opsz' 24;}
  a.brandbar{text-decoration:none;font-weight:800;}
  .btn-wa{background:#25D366;color:#fff;}
  .btn-dark{background:#0b1c30;color:#fff;}
</style>
"""


# ---- how-to-use & safety copy (generic, by product type) ----
def product_kind(p):
    n = p["Product Name"].lower()
    if "replacement" in n and "pod" in n: return "pods"
    if "starter kit" in n or "podkit" in n and "kit" in n: return "kit"
    if "pre-charged" in str(p.get("Battery") or "").lower() or str(p.get("Charging")).lower() == "none": return "nocharge"
    return "disposable"

HOW_TO = {
    "disposable": [
        "Remove the packaging and any mouthpiece cover or protective seal.",
        "Check the device is charged. If the indicator light blinks or vapour feels weak, recharge it first.",
        "Inhale gently through the mouthpiece. Most devices are draw-activated, so there are no buttons to press.",
        "Take slow, short puffs and pause between them. Strong nicotine salts hit quickly, so start with a few puffs.",
        "To recharge, use a USB-C cable and a standard phone charger. Unplug it once the light shows it is full, and avoid using it while it charges.",
        "When the flavour fades or it stops producing vapour, the device is finished. Dispose of it responsibly.",
    ],
    "nocharge": [
        "Remove the packaging and any mouthpiece cover or protective seal.",
        "The device comes pre-charged and has no charging port, so there is nothing to plug in.",
        "Inhale gently through the mouthpiece. It is draw-activated, so there are no buttons to press.",
        "Take slow, short puffs and pause between them.",
        "When the flavour fades or it stops producing vapour, the device is finished. Dispose of it responsibly.",
    ],
    "pods": [
        "Make sure your compatible Vapengin device is switched off or not charging.",
        "Remove the protective cap from the new pod and the old pod from the device.",
        "Push the new pod firmly into the device until it clicks into place.",
        "Wait a minute or two for the pod to absorb, then take a gentle first puff.",
        "Replace the pod when the flavour fades or the liquid is used up. Dispose of used pods responsibly.",
    ],
    "kit": [
        "Charge the kit fully with a USB-C cable before first use.",
        "Remove the seal from the pod and fit it firmly into the device.",
        "Inhale gently through the mouthpiece to activate it.",
        "Take slow, short puffs and pause between them.",
        "When the pod is empty, swap in a compatible pod and recharge the device as needed.",
    ],
}

SAFETY = [
    ("Adults only", "For adults aged 18 and over."),
    ("Contains nicotine", "Nicotine is addictive. Not for non-smokers, or for pregnant or breastfeeding women."),
    ("Battery", "Charge with a USB-C cable and do not leave it charging overnight or in the heat."),
    ("Keep safe", "Keep away from children and pets. Recycle used devices at an e-waste point."),
]

def how_to_and_safety_html(p):
    steps = "".join(f'<li class="pl-1">{esc(s)}</li>' for s in HOW_TO[product_kind(p)])
    if product_kind(p) == "pods":
        safety = [("Pods only", "The device and battery are not included. Use with a matching Vapengin device.")] + [s for s in SAFETY if s[0] != "Battery"]
    else:
        safety = SAFETY
    items = "".join(f'<li class="py-2"><strong>{esc(t)}:</strong> <span class="text-gray-600">{esc(d)}</span></li>' for t, d in safety)
    return f"""<div class="mt-8 border border-gray-200 rounded-lg bg-white divide-y divide-gray-200">
    <details id="how-to-use" class="group p-4 sm:p-5">
      <summary class="flex items-center justify-between cursor-pointer list-none font-bold text-base">How to use<span class="material-symbols-outlined text-[20px] text-gray-400 group-open:rotate-180 transition-transform">expand_more</span></summary>
      <ol class="list-decimal pl-5 mt-3 space-y-1.5 text-sm text-gray-700">{steps}</ol>
    </details>
    <details id="safety" class="group p-4 sm:p-5">
      <summary class="flex items-center justify-between cursor-pointer list-none font-bold text-base">Safety &amp; warnings<span class="material-symbols-outlined text-[20px] text-gray-400 group-open:rotate-180 transition-transform">expand_more</span></summary>
      <ul class="mt-2 text-sm divide-y divide-gray-100">{items}</ul>
    </details>
  </div>"""

POD_NOTICE = '<p class="my-3 p-3 text-sm font-bold bg-amber-50 border border-amber-300 rounded text-amber-900">Pods only. The device and battery are not included. You need a matching Vapengin device.</p>'

def flavor_picker_html(p):
    opts = p.get("Flavor Options") or []
    if not opts: return ""
    chips = "".join(
        f'<label class="cursor-pointer"><input type="radio" name="flavor" value="{esc(o)}" class="sr-only peer">'
        f'<span class="block px-3 py-2 text-sm border border-gray-300 rounded bg-white text-gray-700 peer-checked:bg-[#0b1c30] peer-checked:text-white peer-checked:border-[#0b1c30] peer-focus-visible:ring-2 peer-focus-visible:ring-[#4059aa] hover:border-gray-500">{esc(o)}</span></label>'
        for o in opts)
    return f"""<fieldset id="flavor-picker" class="my-4 p-3 border border-transparent rounded">
        <legend class="text-sm font-bold mb-2">Choose your flavour <span class="font-normal text-gray-500">({len(opts)} available)</span></legend>
        <div class="flex flex-wrap gap-2">{chips}</div>
        <p id="flavor-msg" class="text-xs text-red-600 mt-2 hidden">Please choose a flavour first.</p>
        <p class="text-xs text-gray-500 mt-2">Flavour availability can change, so we confirm your pick on WhatsApp before delivery.</p>
      </fieldset>"""

FLAVOR_JS = """
  <script>
    (function () {
      var picker = document.getElementById('flavor-picker');
      var wa = document.getElementById('wa-order-btn');
      if (!picker || !wa) return;
      var base = wa.dataset.base, tail = wa.dataset.tail, instock = wa.dataset.instock === '1';
      var msg = document.getElementById('flavor-msg');
      function chosen() { var r = picker.querySelector('input:checked'); return r ? r.value : ''; }
      function update() {
        var f = chosen();
        var text = instock ? 'Hi, I\\'d like to order: ' + base + (f ? ' (' + f + ')' : '') + tail
                           : 'Hi, is ' + base + (f ? ' (' + f + ')' : '') + ' back in stock? I\\'d like to order one.';
        wa.href = 'https://wa.me/' + wa.dataset.number + '?text=' + encodeURIComponent(text);
        if (f) msg.classList.add('hidden');
      }
      picker.addEventListener('change', update);
      wa.addEventListener('click', function (e) {
        if (!chosen()) { e.preventDefault(); msg.classList.remove('hidden'); picker.scrollIntoView({behavior: 'smooth', block: 'center'}); }
      });
      update();
    })();
  </script>
"""

def _review_date(d):
    import datetime as _dt
    try:
        return _dt.date.fromisoformat(d).strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return d

REVIEW_FORM_TEMPLATE = """<form class="review-form mt-6 border-t border-gray-100 pt-5" data-api="__API__" data-sku="__SKU__" novalidate>
  <h3 class="text-base font-bold mb-3">Write a review</h3>
  <div class="flex flex-row-reverse justify-end gap-1 text-3xl leading-none mb-3 rf-stars" role="radiogroup" aria-label="Your rating">
    <input type="radio" id="rf-5" name="rating" value="5" class="sr-only"><label for="rf-5" title="5 stars" class="cursor-pointer">&#9733;</label>
    <input type="radio" id="rf-4" name="rating" value="4" class="sr-only"><label for="rf-4" title="4 stars" class="cursor-pointer">&#9733;</label>
    <input type="radio" id="rf-3" name="rating" value="3" class="sr-only"><label for="rf-3" title="3 stars" class="cursor-pointer">&#9733;</label>
    <input type="radio" id="rf-2" name="rating" value="2" class="sr-only"><label for="rf-2" title="2 stars" class="cursor-pointer">&#9733;</label>
    <input type="radio" id="rf-1" name="rating" value="1" class="sr-only"><label for="rf-1" title="1 star" class="cursor-pointer">&#9733;</label>
  </div>
  <input type="text" name="author" maxlength="60" placeholder="Your name" aria-label="Your name" class="w-full border border-gray-300 rounded-md px-3 py-2 text-sm mb-3">
  <textarea name="text" rows="4" maxlength="1000" placeholder="What did you think of it?" aria-label="Your review" class="w-full border border-gray-300 rounded-md px-3 py-2 text-sm mb-3"></textarea>
  <input type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true" style="position:absolute;left:-9999px;opacity:0">
  <button type="submit" class="bg-[#0b1c30] text-white text-sm font-bold rounded-md px-5 py-2.5">Submit review</button>
  <p class="rf-msg text-sm mt-3" role="status"></p>
</form>
<style>.rf-stars label{color:#d1d5db}.rf-stars input:checked~label,.rf-stars label:hover,.rf-stars label:hover~label{color:#eab308}.rf-stars input:focus-visible+label{outline:2px solid #0b1c30}</style>
<script>
(function () {
  var f = document.querySelector('.review-form'); if (!f) return;
  var msg = f.querySelector('.rf-msg'), btn = f.querySelector('button');
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var r = f.querySelector('input[name=rating]:checked');
    var body = {sku: f.dataset.sku, rating: r ? r.value : '', author: f.author.value, text: f.text.value, website: f.website.value};
    if (!r) { msg.textContent = 'Please choose a star rating.'; msg.className = 'rf-msg text-sm mt-3 text-red-600'; return; }
    btn.disabled = true; msg.textContent = 'Sending...'; msg.className = 'rf-msg text-sm mt-3 text-gray-600';
    fetch(f.dataset.api, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
      .then(function (res) { return res.json().then(function (d) { return {ok: res.ok && d.ok, d: d}; }); })
      .then(function (x) {
        if (x.ok) { f.reset(); msg.textContent = x.d.message; msg.className = 'rf-msg text-sm mt-3 text-green-700'; }
        else { msg.textContent = x.d.error || 'Could not send. Please try again.'; msg.className = 'rf-msg text-sm mt-3 text-red-600'; btn.disabled = false; }
      })
      .catch(function () { msg.textContent = 'Could not send. Please check your connection and try again.'; msg.className = 'rf-msg text-sm mt-3 text-red-600'; btn.disabled = false; });
  });
})();
</script>"""

def review_form_html(p):
    return REVIEW_FORM_TEMPLATE.replace("__API__", esc(REVIEW_API_URL)).replace("__SKU__", esc(p["SKU"]))

def reviews_html(p):
    """Customer reviews block for a product page (real reviews from reviews.json + a 'write a review' prompt)."""
    rs = REVIEWS_BY_SKU.get(p["SKU"], [])
    cta = review_form_html(p)
    if not rs:
        return (f'<section id="reviews" class="mt-10 border border-gray-200 rounded-lg p-5 sm:p-6 bg-white">'
                f'<h2 class="text-lg font-bold mb-2">Customer reviews</h2>'
                f'<p class="text-sm text-gray-600 mb-3">No reviews yet. Be the first to review this product.</p>{cta}</section>')
    avg = round(sum(r["rating"] for r in rs) / len(rs), 1)
    stars = lambda n: "\u2605" * n + "\u2606" * (5 - n)
    cards = "".join(
        f'<article class="border-t border-gray-100 pt-4 mt-4">'
        f'<div class="flex items-center justify-between gap-3 flex-wrap"><span class="text-yellow-500 leading-none" aria-label="Rated {r["rating"]} out of 5">{stars(r["rating"])}</span>'
        f'<span class="text-xs text-gray-400">{esc(_review_date(r["date"]))}</span></div>'
        f'<p class="text-sm text-gray-700 mt-2">{esc(r["text"])}</p>'
        f'<p class="text-xs text-gray-500 mt-2"><strong>{esc(r["author"])}</strong>' + (f' &middot; via {esc(r["source"])}' if r["source"] else "") + '</p></article>'
        for r in rs[:10]
    )
    return (f'<section id="reviews" class="mt-10 border border-gray-200 rounded-lg p-5 sm:p-6 bg-white">'
            f'<h2 class="text-lg font-bold mb-2">Customer reviews</h2>'
            f'<div class="flex items-center gap-3 mb-1"><span class="text-3xl font-bold">{avg}</span>'
            f'<span class="text-yellow-500 text-lg leading-none" aria-hidden="true">{stars(int(round(avg)))}</span>'
            f'<span class="text-sm text-gray-500">{len(rs)} review' + ("s" if len(rs) != 1 else "") + '</span></div>'
            f'{cards}{cta}</section>')

def product_title_tag(p):
    """SEO <title> for a product page: 'Buy <Product> Vape in Kilimani | 15–30 Min Delivery'.
    Filler words and (asides) are dropped so titles stay short and unique per product."""
    n = p["Product Name"]
    n = re.sub(r"\s*\([^)]*\)", "", n)                       # drop (...) asides
    n = re.sub(r"(?i)\b(disposable|rechargeable|puffs)\b", "", n)  # filler words
    n = re.sub(r"\s*:\s*", " ", n)                            # "25K: Grape Ice" -> "25K Grape Ice"
    n = re.sub(r"\s+[-–&,]+(?=\s|$)", " ", n)                 # dangling separators
    n = re.sub(r"\s+", " ", n).strip(" ,-:&")
    if not re.search(r"(?i)\b(vapes?|pods?|kit)\b", n):
        n += " Vape"
    return f"Buy {n} in Kilimani | 15–30 Min Delivery"



# ---- product page UI (matches the homepage: top bar with cart, floating buttons, sharp equal buttons) ----
_HC = {"All Time Popular": 0, "Trending": 1, "Best Selling": 2}
HOME_K = {p["SKU"]: i for i, p in enumerate(sorted(
    PRODUCTS, key=lambda p: (-(p.get("Popularity") or 0), _HC.get(p.get("Category"), 3), (p.get("Product Name") or "").lower())))}
PCART_SVG = '<svg viewBox="0 0 32 32" fill="none" stroke="#333" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M2.5 4.5h4.2l3.3 15.5h14.5l3-11.5H8"/><path d="M10.5 24.5h14"/><circle cx="12" cy="28" r="1.3" fill="#333"/><circle cx="23" cy="28" r="1.3" fill="#333"/></svg>'
PWA_PATH = "M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"
PWA_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#fff" d="' + PWA_PATH + '"/></svg>'
PCALL_SVG = '<svg viewBox="0 0 32 32" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M7 4h5l2.500 6.500-3.200 2.200a15 15 0 0 0 7 7l2.200-3.200L27 19v5a3 3 0 0 1-3.200 3C13 26.400 5.600 19 5 8.200A3 3 0 0 1 7 4z"/></svg>'
PFLOAT_HTML = ('<div class="fabs"><a class="fab fab-call" href="tel:+254118174145" aria-label="Call us">' + PCALL_SVG + '</a>'
               '<a class="fab fab-wa" href="https://wa.me/254118174145?text=Hi%2C%20I%27d%20like%20to%20order%20a%20vape" target="_blank" rel="noopener" aria-label="Chat on WhatsApp">' + PWA_SVG + '</a></div>')
PRODUCT_UI_CSS = """<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet"/>
<style>
body{background:#fff;font-family:Roboto,"Helvetica Neue",Arial,sans-serif;color:#333;padding-bottom:96px}
.pbar{position:sticky;top:0;z-index:30;display:flex;align-items:center;gap:10px;padding:10px 14px;background:#fff;border-bottom:1px solid #eee}
.pbrand{white-space:nowrap}
.pcall{margin-left:auto;display:inline-flex;align-items:center;gap:6px;background:#0b1c30;color:#fff;font-weight:700;font-size:14px;line-height:1;padding:8px 12px;border-radius:999px;text-decoration:none;white-space:nowrap}
.pcall svg{width:16px;height:16px;fill:none;stroke:#fff;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.pback,.cartb{position:relative;flex:none;display:flex;align-items:center;justify-content:center;width:42px;height:42px;border:0;border-radius:8px;background:#f1f1f1;cursor:pointer;text-decoration:none}
.cartb svg{width:58%;height:58%}
.pbrand{flex:1;font-size:21px;font-weight:700;letter-spacing:.01em;line-height:1;color:#0b1c30;text-decoration:none}
.pbrand b{color:#e14646}
@media(max-width:420px){.pbar{gap:6px;padding:10px 10px}.pback,.cartb{width:36px;height:36px}.pbrand{font-size:17px}.pcall{font-size:13px;padding:7px 9px;gap:4px}.pcall svg{width:14px;height:14px}}
@media(max-width:340px){.pbrand{font-size:15px}.pcall{font-size:12px;padding:6px 7px}.pcall svg{display:none}}
.bd{position:absolute;top:-5px;right:-5px;min-width:18px;height:18px;padding:0 4px;border-radius:99px;background:#e14646;color:#fff;font-style:normal;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 1.5px #fff}
.bd[hidden]{display:none}
.pact{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:24px}
.pact.one{grid-template-columns:1fr}
.ac,.aw{display:flex;align-items:center;justify-content:center;gap:8px;min-width:0;height:52px;border:0;border-radius:3px;color:#fff;font:inherit;font-weight:700;font-size:14px;letter-spacing:.02em;text-decoration:none;cursor:pointer;padding:0 10px;text-align:center;line-height:1.2}
.ac{background:#0b1c30}.ac.ok{background:#1e9e4a}
.aw{background:#25d366}.aw.oos{background:#4b5563}
.aw svg{flex:none;width:20px;height:20px}
.pshare{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;height:44px;margin-top:8px;border:1px solid #d9d9d9;border-radius:3px;background:#fff;color:#555;font:inherit;font-weight:500;font-size:13px;cursor:pointer}
.fabs{position:fixed;right:16px;bottom:calc(18px + env(safe-area-inset-bottom,0px));z-index:40;display:flex;flex-direction:column;gap:12px}
.fab{display:flex;align-items:center;justify-content:center;width:56px;height:56px;border-radius:50%;box-shadow:0 3px 10px rgba(0,0,0,.28);text-decoration:none}
.fab svg{width:52%;height:52%}
.fab-wa{background:#25d366}.fab-call{background:#0b1c30}
.fab-logo{position:fixed;left:16px;bottom:calc(18px + env(safe-area-inset-bottom,0px));z-index:40;background:#fff;overflow:hidden;border:2px solid #fff}
.fab-logo img{width:100%;height:100%;object-fit:cover;display:block}
</style>"""

CART_JS = r"""(function () {
  var D = __DATA__, WA = '254118174145', KEY = 'kilimani_cart';
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function money(n) { return 'KES ' + Number(n || 0).toLocaleString('en-US'); }
  function sGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function sSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var st = document.createElement('style');
  st.textContent = '#sheet{position:fixed;inset:0;z-index:100;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;background:rgba(0,0,0,.45)}#sheet[hidden]{display:none}.sh{width:100%;max-width:560px;background:#fff;border-radius:14px 14px 0 0;max-height:78%;display:flex;flex-direction:column;padding-bottom:env(safe-area-inset-bottom,0px);font-family:Roboto,Arial,sans-serif;color:#333}.shh{display:flex;justify-content:space-between;align-items:center;padding:14px 16px;border-bottom:1px solid #f2f2f2;font-size:15px;font-weight:500}.shh button{border:0;background:none;font-size:26px;line-height:1;color:#999;cursor:pointer;padding:0 4px}#ci{overflow-y:auto}.ci{display:flex;align-items:center;gap:12px;padding:10px 16px;border-bottom:1px solid #f5f5f5}.ci img{width:46px;height:46px;object-fit:contain;background:#fafafa;flex:none}.ci div{flex:1;min-width:0;font-size:13px;line-height:1.35}.ci b{font-weight:500;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ci span{color:#888;font-size:12px}.ci button{border:0;background:none;color:#b33;font-size:12px;cursor:pointer;padding:8px}#ce{padding:30px 16px;text-align:center;color:#888;font-size:13px}#cf{padding:12px 16px 14px;border-top:1px solid #f2f2f2}.tot{display:flex;justify-content:space-between;font-size:14px;margin-bottom:10px}#cw{display:block;text-align:center;background:#25d366;color:#fff;text-decoration:none;font-weight:500;font-size:13px;letter-spacing:.04em;padding:12px;border-radius:3px}';
  document.head.appendChild(st);
  var sh = document.createElement('div'); sh.id = 'sheet'; sh.hidden = true;
  sh.innerHTML = '<div class="sh" role="dialog" aria-label="Your cart"><div class="shh"><span>Your Cart</span><button type="button" id="cx" aria-label="Close cart">&times;</button></div><div id="ci"></div><div id="ce">Your cart is empty.</div><div id="cf" hidden><div class="tot"><span>Total</span><b id="ct">KES 0</b></div><a id="cw" href="#" target="_blank" rel="noopener">CHECKOUT VIA WHATSAPP</a></div></div>';
  document.body.appendChild(sh);
  var $ = function (id) { return document.getElementById(id); };
  var cart = []; try { var sv = sGet(KEY); if (sv) cart = JSON.parse(sv); } catch (e) { cart = []; } if (!Array.isArray(cart)) cart = [];
  function total() { return cart.reduce(function (s, c) { var d = D[c.idx]; return s + (d && d.p ? d.p * c.qty : 0); }, 0); }
  function render() {
    var n = cart.reduce(function (s, c) { return s + c.qty; }, 0);
    if ($('cb')) { $('cb').textContent = n; $('cb').hidden = n === 0; }
    if (!cart.length) { $('ci').innerHTML = ''; $('ce').hidden = false; $('cf').hidden = true; return; }
    $('ce').hidden = true; $('cf').hidden = false;
    $('ci').innerHTML = cart.map(function (c) {
      var d = D[c.idx]; if (!d) return '';
      return '<div class="ci">' + (d.i ? '<img src="' + esc(d.i) + '" alt="">' : '') + '<div><b>' + esc(d.n) + '</b><span>' + c.qty + ' &times; ' + (d.p ? money(d.p) + ' = ' + money(d.p * c.qty) : 'price to confirm') + '</span></div><button type="button" data-rm="' + c.idx + '">Remove</button></div>';
    }).join('');
    $('ct').textContent = money(total());
    var lines = cart.map(function (c) {
      var d = D[c.idx]; if (!d) return '';
      var fl = d.m ? ' (flavour to be confirmed)' : (d.f ? ' (' + d.f + ')' : '');
      return c.qty + ' x ' + d.n + fl + ' - ' + (d.p ? money(d.p) + ' each' : 'price to confirm');
    }).join('\n');
    $('cw').href = 'https://wa.me/' + WA + '?text=' + encodeURIComponent("Hi, I'd like to order:\n" + lines + '\n\nTotal: ' + money(total()));
  }
  $('ci').addEventListener('click', function (e) {
    var b = e.target.closest('[data-rm]'); if (!b) return;
    var i = cart.findIndex(function (c) { return c.idx === parseInt(b.dataset.rm, 10); });
    if (i > -1) cart.splice(i, 1);
    sSet(KEY, JSON.stringify(cart)); render();
  });
  var tc = $('t-cart'); if (tc) tc.addEventListener('click', function () { render(); sh.hidden = false; });
  $('cx').addEventListener('click', function () { sh.hidden = true; });
  sh.addEventListener('click', function (e) { if (e.target === sh) sh.hidden = true; });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') sh.hidden = true; });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-add]'); if (!b) return;
    var k = parseInt(b.dataset.add, 10), c = cart.find(function (x) { return x.idx === k; });
    if (c) c.qty += 1; else cart.push({ idx: k, qty: 1 });
    sSet(KEY, JSON.stringify(cart)); render();
    b.textContent = 'Added \u2713'; b.classList.add('ok');
    clearTimeout(b._t); b._t = setTimeout(function () { b.textContent = 'Add to cart'; b.classList.remove('ok'); }, 1200);
  });
  render();
})();
"""
_cart_data = {HOME_K[p["SKU"]]: {"n": p["Product Name"], "p": p.get("Price (KES)"), "i": p.get("Image URL"),
                                 "f": p.get("Flavor"), "m": bool(p.get("Flavor Options"))} for p in PRODUCTS}
with open(os.path.join(ASSETS_DIR, "cart.js"), "w", encoding="utf-8") as _f:
    _f.write(CART_JS.replace("__DATA__", json.dumps(_cart_data, ensure_ascii=False, separators=(",", ":"))))

def render_product_page(p):
    name = p["Product Name"]
    brand = p.get("Brand/Line") or ""
    flavor = p.get("Flavor") or ""
    price = p.get("Price (KES)")
    orig = p.get("Original Price (KES)")
    price_fmt = money(price) or "Contact for price"
    orig_fmt = money(orig)
    canonical = f"{SITE_ROOT}/products/{p['slug']}.html"
    img = p.get("Image URL") or ""
    desc_bits = [b for b in [brand, flavor, p.get("Puff Count") and f"{p['Puff Count']} puffs", p.get("Nicotine")] if b]
    meta_desc = f"Buy {name} online in Kilimani with fast 15-30 min delivery. ✅ Pay on delivery. {price_fmt}" + (", " + ", ".join(str(b) for b in desc_bits) if desc_bits else "") + ". Order via WhatsApp."
    meta_desc = (p.get("SEO Description") or "").strip() or truncate_words(meta_desc, 160)
    title_tag = (p.get("SEO Title") or "").strip() or product_title_tag(p)
    share_title = f"Buy {name} — {price_fmt}" + (f" (was {orig_fmt})" if orig_fmt else "")
    share_desc = f"Buy {name} in Kilimani with fast 15-30 min delivery. ✅ Pay on delivery. " + ", ".join(str(b) for b in desc_bits) + ". Order via WhatsApp."
    share_desc = truncate_words(share_desc, 200)
    if p.get("Flavor Options"): flavor = ""
    wa_msg = (f"Hi, I'd like to order: {name}" + (f" ({flavor})" if flavor else "") + f" - {price_fmt}") if p["InStock"] else \
             (f"Hi, is {name}" + (f" ({flavor})" if flavor else "") + " back in stock? I'd like to order one.")
    wa_link = f"https://wa.me/{WHATSAPP_NUMBER}?text=" + wa_msg.replace(" ", "%20").replace(",", "%2C").replace("(", "%28").replace(")", "%29").replace("?", "%3F")
    stock_badge = ('<span class="inline-flex items-center gap-1 text-xs font-bold text-green-700 bg-green-50 border border-green-200 px-2 py-1 rounded">'
                   '<span class="material-symbols-outlined text-[14px]">check_circle</span>In Stock</span>') if p["InStock"] else \
                  ('<span class="inline-flex items-center gap-1 text-xs font-bold text-red-700 bg-red-50 border border-red-200 px-2 py-1 rounded">'
                   '<span class="material-symbols-outlined text-[14px]">cancel</span>Out of Stock</span>')

    spec_rows = [
        ("Brand", brand),
        ("Flavor", (f"{len(p['Flavor Options'])} flavours (choose below)" if p.get("Flavor Options") else flavor)),
        ("Puff Count", p.get("Puff Count")),
        ("Nicotine Strength", p.get("Nicotine") or "5%"),
        ("Battery", p.get("Battery")),
        ("Podkit Capacity", p.get("E-Liquid Capacity")),
        ("Charging", p.get("Charging")),
        ("Category", p.get("Category")),
    ]
    spec_html = "\n".join(
        f'<div class="flex justify-between gap-3 py-2"><dt class="text-gray-500">{esc(k)}</dt><dd class="font-medium text-right text-gray-900">{esc(v)}</dd></div>'
        for k, v in spec_rows if v
    )
    # description: drop the parts that repeat the flavour picker and the delivery line (facts stay on the page)
    _dparts = [t for t in p["DescriptionParts"]
               if not t.startswith("Choose from ") and t not in _CLOSERS]
    desc_html = '<ul class="mt-4 space-y-1.5 text-sm text-gray-700 list-disc pl-5">' + "".join(
        f"<li>{esc(t)}</li>" for t in detail_bullets(p)) + "</ul>"

    ld = {
        "@context": "https://schema.org/",
        "@type": "Product",
        "name": name,
        "image": [img] if img else [],
        "description": p["Description"],
        "sku": p.get("SKU"),
        "brand": {"@type": "Brand", "name": brand or "Kilimani E-cigs"},
        "offers": {
            "@type": "Offer",
            "url": canonical,
            "priceCurrency": "KES",
            "price": price if price else "0",
            "availability": "https://schema.org/InStock" if p["InStock"] else "https://schema.org/OutOfStock",
            "itemCondition": "https://schema.org/NewCondition",
            "areaServed": {"@type": "Place", "name": "Kilimani, Nairobi"},
            "seller": {"@type": "Store", "name": "Kilimani E-cigs"},
            **offer_shipping_and_returns_ld(),
        },
    }
    _rs = REVIEWS_BY_SKU.get(p["SKU"], [])
    if _rs:
        ld["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": str(p["Rating"]), "reviewCount": str(len(_rs)), "bestRating": "5", "worstRating": "1"}
        ld["review"] = [{"@type": "Review", "author": {"@type": "Person", "name": r["author"]}, "reviewBody": r["text"],
                         **({"datePublished": r["date"]} if r["date"] else {}),
                         "reviewRating": {"@type": "Rating", "ratingValue": str(r["rating"]), "bestRating": "5", "worstRating": "1"}} for r in _rs[:10]]
    local_ld = local_business_ld(SITE_ROOT)

    orig_html = f'<span class="text-gray-400 line-through ml-2 text-lg">{esc(orig_fmt)}</span>' if orig_fmt else ""
    disc_html = f'<span class="bg-[#0b1c30] text-white px-2 py-1 text-xs ml-2 align-middle">-{esc(p.get("Discount %"))}</span>' if p.get("Discount %") else ""
    note_html = f'<div class="mt-4 p-3 bg-blue-50 border border-blue-100 rounded text-sm">Note: {esc(p["Notes"])}</div>' if p.get("Notes") else ""
    img_html = (f'<img src="{esc(img)}" alt="{esc(name)}" width="800" height="800" loading="eager" fetchpriority="high" class="block w-full h-auto max-h-[80vh] object-contain" '
                f'onerror="this.style.display=\'none\'">') if img else '<span class="material-symbols-outlined text-6xl text-gray-300">image</span>'

    # ---- internal linking: "continue browsing" related products (same brand first, then same category, then anything else) ----
    same_brand = [x for x in PRODUCTS if x is not p and x.get("Brand/Line") == brand]
    same_category = [x for x in PRODUCTS if x is not p and x.get("Category") == p.get("Category") and x not in same_brand]
    RELATED_COUNT = 8
    related = (same_brand + same_category)[:RELATED_COUNT]
    if len(related) < RELATED_COUNT:
        filler = [x for x in PRODUCTS if x is not p and x not in related]
        related += filler[: RELATED_COUNT - len(related)]

    def related_card(rp):
        rimg = rp.get("Image URL") or ""
        rimg_html = (f'<img src="{esc(rimg)}" alt="{esc(rp["Product Name"])}" loading="lazy" decoding="async" class="w-full h-full object-cover">'
                     if rimg else '<span class="material-symbols-outlined text-3xl text-gray-300">image</span>')
        rprice = money(rp.get("Price (KES)")) or ""
        rdisc = f'<span class="absolute top-1.5 left-1.5 bg-[#0b1c30] text-white px-1.5 py-0.5 text-[9px] font-bold">-{esc(rp["Discount %"])}</span>' if rp.get("Discount %") else ""
        roos = '<span class="absolute top-1.5 right-1.5 bg-red-600 text-white px-1.5 py-0.5 text-[9px] font-bold">OUT OF STOCK</span>' if not rp.get("InStock", True) else ""
        return f"""<a href="{esc(rp['slug'])}.html" class="block group">
          <div class="relative aspect-square bg-white border border-gray-200 mb-2 overflow-hidden flex items-center justify-center group-hover:border-[#0b1c30] transition-colors">{rimg_html}{rdisc}{roos}</div>
          <p class="text-xs font-bold line-clamp-2">{esc(rp['Product Name'])}</p>
          <p class="text-xs text-[#4059aa] font-bold">{esc(rprice)}</p>
        </a>"""

    related_html = "\n".join(related_card(rp) for rp in related)

    html_out = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{esc(title_tag)}</title>
<meta name="description" content="{esc(meta_desc)}"/>
<link rel="canonical" href="{esc(canonical)}"/>
<meta property="og:type" content="product"/>
<meta property="og:title" content="{esc(share_title)}"/>
<meta property="og:description" content="{esc(share_desc)}"/>
<meta property="og:url" content="{esc(canonical)}"/>
{f'<meta property="og:image" content="{esc(img)}"/>' if img else ''}
{f'<meta property="og:image:width" content="800"/>' if img else ''}
{f'<meta property="og:image:height" content="800"/>' if img else ''}
<meta property="og:site_name" content="Kilimani E-cigs"/>
<meta name="twitter:card" content="summary_large_image"/>
<meta name="twitter:title" content="{esc(share_title)}"/>
<meta name="twitter:description" content="{esc(share_desc)}"/>
{f'<meta name="twitter:image" content="{esc(img)}"/>' if img else ''}
<meta property="product:price:amount" content="{price if price else '0'}"/>
<meta property="product:price:currency" content="KES"/>
<meta property="product:availability" content="{'in stock' if p['InStock'] else 'out of stock'}"/>
<meta name="geo.region" content="KE-30"/>
<meta name="geo.placename" content="Kilimani, Nairobi"/>
<meta name="geo.position" content="{BIZ['lat']};{BIZ['lng']}"/>
<meta name="ICBM" content="{BIZ['lat']}, {BIZ['lng']}"/>
{FAVICON_TAGS}
<script type="application/ld+json" id="product-jsonld">{json.dumps(ld, ensure_ascii=False)}</script>
<script type="application/ld+json">{json.dumps(local_ld, ensure_ascii=False)}</script>
{PAGE_HEAD_CSS}
{PRODUCT_UI_CSS}
</head>
<body>
<header class="pbar">
  <a class="pback" href="../index.html" aria-label="Back to all products"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#333" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 5-7 7 7 7"/></svg></a>
  <a class="pbrand" href="../index.html" aria-label="Kilimani Vapes home">Kilimani <b>Vapes</b></a>
  <a class="pcall" href="{PHONE_TEL}" aria-label="Call {PHONE_DISPLAY}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.800.6 2.800.7a2 2 0 0 1 1.700 2z"/></svg>{PHONE_LOCAL}</a>
  <button class="cartb" id="t-cart" type="button" aria-label="Open cart">{PCART_SVG}<i class="bd" id="cb" hidden>0</i></button>
</header>
<main class="max-w-6xl mx-auto px-4 py-8 sm:py-12">
  <nav class="text-xs text-gray-400 mb-6" aria-label="Breadcrumb">
    <a href="../index.html" class="hover:underline">Home</a> /
    <a href="../index.html?brand={esc(brand).replace(' ', '+')}" class="hover:underline">{esc(brand)}</a> /
    <span class="text-gray-600">{esc(name)}</span>
  </nav>
  <div class="grid grid-cols-1 lg:grid-cols-2 gap-10">
    <div class="bg-white border border-gray-200 flex items-center justify-center overflow-hidden self-start">
      {img_html}
    </div>
    <div>
      <p class="text-xs tracking-widest text-gray-500 font-bold mb-2">{esc((p.get('Category') or 'PRODUCT').upper())}</p>
      <h1 class="text-2xl sm:text-3xl font-bold mb-3">{esc(name)}</h1>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 mb-4">
        <span class="text-3xl font-bold text-[#4059aa]">{esc(price_fmt)}</span>{orig_html}{disc_html}
      </div>
      <div class="flex flex-wrap items-center gap-3 mb-5">
        {stock_badge}
      </div>
      {flavor_picker_html(p)}
      {POD_NOTICE if product_kind(p) == "pods" else ""}
      <div class="pact{'' if p['InStock'] else ' one'}">
        {f'<button type="button" class="ac" data-add="{HOME_K[p["SKU"]]}">Add to cart</button>' if p['InStock'] else ''}
        <a id="wa-order-btn" data-number="{WHATSAPP_NUMBER}" data-base="{esc(name)}" data-tail=" - {esc(price_fmt)}" data-instock="{1 if p['InStock'] else 0}" href="{esc(wa_link)}" target="_blank" rel="noopener" class="aw{'' if p['InStock'] else ' oos'}">
          {PWA_SVG}<span>{'WhatsApp' if p['InStock'] else 'Ask About Restock via WhatsApp'}</span>
        </a>
      </div>
      <p class="flex items-start gap-2 text-sm text-gray-600 mt-4">
        <span class="material-symbols-outlined text-[18px] text-green-600">local_shipping</span>
        <span>15-30 min delivery to Kilimani, Nairobi &middot; Pay on delivery (cash or M-Pesa)</span>
      </p>
      {note_html}
      <dl class="mt-5 border-t border-gray-200 divide-y divide-gray-100 text-sm">
        {spec_html}
      </dl>
      {desc_html}
      <div class="mt-5 flex items-center justify-between gap-3 flex-wrap text-sm">
        <a href="../custom-order.html" class="font-bold text-[#0b1c30] hover:underline">Not the flavor or brand you want? Order a custom vape &rarr;</a>
        <button type="button" id="share-btn" data-url="{esc(canonical)}" data-title="{esc(share_title)}" class="pshare" style="width:auto;height:auto;margin:0;border:0;background:none;padding:0;color:#555">
          <span class="material-symbols-outlined text-[18px]">share</span>
          <span id="share-btn-label">Share</span>
        </button>
      </div>
    </div>
  </div>

  {how_to_and_safety_html(p)}

  {FLAVOR_JS}

  <script>
    (function () {{
      var btn = document.getElementById('share-btn');
      var label = document.getElementById('share-btn-label');
      if (!btn) return;
      btn.addEventListener('click', function () {{
        var url = btn.dataset.url;
        var title = btn.dataset.title;
        if (navigator.share) {{
          navigator.share({{ title: title, url: url }}).catch(function () {{ /* user cancelled — ignore */ }});
          return;
        }}
        if (navigator.clipboard && navigator.clipboard.writeText) {{
          navigator.clipboard.writeText(url).then(function () {{
            var original = label.textContent;
            label.textContent = 'Link copied!';
            setTimeout(function () {{ label.textContent = original; }}, 2000);
          }}).catch(function () {{
            window.prompt('Copy this link:', url);
          }});
        }} else {{
          window.prompt('Copy this link:', url);
        }}
      }});
    }})();
  </script>
  {reviews_html(p)}
  <section class="mt-12 sm:mt-16">
    <div class="flex items-center justify-between mb-4">
      <h2 class="text-lg font-bold">Continue browsing &mdash; more vapes in Kilimani</h2>
      <a href="../index.html" class="text-sm font-bold text-[#0b1c30] hover:underline whitespace-nowrap hidden sm:inline">View all products &rarr;</a>
    </div>
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-4">
      {related_html}
    </div>
    <div class="text-center mt-6 sm:hidden">
      <a href="../index.html" class="text-sm font-bold text-[#0b1c30] hover:underline">View all products &rarr;</a>
    </div>
  </section>
</main>
{PFLOAT_HTML}
<footer class="border-t border-gray-200 bg-gray-50 mt-12">
  <div class="max-w-6xl mx-auto px-4 py-8 text-xs text-gray-400 flex flex-wrap items-center justify-center gap-x-2 gap-y-2">
    <span>&copy; Kilimani E-cigs &middot; 15-30 min vape delivery in Kilimani, Nairobi &middot;</span>
    <a href="../index.html" class="underline hover:text-gray-600">Browse all vapes in Kilimani</a> &middot;
    <a href="../custom-order.html" class="underline hover:text-gray-600">Order a custom vape</a> &middot;
    {phone_footer_html()}
  </div>
</footer>
<script src="../assets/cart.js" defer></script>
</body>
</html>
"""
    return html_out.replace("#4059aa", "#e14646")

for p in PRODUCTS:
    with open(os.path.join(PRODUCTS_DIR, f"{p['slug']}.html"), "w") as f:
        f.write(render_product_page(p))

# ---- Custom Vape Order page ----
def render_custom_order_page():
    canonical = f"{SITE_ROOT}/custom-order.html"
    title_tag = "Order a Custom Vape in Kilimani, Nairobi | Kilimani E-cigs"
    meta_desc = "Can't find your flavor or brand? Pay on delivery — request a custom vape order in Kilimani, Nairobi. Tell us what you want on WhatsApp and we'll source it for you."
    share_title = "Order a Custom Vape in Kilimani | Kilimani E-cigs"
    share_desc = "Pay on delivery — tell us the brand, flavor or puff count you want and we'll source it and deliver in Kilimani, Nairobi."

    ld_service = {
        "@context": "https://schema.org/",
        "@type": "Service",
        "serviceType": "Custom vape sourcing and delivery",
        "provider": {"@type": "Store", "name": "Kilimani E-cigs"},
        "areaServed": [{"@type": "Place", "name": a} for a in BIZ["area_served"]],
        "url": canonical,
    }
    local_ld = local_business_ld(SITE_ROOT)

    faq_custom = [
        ("Can I order a vape brand or flavor that's not on your site?",
         "Yes. Tell us the brand, flavor and puff count you're after using the form below or on WhatsApp, and we'll confirm price and availability before sourcing it."),
        ("How long does a custom order take?",
         "Items we already stock deliver in about 15-30 minutes within Kilimani. Custom-sourced items usually take a bit longer — we'll give you a time estimate on WhatsApp before you confirm."),
        ("Is there an extra charge for custom orders?",
         "It depends on the item. We'll always confirm the total price with you on WhatsApp before you commit to the order."),
    ]
    faq_ld = {
        "@context": "https://schema.org/",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faq_custom
        ],
    }
    faq_html = "".join(
        f'<details class="border-b border-gray-200 py-4"><summary class="font-bold cursor-pointer">{esc(q)}</summary>'
        f'<p class="text-gray-500 text-sm mt-2">{esc(a)}</p></details>'
        for q, a in faq_custom
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{esc(title_tag)}</title>
<meta name="description" content="{esc(meta_desc)}"/>
<link rel="canonical" href="{esc(canonical)}"/>
<meta property="og:type" content="website"/>
<meta property="og:site_name" content="Kilimani E-cigs"/>
<meta property="og:title" content="{esc(share_title)}"/>
<meta property="og:description" content="{esc(share_desc)}"/>
<meta property="og:url" content="{esc(canonical)}"/>
<meta name="twitter:card" content="summary"/>
<meta name="twitter:title" content="{esc(share_title)}"/>
<meta name="twitter:description" content="{esc(share_desc)}"/>
<meta name="geo.region" content="KE-30"/>
<meta name="geo.placename" content="Kilimani, Nairobi"/>
<meta name="geo.position" content="{BIZ['lat']};{BIZ['lng']}"/>
<meta name="ICBM" content="{BIZ['lat']}, {BIZ['lng']}"/>
{FAVICON_TAGS}
<script type="application/ld+json">{json.dumps(ld_service, ensure_ascii=False)}</script>
<script type="application/ld+json">{json.dumps(local_ld, ensure_ascii=False)}</script>
<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>
{PAGE_HEAD_CSS}
</head>
<body>
<header class="border-b border-gray-200 bg-white">
  <nav class="max-w-6xl mx-auto px-4 py-4 flex justify-between items-center">
    {brand_logo_html("index.html")}
    <div class="flex items-center gap-5">
      {phone_nav_html()}
      <a href="index.html" class="text-sm text-gray-500 hover:text-black flex items-center gap-1">
        <span class="material-symbols-outlined text-base">arrow_back</span> All products
      </a>
    </div>
  </nav>
</header>
<main class="max-w-3xl mx-auto px-4 py-8 sm:py-12">
  <nav class="text-xs text-gray-400 mb-6" aria-label="Breadcrumb">
    <a href="index.html" class="hover:underline">Home</a> /
    <span class="text-gray-600">Custom Vape Order</span>
  </nav>
  <p class="text-xs tracking-widest text-[#0b1c30] font-bold mb-2">CUSTOM ORDER &middot; KILIMANI, NAIROBI</p>
  <h1 class="text-2xl sm:text-3xl font-bold mb-4">Order a Custom Vape in Kilimani</h1>
  <p class="text-gray-600 mb-8">Can't find the brand, flavor, or puff count you want in our catalog? Tell us what you're after and we'll try to source it and deliver it to you in Kilimani. In-stock items deliver in about 15-30 minutes; custom-sourced items may take a little longer, and we'll confirm timing and price on WhatsApp before you commit.</p>

  <div class="border border-gray-200 rounded p-5 sm:p-6 bg-gray-50">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
      <div>
        <label class="text-xs font-bold text-gray-500 block mb-1" for="co-brand">Brand / product</label>
        <input id="co-brand" type="text" placeholder="e.g. Geek Bar, Lost Mary" class="w-full border border-gray-300 rounded px-3 py-2 text-sm">
      </div>
      <div>
        <label class="text-xs font-bold text-gray-500 block mb-1" for="co-flavor">Preferred flavor</label>
        <input id="co-flavor" type="text" placeholder="e.g. Watermelon Ice" class="w-full border border-gray-300 rounded px-3 py-2 text-sm">
      </div>
      <div>
        <label class="text-xs font-bold text-gray-500 block mb-1" for="co-puffs">Puff count / type</label>
        <input id="co-puffs" type="text" placeholder="e.g. 20,000 puffs, rechargeable" class="w-full border border-gray-300 rounded px-3 py-2 text-sm">
      </div>
      <div>
        <label class="text-xs font-bold text-gray-500 block mb-1" for="co-qty">Quantity</label>
        <input id="co-qty" type="number" min="1" value="1" class="w-full border border-gray-300 rounded px-3 py-2 text-sm">
      </div>
    </div>
    <div class="mb-5">
      <label class="text-xs font-bold text-gray-500 block mb-1" for="co-notes">Anything else we should know?</label>
      <textarea id="co-notes" rows="3" placeholder="Delivery address in Kilimani, budget, alternatives you'd accept..." class="w-full border border-gray-300 rounded px-3 py-2 text-sm"></textarea>
    </div>
    <button id="co-submit" type="button" class="btn-wa w-full flex items-center justify-center gap-2 px-6 py-4 rounded font-bold text-sm">
      <svg viewBox="0 0 32 32" class="w-5 h-5" fill="currentColor"><path d="M16.004 2.667c-7.363 0-13.333 5.97-13.333 13.333 0 2.353.615 4.647 1.782 6.667L2.667 29.333l6.822-1.79a13.26 13.26 0 0 0 6.515 1.71h.006c7.362 0 13.333-5.97 13.333-13.333S23.366 2.667 16.004 2.667Zm0 24.4h-.005a11.05 11.05 0 0 1-5.63-1.542l-.404-.24-4.05 1.062 1.082-3.949-.263-.406a11.03 11.03 0 0 1-1.696-5.905c0-6.11 4.97-11.08 11.072-11.08 2.957 0 5.738 1.153 7.828 3.247a10.996 10.996 0 0 1 3.242 7.837c0 6.11-4.97 11.076-11.076 11.076Z"/></svg>
      Send request via WhatsApp
    </button>
    <p class="text-[11px] text-gray-400 mt-2 text-center">Opens WhatsApp with your request pre-filled — nothing is sent until you hit send there.</p>
  </div>

  <section class="mt-12">
    <h2 class="text-lg font-bold mb-4">Custom order FAQ</h2>
    {faq_html}
  </section>

  <div class="mt-10">
    <a href="index.html" class="text-sm font-bold text-[#0b1c30] hover:underline">&larr; Back to all vapes in Kilimani</a>
  </div>
</main>
<footer class="border-t border-gray-200 bg-gray-50 mt-12">
  <div class="max-w-6xl mx-auto px-4 py-8 text-xs text-gray-400 flex flex-wrap items-center justify-center gap-x-2 gap-y-2">
    <span>&copy; Kilimani E-cigs &middot; 15-30 min vape delivery in Kilimani, Nairobi &middot;</span>
    <a href="index.html" class="underline hover:text-gray-600">Browse all vapes in Kilimani</a> &middot;
    {phone_footer_html()}
  </div>
</footer>
<script>
  document.getElementById('co-submit').addEventListener('click', function () {{
    var brand = document.getElementById('co-brand').value.trim();
    var flavor = document.getElementById('co-flavor').value.trim();
    var puffs = document.getElementById('co-puffs').value.trim();
    var qty = document.getElementById('co-qty').value.trim() || '1';
    var notes = document.getElementById('co-notes').value.trim();

    var lines = ["Hi, I'd like to order a custom vape:"];
    if (brand) lines.push("Brand/product: " + brand);
    if (flavor) lines.push("Flavor: " + flavor);
    if (puffs) lines.push("Puffs/type: " + puffs);
    lines.push("Quantity: " + qty);
    if (notes) lines.push("Notes: " + notes);
    lines.push("(Delivery in Kilimani, Nairobi)");

    var msg = lines.join('\\n');
    window.open('https://wa.me/{WHATSAPP_NUMBER}?text=' + encodeURIComponent(msg), '_blank', 'noopener');
  }});
</script>
</body>
</html>
"""

with open(os.path.join(OUT_DIR, "custom-order.html"), "w") as f:
    f.write(render_custom_order_page())

# ---- Location landing pages ----
# One per genuinely-served area, each with real distinct content (not a
# templated city-name swap) to stay clear of Google's doorway-page policy.
# /vapes-kilimani/ is deliberately NOT created — the homepage already owns
# that exact keyword territory in depth; a second page targeting the same
# term would cannibalize it rather than add anything.
LOCATION_PAGES = [
    {
        "slug": "vapes-lavington",
        "meta": 'Vape delivery to Lavington, Nairobi, including Lavington Mall and Valley Arcade. Right next to our Kilimani base, pay on delivery. Order on WhatsApp.',
        "tagline": 'Fast delivery from our Kilimani base, right next door. Pay on delivery.',
        "area": "Lavington",
        "eyebrow": "VAPE DELIVERY IN LAVINGTON, NAIROBI",
        "intro": (
            "Lavington sits right next to Kilimani, so it's one of our fastest, most "
            "reliable delivery zones — quiet residential streets, close enough that "
            "delivery rarely runs into the traffic that slows things down elsewhere in "
            "Nairobi. Whether you're near Lavington Mall, Valley Arcade, or tucked into "
            "one of the estates further in, the same 41-product catalog and 15-30 minute "
            "delivery applies."
        ),
        "faq": [
            ("How fast is vape delivery to Lavington?",
             "Lavington is one of our closest delivery zones to Kilimani, so it's usually on the faster end of our 15-30 minute window."),
            ("Do you deliver to all of Lavington, including near Valley Arcade and Lavington Mall?",
             "Yes — message us your exact location on WhatsApp and we'll confirm before you order, but Lavington overall is well within our regular delivery zone."),
        ],
    },
    {
        "slug": "vapes-westlands",
        "meta": 'Vape delivery to Westlands, Nairobi, around Sarit Centre and The Mall. Disposable vapes and pod kits in 15-30 minutes, pay on delivery. Order on WhatsApp.',
        "tagline": 'Disposable vapes and pod kits delivered across Westlands in 15-30 minutes. Pay on delivery.',
        "area": "Westlands",
        "eyebrow": "VAPE DELIVERY IN WESTLANDS, NAIROBI",
        "intro": (
            "Westlands is one of Nairobi's busiest business and nightlife districts — "
            "Sarit Centre, The Mall, and the bars and restaurants around them mean a lot "
            "of last-minute orders, especially in the evening. We deliver disposable "
            "vapes and pod kits across Westlands in the same 15-30 minutes as our home "
            "base in Kilimani, with pay-on-delivery so there's no need to sort out "
            "payment before your rider arrives."
        ),
        "faq": [
            ("Do you deliver vapes to Westlands at night?",
             "Yes, within our normal operating hours — message us on WhatsApp and we'll confirm we can still reach you before you place the order."),
            ("How long does delivery to Westlands take?",
             "Typically the same 15-30 minutes as the rest of our delivery zone, traffic depending."),
        ],
    },
    {
        "slug": "vapes-karen",
        "meta": 'Vape delivery to Karen, Nairobi. Full catalog in about 15-30 minutes, delivery fee KES 150-200, pay on delivery. Confirm your location on WhatsApp first.',
        "tagline": 'The full catalog delivered to Karen in 15-30 minutes. Pay on delivery.',
        "area": "Karen",
        "eyebrow": "VAPE DELIVERY IN KAREN, NAIROBI",
        "intro": (
            "Karen is further from our Kilimani base than most of the areas we cover — "
            "spacious plots, quieter roads, a genuinely different pace from central "
            "Nairobi. We still deliver the full catalog out to Karen in the same 15-30 "
            "minute window, with the same pay-on-delivery setup as everywhere else — "
            "message us your location on WhatsApp first and we'll confirm before you order."
        ),
        "faq": [
            ("Do you really deliver all the way to Karen in 15-30 minutes?",
             "Yes — despite the distance from Kilimani, Karen deliveries typically still land in our standard 15-30 minute window. We'll confirm timing with you on WhatsApp before you commit to an order."),
            ("Is there an extra delivery fee for Karen given the distance?",
             "The fee stays within our usual KES 150-200 range — we'll always confirm the exact amount on WhatsApp before you order."),
        ],
    },
]

# ---- Shared page shell for location pages + hub: same look as the homepage, paginated catalog ----
# Product cards link to the canonical /products/<slug>.html pages. Each page keeps its own
# self-referencing canonical, a different product order (seeded per page) and its own copy.
import random as _random
import urllib.parse as _urlparse

AREA_WA_SVG = '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>'
AREA_TW_CONFIG = '<script id="tailwind-config">\n      tailwind.config = {\n        darkMode: "class",\n        theme: {\n          extend: {\n            "colors": {\n                    "secondary-fixed": "#d3e3ff", "on-surface": "#191c20", "on-primary": "#ffffff",\n                    "on-primary-fixed-variant": "#454747", "on-tertiary": "#ffffff", "tertiary-fixed-dim": "#b6c4ff",\n                    "surface-container": "#eceef3", "on-tertiary-container": "#5971c4", "tertiary-fixed": "#dce1ff",\n                    "primary-fixed": "#e2e2e2", "primary-fixed-dim": "#c6c6c7", "on-secondary-fixed-variant": "#38485e",\n                    "surface": "#f8f9ff", "on-error": "#ffffff", "on-error-container": "#93000a",\n                    "tertiary-container": "#ffffff", "border-subtle": "#E2E8F0", "text-muted": "#64748B",\n                    "on-secondary-container": "#56657d", "outline-variant": "#c4c7c8", "secondary-container": "#d3e3ff",\n                    "inverse-primary": "#c6c6c7", "surface-container-lowest": "#ffffff", "inverse-on-surface": "#eff0f6",\n                    "background": "#f8f9ff", "tertiary": "#4059aa", "secondary": "#505f76",\n                    "on-tertiary-fixed-variant": "#264191", "error-container": "#ffdad6", "surface-variant": "#e1e2e8",\n                    "accent-gold": "#FFC329", "surface-bright": "#f8f9ff", "on-background": "#191c20",\n                    "inverse-surface": "#2e3135", "on-tertiary-fixed": "#00164e", "secondary-fixed-dim": "#b7c7e2",\n                    "surface-tint": "#5d5f5f", "surface-container-highest": "#e1e2e8", "surface-container-low": "#f2f3f9",\n                    "outline": "#747878", "on-primary-container": "#747676", "error": "#ba1a1a",\n                    "primary-container": "#ffffff", "surface-dim": "#d8dae0", "on-primary-fixed": "#1a1c1c",\n                    "on-secondary": "#ffffff", "surface-container-high": "#e7e8ee", "on-secondary-fixed": "#0b1c30",\n                    "on-surface-variant": "#444748", "primary": "#5d5f5f"\n            },\n            "borderRadius": {"DEFAULT": "0.125rem", "lg": "0.25rem", "xl": "0.5rem", "full": "0.75rem"},\n            "spacing": {"container-max": "1280px", "stack-xl": "64px", "stack-md": "16px", "margin-mobile": "20px", "margin-desktop": "64px", "stack-lg": "32px", "stack-sm": "8px", "gutter": "24px"},\n            "fontFamily": {"headline-md": ["Hanken Grotesk"], "headline-lg-mobile": ["Hanken Grotesk"], "headline-lg": ["Hanken Grotesk"], "label-caps": ["JetBrains Mono"], "display-lg": ["Hanken Grotesk"], "body-sm": ["Inter"], "body-lg": ["Inter"], "label-md": ["Inter"], "body-md": ["Inter"]},\n            "fontSize": {\n                    "headline-md": ["24px", {"lineHeight": "32px", "fontWeight": "600"}],\n                    "headline-lg-mobile": ["28px", {"lineHeight": "36px", "fontWeight": "600"}],\n                    "headline-lg": ["40px", {"lineHeight": "48px", "letterSpacing": "-0.01em", "fontWeight": "600"}],\n                    "label-caps": ["12px", {"lineHeight": "16px", "letterSpacing": "0.1em", "fontWeight": "500"}],\n                    "display-lg": ["64px", {"lineHeight": "72px", "letterSpacing": "-0.02em", "fontWeight": "700"}],\n                    "body-sm": ["14px", {"lineHeight": "20px", "fontWeight": "400"}],\n                    "body-lg": ["18px", {"lineHeight": "28px", "fontWeight": "400"}],\n                    "label-md": ["12px", {"lineHeight": "16px", "fontWeight": "600"}],\n                    "body-md": ["16px", {"lineHeight": "24px", "fontWeight": "400"}]\n            }\n          },\n        },\n      }\n    </script>'
AREA_CSS = """
  .material-symbols-outlined { font-variation-settings: 'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24; }
  html { scroll-behavior: smooth; }
  body { background-color: #f8f9ff; color: #191c20; overflow-x: hidden; }
  .fluid-headline { font-size: clamp(1.5rem, 5vw, 2.5rem); line-height: 1.2; }
  img { max-width: 100%; display: block; }
  .line-clamp-1 { display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
  .line-clamp-2 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  #empty-state.hidden { display: none; }
  @keyframes hotFlicker { 0%,100% { transform: scale(1) rotate(-3deg); } 50% { transform: scale(1.18) rotate(4deg); } }
  @keyframes hotPulse { 0%,100% { box-shadow: 0 0 0 0 rgba(255,90,40,.5); } 60% { box-shadow: 0 0 0 7px rgba(255,90,40,0); } }
  .hot-flame { display: inline-block; transform-origin: 50% 90%; animation: hotFlicker 1.2s ease-in-out infinite; }
  .hot-badge { background: linear-gradient(135deg,#ff3d2e,#ff8a00); animation: hotPulse 2s ease-out infinite; }
  @media (prefers-reduced-motion: reduce) { .hot-flame, .hot-badge { animation: none; } }
  #hot-products-strip::-webkit-scrollbar { display: none; }
  #mf-drawer input[type=checkbox], #mf-drawer input[type=radio] { -webkit-appearance: none; appearance: none; width: 18px; height: 18px; flex: none; margin: 0; padding: 0; background-color: #fff; border: 1.5px solid #9ca3af; color: #0b1c30; box-shadow: none; outline: none; }
  #mf-drawer input[type=checkbox] { border-radius: 4px; }
  #mf-drawer input[type=radio] { border-radius: 50%; }
  #mf-drawer input[type=checkbox]:checked { background-color: #0b1c30; border-color: #0b1c30; background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 16 16' fill='white' xmlns='http://www.w3.org/2000/svg'%3E%3Cpath d='M12.2 4.8 6.6 10.4 3.8 7.6 2.7 8.7l3.9 3.9 6.7-6.7z'/%3E%3C/svg%3E"); background-size: 100% 100%; }
  #mf-drawer input[type=radio]:checked { background-color: #fff; background-image: none; border: 5px solid #0b1c30; }
  #mf-drawer input:focus { box-shadow: none; outline: none; }
"""
AREA_PAGE_SIZE = 200  # show every product (was 12 per page)

# Homepage cart stores {idx, qty}, where idx is the position in the homepage's sorted product list.
# Mirror that sort (see generate_index.py) so a cart built on any page works on every page.
_HOME_CAT_RANK = {"All Time Popular": 0, "Trending": 1, "Best Selling": 2}
_HOME_IDX = {p["SKU"]: i for i, p in enumerate(sorted(
    PRODUCTS,
    key=lambda p: (-(p.get("Popularity") or 0), _HOME_CAT_RANK.get(p.get("Category"), 3), (p.get("Product Name") or "").lower())))}

def _area_wa_link(name=None, area=None, in_stock=True):
    if name and not in_stock:
        msg = f"Hi, is {name} back in stock? I'd like to order one."
    elif name:
        msg = f"Hi, I'd like to order {name}" + (f" delivered to {area}" if area else "")
    else:
        msg = "Hi, I'd like to order a vape" + (f" delivered to {area}" if area else "")
    return "https://wa.me/254118174145?text=" + _urlparse.quote(msg)

def _area_order(seed, products=None):
    pool = list(PRODUCTS if products is None else products)
    _random.Random(seed).shuffle(pool)
    pool.sort(key=lambda p: 0 if p.get("InStock") else 1)  # stable: in-stock first, shuffled within
    return pool

def _area_card(p, area):
    name = esc(p["Product Name"])
    slug = esc(p["slug"])
    if p.get("Image URL"):
        img = f'<img src="{esc(p["Image URL"])}" alt="{name}" loading="lazy" decoding="async" class="w-full h-full object-cover">'
    else:
        img = '<span class="material-symbols-outlined text-[48px] text-text-muted opacity-40">image</span>'
    disc = (f'<div class="absolute top-2 left-2 sm:top-3 sm:left-3"><span class="bg-on-secondary-fixed text-white px-2 py-1 text-[10px] font-label-caps">-{esc(p["Discount %"])}</span></div>') if p.get("Discount %") else ""
    oos = '<div class="absolute top-2 right-2 sm:top-3 sm:right-3"><span class="bg-red-600 text-white px-2 py-1 text-[10px] font-label-caps">OUT OF STOCK</span></div>' if not p.get("InStock") else ""
    price = f'KES {int(p["Price (KES)"]):,}' if p.get("Price (KES)") else "Ask for price"
    orig = (f'<span class="text-text-muted text-[11px] line-through ml-1">KES {int(p["Original Price (KES)"]):,}</span>'
            if p.get("Original Price (KES)") else "")
    flavor = f'<p class="text-[11px] text-text-muted mb-1 line-clamp-1">{esc(p["Flavor"])}</p>' if p.get("Flavor") else ""
    wa = esc(_area_wa_link(p["Product Name"], area, p.get("InStock")))
    idx = _HOME_IDX[p["SKU"]]
    dis = "" if p.get("InStock") else "opacity-40 pointer-events-none"
    lbl = "ADD TO CART" if p.get("InStock") else "OUT OF STOCK"
    multi = bool(p.get("Flavor Options"))
    return (f'<div class="area-card group flex flex-col">'
            f'<a href="../products/{slug}.html" class="block"><div class="aspect-[4/5] bg-white mb-3 sm:mb-4 relative overflow-hidden border border-border-subtle group-hover:border-on-secondary-fixed transition-colors flex items-center justify-center">{img}{disc}{oos}</div>'
            f'<h3 class="font-body-md text-sm sm:text-body-md font-bold mb-1 line-clamp-2">{name}</h3></a>{flavor}'
            f'<p class="font-label-md text-label-md text-tertiary mb-2 sm:mb-3">{price}{orig}</p>'
            f'<div class="flex gap-2 mt-auto"><button type="button" data-add-idx="{idx}" class="add-to-cart-inline {dis} flex-1 min-w-0 flex items-center justify-center gap-2 border border-border-subtle py-2.5 sm:py-3 font-label-caps text-[10px] sm:text-label-caps hover:bg-surface-container transition-colors"><span class="material-symbols-outlined text-[16px] sm:text-[18px]">add_shopping_cart</span><span>{lbl}</span></button>'
            f'<a href="{wa}" target="_blank" rel="noopener" aria-label="Order {name} on WhatsApp" class="shrink-0 w-11 sm:w-12 flex items-center justify-center bg-[#25D366] text-white hover:opacity-90 transition-opacity">{AREA_WA_SVG}</a></div></div>')

AREA_HOT_SKUS = [
    "prod_01KDNCWZCDS6QG0Z0G9RNBM8T0",  # Lost Mary MT35000 Turbo
    "prod_01KDNNEXR5QNSYTQXJ1Y05WTFF",  # Solobar 50000
    "prod_01KDRF3XW6565PHZBCBNKQTT83",  # Elfbar Raya D3 25K
    "prod_01M0QGZ4JKQDV4Y3GD3NFP1871",  # Al Fakher Crown Bar Mega Max 40K
    "prod_01KDSDS6Y5V7BCHXYM5GHWWMA0",  # Lost Mary BM15000
    "prod_01KDR00V7CKSC8XYY7QAQ95RA2",  # Lost Mary MT15000 Turbo
    "prod_01KZNDHWR4S90XRX1YP4R631Z0",  # Elfbar Raya D3 Blueberry Ice
    "prod_01KDR0G9NARZ2CN8KSF80K8QE9",  # Elfbar E-shisha 16000
]

def _area_hot_card(p):
    img = (f'<img src="{esc(p["Image URL"])}" alt="{esc(p["Product Name"])}" loading="lazy" decoding="async" class="w-full h-full object-cover">'
           if p.get("Image URL") else '<span class="material-symbols-outlined text-[32px] text-text-muted opacity-40">image</span>')
    price = f'KES {int(p["Price (KES)"]):,}' if p.get("Price (KES)") else ""
    orig = (f'<span class="text-text-muted text-[10px] font-normal line-through ml-1">{int(p["Original Price (KES)"]):,}</span>'
            if p.get("Original Price (KES)") else "")
    savings = int(p.get("Original Price (KES)") or 0) - int(p.get("Price (KES)") or 0)
    save = f'<p class="text-[11px] font-bold" style="color:#e8590c">Save KES {savings:,}</p>' if savings > 0 else ""
    return (f'<a href="../products/{esc(p["slug"])}.html" class="hot-card group snap-center shrink-0 w-[190px] sm:w-[230px] block" style="transition:transform .15s ease-out,opacity .15s ease-out;will-change:transform">'
            f'<div class="aspect-square bg-white mb-2 relative overflow-hidden border border-border-subtle group-hover:border-on-secondary-fixed transition-colors flex items-center justify-center">{img}'
            f'<span class="hot-badge absolute top-1.5 left-1.5 inline-flex items-center gap-0.5 text-white rounded-full px-2 py-0.5 text-[10px] font-extrabold tracking-wider shadow"><span class="hot-flame material-symbols-outlined text-[13px] leading-none" style="font-variation-settings:\'FILL\' 1">local_fire_department</span>HOT</span></div>'
            f'<h3 class="font-body-md text-[13px] sm:text-sm font-bold leading-tight line-clamp-2 mb-0.5">{esc(p["Product Name"])}</h3>'
            f'<p class="font-label-md text-[14px] font-bold text-tertiary">{price}{orig}</p>{save}</a>')

def _area_hot_section():
    by_sku = {p["SKU"]: p for p in PRODUCTS}
    cards = "".join(_area_hot_card(by_sku[k]) for k in AREA_HOT_SKUS if k in by_sku and by_sku[k].get("InStock"))
    if not cards:
        return ""
    return (
        '<section class="px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto pt-6 sm:pt-8" id="hot-products">'
        '<div style="background:linear-gradient(180deg,#fff3ec 0%,#ffffff 100%);border:1px solid #ffdccb;border-radius:14px;padding:14px 0 6px">'
        '<div class="flex items-center gap-2 px-4 mb-1"><span class="hot-flame material-symbols-outlined" style="font-size:30px;color:#ff4d2e;font-variation-settings:\'FILL\' 1">local_fire_department</span>'
        '<div><p class="font-label-caps text-label-caps text-on-secondary-fixed font-extrabold leading-none" style="letter-spacing:.2em">HOT RIGHT NOW</p>'
        '<p class="text-[11px] text-text-muted mt-1">Swipe to explore what\'s trending</p></div></div>'
        f'<div id="hot-products-strip" class="flex items-center gap-3 overflow-x-auto snap-x snap-mandatory py-3 px-4" style="scrollbar-width:none;-webkit-overflow-scrolling:touch">{cards}</div>'
        '</div></section>'
    )

AREA_PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>__TITLE__</title>
<meta name="description" content="__DESC__"/>
<link rel="canonical" href="__CANON__"/>
<meta property="og:type" content="website"/>
<meta property="og:site_name" content="Kilimani E-cigs"/>
<meta property="og:title" content="__TITLE__"/>
<meta property="og:description" content="__DESC__"/>
<meta property="og:url" content="__CANON__"/>
__SEO_META__
__GEO__
__FAVICON__
__LD__
<script src="https://cdn.tailwindcss.com?plugins=forms,container-queries"></script>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@100..900&family=Inter:wght@100..900&family=JetBrains+Mono:wght@100..900&family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap" rel="stylesheet"/>
__TWCONFIG__
<style>__CSS__</style>
</head>
<body class="font-body-md">
<header class="sticky top-0 z-50 bg-white border-b border-border-subtle">
<nav class="max-w-container-max mx-auto px-4 sm:px-6 lg:px-margin-desktop h-[64px] sm:h-[72px] flex items-center justify-between gap-4">
__LOGO__
<div class="hidden md:flex items-center gap-8">
<a class="text-text-muted hover:text-on-secondary-fixed transition-colors font-body-md text-body-md" href="../index.html#catalog-view">Shop</a>
<a class="text-text-muted hover:text-on-secondary-fixed transition-colors font-body-md text-body-md" href="../vape-delivery-nairobi/">Areas We Deliver</a>
<a class="text-text-muted hover:text-on-secondary-fixed transition-colors font-body-md text-body-md" href="../Wholesale.html">Wholesale</a>
<a class="text-text-muted hover:text-on-secondary-fixed transition-colors font-body-md text-body-md" href="../custom-order.html">Custom Order</a>
</div>
<div class="flex items-center gap-4">
__PHONE__
<button id="cart-toggle-btn" type="button" aria-label="Cart" class="relative flex items-center justify-center hover:opacity-80 transition-opacity">
<span class="material-symbols-outlined text-on-secondary-fixed">shopping_cart</span>
<span id="cart-badge" class="hidden absolute -top-2 -right-2 bg-on-secondary-fixed text-white text-[10px] font-bold w-4 h-4 rounded-full flex items-center justify-center">0</span>
</button>
<button id="menu-open-btn" type="button" aria-label="Menu" class="md:hidden relative flex items-center justify-center"><span class="material-symbols-outlined text-on-secondary-fixed">menu</span></button>
</div>
</nav>
<div id="cart-panel" class="hidden absolute right-4 sm:right-6 lg:right-margin-desktop top-[64px] sm:top-[72px] w-[90vw] max-w-sm bg-white border border-border-subtle rounded shadow-xl z-50">
<div class="p-4 border-b border-border-subtle flex justify-between items-center">
<span class="font-bold font-body-md">Your Cart</span>
<button id="cart-close-btn" type="button" aria-label="Close cart" class="material-symbols-outlined text-text-muted hover:text-on-surface">close</button>
</div>
<div id="cart-items" class="max-h-72 overflow-y-auto divide-y divide-border-subtle"></div>
<div id="cart-empty" class="p-6 text-center text-text-muted text-body-sm">Your cart is empty.</div>
<div id="cart-footer" class="hidden p-4 border-t border-border-subtle">
<div class="flex justify-between mb-3 font-bold"><span>Total</span><span id="cart-total">KES 0</span></div>
<a id="cart-checkout-btn" href="#" target="_blank" rel="noopener" class="flex items-center justify-center gap-2 bg-[#25D366] text-white px-4 py-3 font-label-caps text-label-caps hover:opacity-90 transition-opacity rounded w-full">__WA_SVG__<span>CHECKOUT VIA WHATSAPP</span></a>
</div>
</div>
</header>
<main>
<section class="relative overflow-hidden text-white sm:min-h-[320px] flex items-center" style="background:linear-gradient(135deg,#0b1c30 0%,#1b3a63 65%,#4059aa 130%)">
__HERO_BG__
<div class="relative z-10 w-full max-w-container-max mx-auto px-4 sm:px-6 lg:px-margin-desktop py-10 sm:py-14__HERO_PAD__">
<nav class="text-xs text-white/60 mb-4" aria-label="Breadcrumb">__BREADCRUMB__</nav>
<h1 class="font-headline-lg font-bold text-3xl sm:text-4xl lg:text-5xl leading-tight mb-3 max-w-3xl">__H1__</h1>
<p class="font-body-lg text-base sm:text-body-lg text-white/80 max-w-2xl mb-6">__INTRO__</p>
<div class="flex flex-col sm:flex-row gap-3 max-w-xl">
<a href="__WA_GENERIC__" target="_blank" rel="noopener" class="flex-1 flex items-center justify-center gap-2 bg-[#25D366] text-white px-6 py-4 rounded font-label-caps text-label-caps hover:opacity-90 transition-opacity">__WA_SVG__<span>ORDER VIA WHATSAPP</span></a>
<a href="#catalog-view" class="flex-1 flex items-center justify-center gap-2 border border-white/40 text-white px-6 py-4 rounded font-label-caps text-label-caps hover:bg-white/10 transition-colors"><span>SHOP THE CATALOG</span><span class="material-symbols-outlined text-[18px]">arrow_downward</span></a>
</div>
</div>
</section>
<section class="bg-amber-50 border-y border-amber-200">
<div class="max-w-container-max mx-auto px-4 sm:px-6 lg:px-margin-desktop py-4 flex items-start sm:items-center gap-3">
<span class="shrink-0 flex items-center justify-center w-10 h-10 rounded-full bg-on-secondary-fixed text-white text-sm font-bold">18+</span>
<p class="text-sm text-on-surface"><strong>Age verification: adults 18 and over only.</strong> By ordering from this site you confirm you are 18 or older. Our products contain nicotine, which is addictive. We do not sell to anyone under 18.</p>
</div>
</section>
__BEFORE_CATALOG__
__HOT__
<section class="py-8 sm:py-stack-xl px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto" id="catalog-view">
<div class="mb-4">
<h2 class="fluid-headline font-headline-lg font-bold text-on-surface">__CAT_HEADING__</h2>
<p class="font-body-md text-body-md text-text-muted" id="result-count">__COUNT_TEXT__</p>
</div>
<div class="flex flex-col sm:flex-row gap-3 sm:items-center mb-4">
<div class="flex-1 flex flex-wrap gap-2" id="brand-filters">__BRAND_CHIPS__</div>
<button id="filter-open-btn" type="button" class="relative inline-flex items-center justify-center gap-2 border border-border-subtle rounded px-4 py-2 text-body-sm font-body-sm font-bold bg-white hover:border-on-secondary-fixed transition-colors"><span class="material-symbols-outlined text-[20px]">tune</span>Filter &amp; sort<span id="filter-open-dot" class="hidden absolute -top-1 -right-1 w-2.5 h-2.5 bg-red-600 rounded-full"></span></button>
</div>
<div id="active-filter-bar" class="hidden mb-4 flex items-center justify-between gap-3 bg-white border border-border-subtle rounded px-3 py-2 text-[13px]"><span id="active-filter-text" class="min-w-0 truncate"></span><button id="active-filter-clear" type="button" class="shrink-0 inline-flex items-center gap-1 font-bold text-on-secondary-fixed underline"><span class="material-symbols-outlined text-[16px]">close</span>Clear</button></div>
<div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-gutter" id="product-grid">
__GRID__
</div>
<p class="text-center text-text-muted py-16 hidden" id="empty-state">No products match this filter.</p>
<div id="pagination" class="flex justify-center items-center gap-2 mt-8 sm:mt-stack-lg flex-wrap"></div>
</section>
<section class="py-10 sm:py-stack-lg border-t border-border-subtle bg-white">
<div class="max-w-container-max mx-auto px-4 sm:px-6 lg:px-margin-desktop grid grid-cols-2 lg:grid-cols-4 gap-6 sm:gap-stack-lg text-center">
<div class="flex flex-col items-center"><span class="material-symbols-outlined text-[32px] text-on-secondary-fixed mb-2">bolt</span><h3 class="font-bold mb-1">Fast Delivery</h3><p class="text-sm text-text-muted">15-30 minutes from our Kilimani base.</p></div>
<div class="flex flex-col items-center"><span class="material-symbols-outlined text-[32px] text-on-secondary-fixed mb-2">payments</span><h3 class="font-bold mb-1">Pay on Delivery</h3><p class="text-sm text-text-muted">No need to pay before your rider arrives.</p></div>
<div class="flex flex-col items-center"><span class="material-symbols-outlined text-[32px] text-on-secondary-fixed mb-2">verified</span><h3 class="font-bold mb-1">Genuine Products</h3><p class="text-sm text-text-muted">Lost Mary, Elfbar, Solobar, Al Fakher and more.</p></div>
<div class="flex flex-col items-center"><span class="material-symbols-outlined text-[32px] text-on-secondary-fixed mb-2">support_agent</span><h3 class="font-bold mb-1">WhatsApp Support</h3><p class="text-sm text-text-muted">Chat with us to confirm stock and delivery.</p></div>
</div>
</section>
__ABOUT__
__FAQ__
__OTHER_AREAS__
</main>
<footer class="border-t border-border-subtle bg-white">
<div class="max-w-container-max mx-auto px-4 sm:px-6 lg:px-margin-desktop py-8 text-xs text-text-muted flex flex-wrap items-center justify-center gap-x-3 gap-y-2">
<span>&copy; Kilimani E-cigs &middot; 15-30 min vape delivery across Nairobi &middot;</span>
<a href="../index.html" class="underline hover:text-on-secondary-fixed">Browse all vapes</a>
<a href="../vape-delivery-nairobi/" class="underline hover:text-on-secondary-fixed">Areas we deliver</a>
<a href="../custom-order.html" class="underline hover:text-on-secondary-fixed">Custom order</a>
<span>&middot;</span>
__PHONE_FOOTER__
</div>
</footer>
<a href="__WA_GENERIC__" target="_blank" rel="noopener" aria-label="Order on WhatsApp" class="fixed bottom-6 right-5 sm:bottom-10 sm:right-8 z-[60] w-14 h-14 sm:w-16 sm:h-16 rounded-full bg-[#25D366] text-white shadow-lg flex items-center justify-center hover:scale-105 transition-transform">__WA_SVG_FLOAT__</a>
<div id="mf-backdrop" class="hidden fixed inset-0 z-[80]" style="background:rgba(0,0,0,.4)"></div>
<aside id="mf-drawer" aria-label="Filter and sort products" aria-hidden="true" class="fixed top-0 right-0 h-full bg-white z-[90] shadow-xl flex flex-col" style="width:70%;min-width:260px;max-width:380px;transform:translateX(100%);transition:transform .3s ease">
<div class="flex items-center justify-between px-4 py-4 border-b border-border-subtle shrink-0">
<span class="font-label-caps text-label-caps text-on-secondary-fixed tracking-widest font-bold">MENU</span>
<button id="mf-close" type="button" aria-label="Close" class="material-symbols-outlined text-text-muted">close</button>
</div>
<div class="px-4 pt-3 shrink-0"><div class="relative"><input id="mf-search" type="text" placeholder="Search flavor, brand..." autocomplete="off" class="w-full border border-border-subtle rounded px-3 py-2 pr-9 text-[14px] bg-white"><span class="material-symbols-outlined absolute right-2 top-2 text-text-muted text-[20px]">search</span></div></div>
<div class="flex-1 overflow-y-auto px-4 py-3">
<nav class="border-y border-border-subtle mb-4">
<a class="block py-3 border-b border-border-subtle font-bold text-on-secondary-fixed" href="#catalog-view" data-mf-nav>Shop</a>
<a class="block py-3 border-b border-border-subtle text-text-muted" href="../vape-delivery-nairobi/">Areas We Deliver</a>
<a class="block py-3 border-b border-border-subtle text-text-muted" href="../Wholesale.html">Wholesale</a>
<a class="block py-3 text-text-muted" href="../custom-order.html">Custom Order</a>
</nav>
<p class="flex items-center gap-1 text-[12px] text-on-secondary-fixed font-bold tracking-widest mb-1"><span class="material-symbols-outlined text-[18px]">swap_vert</span>SORT BY</p>
<div class="mb-3 border-b border-border-subtle pb-2">
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-sort" value="popular" checked>Featured</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-sort" value="name">Name (A-Z)</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-sort" value="price-asc">Price: Low to High</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-sort" value="price-desc">Price: High to Low</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-sort" value="discount">Biggest Discount</label>
</div>
<p class="flex items-center gap-1 text-[12px] text-on-secondary-fixed font-bold tracking-widest mb-2"><span class="material-symbols-outlined text-[18px]">tune</span>FILTER</p>
<p class="text-[11px] text-text-muted font-bold tracking-widest mb-1">SHOW</p>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="checkbox" id="mf-hot"><span class="material-symbols-outlined text-[16px] leading-none text-red-600" style="font-variation-settings:'FILL' 1">local_fire_department</span>Hot only</label>
<p class="text-[11px] text-text-muted font-bold tracking-widest mt-4 mb-1">VAPE BRAND <span class="font-normal tracking-normal">(tick as many as you like)</span></p>
<div id="mf-brands"></div>
<p class="text-[11px] text-text-muted font-bold tracking-widest mt-4 mb-1">PRICE (KES)</p>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-price" value="" checked>Any price</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-price" value="lt2000">Under 2,000</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-price" value="2000-2999">2,000 - 2,999</label>
<label class="flex items-center gap-2 py-2 text-[14px]"><input type="radio" name="mf-price" value="gte3000">3,000+</label>
</div>
<div class="shrink-0 border-t border-border-subtle p-3 flex flex-col gap-2">
<button id="mf-apply" type="button" class="w-full bg-on-secondary-fixed text-white py-2.5 font-label-caps text-[12px] tracking-widest">SHOW <span id="mf-count"></span> PRODUCTS</button>
<button id="mf-clear" type="button" class="w-full text-[12px] text-text-muted underline py-1">Clear all</button>
</div>
</aside>
<script>
(function () {
  var P = __DATA__;
  var PAGE = __PAGE_SIZE__;
  var AREA = "__AREA__";
  var WA_NUM = '254118174145';
  var CART_KEY = 'kilimani_cart';
  var WA_SVG = __WA_SVG_JS__;
  var state = { brands: [], sort: 'popular', hot: false, price: '', q: '', page: 1 };
  var byIdx = {};
  P.forEach(function (p) { byIdx[p.k] = p; });

  var $ = function (id) { return document.getElementById(id); };
  var grid = $('product-grid'), pager = $('pagination'), countEl = $('result-count'), view = $('catalog-view'), empty = $('empty-state');
  var CHIP_BASE = 'brand-chip px-4 py-2 rounded-full border text-body-sm font-body-sm font-bold transition-colors ';
  var CHIP_ON = 'bg-on-secondary-fixed text-white border-on-secondary-fixed';
  var CHIP_OFF = 'bg-white border-border-subtle hover:border-on-secondary-fixed';

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function money(n) { return 'KES ' + Number(n || 0).toLocaleString('en-US'); }

  function waHref(p) {
    var fl = p.m ? ' (please confirm the flavour with me)' : (p.f ? ' (' + p.f + ')' : '');
    var m = p.x
      ? "Hi, I'd like to order " + p.n + fl + (AREA ? ' delivered to ' + AREA : '')
      : 'Hi, is ' + p.n + fl + " back in stock? I'd like to order one.";
    return 'https://wa.me/' + WA_NUM + '?text=' + encodeURIComponent(m);
  }
  function card(p) {
    var img = p.i ? '<img src="' + esc(p.i) + '" alt="' + esc(p.n) + '" loading="lazy" decoding="async" class="w-full h-full object-cover">' : '<span class="material-symbols-outlined text-[48px] text-text-muted opacity-40">image</span>';
    var disc = p.d ? '<div class="absolute top-2 left-2 sm:top-3 sm:left-3"><span class="bg-on-secondary-fixed text-white px-2 py-1 text-[10px] font-label-caps">-' + esc(p.d) + '</span></div>' : '';
    var oos = p.x ? '' : '<div class="absolute top-2 right-2 sm:top-3 sm:right-3"><span class="bg-red-600 text-white px-2 py-1 text-[10px] font-label-caps">OUT OF STOCK</span></div>';
    var price = p.p ? money(p.p) : '&mdash;';
    var orig = p.o ? '<span class="text-text-muted text-[11px] line-through ml-1">' + money(p.o) + '</span>' : '';
    var flavor = p.f ? '<p class="text-[11px] text-text-muted mb-1 line-clamp-1">' + esc(p.f) + '</p>' : '';
    var href = '../products/' + esc(p.s) + '.html';
    return '<div class="area-card group flex flex-col">' +
      '<a href="' + href + '" class="block"><div class="aspect-[4/5] bg-white mb-3 sm:mb-4 relative overflow-hidden border border-border-subtle group-hover:border-on-secondary-fixed transition-colors flex items-center justify-center">' + img + disc + oos + '</div>' +
      '<h3 class="font-body-md text-sm sm:text-body-md font-bold mb-1 line-clamp-2">' + esc(p.n) + '</h3></a>' + flavor +
      '<p class="font-label-md text-label-md text-tertiary mb-2 sm:mb-3">' + price + orig + '</p>' +
      '<div class="flex gap-2 mt-auto"><button type="button" data-add-idx="' + p.k + '" class="add-to-cart-inline ' + (p.x ? '' : 'opacity-40 pointer-events-none') + ' flex-1 min-w-0 flex items-center justify-center gap-2 border border-border-subtle py-2.5 sm:py-3 font-label-caps text-[10px] sm:text-label-caps hover:bg-surface-container transition-colors"><span class="material-symbols-outlined text-[16px] sm:text-[18px]">add_shopping_cart</span><span>' + (p.x ? 'ADD TO CART' : 'OUT OF STOCK') + '</span></button>' +
      '<a href="' + esc(waHref(p)) + '" target="_blank" rel="noopener" aria-label="Order ' + esc(p.n) + ' on WhatsApp" class="shrink-0 w-11 sm:w-12 flex items-center justify-center bg-[#25D366] text-white hover:opacity-90 transition-opacity">' + WA_SVG + '</a></div></div>';
  }

  /* ---------- filtering / sorting ---------- */
  function discount(p) { return (p.o && p.p) ? (p.o - p.p) / p.o : 0; }
  function match(p) {
    if (state.brands.length && state.brands.indexOf(p.b) < 0) return false;
    if (state.hot && !p.h) return false;
    if (state.q && p.t.indexOf(state.q) < 0) return false;
    var pr = p.p || 0;
    if (state.price === 'lt2000' && !(pr < 2000)) return false;
    if (state.price === '2000-2999' && !(pr >= 2000 && pr < 3000)) return false;
    if (state.price === 'gte3000' && !(pr >= 3000)) return false;
    return true;
  }
  function items() {
    var a = P.filter(match);
    if (state.sort === 'name') a = a.slice().sort(function (x, y) { return x.n.localeCompare(y.n); });
    else if (state.sort === 'price-asc') a = a.slice().sort(function (x, y) { return (x.p || 0) - (y.p || 0); });
    else if (state.sort === 'price-desc') a = a.slice().sort(function (x, y) { return (y.p || 0) - (x.p || 0); });
    else if (state.sort === 'discount') a = a.slice().sort(function (x, y) { return discount(y) - discount(x); });
    return a;
  }
  function filtersActive() { return state.brands.length > 0 || state.hot || state.price !== '' || state.q !== ''; }
  var PRICE_LABEL = { 'lt2000': 'Under 2,000', '2000-2999': '2,000 - 2,999', 'gte3000': '3,000+' };
  function syncChips() {
    document.querySelectorAll('#brand-filters [data-brand]').forEach(function (c) {
      var b = c.dataset.brand;
      var on = b === 'All' ? state.brands.length === 0 : (state.brands.length === 1 && state.brands[0] === b);
      c.className = CHIP_BASE + (on ? CHIP_ON : CHIP_OFF);
    });
    document.querySelectorAll('#mf-brands input').forEach(function (i) { i.checked = state.brands.indexOf(i.value) > -1; });
  }
  function syncBars() {
    var act = filtersActive();
    $('filter-open-dot').classList.toggle('hidden', !act);
    var bar = $('active-filter-bar');
    bar.classList.toggle('hidden', !act);
    if (act) {
      var parts = [];
      if (state.hot) parts.push('Hot only');
      if (state.brands.length) parts.push(state.brands.join(', '));
      if (state.price) parts.push(PRICE_LABEL[state.price]);
      if (state.q) parts.push('"' + state.q + '"');
      $('active-filter-text').textContent = 'Filtered: ' + parts.join(' \u00b7 ');
    }
  }

  /* ---------- pagination ---------- */
  function pageBtn(label, page, disabled) {
    var dis = disabled ? 'opacity-40 pointer-events-none' : '';
    var act = page === state.page ? 'bg-on-secondary-fixed text-white border-on-secondary-fixed' : 'bg-white hover:border-on-secondary-fixed';
    return '<button type="button" data-page="' + page + '" class="page-btn ' + dis + ' ' + act + ' border border-border-subtle rounded w-9 h-9 flex items-center justify-center text-body-sm font-body-sm transition-colors">' + label + '</button>';
  }
  function renderPager(total) {
    if (total <= 1) { pager.innerHTML = ''; return; }
    var out = [pageBtn('&laquo;', state.page - 1, state.page === 1)];
    for (var i = 1; i <= total; i++) {
      if (i === 1 || i === total || Math.abs(i - state.page) <= 1) out.push(pageBtn(i, i, false));
      else if (Math.abs(i - state.page) === 2) out.push('<span class="px-1 text-text-muted">&hellip;</span>');
    }
    out.push(pageBtn('&raquo;', state.page + 1, state.page === total));
    pager.innerHTML = out.join('');
    pager.querySelectorAll('.page-btn').forEach(function (b) {
      b.addEventListener('click', function () { state.page = parseInt(b.dataset.page, 10); render(true); });
    });
  }
  function render(scroll) {
    var a = items();
    var total = Math.max(1, Math.ceil(a.length / PAGE));
    if (state.page > total) state.page = total;
    var start = (state.page - 1) * PAGE;
    var slice = a.slice(start, start + PAGE);
    grid.innerHTML = slice.map(card).join('');
    empty.classList.toggle('hidden', a.length !== 0);
    countEl.textContent = a.length ? ('Showing ' + (start + 1) + '\u2013' + (start + slice.length) + ' of ' + a.length + ' products') : '';
    $('mf-count').textContent = a.length;
    renderPager(total);
    syncChips();
    syncBars();
    if (scroll) view.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function change() { state.page = 1; render(false); }

  /* ---------- drawer ---------- */
  var drawer = $('mf-drawer'), backdrop = $('mf-backdrop');
  function drawerOpen() { backdrop.classList.remove('hidden'); drawer.style.transform = 'translateX(0)'; drawer.setAttribute('aria-hidden', 'false'); }
  function drawerClose() { backdrop.classList.add('hidden'); drawer.style.transform = 'translateX(100%)'; drawer.setAttribute('aria-hidden', 'true'); }
  $('filter-open-btn').addEventListener('click', drawerOpen);
  $('menu-open-btn').addEventListener('click', drawerOpen);
  $('mf-close').addEventListener('click', drawerClose);
  backdrop.addEventListener('click', drawerClose);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') drawerClose(); });
  document.querySelectorAll('[data-mf-nav]').forEach(function (a) { a.addEventListener('click', drawerClose); });
  $('mf-apply').addEventListener('click', function () { drawerClose(); view.scrollIntoView({ behavior: 'smooth', block: 'start' }); });

  var brandList = [];
  P.forEach(function (p) { if (p.b && brandList.indexOf(p.b) < 0) brandList.push(p.b); });
  brandList.sort();
  $('mf-brands').innerHTML = brandList.map(function (b) {
    return '<label class="flex items-center gap-2 py-2 text-[14px]"><input type="checkbox" value="' + esc(b) + '">' + esc(b) + '</label>';
  }).join('');
  $('mf-brands').addEventListener('change', function () {
    state.brands = Array.prototype.map.call($('mf-brands').querySelectorAll('input:checked'), function (i) { return i.value; });
    change();
  });
  document.querySelectorAll('input[name="mf-sort"]').forEach(function (r) { r.addEventListener('change', function () { state.sort = r.value; change(); }); });
  document.querySelectorAll('input[name="mf-price"]').forEach(function (r) { r.addEventListener('change', function () { state.price = r.value; change(); }); });
  $('mf-hot').addEventListener('change', function () { state.hot = $('mf-hot').checked; change(); });
  $('mf-search').addEventListener('input', function () { state.q = $('mf-search').value.trim().toLowerCase(); change(); });
  function clearAll() {
    state.brands = []; state.hot = false; state.price = ''; state.q = ''; state.sort = 'popular';
    $('mf-hot').checked = false; $('mf-search').value = '';
    document.querySelector('input[name="mf-price"][value=""]').checked = true;
    document.querySelector('input[name="mf-sort"][value="popular"]').checked = true;
    change();
  }
  $('mf-clear').addEventListener('click', clearAll);
  $('active-filter-clear').addEventListener('click', clearAll);
  document.querySelectorAll('#brand-filters [data-brand]').forEach(function (c) {
    c.addEventListener('click', function () {
      state.brands = c.dataset.brand === 'All' ? [] : [c.dataset.brand];
      change();
    });
  });

  /* ---------- cart (same storage key + index scheme as the homepage, so the cart carries across pages) ---------- */
  var cart = [];
  try { var saved = safeGet(CART_KEY); if (saved) cart = JSON.parse(saved); } catch (e) { cart = []; }
  if (!Array.isArray(cart)) cart = [];
  function saveCart() { safeSet(CART_KEY, JSON.stringify(cart)); }
  var cartPanel = $('cart-panel'), cartToggle = $('cart-toggle-btn');
  function cartTotal() { return cart.reduce(function (s, c) { var p = byIdx[c.idx]; return s + (p && p.p ? p.p * c.qty : 0); }, 0); }
  function renderCart() {
    var count = cart.reduce(function (s, c) { return s + c.qty; }, 0);
    var badge = $('cart-badge');
    badge.textContent = count;
    badge.classList.toggle('hidden', count === 0);
    if (!cart.length) {
      $('cart-items').innerHTML = '';
      $('cart-empty').classList.remove('hidden');
      $('cart-footer').classList.add('hidden');
      return;
    }
    $('cart-empty').classList.add('hidden');
    $('cart-footer').classList.remove('hidden');
    $('cart-items').innerHTML = cart.map(function (c) {
      var p = byIdx[c.idx];
      if (!p) return '';
      var img = p.i ? '<img src="' + esc(p.i) + '" loading="lazy" decoding="async" class="w-12 h-12 object-cover rounded" alt="">' : '<div class="w-12 h-12 bg-surface-container rounded flex items-center justify-center"><span class="material-symbols-outlined text-text-muted text-[18px]">image</span></div>';
      return '<div class="p-3 flex items-center gap-3">' + img +
        '<div class="flex-1 min-w-0"><p class="font-body-sm font-semibold line-clamp-1">' + esc(p.n) + '</p>' +
        '<p class="text-[11px] text-text-muted">' + c.qty + ' &times; ' + money(p.p) + ' = ' + money((p.p || 0) * c.qty) + '</p></div>' +
        '<button type="button" data-remove-idx="' + c.idx + '" aria-label="Remove" class="material-symbols-outlined text-text-muted hover:text-error text-[18px]">delete</button></div>';
    }).join('');
    $('cart-total').textContent = money(cartTotal());
    var lines = cart.map(function (c) {
      var p = byIdx[c.idx];
      if (!p) return '';
      var fl = p.m ? ' (flavour to be confirmed)' : (p.f ? ' (' + p.f + ')' : '');
      return c.qty + ' x ' + p.n + fl + ' - ' + money(p.p) + ' each';
    }).join('\n');
    var msg = "Hi, I'd like to order:\n" + lines + '\n\nTotal: ' + money(cartTotal()) + (AREA ? '\nDelivery to: ' + AREA : '');
    $('cart-checkout-btn').href = 'https://wa.me/' + WA_NUM + '?text=' + encodeURIComponent(msg);
    $('cart-items').querySelectorAll('[data-remove-idx]').forEach(function (b) {
      b.addEventListener('click', function () {
        var i = cart.findIndex(function (c) { return c.idx === parseInt(b.dataset.removeIdx, 10); });
        if (i > -1) cart.splice(i, 1);
        renderCart(); saveCart();
      });
    });
  }
  function addToCart(idx) {
    var p = byIdx[idx];
    if (!p || !p.x) return;
    var ex = cart.find(function (c) { return c.idx === idx; });
    if (ex) ex.qty += 1; else cart.push({ idx: idx, qty: 1 });
    renderCart(); saveCart();
    cartPanel.classList.remove('hidden');
  }
  cartToggle.addEventListener('click', function () { cartPanel.classList.toggle('hidden'); });
  $('cart-close-btn').addEventListener('click', function () { cartPanel.classList.add('hidden'); });
  document.addEventListener('click', function (e) {
    if (!cartPanel.contains(e.target) && !cartToggle.contains(e.target)) cartPanel.classList.add('hidden');
  });
  grid.addEventListener('click', function (e) {
    var b = e.target.closest('.add-to-cart-inline');
    if (b) { e.preventDefault(); e.stopPropagation(); addToCart(parseInt(b.dataset.addIdx, 10)); }
  });

  /* ---------- "Hot right now" carousel (same behaviour as the homepage) ---------- */
  (function () {
    var strip = $('hot-products-strip');
    if (!strip) return;
    var base = Array.prototype.slice.call(strip.children);
    var N = base.length;
    if (!N) return;
    strip.innerHTML = '';
    for (var c = 0; c < 3; c++) base.forEach(function (el) { strip.appendChild(el.cloneNode(true)); });
    function cards() { return strip.querySelectorAll('.hot-card'); }
    function focus() {
      var cs = cards(); if (!cs.length) return;
      var w = cs[0].offsetWidth || 190;
      var pad = Math.max(0, (strip.clientWidth - w) / 2);
      strip.style.paddingLeft = pad + 'px'; strip.style.paddingRight = pad + 'px';
      var mid = strip.getBoundingClientRect().left + strip.clientWidth / 2;
      cs.forEach(function (el) {
        var r = el.getBoundingClientRect();
        var t = Math.min(Math.abs(r.left + r.width / 2 - mid) / (w * 1.1), 1);
        el.style.transform = 'scale(' + (1 - 0.2 * t).toFixed(3) + ')';
        el.style.opacity = (1 - 0.4 * t).toFixed(3);
        var frame = el.firstElementChild, on = t < 0.25;
        if (frame) { frame.style.borderColor = on ? '#ff6a2b' : ''; frame.style.boxShadow = on ? '0 10px 26px rgba(255,90,40,.30)' : ''; }
      });
    }
    function offset(i) {
      var r = cards()[i].getBoundingClientRect();
      var mid = strip.getBoundingClientRect().left + strip.clientWidth / 2;
      return strip.scrollLeft + (r.left + r.width / 2 - mid);
    }
    function scrollToCard(i, smooth) { strip.scrollTo({ left: offset(i), behavior: smooth ? 'smooth' : 'auto' }); }
    function nearest() {
      var mid = strip.getBoundingClientRect().left + strip.clientWidth / 2, best = 0, bd = Infinity;
      cards().forEach(function (el, i) { var r = el.getBoundingClientRect(); var d = Math.abs(r.left + r.width / 2 - mid); if (d < bd) { bd = d; best = i; } });
      return best;
    }
    function normalize() {
      var i = nearest();
      if (i < N || i >= 2 * N) { scrollToCard(((i % N) + N) % N + N, false); focus(); }
    }
    var timer = null, resume = null, settle = null, tick = false;
    function stop() { if (timer) { clearInterval(timer); timer = null; } if (resume) { clearTimeout(resume); resume = null; } }
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    function start() { stop(); if (N > 1 && !reduce) timer = setInterval(function () { scrollToCard(nearest() + 1, true); }, 2800); }
    strip.addEventListener('scroll', function () {
      if (!tick) { tick = true; requestAnimationFrame(function () { focus(); tick = false; }); }
      clearTimeout(settle); settle = setTimeout(normalize, 120);
    }, { passive: true });
    strip.addEventListener('touchstart', stop, { passive: true });
    strip.addEventListener('touchend', function () { resume = setTimeout(start, 2500); }, { passive: true });
    strip.addEventListener('mouseenter', stop);
    strip.addEventListener('mouseleave', start);
    window.addEventListener('resize', focus);
    function init() { scrollToCard(N, false); focus(); }
    init();
    window.addEventListener('load', init);   // re-centre once styles/fonts have settled
    setTimeout(init, 400);
    start();
  })();

  renderCart();
  renderPager(Math.max(1, Math.ceil(P.length / PAGE)));
  $('mf-count').textContent = P.length;
})();
</script>
</body>
</html>
"""

AREA_HERO_SKU = {
    "vapes-westlands": "prod_01KDNCWZCDS6QG0Z0G9RNBM8T0",        # Lost Mary MT35000 Turbo
    "vapes-lavington": "prod_01KDNNEXR5QNSYTQXJ1Y05WTFF",        # Solobar 50000
    "vapes-karen": "prod_01KDRF3XW6565PHZBCBNKQTT83",            # Elfbar Raya D3 25K
    "vape-delivery-nairobi": "prod_01M0QGZ4JKQDV4Y3GD3NFP1871",  # Al Fakher Crown Bar Mega Max 40K
}

def _area_hero_bg(seed, hero=None):
    if hero:  # custom picture (brand pages): {"src": ..., "alt": ..., "href": ...}
        p = {"Image URL": hero["src"], "Product Name": hero["alt"], "slug": None}
        _href = hero.get("href") or "#catalog-view"
    else:
        sku = AREA_HERO_SKU.get(seed)
        p = next((x for x in PRODUCTS if x["SKU"] == sku and x.get("Image URL")), None)
        if not p:
            return "", ""
        _href = None
    img, name, slug = esc(p["Image URL"]), esc(p["Product Name"]), esc(p["slug"] or "")
    if _href is None:
        _href = f"../products/{slug}.html"
    _href = esc(_href)
    bg = (
        f'<img src="{img}" alt="" aria-hidden="true" fetchpriority="high" decoding="async" class="absolute inset-0 w-full h-full object-cover scale-110 blur-xl opacity-30">'
        '<div class="absolute inset-0 bg-gradient-to-r from-[#0b1c30]/95 via-[#0b1c30]/85 to-[#0b1c30]/60"></div>'
        f'<a href="{_href}" aria-label="{name}" class="hidden md:block absolute right-8 lg:right-24 top-1/2 -translate-y-1/2 z-10 bg-white rounded-xl p-2 shadow-2xl rotate-2 hover:rotate-0 transition-transform">'
        f'<img src="{img}" alt="{name}" class="h-52 lg:h-60 w-auto object-contain rounded-lg"></a>'
    )
    return bg, " md:pr-64"

def _area_seo_extras(seed, title, desc, canonical, crumbs, first_products, hero=None):
    """Extra <meta> tags and JSON-LD for the location/hub pages."""
    sku = AREA_HERO_SKU.get(seed)
    hp = next((x for x in PRODUCTS if x["SKU"] == sku and x.get("Image URL")), None)
    if hero:
        hp = {"Image URL": abs_img(hero["src"]), "Product Name": hero["alt"]}
    meta = ['<meta name="robots" content="index, follow, max-image-preview:large"/>',
            '<meta property="og:locale" content="en_KE"/>',
            '<meta name="twitter:card" content="summary"/>',
            f'<meta name="twitter:title" content="{esc(title)}"/>',
            f'<meta name="twitter:description" content="{esc(desc)}"/>']
    if hp:
        meta += [f'<meta property="og:image" content="{esc(hp["Image URL"])}"/>',
                 f'<meta property="og:image:alt" content="{esc(hp["Product Name"])}"/>',
                 f'<meta name="twitter:image" content="{esc(hp["Image URL"])}"/>']
    crumb_ld = {"@context": "https://schema.org/", "@type": "BreadcrumbList",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]}
    list_ld = {"@context": "https://schema.org/", "@type": "ItemList", "name": title, "url": canonical,
               "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                    "url": f"{SITE_ROOT}/products/{p['slug']}.html", "name": p["Product Name"]}
                                   for i, p in enumerate(first_products)]}
    ld = "\n".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (crumb_ld, list_ld))
    return "\n".join(meta), ld

def _render_area_shell(*, canonical, title_tag, meta_desc, ld_blocks, geo_tags, breadcrumb, eyebrow, h1, intro,
                       area, seed, cat_heading, crumbs, before_catalog="", about_html="", faq_html="", other_areas_html="",
                       products=None, hero=None):
    _hero_bg, _hero_pad = _area_hero_bg(seed, hero)
    order = _area_order(seed, products)
    _seo_meta, _seo_ld = _area_seo_extras(seed, title_tag, meta_desc, canonical, crumbs, order[:AREA_PAGE_SIZE], hero)
    ld_blocks = ld_blocks + "\n" + _seo_ld
    first = order[:AREA_PAGE_SIZE]
    brands = []
    for p in order:
        b = p.get("Brand/Line")
        if b and b not in brands:
            brands.append(b)
    chip_cls_on = "bg-on-secondary-fixed text-white border-on-secondary-fixed"
    chip_cls_off = "bg-white border-border-subtle hover:border-on-secondary-fixed"
    chips = "" if len(brands) <= 1 else "".join(
        f'<button type="button" data-brand="{esc(b)}" class="brand-chip px-4 py-2 rounded-full border text-body-sm font-body-sm font-bold transition-colors {chip_cls_on if b == "All" else chip_cls_off}">{esc(b)}</button>'
        for b in ["All"] + brands
    )
    hot = set(AREA_HOT_SKUS)
    data = [{"k": _HOME_IDX[p["SKU"]], "n": p["Product Name"], "s": p["slug"], "i": p.get("Image URL"), "p": p.get("Price (KES)"),
             "o": p.get("Original Price (KES)"), "d": p.get("Discount %"), "f": p.get("Flavor"),
             "b": p.get("Brand/Line"), "x": 1 if p.get("InStock") else 0, "m": 1 if p.get("Flavor Options") else 0,
             "h": 1 if p["SKU"] in hot else 0,
             "t": " ".join([p["Product Name"], p.get("Brand/Line") or "", p.get("Flavor") or ""] + list(p.get("Flavor Options") or [])).lower()}
            for p in order]
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    count_text = f"Showing 1\u2013{len(first)} of {len(order)} products"
    wa_generic = esc(_area_wa_link(None, area))
    tw = AREA_TW_CONFIG
    out = (AREA_PAGE_TEMPLATE
        .replace("__TITLE__", esc(title_tag)).replace("__DESC__", esc(meta_desc)).replace("__CANON__", esc(canonical))
        .replace("__GEO__", geo_tags).replace("__FAVICON__", FAVICON_TAGS).replace("__LD__", ld_blocks)
        .replace("__TWCONFIG__", tw).replace("__CSS__", AREA_CSS)
        .replace("__LOGO__", brand_logo_html("../index.html")).replace("__PHONE__", phone_nav_html())
        .replace("__PHONE_FOOTER__", phone_footer_html()).replace("__WA_GENERIC__", wa_generic)
        .replace("__WA_SVG_JS__", json.dumps(AREA_WA_SVG)).replace("__WA_SVG__", AREA_WA_SVG)
        .replace("__BREADCRUMB__", breadcrumb).replace("__EYEBROW__", esc(eyebrow)).replace("__H1__", esc(h1))
        .replace("__INTRO__", esc(intro)).replace("__BEFORE_CATALOG__", before_catalog).replace("__HOT__", "" if products is not None else _area_hot_section())
        .replace("__CAT_HEADING__", esc(cat_heading)).replace("__COUNT_TEXT__", count_text)
        .replace("__BRAND_CHIPS__", chips).replace("__GRID__", "\n".join(_area_card(p, area) for p in first))
        .replace("__HERO_BG__", _hero_bg).replace("__HERO_PAD__", _hero_pad).replace("__WA_SVG_FLOAT__", AREA_WA_SVG.replace('width="20" height="20"', 'class="w-7 h-7 sm:w-8 sm:h-8" width="30" height="30"')).replace("__SEO_META__", _seo_meta).replace("__ABOUT__", about_html).replace("__FAQ__", faq_html).replace("__OTHER_AREAS__", other_areas_html)
        .replace("__DATA__", data_json).replace("__PAGE_SIZE__", str(AREA_PAGE_SIZE))
        .replace("__AREA__", esc(area) if area else ""))
    return out

def render_location_page(loc):
    canonical = f"{SITE_ROOT}/{loc['slug']}/"
    title_tag = f"Buy Vapes in {loc['area']}, Nairobi | 15-30 Min Delivery"
    meta_desc = loc["meta"]
    faq_ld = {
        "@context": "https://schema.org/",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in loc["faq"]
        ],
    }
    service_ld = {
        "@context": "https://schema.org/",
        "@type": "Service",
        "serviceType": "Vape delivery",
        "provider": {"@type": "Store", "name": "Kilimani E-cigs"},
        "areaServed": {"@type": "Place", "name": f"{loc['area']}, Nairobi"},
        "url": canonical,
    }
    ld_blocks = "\n".join(
        f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>'
        for x in (service_ld, local_business_ld(SITE_ROOT), faq_ld)
    )
    geo = (f'<meta name="geo.region" content="KE-30"/>\n'
           f'<meta name="geo.placename" content="{esc(loc["area"])}, Nairobi"/>')
    breadcrumb = (f'<a href="../index.html" class="hover:underline">Home</a> / '
                  f'<a href="../vape-delivery-nairobi/" class="hover:underline">Areas We Deliver To</a> / '
                  f'<span class="text-white">{esc(loc["area"])}</span>')
    faq_html = (
        '<section class="py-10 sm:py-stack-lg border-t border-border-subtle">'
        '<div class="max-w-3xl mx-auto px-4 sm:px-6">'
        f'<h2 class="fluid-headline font-headline-lg font-bold mb-4">{esc(loc["area"])} Delivery FAQ</h2>'
        + "".join(
            f'<details class="border-b border-border-subtle py-4"><summary class="font-bold cursor-pointer">{esc(q)}</summary>'
            f'<p class="text-text-muted text-body-sm mt-2">{esc(a)}</p></details>'
            for q, a in loc["faq"]
        ) + '</div></section>'
    )
    about_html = (
        '<section class="py-10 sm:py-stack-lg border-t border-border-subtle bg-white">'
        '<div class="max-w-3xl mx-auto px-4 sm:px-6">'
        f'<h2 class="fluid-headline font-headline-lg font-bold mb-4">Vape delivery in {esc(loc["area"])}</h2>'
        f'<p class="text-text-muted leading-relaxed">{esc(loc["intro"].replace("41-product", f"{len(PRODUCTS)}-product"))}</p></div></section>'
    )
    other = [l for l in LOCATION_PAGES if l["slug"] != loc["slug"]]
    chip = "text-sm border border-border-subtle bg-white rounded-full px-4 py-1.5 hover:border-on-secondary-fixed transition-colors"
    other_html = (
        '<section class="pb-12 px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto">'
        '<h2 class="text-sm font-bold text-text-muted mb-3">Other areas we deliver to</h2><div class="flex flex-wrap gap-2">'
        f'<a href="../index.html" class="{chip}">Kilimani</a>'
        + "".join(f'<a href="../{l["slug"]}/" class="{chip}">{esc(l["area"])}</a>' for l in other)
        + '</div></section>'
    )
    return _render_area_shell(
        canonical=canonical, title_tag=title_tag, meta_desc=meta_desc, ld_blocks=ld_blocks, geo_tags=geo,
        breadcrumb=breadcrumb, eyebrow=loc["eyebrow"], h1=f"Vape Delivery in {loc['area']}, Nairobi",
        intro=loc["tagline"], area=loc["area"], seed=loc["slug"],
        crumbs=[("Home", f"{SITE_ROOT}/index.html"), ("Areas We Deliver To", f"{SITE_ROOT}/vape-delivery-nairobi/"), (loc["area"], canonical)],
        cat_heading=f"Vapes delivered to {loc['area']}", about_html=about_html, faq_html=faq_html, other_areas_html=other_html,
    )

def render_nairobi_hub_page():
    canonical = f"{SITE_ROOT}/vape-delivery-nairobi/"
    title_tag = "Vape Delivery Nairobi | Kilimani, Lavington, Westlands, Karen"
    meta_desc = "Vape delivery across Nairobi — Kilimani, Lavington, Westlands, Karen and nearby areas. 15-30 min delivery, pay on delivery. Order via WhatsApp."
    ld_blocks = f'<script type="application/ld+json">{json.dumps(local_business_ld(SITE_ROOT), ensure_ascii=False)}</script>'
    card_cls = "block bg-white border border-border-subtle rounded-lg p-5 hover:border-on-secondary-fixed transition-colors"
    area_cards = "".join(
        f'<a href="../{l["slug"]}/" class="{card_cls}"><h3 class="font-bold text-lg mb-1">{esc(l["area"])}</h3>'
        f'<p class="text-sm text-text-muted">15-30 min delivery &rarr;</p></a>'
        for l in LOCATION_PAGES
    )
    before = (
        '<section class="pt-8 sm:pt-stack-xl px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto">'
        '<h2 class="fluid-headline font-headline-lg font-bold mb-5">Choose your area</h2>'
        '<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">'
        f'<a href="../index.html" class="{card_cls}"><h3 class="font-bold text-lg mb-1">Kilimani <span class="text-xs font-normal text-text-muted">(home base)</span></h3>'
        '<p class="text-sm text-text-muted">Browse the full catalog &rarr;</p></a>'
        f'{area_cards}</div>'
        '<p class="text-sm text-text-muted mt-5">Not seeing your area? '
        '<a href="https://wa.me/254118174145?text=Hi%2C%20do%20you%20deliver%20to%20my%20area%3F" target="_blank" rel="noopener" class="font-bold text-on-secondary-fixed hover:underline">Ask us on WhatsApp</a> '
        "— we're often able to cover nearby areas too.</p></section>"
    )
    breadcrumb = '<a href="../index.html" class="hover:underline">Home</a> / <span class="text-white">Areas We Deliver To</span>'
    return _render_area_shell(
        canonical=canonical, title_tag=title_tag, meta_desc=meta_desc, ld_blocks=ld_blocks, geo_tags="",
        breadcrumb=breadcrumb, eyebrow="VAPE DELIVERY ACROSS NAIROBI", h1="Where We Deliver in Nairobi",
        intro="Disposable vapes and pod kits delivered across Nairobi in 15-30 minutes. Pay on delivery.",
        area=None, seed="vape-delivery-nairobi", cat_heading="Popular vapes we deliver", before_catalog=before,
        crumbs=[("Home", f"{SITE_ROOT}/index.html"), ("Areas We Deliver To", canonical)],
    )


os.makedirs(os.path.join(OUT_DIR, "vape-delivery-nairobi"), exist_ok=True)
with open(os.path.join(OUT_DIR, "vape-delivery-nairobi", "index.html"), "w") as f:
    f.write(render_nairobi_hub_page())

for loc in LOCATION_PAGES:
    os.makedirs(os.path.join(OUT_DIR, loc["slug"]), exist_ok=True)
    with open(os.path.join(OUT_DIR, loc["slug"], "index.html"), "w") as f:
        f.write(render_location_page(loc))


# ---- brand pages: /<slug>-vapes/ (edit titles/descriptions/pictures in source/brands.json or the Django admin) ----
def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as _f:
            return json.load(_f)
    except FileNotFoundError:
        return default

BRANDS_CFG = [b for b in _load_json("brands.json", []) if b.get("published", True) and b.get("slug")]
SITE_SETTINGS = _load_json("site_settings.json", {})

CATEGORIES_CFG = [c for c in _load_json("categories.json", []) if c.get("published", True) and c.get("slug")]

def category_url_path(c):
    return c["slug"] if c["slug"].endswith("nairobi") else f"{c['slug']}-nairobi"

def category_products(c):
    names = set(c.get("product_categories") or [c.get("name")])
    return [p for p in PRODUCTS if p.get("Category") in names]


def brand_products(b):
    names = set(b.get("product_brands") or [b.get("name")])
    return [p for p in PRODUCTS if p.get("Brand/Line") in names]

def brand_url_path(b):
    return f"{b['slug']}-vapes"

def brand_picture(b, items):
    """Picture to show for a brand: its own image if set, else the first in-stock product photo."""
    v = (b.get("image") or "").strip()
    if v:
        return v if v.startswith(("http://", "https://")) else v
    pick = next((p for p in items if p.get("InStock") and p.get("Image URL")), None) or next((p for p in items if p.get("Image URL")), None)
    return pick["Image URL"] if pick else ""

def _page_img_src(v):
    """Site-relative image paths need ../ because brand pages live one folder deep."""
    return v if (not v or v.startswith(("http://", "https://", "../"))) else "../" + v

def brand_alt(b):
    """Picture description for Google Images / screen readers (own text from the admin, else automatic)."""
    return (b.get("image_alt") or "").strip() or f"{b['name']} vapes in Nairobi"

def brand_defaults(b, items):
    name = b["name"]
    prices = [int(p["Price (KES)"]) for p in items if p.get("Price (KES)")]
    frm = f" from KES {min(prices):,}" if prices else ""
    return {
        "title": f"Buy {name} Vapes in Nairobi | 15-30 Min Delivery",
        "meta": truncate_words(f"Shop {len(items)} {name} vapes in Nairobi{frm}. Fast 15-30 min delivery, pay on delivery. Order via WhatsApp.", 160),
        "h1": f"{name} Vapes in Nairobi",
        "intro": f"{name} disposable vapes and pods delivered across Nairobi in 15-30 minutes. Pay on delivery.",
        "about": (f"Looking for {name} in Nairobi? Kilimani E-cigs stocks {len(items)} {name} products with fast delivery "
                  f"around Kilimani, Lavington, Westlands, Karen and nearby areas. Pay on delivery, and order on WhatsApp in seconds."),
    }

def render_brand_page(b, items, all_brands):
    d = brand_defaults(b, items)
    title_tag = (b.get("seo_title") or "").strip() or d["title"]
    meta_desc = (b.get("seo_description") or "").strip() or d["meta"]
    h1 = (b.get("h1") or "").strip() or d["h1"]
    intro = (b.get("intro") or "").strip() or d["intro"]
    about = (b.get("about") or "").strip() or d["about"]
    canonical = f"{SITE_ROOT}/{brand_url_path(b)}/"
    pic = brand_picture(b, items)
    hero = {"src": _page_img_src(pic), "alt": brand_alt(b)} if pic else None
    breadcrumb = ('<a href="../index.html" class="hover:underline">Home</a> / '
                  '<a href="../vape-brands/" class="hover:underline">Vape Brands</a> / '
                  f'<span class="text-white">{esc(b["name"])}</span>')
    about_html = (
        '<section class="py-10 sm:py-stack-lg border-t border-border-subtle bg-white">'
        '<div class="max-w-3xl mx-auto px-4 sm:px-6">'
        f'<h2 class="fluid-headline font-headline-lg font-bold mb-4">About {esc(b["name"])} vapes in Nairobi</h2>'
        + "".join(f'<p class="text-text-muted leading-relaxed mb-3">{esc(para.strip())}</p>' for para in re.split(r"\n\s*\n", about) if para.strip())
        + '</div></section>')
    chip = "text-sm border border-border-subtle bg-white rounded-full px-4 py-1.5 hover:border-on-secondary-fixed transition-colors"
    other_html = (
        '<section class="pb-12 px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto">'
        '<h2 class="text-sm font-bold text-text-muted mb-3">Shop other brands</h2><div class="flex flex-wrap gap-2">'
        + "".join(f'<a href="../{brand_url_path(o)}/" class="{chip}">{esc(o["name"])}</a>' for o, _i in all_brands if o["slug"] != b["slug"])
        + f'<a href="../vape-brands/" class="{chip}">All brands</a></div>'
        + ('<h2 class="text-sm font-bold text-text-muted mt-6 mb-3">Shop by category</h2><div class="flex flex-wrap gap-2">'
           + "".join(f'<a href="../{category_url_path(o)}/" class="{chip}">{esc(o["name"])}</a>' for o in CATEGORIES_CFG if category_products(o))
           + '</div>' if CATEGORIES_CFG else "")
        + '</section>')
    ld_blocks = f'<script type="application/ld+json">{json.dumps(local_business_ld(SITE_ROOT), ensure_ascii=False)}</script>'
    collection = {"@context": "https://schema.org/", "@type": "CollectionPage", "name": h1, "url": canonical,
                  "description": meta_desc, "inLanguage": "en-KE",
                  "isPartOf": {"@type": "WebSite", "name": "Kilimani Vapes", "url": SITE_ROOT + "/"}}
    if pic:
        collection["primaryImageOfPage"] = {"@type": "ImageObject", "url": abs_img(pic), "caption": brand_alt(b),
                                            "name": brand_alt(b)}
        collection["image"] = abs_img(pic)
    ld_blocks += f'\n<script type="application/ld+json">{json.dumps(collection, ensure_ascii=False)}</script>'
    return _render_area_shell(
        canonical=canonical, title_tag=title_tag, meta_desc=meta_desc, ld_blocks=ld_blocks, geo_tags="",
        breadcrumb=breadcrumb, eyebrow=f"{b['name'].upper()} IN NAIROBI", h1=h1, intro=intro, area=None,
        seed=brand_url_path(b), cat_heading=f"All {b['name']} vapes",
        crumbs=[("Home", f"{SITE_ROOT}/index.html"), ("Vape Brands", f"{SITE_ROOT}/vape-brands/"), (b["name"], canonical)],
        about_html=about_html, other_areas_html=other_html, products=items, hero=hero,
    )

def render_brands_hub(all_brands):
    canonical = f"{SITE_ROOT}/vape-brands/"
    hub = SITE_SETTINGS.get("brands_hub", {}) or {}
    title_tag = (hub.get("seo_title") or "").strip() or "Vape Brands in Nairobi | Lost Mary, Elfbar, Solobar & More"
    meta_desc = (hub.get("seo_description") or "").strip() or "Shop every vape brand we stock in Nairobi: Lost Mary, Elfbar, Solobar, Al Fakher, Voom and more. 15-30 min delivery, pay on delivery."
    card_cls = "block bg-white border border-border-subtle rounded-lg overflow-hidden hover:border-on-secondary-fixed transition-colors"
    cards = ""
    for b, items in all_brands:
        pic = _page_img_src(brand_picture(b, items))
        img = (f'<div class="aspect-square bg-white flex items-center justify-center"><img src="{esc(pic)}" alt="{esc(brand_alt(b))}" loading="lazy" decoding="async" class="w-full h-full object-contain"></div>'
               if pic else "")
        cards += (f'<a href="../{brand_url_path(b)}/" class="{card_cls}">{img}<div class="p-4"><h3 class="font-bold text-lg mb-1">{esc(b["name"])}</h3>'
                  f'<p class="text-sm text-text-muted">{len(items)} products &rarr;</p></div></a>')
    before = ('<section class="pt-8 sm:pt-stack-xl px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto">'
              '<h2 class="fluid-headline font-headline-lg font-bold mb-5">Choose a brand</h2>'
              f'<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">{cards}</div></section>')
    breadcrumb = '<a href="../index.html" class="hover:underline">Home</a> / <span class="text-white">Vape Brands</span>'
    ld_blocks = f'<script type="application/ld+json">{json.dumps(local_business_ld(SITE_ROOT), ensure_ascii=False)}</script>'
    return _render_area_shell(
        canonical=canonical, title_tag=title_tag, meta_desc=meta_desc, ld_blocks=ld_blocks, geo_tags="",
        breadcrumb=breadcrumb, eyebrow="SHOP BY BRAND", h1=(hub.get("h1") or "").strip() or "Vape Brands in Nairobi",
        intro=(hub.get("intro") or "").strip() or "Every brand we stock, delivered across Nairobi in 15-30 minutes. Pay on delivery.",
        area=None, seed="vape-brands", cat_heading="Popular vapes", before_catalog=before,
        crumbs=[("Home", f"{SITE_ROOT}/index.html"), ("Vape Brands", canonical)],
    )

BRAND_PAGES = [(b, brand_products(b)) for b in BRANDS_CFG]
BRAND_PAGES = [(b, items) for b, items in BRAND_PAGES if items]   # a brand with nothing published gets no page
BRAND_IMG = {f"{SITE_ROOT}/{brand_url_path(b)}/": (abs_img(brand_picture(b, items)), brand_alt(b))
             for b, items in BRAND_PAGES if brand_picture(b, items)}
if BRAND_PAGES:
    os.makedirs(os.path.join(OUT_DIR, "vape-brands"), exist_ok=True)
    with open(os.path.join(OUT_DIR, "vape-brands", "index.html"), "w", encoding="utf-8") as f:
        f.write(render_brands_hub(BRAND_PAGES))
    for b, items in BRAND_PAGES:
        os.makedirs(os.path.join(OUT_DIR, brand_url_path(b)), exist_ok=True)
        with open(os.path.join(OUT_DIR, brand_url_path(b), "index.html"), "w", encoding="utf-8") as f:
            f.write(render_brand_page(b, items, BRAND_PAGES))

# ---- category pages: /<slug>-nairobi/, e.g. /disposable-vapes-nairobi/ (edit in source/categories.json or the Django admin) ----
def category_alt(c):
    return (c.get("image_alt") or "").strip() or f"{c['name']} in Nairobi"

def category_defaults(c, items):
    name, low = c["name"], c["name"].lower()
    prices = [int(p["Price (KES)"]) for p in items if p.get("Price (KES)")]
    frm = f" from KES {min(prices):,}" if prices else ""
    brands = []
    for p in items:
        b = p.get("Brand/Line")
        if b and b not in brands:
            brands.append(b)
    brand_text = (" Brands include " + ", ".join(brands[:8]) + ".") if brands else ""
    return {
        "title": f"Buy {name} in Nairobi | 15-30 Min Delivery",
        "meta": truncate_words(f"Shop {len(items)} {low} in Nairobi{frm}. Fast 15-30 min delivery, pay on delivery. Order via WhatsApp.", 160),
        "h1": f"{name} in Nairobi",
        "intro": f"{name} delivered across Nairobi in 15-30 minutes. Pay on delivery.",
        "about": (f"Looking for {low} in Nairobi? Kilimani E-cigs stocks {len(items)} {low} with fast delivery around Kilimani, "
                  f"Lavington, Westlands, Karen and nearby areas.{brand_text}\n\n"
                  "Pay on delivery with cash or M-Pesa, and order on WhatsApp in seconds. Only 18+ can buy vapes."),
    }

def render_category_page(c, items, all_cats):
    d = category_defaults(c, items)
    title_tag = (c.get("seo_title") or "").strip() or d["title"]
    meta_desc = (c.get("seo_description") or "").strip() or d["meta"]
    h1 = (c.get("h1") or "").strip() or d["h1"]
    intro = (c.get("intro") or "").strip() or d["intro"]
    about = (c.get("about") or "").strip() or d["about"]
    canonical = f"{SITE_ROOT}/{category_url_path(c)}/"
    pic = brand_picture(c, items)
    hero = {"src": _page_img_src(pic), "alt": category_alt(c)} if pic else None
    breadcrumb = ('<a href="../index.html" class="hover:underline">Home</a> / '
                  f'<span class="text-white">{esc(c["name"])}</span>')
    about_html = (
        '<section class="py-10 sm:py-stack-lg border-t border-border-subtle bg-white">'
        '<div class="max-w-3xl mx-auto px-4 sm:px-6">'
        f'<h2 class="fluid-headline font-headline-lg font-bold mb-4">About {esc(c["name"].lower())} in Nairobi</h2>'
        + "".join(f'<p class="text-text-muted leading-relaxed mb-3">{esc(para.strip())}</p>' for para in re.split(r"\n\s*\n", about) if para.strip())
        + '</div></section>')
    chip = "text-sm border border-border-subtle bg-white rounded-full px-4 py-1.5 hover:border-on-secondary-fixed transition-colors"
    others = [o for o, _i in all_cats if o["slug"] != c["slug"]]
    other_html = (
        '<section class="pb-12 px-4 sm:px-6 lg:px-margin-desktop max-w-container-max mx-auto">'
        + ('<h2 class="text-sm font-bold text-text-muted mb-3">Other categories</h2><div class="flex flex-wrap gap-2 mb-6">'
           + "".join(f'<a href="../{category_url_path(o)}/" class="{chip}">{esc(o["name"])}</a>' for o in others) + '</div>' if others else "")
        + '<h2 class="text-sm font-bold text-text-muted mb-3">Shop by brand</h2><div class="flex flex-wrap gap-2">'
        + "".join(f'<a href="../{brand_url_path(b)}/" class="{chip}">{esc(b["name"])}</a>' for b, _i in BRAND_PAGES)
        + f'<a href="../vape-brands/" class="{chip}">All brands</a></div></section>')
    ld_blocks = f'<script type="application/ld+json">{json.dumps(local_business_ld(SITE_ROOT), ensure_ascii=False)}</script>'
    collection = {"@context": "https://schema.org/", "@type": "CollectionPage", "name": h1, "url": canonical,
                  "description": meta_desc, "inLanguage": "en-KE",
                  "isPartOf": {"@type": "WebSite", "name": "Kilimani Vapes", "url": SITE_ROOT + "/"}}
    if pic:
        collection["primaryImageOfPage"] = {"@type": "ImageObject", "url": abs_img(pic), "caption": category_alt(c), "name": category_alt(c)}
        collection["image"] = abs_img(pic)
    ld_blocks += f'\n<script type="application/ld+json">{json.dumps(collection, ensure_ascii=False)}</script>'
    return _render_area_shell(
        canonical=canonical, title_tag=title_tag, meta_desc=meta_desc, ld_blocks=ld_blocks, geo_tags="",
        breadcrumb=breadcrumb, eyebrow=f"{c['name'].upper()} IN NAIROBI", h1=h1, intro=intro, area=None,
        seed=category_url_path(c), cat_heading=f"All {c['name'].lower()}",
        crumbs=[("Home", f"{SITE_ROOT}/index.html"), (c["name"], canonical)],
        about_html=about_html, other_areas_html=other_html, products=items, hero=hero,
    )

CATEGORY_PAGES = [(c, category_products(c)) for c in CATEGORIES_CFG]
CATEGORY_PAGES = [(c, items) for c, items in CATEGORY_PAGES if items]   # nothing published = no page
CATEGORY_IMG = {f"{SITE_ROOT}/{category_url_path(c)}/": (abs_img(brand_picture(c, items)), category_alt(c))
                for c, items in CATEGORY_PAGES if brand_picture(c, items)}
for c, items in CATEGORY_PAGES:
    os.makedirs(os.path.join(OUT_DIR, category_url_path(c)), exist_ok=True)
    with open(os.path.join(OUT_DIR, category_url_path(c), "index.html"), "w", encoding="utf-8") as f:
        f.write(render_category_page(c, items, CATEGORY_PAGES))

# ---- sitemap.xml ----
location_urls = [f"{SITE_ROOT}/vape-delivery-nairobi/"] + [f"{SITE_ROOT}/{l['slug']}/" for l in LOCATION_PAGES]
brand_urls = ([f"{SITE_ROOT}/vape-brands/"] + [f"{SITE_ROOT}/{brand_url_path(b)}/" for b, _i in BRAND_PAGES]) if BRAND_PAGES else []
category_urls = [f"{SITE_ROOT}/{category_url_path(c)}/" for c, _i in CATEGORY_PAGES]
urls = [f"{SITE_ROOT}/index.html", f"{SITE_ROOT}/custom-order.html"] + location_urls + category_urls + brand_urls + [f"{SITE_ROOT}/Kilimani-vapes-online.html", f"{SITE_ROOT}/Wholesale.html"] + [f"{SITE_ROOT}/products/{p['slug']}.html" for p in PRODUCTS]
sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
# Image sitemap: tell Google which product photo belongs to each product page (helps product images show in search results)
_IMG_BY_URL = {f"{SITE_ROOT}/products/{p['slug']}.html": p for p in PRODUCTS if p.get("Image URL")}
for u in urls:
    _p = _IMG_BY_URL.get(u)
    if u in BRAND_IMG or u in CATEGORY_IMG:
        _bi = BRAND_IMG.get(u) or CATEGORY_IMG[u]
        sitemap.append(f"  <url><loc>{esc(u)}</loc><image:image><image:loc>{esc(_bi[0])}</image:loc><image:title>{esc(_bi[1])}</image:title></image:image></url>")
    elif _p:
        sitemap.append(f"  <url><loc>{esc(u)}</loc><image:image><image:loc>{esc(_p['Image URL'])}</image:loc><image:title>{esc(_p['Product Name'])}</image:title></image:image></url>")
    else:
        sitemap.append(f"  <url><loc>{esc(u)}</loc></url>")
sitemap.append("</urlset>")
with open(os.path.join(OUT_DIR, "sitemap.xml"), "w") as f:
    f.write("\n".join(sitemap))

# ---- robots.txt ----
with open(os.path.join(OUT_DIR, "robots.txt"), "w") as f:
    f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_ROOT}/sitemap.xml\n")

# ---- save product->slug map for the catalog-page patch step ----
try:
    with open("slug_map.json") as f:
        _OLD_SLUGS = json.load(f)
except (OSError, ValueError):
    _OLD_SLUGS = {}
try:
    with open("old_slugs.json") as f:
        _REDIR = json.load(f)  # {old slug: SKU}
except (OSError, ValueError):
    _REDIR = {}
for _sku, _old in _OLD_SLUGS.items():
    _REDIR[_old] = _sku
_cur = {p["SKU"]: p["slug"] for p in PRODUCTS}
_REDIR = {o: k for o, k in _REDIR.items() if k in _cur and _cur[k] != o and o not in _used_slugs}
with open("old_slugs.json", "w") as f:
    json.dump(_REDIR, f, indent=1, sort_keys=True)
# Old addresses (e.g. the ones ending in a random code) keep working: 301 to the new address.
# Netlify / Cloudflare Pages read this file; Django (backend) reads it too.
with open(os.path.join(OUT_DIR, "_redirects"), "w") as f:
    f.write("".join(f"/products/{o} /products/{_cur[k]} 301\n" for o, k in sorted(_REDIR.items())))
    # hand-written extras (source/extra_redirects.txt) - kept on every rebuild
    try:
        with open("extra_redirects.txt") as _x:
            f.write("".join(l if l.endswith("\n") else l + "\n" for l in _x if l.strip() and not l.startswith("#")))
    except OSError:
        pass
# remove product pages that no longer exist (old addresses, hidden products)
import glob as _glob
for _f in _glob.glob(os.path.join(OUT_DIR, "products", "*.html")):
    if os.path.basename(_f)[:-5] not in _used_slugs:
        os.remove(_f)
with open("slug_map.json", "w") as f:
    json.dump(_cur, f)

print(f"Generated {len(PRODUCTS)} product pages, custom-order.html, {len(LOCATION_PAGES)} location pages, 1 hub page, {len(BRAND_PAGES)} brand pages, sitemap.xml, robots.txt ({UNPUBLISHED_COUNT} unpublished product(s) skipped)")
