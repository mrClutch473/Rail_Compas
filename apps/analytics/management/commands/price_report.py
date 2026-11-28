from django.core.management.base import BaseCommand

from ...services import build_report
from ...thesis import comparison


class Command(BaseCommand):
    help = "Seller comparison over the collected data, as markdown tables for the thesis."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)

    def handle(self, *args, **options):
        self.stdout.write("\n".join(comparison(build_report(options["days"]))))
