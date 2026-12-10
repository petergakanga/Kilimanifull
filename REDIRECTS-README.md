# Old Google URLs -> new clean URLs

Every old address (`/products/xxx-md6cx2.html`, `/Wholesale.html`, `/index.html` ...) answers with a
**301** to the new clean address. Keep this in place until Google has re-indexed everything
(check Search Console > Pages; usually 2-3 months), then it can stay forever - it costs nothing.

Where the redirects live
- `site/_redirects`            all 134 product redirects (Netlify / Cloudflare Pages / Django read this)
- `source/extra_redirects.txt` hand-written extras; copied into `_redirects` on every rebuild (edit THIS one, not `_redirects`)
- `backend/shop/site_views.py` Django already applies `_redirects` and turns any `.html` into the clean address
- `deploy/nginx.conf` + `deploy/make_nginx_map.py`  only if nginx serves the site directly

If the site is served by Django (backend): nothing else to do, just deploy.
If nginx serves the `site/` folder: 
1. `python3 deploy/make_nginx_map.py`
2. copy `deploy/old-urls.map` to `/etc/nginx/kilimani-old-urls.map`
3. use `deploy/nginx.conf` (set `root` to the `site` folder of THIS version)
4. `sudo nginx -t && sudo systemctl reload nginx`
Test: `curl -I https://www.kilimanivapes.co.ke/Wholesale.html`  -> 301 to /Wholesale


## Wrong / unknown addresses (404 page)
Any address that does not exist shows `site/404.html`: the homepage, a short "page not found" note on top
and "Other vapes you may like" at the bottom (status stays 404 so Google ignores it).
- It is built automatically by `source/make_404.py` (called from `generate_index.py`), so it always matches the homepage.
- nginx: `deploy/nginx.conf` has `error_page 404 /404.html;` (reload nginx after copying it).
- Django: `backend/shop/site_views.py` serves it for every unknown address.
- GitHub Pages / Netlify / Cloudflare Pages use `404.html` automatically.
- Test: `curl -I https://www.kilimanivapes.co.ke/this-does-not-exist` -> `404` and the page shows the homepage.

### If you still see the plain nginx 404
1. `ls /var/www/kilimanivapes/site/404.html` must exist (upload the new `site/` folder).
2. The `error_page 404 /404.html;` + `location = /404.html { internal; }` lines must be in the SAME server block that has `listen 443 ssl` (certbot often makes a separate one).
3. The `.html` rewrite must exclude 404.html: `rewrite ^/(?!404\.html$)(.+)\.html$ /$1 permanent;`
4. `sudo nginx -t && sudo systemctl reload nginx`, then test in a private window (browsers cache).
