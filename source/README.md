# Kilimani E-cigs — Source Files

This folder is the **editable source** for your site. Edit `products.json`,
run one command, and it rebuilds the whole site (homepage + every product
page + sitemap + custom-order page) into the `site/` folder.

## Notes

The site is **frontend only** — plain static HTML, no backend, no login. Customer reviews are real ones you add yourself (see "Customer reviews" below); there is no form on the site for visitors to post them. The homepage product cards are written straight into `index.html` at build time (so Google sees real products without running JavaScript); JS then only handles search, filters, sorting, pagination and the WhatsApp cart.

## Files

- `products.json` — **the only file you should normally need to touch.** One
  entry per product, nicely indented so it's easy to read and edit in any
  text editor. Products are sorted alphabetically by brand, with any
  `Published: false` products grouped together at the very bottom so they're
  easy to find when you're ready to add their photo and turn them on.
- `generate.py` — builds each product page + the custom-order page. Don't
  edit unless you want to change page design.
- `generate_index.py` — builds the homepage. Don't edit unless you want to
  change homepage design.
- `reviews.json` — real customer reviews (see "Customer reviews").
- `add_review.py` — small helper that adds a review to `reviews.json`.
- `slug_map.json` — auto-generated, don't edit by hand.
- `site/` — the finished, ready-to-upload website. This is what you deploy.

## How to add a new product

1. Open `products.json`.
2. Copy this template, paste it as a new entry in the array (add a comma
   after the previous entry), and fill in the fields:

```json
{
    "Product Name": "Full product name as it should appear on the page",
    "Brand/Line": "Brand name, e.g. Elfbar",
    "Flavor": "Flavor name, or 'All Flavours (N options)' if it's a multi-flavor listing",
    "Price (KES)": 2000,
    "Original Price (KES)": 2500,
    "Discount %": "20%",
    "Puff Count": "10,000",
    "Nicotine": "5% (50mg)",
    "Battery": "600mAh rechargeable",
    "E-Liquid Capacity": "16ml",
    "Charging": "USB-C",
    "Category": "Trending",
    "SKU": "prod_KV0011",
    "Image URL": "https://your-real-image-url-here.webp",
    "Product URL": "https://www.vapezone.co.ke/ke/products/whatever-the-source-was",
    "Notes": null,
    "Published": true
}
```

**Field notes:**
- Any field can be `null` if you don't have that info — the page just skips it.
- `SKU` must be unique. For your own new products, anything like
  `prod_KV0011`, `prod_KV0012`, etc. is fine — just keep counting up.
- `Image URL`: leave as `null` if you don't have a real photo yet.
- `Published`: **this is the on/off switch.**
  - `true` → shows up on the site, gets its own page, included in the sitemap.
  - `false` → completely hidden (no page generated, not in the product grid,
    not in search, not in the sitemap) — but the data stays saved in the file
    so you can flip it back to `true` the moment you have a real photo, with
    nothing else to redo.

## How to rebuild the site after editing

From inside this folder, run:

```bash
python3 source/generate_index.py
```

That's it — this single command regenerates everything (it also runs
`generate.py` internally). You'll see a summary line like:

```
Generated 41 product pages, custom-order.html, sitemap.xml, robots.txt (9 unpublished product(s) skipped)
```

Then take everything inside the `site/` folder and upload it to your host —
that's the whole live website.

## Hiding a product you already have (not just new ones)

Find its entry in `products.json` by product name, set `"Published": false`,
save, and rerun the command above. It disappears from the site immediately;
its data isn't deleted, so you can bring it back anytime by setting it to
`true` again and rebuilding.

## Customer reviews

Reviews live in `reviews.json` (starts empty). Only add reviews that real customers actually gave you
(a WhatsApp message, a Google review, ...). Made-up reviews break Google's rules and can cost you rich results.

Once a product has at least one review, its page shows the reviews with an average, the product gets
star-rating markup for Google, and the stars appear on its homepage card. Products with no reviews show a
small "Share your review on WhatsApp" prompt instead (no rating markup).

**Add one from the command line:**

```bash
python3 source/add_review.py --list          # see product names / SKUs
python3 source/add_review.py --product "solobar 50" --author "Brian" --rating 5 \
    --text "Delivered in 20 minutes, flavour was great." --source WhatsApp
python3 source/generate_index.py             # rebuild
```

Run `python3 source/add_review.py` with no arguments and it asks you step by step.
Or edit `reviews.json` by hand — each entry looks like:

```json
{ "sku": "prod_...", "author": "Brian", "rating": 5, "date": "2026-10-13", "text": "...", "source": "WhatsApp" }
```

## Automatic rebuild with GitHub Actions

The `.github/workflows/` folder has two workflows (they only work if this folder is a GitHub repository whose
default branch is `main`):

- **Build site** — runs `python3 source/generate_index.py` and commits the new `site/` folder whenever you push a
  change inside `source/` (for example an edited `products.json`). You can also start it by hand: Actions tab
  > Build site > Run workflow.
- **Add customer review** — Actions tab > Add customer review > Run workflow. Fill in the form (product, name,
  stars, what they said, source) and it adds the review, rebuilds the site and commits it. Works from the
  GitHub mobile site.

Your host needs to publish from this repository (for example GitHub Pages, Netlify or Cloudflare Pages pointed at
the `site/` folder). If you upload by hand instead, download the updated `site/` folder after the workflow runs.

## Requirements

Just Python 3 — no installs needed, the scripts use only the standard
library.


## Brand pages and Google text

`brands.json` has one entry per brand page (`/<slug>-vapes/`). Fill `seo_title`, `seo_description`, `h1`, `intro`,
`about` and `image` to control how the page looks on Google and on the site; leave `""` for automatic text.
`site_settings.json` does the same for the homepage (`home_title`, `home_description`) and the `/vape-brands/` page.
Any product can also get `"SEO Title"` and `"SEO Description"` in `products.json`. Then rebuild as usual.
