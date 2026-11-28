from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from ...health import SELLER_SILENT_HOURS, health_report


class Command(BaseCommand):
    help = "Before a demo: is everything alive? --live also runs one real sync right now."

    def add_arguments(self, parser):
        parser.add_argument("--live", action="store_true")
        parser.add_argument("--route", default="volgograd:moskva", help="origin:destination")

    def handle(self, *args, live: bool, route: str, **options):
        report = health_report()
        ok = self.style.SUCCESS
        bad = self.style.ERROR
        if not report["db"]:
            self.stdout.write(bad("database: unreachable"))
            return
        self.stdout.write(ok("database: ok"))
        seen = report["worker_seen_min"]
        line = f"worker: last seen {seen} min ago" if seen is not None else "worker: never seen"
        self.stdout.write((ok if seen is not None and seen < 15 else bad)(line))
        for code, hours in report["sellers_last_ok_h"].items():
            fresh = hours is not None and hours < SELLER_SILENT_HOURS
            text = f"{code}: last data {hours} h ago" if hours is not None else f"{code}: no data"
            self.stdout.write((ok if fresh else bad)(text))

        if live:
            origin, destination = route.split(":")
            day = (timezone.localdate() + timedelta(days=1)).isoformat()
            self.stdout.write(f"live sync {origin} → {destination} {day}:")
            call_command("sync", origin, destination, day, "--now", stdout=self.stdout)
