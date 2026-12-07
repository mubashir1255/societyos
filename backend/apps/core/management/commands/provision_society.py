from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.societies.models import Society


class Command(BaseCommand):
    help = "Create a society and its first administrator securely."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True)
        parser.add_argument("--email", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        password = getpass("Administrator password: ")
        confirm = getpass("Confirm password: ")
        if password != confirm:
            raise CommandError("Passwords do not match.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(str(exc))
        society = Society.objects.create(name=options["name"])
        user = User.objects.create_user(
            username=options["email"],
            email=options["email"],
            password=password,
            role="society_admin",
            society=society,
        )
        self.stdout.write(
            self.style.SUCCESS("Society and administrator created: " + user.email)
        )
