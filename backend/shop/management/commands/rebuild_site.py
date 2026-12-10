from django.core.management.base import BaseCommand, CommandError

from shop import services


class Command(BaseCommand):
    help = "Export the database to source/*.json and rebuild the static website in site/."

    def handle(self, *args, **opts):
        try:
            n, r, summary = services.rebuild_site()
        except services.RebuildError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Rebuilt site from {n} products and {r} reviews. {summary}"))
