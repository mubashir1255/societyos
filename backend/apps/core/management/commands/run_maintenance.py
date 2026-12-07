from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.jobs import dispatch_reminders, generate_monthly


class Command(BaseCommand):
    help = "Run idempotent monthly billing and due/lease reminders using a society administrator."

    def add_arguments(self, parser):
        parser.add_argument("--admin-email", required=True)
        parser.add_argument("--period", default=None)
        parser.add_argument("--billing", action="store_true")

    def handle(self, *args, **options):
        user = User.objects.filter(
            email=options["admin_email"],
            role="society_admin",
            is_active=True,
            society__active=True,
        ).first()
        if not user:
            raise CommandError("Active society admin required.")
        if options["billing"]:
            period = options["period"] or timezone.localdate().strftime("%Y-%m")
            created = generate_monthly(
                user, period, timezone.localdate() + timedelta(days=15)
            )
            self.stdout.write("Invoices created: " + str(len(created)))
        self.stdout.write("Reminders dispatched: " + str(dispatch_reminders(user)))
        from apps.community.jobs import broadcast_notices, additional_reminders

        self.stdout.write("Notice recipients: " + str(broadcast_notices(user)))
        additional_reminders(user)
