from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Create a platform operator. This role cannot read tenant private records."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, **options):
        password = getpass("Platform password: ")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(str(exc))
        user = User.objects.create_user(
            username=options["email"],
            email=options["email"],
            password=password,
            role="platform_admin",
        )
        self.stdout.write(
            self.style.SUCCESS("Platform operator created: " + user.email)
        )
