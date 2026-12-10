from django.contrib import admin
from django.urls import include, path, re_path

from shop.site_views import serve_site

admin.site.site_header = "Kilimani Vapes admin"
admin.site.site_title = "Kilimani Vapes"
admin.site.index_title = "Manage products & reviews"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("shop.urls")),
    # Everything else is the website itself (the ../site folder): "/" = homepage
    path("", serve_site, name="site-home"),
    re_path(r"^(?!(?:admin|api)(?:/|$))(?P<path>.+)$", serve_site, name="site-page"),
]
