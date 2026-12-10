from django.urls import path

from . import views

urlpatterns = [
    path("products/", views.product_list, name="product-list"),
    path("products/<str:sku>/", views.product_detail, name="product-detail"),
    path("brands/", views.brand_list, name="brand-list"),
    path("reviews/", views.review_list, name="review-list"),
    path("reviews/submit/", views.submit_review, name="review-submit"),
]
