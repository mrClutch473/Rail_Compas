from django.core.management.base import BaseCommand

from ...thesis import thesis_markdown


class Command(BaseCommand):
    help = "All numbers for the thesis as one Markdown document."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--check", help="filled price check sheet (CSV)")
        parser.add_argument("--coverage", help="e.g. 94%%, from the CI run")
        parser.add_argument("-o", "--output")

    def handle(self, *args, **options):
        text = thesis_markdown(options["days"], options["check"], options["coverage"])
        if options["output"]:
            with open(options["output"], "w", encoding="utf-8") as fh:
                fh.write(text)
        else:
            self.stdout.write(text)
