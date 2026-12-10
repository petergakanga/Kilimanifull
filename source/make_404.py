"""Build site/404.html: the homepage + a "page not found" note on top + "Other vapes you may like" at the bottom.

Runs automatically at the end of generate_index.py (after the homepage is built), or by hand:
    python3 source/make_404.py

How it works
- It copies the finished site/index.html, so the 404 page always looks like the current homepage.
- <base href="/"> is added so every relative link/image (products/..., images/...) still works when
  the broken address is deep, e.g. /products/old/thing/.
- The product tiles for the recommendations are taken from the homepage itself, so Add-to-cart and
  WhatsApp buttons work in them.
- The page is "noindex" and the server still answers with status 404, so Google does not index it.
"""
import os
import re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")
COUNT = 12  # how many recommended vapes to show

src = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()

# ---- pick a varied set of tiles (one brand at a time, so it is not 12 of the same vape) ----
tiles = re.findall(r'<div class="tile" data-k="\d+">.*?</div></div>', src, flags=re.S)
seen, by_brand = set(), defaultdict(list)
for t in tiles:
    m = re.search(r'href="products/([^"]+)"', t)
    if not m or m.group(1) in seen:
        continue
    seen.add(m.group(1))
    by_brand[m.group(1).split("-")[0]].append(t)

picked, queues = [], [list(v) for v in by_brand.values()]
while len(picked) < COUNT and any(queues):
    for q in queues:
        if q and len(picked) < COUNT:
            picked.append(q.pop(0))

recs = (
    '<section class="card ib" id="recommended"><h2>Other vapes you may like</h2>'
    '<div class="tg">' + "".join(picked) + "</div>"
    '<div class="btns" style="margin-top:14px"><a class="btn dark" href="/">See all vapes</a>'
    '<a class="btn wa" href="https://wa.me/254118174145?text=Hi%2C%20I%27d%20like%20to%20order%20a%20vape" '
    'target="_blank" rel="noopener">Order on WhatsApp</a></div></section>\n'
)

notice = (
    '<section class="card ib" id="not-found"><h2>Oops, we could not find that page</h2>'
    "<p>The link may be old or mistyped. Here is our home page, and a few vapes you might like at the bottom.</p></section>\n"
)

out = src
# head: base href first, noindex, no canonical, clear title
out = out.replace("<head>", '<head>\n<base href="/"/>', 1)
out = re.sub(r'<link rel="canonical"[^>]*>\n?', "", out, count=1)
out = re.sub(r'<meta name="robots"[^>]*>\n?', "", out)
out = out.replace("</title>", "</title>\n<meta name=\"robots\" content=\"noindex,follow\"/>", 1)
out = re.sub(r"<title>.*?</title>", "<title>Page not found | Kilimani Vapes</title>", out, count=1, flags=re.S)

# body: note at the top of <main>, recommendations just above the copyright line at the bottom
out = out.replace('<main id="panel">', '<main id="panel">\n' + notice, 1)
idx = out.rfind('<p class="fine">')
if idx == -1:
    idx = out.rfind("</main>")
out = out[:idx] + recs + out[idx:]

with open(os.path.join(SITE, "404.html"), "w", encoding="utf-8") as f:
    f.write(out)
print("404.html written (%d recommended vapes)" % len(picked))
