from datetime import time, timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import Invoice, Payment
from apps.community.models import Document
from apps.complaints.models import Activity, Complaint
from apps.core.models import Approval
from apps.core.permissions import allowed
from apps.core.services import (
    book_facility,
    complaint_transition,
    decide_approval,
    gate_action,
    issue_invoice,
    record_payment,
    reverse_payment,
    transfer_ownership,
)
from apps.core.views import validate_upload
from apps.facilities.models import Booking, Facility
from apps.properties.models import Ownership, Property
from apps.residents.models import Resident
from apps.societies.models import Society
from apps.visitors.models import Blacklist, Visitor


class WorkflowTests(TestCase):
    def setUp(self):
        self.s = Society.objects.create(name="Test Valley")
        self.other = Society.objects.create(name="Other Valley")
        self.admin = self.user("admin", "society_admin")
        self.resident = self.user("resident", "resident")
        self.guard = self.user("guard", "guard")
        self.accounts = self.user("accounts", "accounts_manager")
        self.manager = self.user("manager", "manager")
        self.officer = self.user("officer", "complaint_manager")
        self.property = Property.objects.create(society=self.s, number="A-001")
        self.foreign = Property.objects.create(society=self.other, number="SECRET-001")
        self.person = Resident.objects.create(
            society=self.s,
            user=self.resident,
            property=self.property,
            name="Resident",
            phone="03000000000",
            move_in=timezone.localdate(),
        )
        self.invoice = issue_invoice(
            self.admin,
            self.property,
            "2026-10",
            timezone.localdate() + timedelta(days=10),
            [("Maintenance", 2, Decimal("100.25"))],
            tax=Decimal("5.50"),
            discount=Decimal("1.00"),
        )
        self.facility = Facility.objects.create(
            society=self.s,
            name="Hall",
            capacity=30,
            price=0,
            opens=time(0),
            closes=time(23, 59),
        )
        self.client.force_login(self.admin)

    def user(self, name, role, society=None):
        return User.objects.create_user(
            username=name,
            email=name + "@example.test",
            password="Very-Strong-Password-2026!",
            role=role,
            society=society or self.s,
        )

    def visitor(self, **kwargs):
        data = {
            "society": self.s,
            "name": "Visitor",
            "phone": "03000000001",
            "purpose": "Guest",
            "property": self.property,
            "host": self.resident,
            "valid_from": timezone.now() - timedelta(hours=1),
            "expires": timezone.now() + timedelta(hours=1),
        }
        data.update(kwargs)
        return Visitor.objects.create(**data)

    def booking_times(self):
        start = timezone.localtime(timezone.now() + timedelta(days=2)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        return start, start + timedelta(hours=1)

    def test_email_authentication(self):
        self.client.logout()
        self.assertTrue(
            self.client.login(
                username=self.admin.email, password="Very-Strong-Password-2026!"
            )
        )

    def test_anonymous_redirect(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/ui/").status_code, 302)

    def test_admin_has_all_permissions(self):
        for module in [
            "users",
            "invoices",
            "payments",
            "approvals",
            "audit",
            "visitors",
        ]:
            self.assertTrue(allowed(self.admin, module, "approve"))

    def test_guard_cannot_bill(self):
        self.assertFalse(allowed(self.guard, "payments", "create"))
        with self.assertRaises(PermissionDenied):
            record_payment(self.guard, self.invoice, 1, "cash")

    def test_manager_cannot_escalate(self):
        self.assertFalse(allowed(self.manager, "users", "edit"))
        self.manager.grants = ["users.edit"]
        self.manager.save()
        self.assertFalse(allowed(self.manager, "users", "edit"))

    def test_denial_overrides_grant(self):
        self.accounts.grants = ["payments.reverse"]
        self.accounts.denials = ["payments.reverse"]
        self.accounts.save()
        self.assertFalse(allowed(self.accounts, "payments", "reverse"))

    def test_property_uniqueness_per_society(self):
        with self.assertRaises(ValidationError):
            Property.objects.create(society=self.s, number="A-001")
        Property.objects.create(society=self.other, number="A-001")

    def test_cross_tenant_relation_rejected(self):
        with self.assertRaises(ValidationError):
            Resident.objects.create(
                society=self.s,
                property=self.foreign,
                name="Bad",
                phone="123",
                move_in=timezone.localdate(),
            )

    def test_cross_tenant_detail_is_404(self):
        self.assertEqual(
            self.client.get(
                "/api/ui/app/properties/" + str(self.foreign.pk) + "/"
            ).status_code,
            404,
        )

    def test_cross_tenant_post_rejected(self):
        r = self.client.post(
            "/api/ui/app/residents/new/",
            {
                "property": str(self.foreign.pk),
                "name": "Bad",
                "relationship": "owner",
                "phone": "123",
                "move_in": "2026-10-01",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Select a valid choice")

    def test_foreign_society_not_in_listing(self):
        self.assertNotContains(self.client.get("/api/ui/app/properties/"), "SECRET-001")

    def test_invoice_decimal_total(self):
        self.assertEqual(self.invoice.total, Decimal("205.00"))

    def test_partial_payment(self):
        record_payment(self.accounts, self.invoice, Decimal("20.00"), "cash")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.outstanding, Decimal("185.00"))
        self.assertEqual(self.invoice.status, "partially_paid")

    def test_overpayment_rejected(self):
        with self.assertRaises(ValidationError):
            record_payment(self.admin, self.invoice, Decimal("206"), "cash")

    def test_negative_payment_rejected(self):
        with self.assertRaises(ValidationError):
            record_payment(self.admin, self.invoice, Decimal("-1"), "cash")

    def test_payment_reversal_preserves_record(self):
        p = record_payment(self.admin, self.invoice, 50, "cash")
        reverse_payment(self.admin, p, "Correction")
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(self.invoice.outstanding, Decimal("205.00"))

    def test_double_reversal_rejected(self):
        p = record_payment(self.admin, self.invoice, 50, "cash")
        reverse_payment(self.admin, p, "Correction")
        with self.assertRaises(ValidationError):
            reverse_payment(self.admin, p, "Again")

    def test_approval_executes_payment_once(self):
        self.s.config = {"approval_payment": True}
        self.s.save()
        a = record_payment(self.accounts, self.invoice, 10, "cash")
        self.assertIsInstance(a, Approval)
        self.assertEqual(self.invoice.paid, 0)
        decide_approval(self.admin, a, "approved")
        self.assertEqual(self.invoice.paid, 10)
        with self.assertRaises(ValidationError):
            decide_approval(self.admin, a, "approved")

    def test_ownership_history(self):
        transfer_ownership(self.admin, self.property, self.person)
        transfer_ownership(self.admin, self.property, self.person)
        self.assertEqual(Ownership.objects.count(), 2)
        self.assertEqual(Ownership.objects.filter(end__isnull=True).count(), 1)

    def test_visitor_entry_exit(self):
        v = self.visitor()
        gate_action(self.guard, v, "entry")
        v.refresh_from_db()
        self.assertEqual(v.status, "inside")
        gate_action(self.guard, v, "exit")
        v.refresh_from_db()
        self.assertEqual(v.status, "exited")

    def test_expired_pass_rejected(self):
        v = self.visitor(expires=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(ValidationError):
            gate_action(self.guard, v, "entry")

    def test_duplicate_entry_rejected(self):
        v = self.visitor()
        gate_action(self.guard, v, "entry")
        with self.assertRaises(ValidationError):
            gate_action(self.guard, v, "entry")

    def test_blacklist_rejects(self):
        v = self.visitor()
        Blacklist.objects.create(
            society=self.s, name="Different", phone=v.phone, reason="Test"
        )
        with self.assertRaises(ValidationError):
            gate_action(self.guard, v, "entry")

    def test_blank_blacklist_phone_not_match(self):
        v = self.visitor()
        Blacklist.objects.create(
            society=self.s, name="Different", phone="", reason="Test"
        )
        gate_action(self.guard, v, "entry")

    def test_qr_contains_token_not_pii(self):
        v = self.visitor()
        r = self.client.get("/api/ui/qr/" + str(v.pk) + "/")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b"03000000001", r.content)

    def test_resident_cannot_gate(self):
        with self.assertRaises(PermissionDenied):
            gate_action(self.resident, self.visitor(), "entry")

    def test_facility_overlap_rejected(self):
        start, end = self.booking_times()
        book_facility(self.resident, self.facility, start, end)
        with self.assertRaises(ValidationError):
            book_facility(
                self.resident,
                self.facility,
                start + timedelta(minutes=15),
                end + timedelta(minutes=15),
            )

    def test_adjacent_booking_allowed(self):
        start, end = self.booking_times()
        book_facility(self.resident, self.facility, start, end)
        book_facility(self.resident, self.facility, end, end + timedelta(hours=1))
        self.assertEqual(Booking.objects.count(), 2)

    def test_capacity_rejected(self):
        start, end = self.booking_times()
        with self.assertRaises(ValidationError):
            book_facility(self.resident, self.facility, start, end, 31)

    def test_complaint_workflow(self):
        c = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.resident,
            title="Water",
            description="Fix it",
            category="water",
            expected_resolution=timezone.now() + timedelta(days=1),
        )
        complaint_transition(self.officer, c, "in_progress", "Team dispatched")
        complaint_transition(self.officer, c, "resolved", "Restored")
        with self.assertRaises(PermissionDenied):
            complaint_transition(self.officer, c, "closed")
        complaint_transition(self.admin, c, "closed")
        self.assertEqual(Activity.objects.count(), 3)

    def test_invalid_complaint_transition(self):
        c = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.resident,
            title="Water",
            description="Fix it",
            category="water",
            expected_resolution=timezone.now(),
        )
        with self.assertRaises(ValidationError):
            complaint_transition(self.admin, c, "closed")

    def test_resident_own_invoice_only(self):
        other = Property.objects.create(society=self.s, number="A-002")
        hidden = issue_invoice(
            self.admin, other, "2026-10", timezone.localdate(), [("Private", 1, 10)]
        )
        self.client.force_login(self.resident)
        self.assertEqual(
            self.client.get("/api/ui/app/invoices/" + str(hidden.pk) + "/").status_code,
            404,
        )

    def test_api_isolation(self):
        api = APIClient()
        api.force_authenticate(self.admin)
        r = api.get("/api/v1/properties/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(
            api.get("/api/v1/properties/" + str(self.foreign.pk) + "/").status_code, 404
        )

    def test_api_guard_cannot_create_invoice(self):
        api = APIClient()
        api.force_authenticate(self.guard)
        self.assertEqual(api.post("/api/v1/invoices/", {}).status_code, 403)

    def test_api_resident_cannot_use_other_property(self):
        other = Property.objects.create(society=self.s, number="A-002")
        api = APIClient()
        api.force_authenticate(self.resident)
        r = api.post(
            "/api/v1/visitors/",
            {
                "property": str(other.pk),
                "name": "Visitor",
                "phone": "123",
                "purpose": "Guest",
                "valid_from": timezone.now().isoformat(),
                "expires": (timezone.now() + timedelta(hours=1)).isoformat(),
            },
        )
        self.assertEqual(r.status_code, 400)

    def test_api_deletion_disabled(self):
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertEqual(
            api.delete("/api/v1/properties/" + str(self.property.pk) + "/").status_code,
            403,
        )

    def test_secure_upload_validation(self):
        validate_upload(
            SimpleUploadedFile(
                "test.pdf", b"%PDF-1.4 example", content_type="application/pdf"
            )
        )
        with self.assertRaises(ValidationError):
            validate_upload(SimpleUploadedFile("evil.pdf", b"<script>evil</script>"))
        with self.assertRaises(ValidationError):
            validate_upload(SimpleUploadedFile("evil.exe", b"MZ"))

    def test_csrf_protected_forms(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(
            client.post("/api/ui/app/properties/new/", {}).status_code, 403
        )

    def test_no_audit_edit(self):
        self.assertEqual(self.client.get("/api/ui/app/audit/new/").status_code, 403)

    def test_suspended_tenant(self):
        self.s.active = False
        self.s.save()
        self.assertEqual(self.client.get("/api/ui/").status_code, 403)

    def test_reports(self):
        self.assertContains(self.client.get("/api/ui/reports/"), "205")

    def test_receipt_pdf(self):
        payment = record_payment(self.admin, self.invoice, 20, "cash")
        r = self.client.get("/api/ui/pdf/payments/" + str(payment.pk) + "/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_dashboard_and_form_render(self):
        for url in [
            "/api/ui/",
            "/api/ui/control/",
            "/api/ui/app/properties/new/",
            "/api/ui/app/invoices/new/",
            "/api/ui/app/payments/new/",
            "/api/ui/gate/",
            "/api/ui/profile/",
            "/api/ui/password-change/",
            "/api/ui/search/?q=A-001",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_user_id_routing(self):
        self.assertEqual(
            self.client.get("/api/ui/users/" + str(self.admin.pk) + "/").status_code,
            200,
        )

    def test_login_throttle(self):
        self.client.logout()
        for _ in range(5):
            self.client.post(
                "/api/ui/login/", {"username": "bad@example.test", "password": "bad"}
            )
        self.assertEqual(
            self.client.post(
                "/api/ui/login/", {"username": "bad@example.test", "password": "bad"}
            ).status_code,
            429,
        )

    def test_collection_total_uses_date_ranges(self):
        record_payment(self.admin, self.invoice, 20, "cash")
        self.assertContains(self.client.get("/api/ui/"), "PKR 20")

    def test_monthly_billing_idempotent(self):
        from apps.billing.jobs import generate_monthly
        from apps.billing.models import Charge

        Charge.objects.create(
            society=self.s, name="Maintenance", amount=25, recurring=True
        )
        self.assertEqual(
            len(
                generate_monthly(
                    self.admin, "2026-11", timezone.localdate() + timedelta(days=20)
                )
            ),
            1,
        )
        self.assertEqual(
            len(
                generate_monthly(
                    self.admin, "2026-11", timezone.localdate() + timedelta(days=20)
                )
            ),
            0,
        )

    def test_monthly_billing_phase_filter(self):
        from apps.billing.jobs import generate_monthly
        from apps.billing.models import Charge
        from apps.properties.models import Structure

        phase = Structure.objects.create(society=self.s, name="Phase 1", kind="phase")
        block = Structure.objects.create(
            society=self.s, name="Block A", kind="block", parent=phase
        )
        street = Structure.objects.create(
            society=self.s, name="Street 1", kind="street", parent=block
        )
        self.property.structure = street
        self.property.save()
        Charge.objects.create(society=self.s, name="Water", amount=10, recurring=True)
        self.assertEqual(
            len(
                generate_monthly(
                    self.admin, "2026-11", timezone.localdate(), structure=phase
                )
            ),
            1,
        )

    def test_reminders_skip_daily_duplicates(self):
        from apps.billing.jobs import dispatch_reminders

        self.invoice.due_date = timezone.localdate() - timedelta(days=2)
        self.invoice.save()
        self.assertEqual(dispatch_reminders(self.admin), 1)
        self.assertEqual(dispatch_reminders(self.admin), 0)

    def test_structural_parent_validation(self):
        from apps.properties.models import Structure

        with self.assertRaises(ValidationError):
            Structure.objects.create(society=self.s, name="Block", kind="block")

    def test_resident_form_sla_is_server_assigned(self):
        self.client.force_login(self.resident)
        r = self.client.post(
            "/api/ui/app/complaints/new/",
            {
                "property": str(self.property.pk),
                "title": "Water pressure",
                "description": "Please check",
                "category": "water",
                "priority": "high",
            },
        )
        self.assertEqual(r.status_code, 302)
        complaint = Complaint.objects.get(title="Water pressure")
        self.assertGreater(
            complaint.expected_resolution, timezone.now() + timedelta(hours=47)
        )

    def test_internal_comment_not_visible_to_resident(self):
        c = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.resident,
            title="Water",
            description="Fix it",
            category="water",
            expected_resolution=timezone.now(),
        )
        Activity.objects.create(
            society=self.s,
            complaint=c,
            author=self.admin,
            message="CONFIDENTIAL STAFF NOTE",
            internal=True,
        )
        self.client.force_login(self.resident)
        self.assertNotContains(
            self.client.get("/api/ui/app/complaints/" + str(c.pk) + "/"),
            "CONFIDENTIAL STAFF NOTE",
        )

    def test_resident_comment_forces_public(self):
        c = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.resident,
            title="Water",
            description="Fix it",
            category="water",
            expected_resolution=timezone.now(),
        )
        self.client.force_login(self.resident)
        self.client.post(
            "/api/ui/complaints/" + str(c.pk) + "/comment/",
            {"message": "Resident update", "internal": "on"},
        )
        self.assertFalse(Activity.objects.get(message="Resident update").internal)

    def test_staff_can_only_see_assigned_work(self):
        staff = self.user("staff", "staff")
        hidden = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.admin,
            title="Restricted",
            description="test",
            category="water",
            expected_resolution=timezone.now(),
        )
        self.client.force_login(staff)
        self.assertEqual(
            self.client.get(
                "/api/ui/app/complaints/" + str(hidden.pk) + "/"
            ).status_code,
            404,
        )

    def test_private_document_access(self):
        import tempfile

        with (
            tempfile.TemporaryDirectory() as folder,
            override_settings(MEDIA_ROOT=folder),
        ):
            doc = Document.objects.create(
                society=self.s,
                owner=self.admin,
                property=self.property,
                title="Private test",
                file=SimpleUploadedFile("test.pdf", b"%PDF-1.4 example"),
            )
            self.client.force_login(self.resident)
            self.assertEqual(
                self.client.get("/api/ui/download/" + str(doc.pk) + "/").status_code,
                404,
            )
            self.client.force_login(self.admin)
            r = self.client.get("/api/ui/download/" + str(doc.pk) + "/")
            self.assertEqual(r.status_code, 200)
            self.assertTrue(b"".join(r.streaming_content).startswith(b"%PDF"))

    def test_resident_cannot_export_private_lists(self):
        self.client.force_login(self.resident)
        self.assertEqual(
            self.client.get("/api/ui/app/invoices/export/").status_code, 403
        )

    def test_xlsx_export(self):
        r = self.client.get("/api/ui/app/properties/export/?format=xlsx")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"PK"))

    def test_admin_user_creation(self):
        r = self.client.post(
            "/api/ui/app/users/new/",
            {
                "email": "new@example.test",
                "username": "new",
                "first_name": "New",
                "last_name": "User",
                "role": "guard",
                "is_active": "on",
                "new_password": "A-New-Very-Strong-Password-2026!",
                "grants": ["visitors.create"],
                "denials": [],
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.objects.get(email="new@example.test").society, self.s)

    def test_platform_role_cannot_be_created_by_society(self):
        r = self.client.post(
            "/api/ui/app/users/new/",
            {
                "email": "bad@example.test",
                "username": "bad",
                "role": "platform_admin",
                "new_password": "A-New-Very-Strong-Password-2026!",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="bad@example.test").exists())

    def test_admin_cannot_remove_own_authority(self):
        r = self.client.post(
            "/api/ui/users/" + str(self.admin.pk) + "/edit/",
            {
                "email": self.admin.email,
                "username": self.admin.username,
                "role": "guard",
                "is_active": "on",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, "society_admin")

    def test_platform_cannot_read_tenant(self):
        platform = User.objects.create_user(
            username="platform",
            email="platform@example.test",
            password="strong",
            role="platform_admin",
        )
        self.client.force_login(platform)
        self.assertEqual(self.client.get("/api/ui/app/properties/").status_code, 403)

    def test_platform_onboards_admin(self):
        platform = User.objects.create_user(
            username="platform",
            email="platform@example.test",
            password="strong",
            role="platform_admin",
        )
        self.client.force_login(platform)
        r = self.client.post(
            "/api/ui/platform/",
            {
                "name": "New Community",
                "active": "on",
                "plan": "Starter",
                "property_limit": 100,
                "admin_email": "newadmin@example.test",
                "admin_name": "Admin",
                "admin_password": "Long-Strong-2026-Password!",
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(
            User.objects.get(email="newadmin@example.test").society.name,
            "New Community",
        )

    def test_plan_property_limit(self):
        self.s.property_limit = 1
        self.s.save()
        r = self.client.post(
            "/api/ui/app/properties/new/",
            {
                "number": "OVER-LIMIT",
                "kind": "house",
                "status": "vacant",
                "active": "on",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Property.objects.filter(number="OVER-LIMIT").exists())

    def test_api_plan_limit(self):
        self.s.property_limit = 1
        self.s.save()
        api = APIClient()
        api.force_authenticate(self.admin)
        self.assertEqual(
            api.post(
                "/api/v1/properties/", {"number": "OVER-LIMIT", "kind": "house"}
            ).status_code,
            400,
        )

    def test_user_permissions_form_renders(self):
        self.assertContains(
            self.client.get("/api/ui/app/users/new/"), "Additional permissions"
        )

    def test_visitor_form_creation(self):
        self.client.force_login(self.resident)
        r = self.client.post(
            "/api/ui/app/visitors/new/",
            {
                "name": "Guest",
                "phone": "123",
                "purpose": "Visit",
                "kind": "guest",
                "property": str(self.property.pk),
                "valid_from": (timezone.now() + timedelta(hours=1)).isoformat(),
                "expires": (timezone.now() + timedelta(hours=2)).isoformat(),
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Visitor.objects.get(name="Guest").host, self.resident)

    def test_booking_form_creation(self):
        self.client.force_login(self.resident)
        start, end = self.booking_times()
        r = self.client.post(
            "/api/ui/app/bookings/new/",
            {
                "facility": str(self.facility.pk),
                "starts": start.isoformat(),
                "ends": end.isoformat(),
                "guests": 2,
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Booking.objects.count(), 1)

    def test_invoice_form_additional_items(self):
        r = self.client.post(
            "/api/ui/app/invoices/new/",
            {
                "property": str(self.property.pk),
                "period": "2026-11",
                "due_date": "2026-11-15",
                "description": "Main",
                "quantity": 2,
                "unit_price": "10",
                "tax": 0,
                "discount": 0,
                "penalty": 0,
                "lines-TOTAL_FORMS": 1,
                "lines-INITIAL_FORMS": 0,
                "lines-MIN_NUM_FORMS": 0,
                "lines-MAX_NUM_FORMS": 20,
                "lines-0-description": "Water",
                "lines-0-quantity": 1,
                "lines-0-unit_price": "5.25",
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Invoice.objects.get(period="2026-11").total, Decimal("25.25"))

    def test_invoice_cancel_requires_payment_reversal(self):
        record_payment(self.admin, self.invoice, 10, "cash")
        self.client.post(
            "/api/ui/app/invoices/" + str(self.invoice.pk) + "/action/",
            {"action": "cancel", "reason": "Test"},
        )
        self.invoice.refresh_from_db()
        self.assertNotEqual(self.invoice.status, "cancelled")

    def test_cancelled_visitor_cannot_enter(self):
        v = self.visitor(status="cancelled")
        with self.assertRaises(ValidationError):
            gate_action(self.guard, v, "entry")

    def test_guard_manual_pass(self):
        self.client.force_login(self.guard)
        self.assertEqual(self.client.get("/api/ui/app/visitors/new/").status_code, 200)

    def test_cancelled_booking_frees_slot(self):
        start, end = self.booking_times()
        b = book_facility(self.resident, self.facility, start, end)
        b.status = "cancelled"
        b.save()
        self.assertIsNotNone(book_facility(self.resident, self.facility, start, end))

    def test_invalid_lease_dates(self):
        from apps.residents.models import Lease

        with self.assertRaises(ValidationError):
            Lease.objects.create(
                society=self.s,
                resident=self.person,
                landlord=self.person,
                property=self.property,
                start=timezone.localdate(),
                end=timezone.localdate(),
                rent=10,
            )

    def test_api_resident_sla_default(self):
        api = APIClient()
        api.force_authenticate(self.resident)
        r = api.post(
            "/api/v1/complaints/",
            {
                "property": str(self.property.pk),
                "title": "Water",
                "description": "Please check",
                "category": "water",
                "priority": "medium",
            },
        )
        self.assertEqual(r.status_code, 201)

    def test_email_verification_signature(self):
        from django.core import signing

        token = signing.dumps(
            {"user": self.admin.pk, "email": self.admin.email}, salt="habitat-verify"
        )
        self.client.get("/api/ui/verify-email/", {"token": token})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.email_verified)

    def test_email_verification_wrong_user(self):
        from django.core import signing

        token = signing.dumps(
            {"user": self.resident.pk, "email": self.resident.email},
            salt="habitat-verify",
        )
        self.client.get("/api/ui/verify-email/", {"token": token})
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.email_verified)

    def test_password_reset_flow(self):
        with override_settings(
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
        ):
            from django.core import mail

            self.client.logout()
            self.client.post("/api/ui/password-reset/", {"email": self.admin.email})
            self.assertEqual(len(mail.outbox), 1)

    def test_token_auth_and_revoke(self):
        api = APIClient()
        r = api.post(
            "/api/v1/auth/token/",
            {"email": self.resident.email, "password": "Very-Strong-Password-2026!"},
        )
        self.assertEqual(r.status_code, 200)
        token = r.data["token"]
        api.credentials(HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(api.get("/api/v1/profile/").status_code, 200)
        self.assertEqual(api.post("/api/v1/auth/logout/").status_code, 200)
        self.assertEqual(api.get("/api/v1/profile/").status_code, 403)

    def test_api_token_throttled(self):
        api = APIClient()
        for _ in range(5):
            api.post(
                "/api/v1/auth/token/", {"email": "bad@example.test", "password": "bad"}
            )
        self.assertEqual(
            api.post(
                "/api/v1/auth/token/", {"email": "bad@example.test", "password": "bad"}
            ).status_code,
            429,
        )

    def test_scheduled_notice_hidden(self):
        from apps.community.models import Notice

        Notice.objects.create(
            society=self.s,
            title="NOT-YET-PUBLISHED",
            body="Hidden",
            publish_at=timezone.now() + timedelta(days=1),
        )
        self.client.force_login(self.resident)
        self.assertNotContains(
            self.client.get("/api/ui/app/notices/"), "NOT-YET-PUBLISHED"
        )

    def test_wrong_role_notice_hidden(self):
        from apps.community.models import Notice

        Notice.objects.create(
            society=self.s,
            title="STAFF-ONLY-NOTICE",
            body="Hidden",
            target_role="guard",
            publish_at=timezone.now() - timedelta(days=1),
        )
        self.client.force_login(self.resident)
        self.assertNotContains(
            self.client.get("/api/ui/app/notices/"), "STAFF-ONLY-NOTICE"
        )

    def test_every_authorized_admin_list_opens(self):
        from apps.core.registry import REGISTRY

        for module in REGISTRY:
            with self.subTest(module=module):
                self.assertEqual(
                    self.client.get("/api/ui/app/" + module + "/").status_code, 200
                )


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import close_old_connections, connection
from django.test import TransactionTestCase


class MySQLConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.s = Society.objects.create(name="Concurrency Test")
        self.user = User.objects.create_user(
            username="concurrency",
            email="concurrency@example.test",
            password="strong",
            society=self.s,
            role="society_admin",
        )
        self.property = Property.objects.create(society=self.s, number="A-001")
        self.invoice = issue_invoice(
            self.user,
            self.property,
            "2026-10",
            timezone.localdate(),
            [("Dues", 1, 200)],
        )
        self.facility = Facility.objects.create(
            society=self.s,
            name="Hall",
            capacity=10,
            price=0,
            opens=time(0),
            closes=time(23, 59),
        )

    @skipUnless(connection.vendor == "mysql", "Requires MySQL InnoDB row locks")
    def test_concurrent_allocations_do_not_overpay(self):
        barrier = Barrier(2)

        def allocate():
            close_old_connections()
            try:
                user = User.objects.get(pk=self.user.pk)
                invoice = Invoice.objects.get(pk=self.invoice.pk)
                barrier.wait(timeout=5)
                try:
                    record_payment(user, invoice, 150, "cash")
                    return "saved"
                except ValidationError:
                    return "rejected"
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: allocate(), range(2)))
        self.assertCountEqual(results, ["saved", "rejected"])
        self.assertEqual(self.invoice.paid, Decimal("150"))

    @skipUnless(connection.vendor == "mysql", "Requires MySQL InnoDB row locks")
    def test_concurrent_bookings_reserve_only_once(self):
        barrier = Barrier(2)
        start = timezone.localtime(timezone.now() + timedelta(days=2)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        end = start + timedelta(hours=1)

        def reserve():
            close_old_connections()
            try:
                user = User.objects.get(pk=self.user.pk)
                facility = Facility.objects.get(pk=self.facility.pk)
                barrier.wait(timeout=5)
                try:
                    book_facility(user, facility, start, end)
                    return "saved"
                except ValidationError:
                    return "rejected"
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: reserve(), range(2)))
        self.assertCountEqual(results, ["saved", "rejected"])
        self.assertEqual(Booking.objects.count(), 1)
