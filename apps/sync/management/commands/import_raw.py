from pathlib import Path

from django.core.management.base import BaseCommand

from scraper.config import ScraperConfig

from ...importer import import_paths


class Command(BaseCommand):
    help = "Import raw answers collected on another computer (scraper batch), D-35."

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="+", help="raw files or folders with them")

    def handle(self, *args, paths, **options):
        counts = import_paths([Path(p) for p in paths], ScraperConfig().raw_dir)
        for outcome, n in counts.most_common():
            self.stdout.write(f"{outcome}: {n}")
