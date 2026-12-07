import os
import secrets
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Charge, Invoice, InvoiceItem, Payment
from apps.community.models import Employee, Notice, Vehicle
from apps.complaints.models import Activity, Complaint
from apps.facilities.models import Facility
from apps.properties.models import Ownership, Property, Structure
from apps.residents.models import DomesticWorker, Household, Lease, Resident
from apps.societies.models import Society
from apps.visitors.models import Visitor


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
        now = timezone.now()
        today = timezone.localdate()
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
        phases = [
            Structure.objects.create(
                society=society, name="Phase " + str(i), kind="phase"
            )
            for i in [1, 2]
        ]
        blocks = [
            Structure.objects.create(
                society=society,
                name="Block " + letter,
                kind="block",
                parent=phases[i // 2],
            )
            for i, letter in enumerate("ABCD")
        ]
        streets = [
            Structure.objects.create(
                society=society,
                name="Street " + str(i + 1),
                kind="street",
                parent=block,
            )
            for i, block in enumerate(blocks)
        ]
        for n in range(1, 25):
            prop = Property.objects.create(
                society=society,
                number="GV-" + str(n).zfill(3),
                structure=streets[(n - 1) % 4],
                kind="house" if n < 20 else "apartment",
                size="10 Marla" if n < 20 else "1200 sq ft",
                status="owner_occupied" if n % 3 else "tenant_occupied",
                possession=True,
            )
            person = Resident.objects.create(
                society=society,
                property=prop,
                name="Ayaan Ahmed"
                if n == 1
                else "Sara Ali"
                if n == 2
                else "Demo Resident " + str(n),
                phone="+92 300 " + str(n).zfill(7),
                email=f"person{n}@example.test",
                relationship="tenant" if n == 2 else "owner",
                move_in=today - timedelta(days=120),
                user=users["resident"]
                if n == 1
                else users["tenant"]
                if n == 2
                else None,
            )
            if person.relationship == "owner":
                Ownership.objects.create(
                    society=society,
                    property=prop,
                    owner=person,
                    start=today - timedelta(days=180),
                )
            for offset in range(6):
                issued = today - timedelta(days=30 * offset)
                inv = Invoice.objects.create(
                    society=society,
                    property=prop,
                    number=f"DEMO-{n:03}-{offset}",
                    period=issued.strftime("%Y-%m"),
                    issue_date=issued,
                    due_date=issued + timedelta(days=15),
                    status="issued",
                )
                InvoiceItem.objects.create(
                    society=society,
                    invoice=inv,
                    description="Monthly maintenance",
                    quantity=1,
                    unit_price=4500,
                )
                InvoiceItem.objects.create(
                    society=society,
                    invoice=inv,
                    description="Water & sanitation",
                    quantity=1,
                    unit_price=1500,
                )
                if (n + offset) % 4:
                    amount = Decimal("6000") if n % 5 else Decimal("3000")
                    payment = Payment.objects.create(
                        society=society,
                        invoice=inv,
                        reference=f"DEMO-RCPT-{n}-{offset}",
                        amount=amount,
                        method="bank_transfer" if n % 2 else "cash",
                        recorded_by=users["accounts_manager"],
                    )
                    Payment.objects.filter(pk=payment.pk).update(
                        created_at=now - timedelta(days=30 * offset)
                    )
                    inv.status = "paid" if amount == 6000 else "partially_paid"
                    inv.save()
            if n <= 6:
                Vehicle.objects.create(
                    society=society,
                    property=prop,
                    registration=f"LEA-{1000 + n}",
                    make="Toyota",
                    model="Corolla",
                    color="White",
                    status="approved",
                )
        properties = list(Property.objects.filter(society=society).order_by("number"))
        owner = Resident.objects.get(property=properties[0])
        tenant = Resident.objects.get(property=properties[1])
        Lease.objects.create(
            society=society,
            resident=tenant,
            landlord=owner,
            property=properties[1],
            start=today - timedelta(days=120),
            end=today + timedelta(days=180),
            rent=50000,
        )
        Household.objects.create(
            society=society,
            resident=owner,
            name="Demo Family Member",
            relation="Spouse",
        )
        DomesticWorker.objects.create(
            society=society,
            property=properties[0],
            name="Demo Driver",
            kind="driver",
            identity="DEMO-ONLY",
            phone="+92 300 0000099",
            working_days="Monday–Saturday",
            access_hours="08:00–18:00",
            expires=today + timedelta(days=180),
            status="approved",
        )
        for i, (title, category) in enumerate(
            [
                ("Street light needs repair", "electricity"),
                ("Water pressure is low", "water"),
                ("Waste collection request", "garbage"),
                ("Noise near community hall", "noise"),
                ("Road maintenance request", "roads"),
            ]
        ):
            c = Complaint.objects.create(
                society=society,
                property=properties[i],
                reporter=users["resident"] if i == 0 else users["society_admin"],
                title=title,
                description="Fictional demo service request for product walkthrough.",
                category=category,
                priority="high" if i == 0 else "medium",
                expected_resolution=now + timedelta(hours=24),
                status="open",
            )
            Activity.objects.create(
                society=society,
                complaint=c,
                author=c.reporter,
                message="Complaint submitted",
            )
        for i in range(8):
            Visitor.objects.create(
                society=society,
                name=["Hamza Malik", "Maira Khan", "Faisal Ahmad", "Ali Raza"][i % 4],
                phone="+92 300 " + str(i + 100).zfill(7),
                purpose="Family visit" if i % 2 else "Delivery",
                property=properties[i % 3],
                host=users["resident"] if i % 3 == 0 else users["society_admin"],
                valid_from=now - timedelta(hours=1),
                expires=now + timedelta(hours=8),
                status="inside" if i < 2 else "approved",
                entered_at=now - timedelta(minutes=30) if i < 2 else None,
            )
        for name, price, capacity in [
            ("Community Hall", 5000, 80),
            ("Tennis Court", 500, 4),
            ("Fitness Studio", 0, 20),
        ]:
            Facility.objects.create(
                society=society,
                name=name,
                price=price,
                capacity=capacity,
                opens=time(6),
                closes=time(23),
                rules="Please leave the facility clean and follow community guidelines.",
            )
        for i, department in enumerate(["Security", "Accounts", "Maintenance"]):
            Employee.objects.create(
                society=society,
                name="Demo Team Member " + str(i + 1),
                employee_id="EMP-" + str(i + 1),
                department=department,
                designation=department + " Officer",
                phone="+92 300 0000000",
                joining_date=today - timedelta(days=180),
                shift="09:00–18:00",
            )
        Notice.objects.create(
            society=society,
            title="Community clean-up this weekend",
            body="Join your neighbours at the community park on Saturday morning. Together, we keep Green Valley beautiful.",
            publish_at=now - timedelta(days=1),
        )
        Notice.objects.create(
            society=society,
            title="Maintenance dues are now available",
            body="View your latest invoice in the billing app. Bank transfer and cash payments can be recorded by the accounts team.",
            publish_at=now - timedelta(days=2),
        )
        Notice.objects.create(
            society=society,
            title="Updated visitor guidelines",
            body="Create a secure visitor pass before your guests arrive. Show the QR code at the main gate.",
            publish_at=now - timedelta(days=3),
        )
        Charge.objects.create(
            society=society, name="Monthly maintenance", amount=4500, recurring=True
        )
        Charge.objects.create(
            society=society, name="Water & sanitation", amount=1500, recurring=True
        )
        Property.objects.create(society=second, number="CITY-001", kind="apartment")
        self.stdout.write(
            self.style.SUCCESS("DEVELOPMENT ONLY — shared demo password: " + password)
        )
        for user in list(users.values()) + [outsider]:
            self.stdout.write(user.role + ": " + user.email)
