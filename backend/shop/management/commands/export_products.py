from django.core.management.base import BaseCommand

from shop import services


class Command(BaseCommand):
    help = "Write the database back to source/products.json and source/reviews.json."

    def handle(self, *args, **opts):
        n = services.export_products()
        r = services.export_reviews()
        b = services.export_brands()
        services.export_categories()
        services.export_site_settings()
        self.stdout.write(self.style.SUCCESS(f"Wrote {n} products, {r} reviews and {b} brands (plus site settings)."))
