#!/usr/bin/env python3
"""Build deploy/old-urls.map for nginx from site/_redirects (run after every rebuild).
Usage:  python3 deploy/make_nginx_map.py
Then copy deploy/old-urls.map to /etc/nginx/kilimani-old-urls.map and reload nginx."""
import os
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "..", "site", "_redirects")
rows = {}
for line in open(src, encoding="utf-8"):
    p = line.split()
    if len(p) >= 2 and p[0].startswith("/"):
        rows[p[0]] = p[1]; rows[p[0] + ".html"] = p[1]
rows.update({"/index.html": "/", "/custom-order.html": "/custom-order",
             "/Wholesale.html": "/Wholesale", "/Kilimani-vapes-online.html": "/Kilimani-vapes-online"})
with open(os.path.join(here, "old-urls.map"), "w") as f:
    f.write("# generated from site/_redirects - do not edit by hand\n")
    for k in sorted(rows): f.write(f"{k} {rows[k]};\n")
print(len(rows), "redirects written to deploy/old-urls.map")
