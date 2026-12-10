# Kilimani Vapes — Django backend

Adds an admin panel and a read-only API on top of your existing static site.
`source/products.json` stays the source of truth for the site build; the backend loads it into a
database, lets you edit products in a browser, and writes the changes back.

**Products can be edited but never deleted.** There is no delete button or bulk-delete action in the
admin, and `Product.delete()` / `Product.objects.filter(...).delete()` raise an error in code too.
To take a product off the website, untick **Published** (same as `"Published": false`).

## First-time setup

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python manage.py makemigrations shop     # creates the tables (one time)
python manage.py migrate
python manage.py import_products         # loads source/products.json + reviews.json (114 products)
python manage.py createsuperuser         # your admin login
python manage.py runserver
```

Or just run `./run.sh` (Windows: `run.bat`) - it does all of the above and asks you to create the admin login the first time.

- Website: http://127.0.0.1:8000/  (Django serves the `site/` folder; links have no `.html`, e.g. `/products/<name>`, `/custom-order`)
- Admin panel: http://127.0.0.1:8000/admin/

## Brand pages & Google text (SEO)

Every brand now has its own page on the website, e.g. `/lost-mary-vapes/`, with a big picture, its products,
an "About" text and links to the other brands. All brands are listed at `/vape-brands/`, and both are added to
`sitemap.xml` (with the brand picture) and linked from the homepage ("Shop by brand").

In the admin, open **Brands** > pick a brand. You can change:

- **Google title** and **Google description**: exactly what you want shown in search results. A live-style
  preview and a character counter show how it will look (aim for under 60 and 160 characters).
- **Picture**: shown on the page, used as the share picture, and in the homepage menu.
- **Page heading (H1)**, **Intro line** and **About text**.

Leave any box blank and a sensible automatic text is used. **Products** have the same Google title/description
boxes (blank = the current automatic title). **Site settings** controls the homepage and the "all brands" page
on Google. Click **Add brand +** to make a page for a new brand (set "Product brand names" to the
"Brand / line" value your products use).

After editing, run **Rebuild website now** and deploy `site/`. Google re-reads changes over days to weeks; after
the first deploy, submit `sitemap.xml` in Google Search Console and use "Request indexing" on the new brand
pages. Nobody can guarantee a ranking, but unique titles, descriptions, pictures and text per brand give Google
what it needs.

New files used by the site build: `source/brands.json` and `source/site_settings.json`.

## Day-to-day

1. Edit a product in the admin (price and Published can be changed straight from the list).
2. Tick products > Action **Rebuild website now** > Go. This writes `source/products.json` +
   `source/reviews.json` and runs `source/generate_index.py`, so `site/` is updated.
3. Upload/deploy `site/` as you do now.

To rebuild automatically on every save, set `AUTO_REBUILD_ON_SAVE=1`.

## Commands

| Command | What it does |
|---|---|
| `python manage.py import_products` | products, reviews, brands and site settings (source/*.json) → database. Updates, never deletes. |
| `python manage.py export_products` | database → products.json, reviews.json, brands.json, site_settings.json |
| `python manage.py rebuild_site` | export, then run `generate_index.py` |

If you still edit `products.json` by hand or via GitHub, run `import_products` afterwards so the
database doesn't overwrite your changes on the next export.

## API (read-only, published products only)

- `GET /api/products/?brand=&category=&q=`
- `GET /api/products/<sku>/` (includes approved reviews)
- `GET /api/brands/`
- `GET /api/reviews/`

Set `CORS_ALLOWED_ORIGINS` to your site's domain if the browser will call it from there.

## Production

Copy `.env.example` values into your host's environment, set `DJANGO_DEBUG=0` and a real
`DJANGO_SECRET_KEY`, run `python manage.py collectstatic --noinput`, and serve with
`gunicorn config.wsgi`. The rebuild feature needs the backend to run on a server that has the
`source/` and `site/` folders (set `SITE_SOURCE_DIR` if the path differs).

## Not changed

The WhatsApp cart, product pages' design and the GitHub workflows are untouched. `generate.py` and
`generate_index.py` gained brand pages, the homepage/product Google-text overrides and the sitemap entries;
with the original `brands.json`/`site_settings.json` left blank, every existing page stays the same.


## Adding a product
Admin > Products > Add. Fill in: **name, brand, category, flavour, price, image**, then Save.
Brand, category and flavour are one box each: click it to choose from what you already have, or type a new one (it is in the list next time). Upload the image from your computer (no URL needed). Tick/untick **In stock** and **Published**. The SKU, page address, Google title/description, discount % and page text are created automatically. "More details" (puffs, nicotine, battery...) and "Advanced" (own Google text) are optional and closed.

Images: on the product form use **Image** and pick a photo from your computer. It is resized, saved as .webp in `site/images/products/` and the Image URL is filled in automatically (use "Rebuild website" so it shows on the pages).

## Adding a brand
Admin > Brands > Add: type the **brand name**, tick which product lines belong to it, optionally upload a picture, save. The page address (`/lost-mary-vapes/`), Google title/description and page text are created automatically. The "Advanced" section is only for overriding the Google text.

## Customer reviews (no more WhatsApp)
Every product page has a **Write a review** form (stars, name, comment). Reviews go to the database as *waiting*, so nobody sees them yet.
Admin > Reviews: waiting reviews are listed first. Tick **Approved** (or select them > "Approve selected reviews"), then **Rebuild website**; they appear on the product page and in Google's star rating data.
- Spam protection: hidden trap field + max 5 reviews per visitor per hour (`REVIEW_RATE_LIMIT`).
- The form sends to `/api/reviews/submit/`. If your website is hosted somewhere else than Django, set `REVIEW_API_URL` to the full address (e.g. `https://admin.yourdomain/api/reviews/submit/`) before rebuilding, and `CORS_ALLOWED_ORIGINS` to your website address.

## Product details as bullets
On the product form, **Product details**: one point per line. Each line becomes a bullet on the page. Leave it empty and the bullets are made from the puff count, nicotine, battery, flavour etc.

## Categories (e.g. "Disposable Vapes") and Brand pages
- **Admin > Categories**: ranking pages for what people search, e.g. *Disposable Vapes* = `/disposable-vapes-nairobi/`. Click **Add category**, type the name (e.g. "Rechargeable Vapes"), tick which product categories it should list, save. The address is made for you. One is already set up: Disposable Vapes.
- **Admin > Brand pages**: one page per brand, e.g. Lost Mary = `/lost-mary-vapes/`.
Both are edited the same way. Open one:
- **How it shows on Google**: a live preview of the title + description. Empty = the website writes them; type your own to change what Google shows (title ~50-60 characters, description ~120-160).
- **Picture**: upload a clear product photo and write a short **Picture description**. It is used on the page, in the Google Images list (image sitemap), in the page data for Google, and when the link is shared on WhatsApp.
Then **Rebuild website**. Google needs days to weeks to show changes; submit `sitemap.xml` in Google Search Console to speed it up.
