"""Serve the generated website (the ../site folder) straight from Django.

Run `python manage.py runserver` and open http://127.0.0.1:8000/ : the homepage,
brand pages, product pages, images, sitemap.xml, robots.txt, llms.txt all work
with the same clean URLs as on the live site. After "Rebuild website now" in the
admin, just refresh the browser - the new pages are picked up instantly.
"""
import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponseNotFound, HttpResponsePermanentRedirect
from django.utils._os import safe_join
from django.views.decorators.http import require_GET


def _site_dir() -> Path:
    return Path(settings.SITE_DIR)


_redirect_cache = {"mtime": None, "map": {}}


def _redirects():
    """Read site/_redirects ("/products/old /products/new 301" per line)."""
    f = _site_dir() / "_redirects"
    try:
        mtime = f.stat().st_mtime
    except OSError:
        return {}
    if _redirect_cache["mtime"] != mtime:
        m = {}
        for line in f.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].startswith("/"):
                m[parts[0].strip("/")] = parts[1]
        _redirect_cache.update(mtime=mtime, map=m)
    return _redirect_cache["map"]


def _not_found_page(request):
    """site/404.html (homepage + recommended vapes) with a real 404 status; plain 404 if it is missing."""
    page = _site_dir() / "404.html"
    if page.is_file():
        return HttpResponseNotFound(page.read_bytes(), content_type="text/html; charset=utf-8")
    raise Http404("Not found")


@require_GET
def serve_site(request, path=""):
    try:
        return _serve_site(request, path)
    except Http404:
        return _not_found_page(request)


def _serve_site(request, path=""):
    root = _site_dir()

    if path == "_redirects":
        raise Http404("Not found")
    bare = path[:-5] if path.endswith(".html") else path
    target_url = _redirects().get(bare.strip("/"))
    if target_url:
        return HttpResponsePermanentRedirect(target_url)

    # Old addresses: /products/foo.html -> /products/foo, /index.html -> /
    if path.endswith(".html"):
        clean = path[: -len("index.html")] if path.endswith("index.html") else path[: -len(".html")]
        query = request.META.get("QUERY_STRING")
        return HttpResponsePermanentRedirect("/" + clean + ("?" + query if query else ""))
    try:
        target = Path(safe_join(str(root), path))
    except Exception:
        raise Http404("Not found")

    if target.is_dir():
        # /vape-brands -> /vape-brands/ so relative links (../images/...) keep working
        if path and not request.path.endswith("/"):
            return HttpResponsePermanentRedirect(request.path + "/")
        target = target / "index.html"

    if not target.is_file():
        # also allow /Wholesale -> Wholesale.html style lookups
        alt = target.with_suffix(".html") if not target.suffix else None
        if alt and alt.is_file():
            target = alt
        else:
            raise Http404("Not found")

    content_type, _ = mimetypes.guess_type(str(target))
    response = FileResponse(open(target, "rb"), content_type=content_type or "application/octet-stream")
    # always show fresh pages while developing / after a rebuild
    if settings.DEBUG:
        response["Cache-Control"] = "no-cache"
    return response
