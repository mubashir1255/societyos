from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.core.sample_data import populate
from apps.properties.models import Property
from apps.societies.models import Society


class Command(BaseCommand):
    help = (
        "Fill an existing society with fictional sample records (properties, residents, "
        "billing history, complaints, visitors, facilities, staff, notices). "
        "Creates no logins. Refuses if the society already has properties."
    )

    def add_arguments(self, parser):
        parser.add_argument("--society", required=True, help="Exact society name")

    def handle(self, *args, **options):
        society = Society.objects.filter(name=options["society"]).first()
        if not society:
            raise CommandError("No society named " + repr(options["society"]))
        if Property.objects.filter(society=society).exists():
            raise CommandError("This society already has properties; nothing changed.")
        admin = (
            User.objects.filter(society=society, role="society_admin", is_active=True)
            .order_by("id")
            .first()
        )
        if not admin:
            raise CommandError("The society needs an active administrator first.")
        populate(society, admin=admin)
        self.stdout.write(
            self.style.SUCCESS(
                "Sample data added to "
                + society.name
                + ": "
                + str(Property.objects.filter(society=society).count())
                + " properties."
            )
        )
