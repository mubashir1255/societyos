from datetime import time, timedelta
from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.societies.models import Society
from apps.properties.models import Property, Structure
from apps.residents.models import Resident
from apps.facilities.models import Facility, Blackout
from apps.community.models import Notice
from apps.core.services import (
    book_facility,
    booking_decision,
    issue_invoice,
    record_payment,
    decide_approval,
)


class CompletionTests(TestCase):
    def setUp(self):
        self.s = Society.objects.create(name="Completion")
        self.foreign = Society.objects.create(name="Foreign")
        self.admin = self.user("admin", "society_admin")
        self.manager = self.user("manager", "manager")
        self.accounts = self.user("accounts", "accounts_manager")
        self.resident = self.user("resident", "resident")
        self.property = Property.objects.create(society=self.s, number="A1")
        self.person = Resident.objects.create(
            society=self.s,
            user=self.resident,
            property=self.property,
            name="Resident",
            phone="0300",
            move_in=timezone.localdate(),
        )
        self.facility = Facility.objects.create(
            society=self.s, name="Hall", opens=time(0), closes=time(23, 59)
        )
        self.start = timezone.localtime(timezone.now() + timedelta(days=3)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        self.end = self.start + timedelta(hours=1)
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def user(self, name, role):
        return User.objects.create_user(
            username=name,
            email=name + "@completion.test",
            password="LongPassword2026!",
            role=role,
            society=self.s,
        )

    def invoice(self):
        return issue_invoice(
            self.admin,
            self.property,
            "2026-10",
            timezone.localdate(),
            [("Fee", 1, Decimal("200"))],
        )

    def test_blackout_prevents_booking(self):
        Blackout.objects.create(
            society=self.s,
            facility=self.facility,
            starts=self.start,
            ends=self.end,
            reason="Maintenance",
        )
        with self.assertRaises(ValidationError):
            book_facility(self.resident, self.facility, self.start, self.end)

    def test_duration_enforced(self):
        self.facility.max_duration_minutes = 30
        self.facility.save()
        with self.assertRaises(ValidationError):
            book_facility(self.resident, self.facility, self.start, self.end)

    def test_fee_invoice_once_and_cancellation(self):
        self.facility.price = Decimal("500")
        self.facility.save()
        b = book_facility(self.resident, self.facility, self.start, self.end)
        b = booking_decision(self.admin, b, "approved")
        self.assertEqual(b.invoice.total, Decimal("500"))
        with self.assertRaises(ValidationError):
            booking_decision(self.admin, b, "approved")
        b = booking_decision(self.resident, b, "cancelled", "Plans changed")
        self.assertEqual(b.invoice.status, "cancelled")

    def test_paid_cancellation_requires_reversal(self):
        self.facility.price = Decimal("500")
        self.facility.save()
        b = booking_decision(
            self.admin,
            book_facility(self.resident, self.facility, self.start, self.end),
            "approved",
        )
        record_payment(self.admin, b.invoice, 500, "cash")
        with self.assertRaises(ValidationError):
            booking_decision(self.resident, b, "cancelled", "Changed")

    def test_cancellation_window(self):
        self.facility.cancellation_hours = 100
        self.facility.save()
        b = book_facility(self.resident, self.facility, self.start, self.end)
        with self.assertRaises(ValidationError):
            booking_decision(self.resident, b, "cancelled", "Changed")

    def test_manager_then_admin_executes_once(self):
        self.s.config = {"approval_payment": True, "approval_chain": "manager_admin"}
        self.s.save()
        self.accounts.society = self.s
        approval = record_payment(self.accounts, self.invoice(), 100, "cash")
        with self.assertRaises(PermissionDenied):
            decide_approval(self.admin, approval, "approved")
        approval = decide_approval(self.manager, approval, "approved")
        self.assertEqual(approval.status, "pending")
        self.assertEqual(approval.current_stage, 1)
        approval = decide_approval(self.admin, approval, "approved")
        self.assertEqual(approval.status, "approved")
        self.assertEqual(len(approval.history), 2)
        with self.assertRaises(ValidationError):
            decide_approval(self.admin, approval, "approved")

    def test_duplicate_reference_rejected_across_invoices(self):
        record_payment(self.admin, self.invoice(), 100, "bank_transfer", "TX-1")
        with self.assertRaises(ValidationError):
            record_payment(self.admin, self.invoice(), 100, "bank_transfer", "TX-1")

    def test_targeted_notice_descendant_and_user(self):
        phase = Structure.objects.create(society=self.s, name="Phase A", kind="phase")
        block = Structure.objects.create(
            society=self.s, name="Block A", kind="block", parent=phase
        )
        self.property.structure = block
        self.property.save()
        Notice.objects.create(
            society=self.s,
            title="YOUR-PHASE",
            body="Hello",
            target_structure=phase,
            publish_at=timezone.now(),
        )
        Notice.objects.create(
            society=self.s,
            title="OTHER-PERSON",
            body="Private",
            target_user=self.admin,
            publish_at=timezone.now(),
        )
        self.client.force_login(self.resident)
        r = self.client.get("/api/ui/app/notices/")
        self.assertContains(r, "YOUR-PHASE")
        self.assertNotContains(r, "OTHER-PERSON")

    def test_invoice_api_items(self):
        r = self.api.post(
            "/api/v1/invoices/",
            {
                "property": str(self.property.pk),
                "period": "2026-10",
                "due_date": str(timezone.localdate()),
                "items": [{"description": "A", "quantity": 2, "unit_price": "10.50"}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(str(r.data["total"])), Decimal("21"))

    def test_foreign_invoice_api_denied(self):
        prop = Property.objects.create(society=self.foreign, number="SECRET")
        r = self.api.post(
            "/api/v1/invoices/",
            {
                "property": str(prop.pk),
                "period": "2026-10",
                "due_date": str(timezone.localdate()),
                "items": [{"description": "A", "quantity": 1, "unit_price": "10"}],
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_mobile_society_scoped(self):
        r = self.api.get("/api/v1/societies/")
        self.assertEqual(r.data["id"], str(self.s.pk))

    def test_resident_cannot_lookup_other_pass(self):
        self.api.force_authenticate(self.resident)
        self.assertEqual(
            self.api.post("/api/v1/passes/lookup/", {"token": "other"}).status_code, 403
        )

    def test_api_document_validation_and_storage_limit(self):
        self.s.storage_limit_mb = 0
        self.s.save()
        r = self.api.post(
            "/api/v1/documents/",
            {"title": "Doc", "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 example")},
            format="multipart",
        )
        self.assertEqual(r.status_code, 400)

    def test_visitor_plan_limit(self):
        self.s.monthly_visitor_limit = 0
        self.s.save()
        r = self.api.post(
            "/api/v1/visitors/",
            {
                "name": "Guest",
                "phone": "1",
                "property": str(self.property.pk),
                "purpose": "Visit",
                "kind": "guest",
                "valid_from": self.start.isoformat(),
                "expires": self.end.isoformat(),
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_platform_limit_edit_authority(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(
                "/api/ui/platform/" + str(self.s.pk) + "/edit/"
            ).status_code,
            403,
        )

    def test_availability_no_resident_identity(self):
        book_facility(self.resident, self.facility, self.start, self.end)
        self.api.force_authenticate(self.resident)
        r = self.api.get(
            "/api/v1/facilities/" + str(self.facility.pk) + "/availability/"
        )
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("resident", r.data["unavailable"][0])

    def test_money_nonfinite_rejected(self):
        for value in ["NaN", "Infinity", "0.001", "nonsense"]:
            with self.assertRaises(ValidationError):
                record_payment(self.admin, self.invoice(), value, "cash")

    def test_blackout_cannot_overlap_reservation(self):
        book_facility(self.resident, self.facility, self.start, self.end)
        with self.assertRaises(ValidationError):
            Blackout.objects.create(
                society=self.s,
                facility=self.facility,
                starts=self.start,
                ends=self.end,
                reason="Blocked",
            )

    def test_booking_chain_cannot_be_bypassed(self):
        self.s.config = {"approval_chain": "manager_admin"}
        self.s.save()
        self.resident.society = self.s
        b = book_facility(self.resident, self.facility, self.start, self.end)
        with self.assertRaises(PermissionDenied):
            booking_decision(self.admin, b, "approved")
        from apps.core.models import Approval

        a = Approval.objects.get(operation="booking")
        a = decide_approval(self.manager, a, "approved")
        decide_approval(self.admin, a, "approved")
        b.refresh_from_db()
        self.assertEqual(b.status, "approved")

    @override_settings(
        EMAIL_NOTIFICATIONS=True,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_email_outbox_once(self):
        from django.core import mail
        from apps.core.services import notify
        from apps.community.jobs import dispatch_deliveries
        from apps.community.models import Delivery

        notify(self.resident, "Test notice", "Body")
        self.assertEqual(Delivery.objects.count(), 1)
        self.assertEqual(dispatch_deliveries(), 1)
        self.assertEqual(dispatch_deliveries(), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_notice_broadcast_idempotent(self):
        from apps.community.jobs import broadcast_notices
        from apps.community.models import Notification

        Notice.objects.create(
            society=self.s,
            title="BROADCAST",
            body="Hello",
            target_user=self.resident,
            publish_at=timezone.now(),
        )
        broadcast_notices(self.admin)
        count = Notification.objects.count()
        broadcast_notices(self.admin)
        self.assertEqual(Notification.objects.count(), count)
        self.assertTrue(Notification.objects.filter(recipient=self.resident).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.accounts).exists())

    def test_foreign_private_photo_hidden(self):
        p = Property.objects.create(society=self.foreign, number="X")
        Property.objects.filter(pk=p.pk).update(photo="tenants/foreign/example.png")
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(f"/api/ui/media/properties/{p.pk}/photo/").status_code, 404
        )

    def test_household_cannot_attach_other_resident(self):
        other = self.user("other", "resident")
        person = Resident.objects.create(
            society=self.s,
            user=other,
            property=self.property,
            name="Other",
            phone="1",
            move_in=timezone.localdate(),
        )
        self.api.force_authenticate(self.resident)
        r = self.api.post(
            "/api/v1/households/",
            {"resident": str(person.pk), "name": "Member", "relation": "Family"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_facility_charge_does_not_skip_monthly_dues(self):
        from apps.billing.models import Charge
        from apps.billing.jobs import generate_monthly

        self.facility.price = 100
        self.facility.save()
        booking_decision(
            self.admin,
            book_facility(self.resident, self.facility, self.start, self.end),
            "approved",
        )
        Charge.objects.create(society=self.s, name="Dues", amount=50, recurring=True)
        self.assertEqual(
            len(
                generate_monthly(
                    self.admin,
                    timezone.localdate().strftime("%Y-%m"),
                    timezone.localdate(),
                )
            ),
            1,
        )

    def test_operational_report_permissions(self):
        self.client.force_login(self.resident)
        self.assertEqual(
            self.client.get("/api/ui/reports/operations/?kind=security").status_code,
            403,
        )
        self.client.force_login(self.admin)
        for kind in ["security", "complaints", "facilities", "staff"]:
            self.assertEqual(
                self.client.get("/api/ui/reports/operations/?kind=" + kind).status_code,
                200,
            )

    def test_platform_updates_limits(self):
        platform = User.objects.create_user(
            username="platform", email="platform@completion.test", role="platform_admin"
        )
        self.client.force_login(platform)
        r = self.client.post(
            f"/api/ui/platform/{self.s.pk}/edit/",
            {
                "name": "Updated",
                "plan": "Starter",
                "property_limit": 10,
                "staff_limit": 2,
                "storage_limit_mb": 20,
                "monthly_visitor_limit": 30,
                "contact": "",
            },
        )
        self.assertEqual(r.status_code, 302)
        self.s.refresh_from_db()
        self.assertEqual(self.s.staff_limit, 2)

    @override_settings(MEDIA_ROOT="/tmp/societyos-completion-media")
    def test_mobile_private_download_uses_token(self):
        from apps.community.models import Document
        from rest_framework.authtoken.models import Token

        doc = Document.objects.create(
            society=self.s,
            owner=self.resident,
            title="Private",
            file=SimpleUploadedFile("private.pdf", b"%PDF-1.4 private"),
        )
        self.api.force_authenticate(user=None)
        token = Token.objects.create(user=self.resident)
        self.api.credentials(HTTP_AUTHORIZATION="Token " + token.key)
        response = self.api.get(f"/api/v1/documents/{doc.pk}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"private", b"".join(response.streaming_content))

    def test_mobile_cancel_visitor_clears_pending_approval(self):
        from apps.visitors.models import Visitor
        from apps.core.services import submit_approval

        visitor = Visitor.objects.create(
            society=self.s,
            property=self.property,
            host=self.resident,
            name="Guest",
            phone="1",
            purpose="Visit",
            valid_from=self.start,
            expires=self.end,
            status="pending",
        )
        approval = submit_approval(self.resident, "visitors", {"id": str(visitor.pk)})
        self.api.force_authenticate(self.resident)
        response = self.api.post(
            f"/api/v1/visitors/{visitor.pk}/workflow/",
            {"action": "cancel", "reason": "Changed plans"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        approval.refresh_from_db()
        self.assertEqual(approval.status, "cancelled")

    def test_mobile_internal_comment_denied(self):
        from apps.complaints.models import Complaint

        complaint = Complaint.objects.create(
            society=self.s,
            property=self.property,
            reporter=self.resident,
            title="Help",
            description="Check",
            category="water",
            expected_resolution=self.end,
        )
        self.api.force_authenticate(self.resident)
        response = self.api.post(
            f"/api/v1/complaints/{complaint.pk}/workflow/",
            {"action": "comment", "note": "Private", "internal": True},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self.api.post(
            f"/api/v1/complaints/{complaint.pk}/workflow/",
            {"action": "comment", "note": "Update", "internal": False},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_requester_can_view_only_own_approval(self):
        from apps.core.services import submit_approval

        own = submit_approval(self.resident, "visitors", {"id": "own"})
        other = submit_approval(self.accounts, "payment", {"invoice": "private"})
        self.client.force_login(self.resident)
        self.assertEqual(
            self.client.get(f"/api/ui/app/approvals/{own.pk}/").status_code, 200
        )
        self.assertEqual(
            self.client.get(f"/api/ui/app/approvals/{other.pk}/").status_code, 404
        )

    def test_suspended_token_profile_blocked(self):
        from rest_framework.authtoken.models import Token

        token = Token.objects.create(user=self.resident)
        self.api.force_authenticate(user=None)
        self.api.credentials(HTTP_AUTHORIZATION="Token " + token.key)
        self.s.active = False
        self.s.save()
        self.assertEqual(self.api.get("/api/v1/profile/").status_code, 403)
        self.assertEqual(self.api.post("/api/v1/auth/logout/").status_code, 200)

    def test_payment_gateway_disabled_without_adapter(self):
        from unittest.mock import patch
        from apps.integrations.providers import (
            payment_provider,
            IntegrationUnavailable,
            Checkout,
        )

        with patch.dict(
            "os.environ",
            {"PAYMENT_INTEGRATIONS_ENABLED": "0", "PAYMENT_GATEWAY": "stripe"},
        ):
            with self.assertRaises(IntegrationUnavailable):
                payment_provider().create_checkout(Checkout("TEST", Decimal("10")))

    def test_logo_over_storage_limit_returns_form_error(self):
        import io
        from PIL import Image

        image = io.BytesIO()
        Image.new("RGB", (10, 10), "white").save(image, format="PNG")
        self.s.storage_limit_mb = 0
        self.s.save()
        self.client.force_login(self.admin)
        response = self.client.post(
            "/api/ui/control/",
            {
                "name": self.s.name,
                "contact": "",
                "brand_color": "#087f73",
                "complaint_sla_hours": 48,
                "approval_chain": "admin",
                "logo": SimpleUploadedFile(
                    "logo.png", image.getvalue(), content_type="image/png"
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "storage plan limit reached")
