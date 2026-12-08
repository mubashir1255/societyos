import os
import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.properties.models import Property
from apps.societies.models import Society


class Command(BaseCommand):
    help = "Create fictional development data. Existing demo data is preserved."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if not getattr(settings, "ENABLE_DEMO_SEED", False):
            raise CommandError(
                "Demo seeding is disabled outside local development settings."
            )
        if Society.objects.filter(name="Green Valley Society").exists():
            self.stdout.write(
                "Demo society already exists. No data or passwords changed."
            )
            return
        password = os.getenv("DEMO_PASSWORD") or secrets.token_urlsafe(15)
        society = Society.objects.create(
            name="Green Valley Society",
            contact="Community Office · Lahore · +92 300 0000000",
        )
        second = Society.objects.create(
            name="City Heights Apartments", plan="Starter", property_limit=100
        )
        users = {}
        for role in [
            "platform_admin",
            "society_admin",
            "accounts_manager",
            "security_manager",
            "guard",
            "resident",
            "tenant",
            "complaint_manager",
            "facility_manager",
        ]:
            email = {
                "society_admin": "admin",
                "platform_admin": "platform",
                "accounts_manager": "accounts",
                "security_manager": "security",
                "complaint_manager": "complaints",
                "facility_manager": "facilities",
            }.get(role, role) + "@demo.societyos.test"
            users[role] = User.objects.create_user(
                username=role,
                email=email,
                password=password,
                first_name={
                    "society_admin": "Zain",
                    "resident": "Ayaan",
                    "tenant": "Sara",
                    "guard": "Bilal",
                }.get(role, role.replace("_", " ").title()),
                society=None if role == "platform_admin" else society,
                role=role,
            )
        outsider = User.objects.create_user(
            username="city_admin",
            email="city@demo.societyos.test",
            password=password,
            role="society_admin",
            society=second,
            first_name="City Admin",
        )
        from apps.core.sample_data import populate

        populate(
            society,
            admin=users["society_admin"],
            accounts=users["accounts_manager"],
            resident_user=users["resident"],
            tenant_user=users["tenant"],
        )
        Property.objects.create(society=second, number="CITY-001", kind="apartment")
        self.stdout.write(
            self.style.SUCCESS("DEVELOPMENT ONLY — shared demo password: " + password)
        )
        for user in list(users.values()) + [outsider]:
            self.stdout.write(user.role + ": " + user.email)
