"""Create the first accounts from environment variables, once.

Render's free plan has no shell, so the interactive provision_* commands cannot
be used there. This runs at every container start and does nothing once the
accounts exist. Remove the BOOTSTRAP_*_PASSWORD variables after first login.
"""

import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.societies.models import Society


class Command(BaseCommand):
    help = "Create the platform operator and first society admin from BOOTSTRAP_* env vars if missing."

    def _password(self, var):
        password = os.getenv(var, "")
        if not password:
            return None
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(var + ": " + " ".join(exc.messages))
        return password

    @transaction.atomic
    def handle(self, *args, **options):
        email = os.getenv("BOOTSTRAP_PLATFORM_EMAIL", "").strip().lower()
        password = self._password("BOOTSTRAP_PLATFORM_PASSWORD")
        if email and password and not User.objects.filter(email=email).exists():
            User.objects.create_user(
                username=email, email=email, password=password, role="platform_admin"
            )
            self.stdout.write("Platform operator created: " + email)

        name = os.getenv("BOOTSTRAP_SOCIETY_NAME", "").strip()
        email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        password = self._password("BOOTSTRAP_ADMIN_PASSWORD")
        if name and email and password and not User.objects.filter(email=email).exists():
            society = Society.objects.create(name=name)
            User.objects.create_user(
                username=email,
                email=email,
                password=password,
                role="society_admin",
                society=society,
            )
            self.stdout.write("Society and administrator created: " + email)
