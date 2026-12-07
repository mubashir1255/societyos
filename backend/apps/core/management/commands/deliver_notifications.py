from django.core.management.base import BaseCommand
from apps.community.jobs import dispatch_deliveries


class Command(BaseCommand):
    help = "Deliver pending configured email notifications with bounded retries."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        self.stdout.write(
            "Messages accepted: "
            + str(dispatch_deliveries(max(1, min(options["limit"], 1000))))
        )
