"""Remove ".html" from every internal link, canonical, sitemap entry and llms.txt line.

Files on disk keep their names (products/foo.html), but the website addresses become
/products/foo, /custom-order, /Wholesale and the homepage is just "/".
Django (backend/shop/site_views.py) and static hosts such as GitHub Pages, Netlify and
Cloudflare Pages all serve /products/foo from products/foo.html.
Safe to run many times. Called automatically at the end of generate_index.py.
"""
import glob
import os
import re

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
ROOT = r"https://www\.kilimanivapes\.co\.ke"


def clean(s):
    # JS that builds links: '../products/' + esc(p.s) + '.html'
    s = re.sub(r"\s*\+\s*'\.html'", "", s)
    # JS string ending in .html right before a quote: + '.html"><span ...
    s = re.sub(r"'\.html(?=\")", "'", s)
    # absolute homepage
    s = re.sub(r"(" + ROOT + r")/index\.html", r"\1/", s)
    # relative homepage links: index.html, ../index.html (+ #anchor / ?query kept)
    s = re.sub(r'(href=")((?:\.\./)*)index\.html', lambda m: m.group(1) + (m.group(2) or "./"), s)
    # every other page: name.html  ->  name   (only when it ends a URL)
    s = re.sub(r"(?<=[\w}-])\.html(?=[\"'#?)`]|</loc>|\s|$)", "", s)
    return s


def old_to_new():
    """{old product slug: current slug}, so hand-made pages never keep a dead link."""
    import json
    src = os.path.dirname(os.path.abspath(__file__))
    try:
        old = json.load(open(os.path.join(src, "old_slugs.json")))
        cur = json.load(open(os.path.join(src, "slug_map.json")))
    except (OSError, ValueError):
        return {}
    return {o: cur[k] for o, k in old.items() if k in cur}


def fix_old_links(s, mapping):
    if not mapping:
        return s
    slug_pat = re.compile(r'("slug": ")(' + "|".join(re.escape(o) for o in sorted(mapping, key=len, reverse=True)) + r')(")')
    s = slug_pat.sub(lambda m: m.group(1) + mapping[m.group(2)] + m.group(3), s)
    pat = re.compile(r"products/(" + "|".join(re.escape(o) for o in sorted(mapping, key=len, reverse=True)) + r")(?![\w-])")
    return pat.sub(lambda m: "products/" + mapping[m.group(1)], s)


def main():
    mapping = old_to_new()
    n = 0
    for pattern in ("**/*.html", "sitemap.xml", "llms.txt"):
        for path in glob.glob(os.path.join(SITE, pattern), recursive=True):
            old = open(path, encoding="utf-8").read()
            new = fix_old_links(clean(old), mapping)
            if new != old:
                open(path, "w", encoding="utf-8").write(new)
                n += 1
    print(f"clean_urls: updated {n} files")


if __name__ == "__main__":
    main()
