from django.core.management.base import BaseCommand

from shop import services


class Command(BaseCommand):
    help = "Load products.json, reviews.json, brands.json and site_settings.json into the database (updates by SKU, never deletes)."

    def add_arguments(self, parser):
        parser.add_argument("--products", help="path to products.json (default: source/products.json)")
        parser.add_argument("--reviews", help="path to reviews.json (default: source/reviews.json)")

    def handle(self, *args, **opts):
        created, updated = services.import_products(opts["products"])
        added, skipped = services.import_reviews(opts["reviews"])
        b_created, b_updated = services.import_brands()
        c_created, c_updated = services.import_categories()
        services.import_site_settings()
        self.stdout.write(self.style.SUCCESS(
            f"Products: {created} created, {updated} updated. Reviews: {added} added, {skipped} skipped. "
            f"Brands: {b_created} created, {b_updated} updated. Categories: {c_created} created, {c_updated} updated."
        ))
