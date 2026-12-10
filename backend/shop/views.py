import datetime
import json

from django.conf import settings
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import Brand, Product, Review

PRODUCT_FIELDS = (
    "sku", "name", "brand", "flavor", "flavor_options", "price", "original_price", "discount",
    "puff_count", "nicotine", "battery", "e_liquid_capacity", "charging", "category",
    "image_url", "notes", "popularity", "rating", "rating_count",
)


def product_dict(p, with_reviews=False):
    d = {f: getattr(p, f) for f in PRODUCT_FIELDS}
    d["in_stock"] = "out of stock" not in (p.notes or "").lower()
    d.pop("notes")
    if with_reviews:
        d["reviews"] = [review_dict(r) for r in p.reviews.filter(approved=True)]
    return d


def review_dict(r):
    return {"author": r.author, "rating": r.rating, "text": r.text,
            "date": r.date.isoformat(), "source": r.source}


@require_GET
def product_list(request):
    qs = Product.objects.filter(published=True)
    for param, field in (("brand", "brand__iexact"), ("category", "category__iexact")):
        if request.GET.get(param):
            qs = qs.filter(**{field: request.GET[param]})
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(name__icontains=q)
    data = [product_dict(p) for p in qs]
    return JsonResponse({"count": len(data), "products": data})


@require_GET
def product_detail(request, sku):
    try:
        p = Product.objects.get(sku=sku, published=True)
    except Product.DoesNotExist:
        raise Http404("No such product")
    return JsonResponse(product_dict(p, with_reviews=True))


@require_GET
def review_list(request):
    qs = Review.objects.filter(approved=True, product__published=True).select_related("product")
    data = [dict(review_dict(r), sku=r.product.sku) for r in qs]
    return JsonResponse({"count": len(data), "reviews": data})


@require_GET
def brand_list(request):
    data = [{"slug": b.slug, "name": b.name, "url": b.url_path, "image": b.image,
             "title": b.seo_title, "description": b.seo_description, "h1": b.h1, "intro": b.intro}
            for b in Brand.objects.filter(published=True)]
    return JsonResponse({"count": len(data), "brands": data})


@csrf_exempt
@require_POST
def submit_review(request):
    """Visitors write a review on a product page. It is saved as NOT approved: it only appears on the
    website after you tick "Approved" in the admin (Reviews) and rebuild."""
    try:
        data = json.loads(request.body) if request.content_type == "application/json" else request.POST
    except ValueError:
        return JsonResponse({"ok": False, "error": "Something went wrong. Please try again."}, status=400)

    if (data.get("website") or "").strip():  # hidden trap field: only robots fill it in
        return JsonResponse({"ok": True, "message": "Thank you! Your review will appear after we check it."})

    ip = (request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0] or request.META.get("REMOTE_ADDR", "")).strip()
    key = f"review-rate:{ip}"
    count = cache.get(key, 0)
    if count >= settings.REVIEW_RATE_LIMIT:
        return JsonResponse({"ok": False, "error": "Too many reviews from your connection. Please try again later."}, status=429)

    author = (data.get("author") or "").strip()
    text = (data.get("text") or "").strip()
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    product = Product.objects.filter(sku=(data.get("sku") or "").strip(), published=True).first()
    if not product:
        return JsonResponse({"ok": False, "error": "We couldn't find that product."}, status=404)
    if not 1 <= rating <= 5:
        return JsonResponse({"ok": False, "error": "Please choose a star rating."}, status=400)
    if not 2 <= len(author) <= 60:
        return JsonResponse({"ok": False, "error": "Please enter your name."}, status=400)
    if not 10 <= len(text) <= 1000:
        return JsonResponse({"ok": False, "error": "Please write a few words about the product (10-1000 characters)."}, status=400)

    Review.objects.create(product=product, author=author, rating=rating, text=text,
                          date=datetime.date.today(), source="Website", approved=False)
    cache.set(key, count + 1, 3600)
    return JsonResponse({"ok": True, "message": "Thank you! Your review will appear after we check it."})
