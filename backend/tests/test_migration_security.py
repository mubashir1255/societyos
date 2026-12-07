"""Regression tests for the Next.js boundary and security changes."""

import io
import json
import tempfile
from datetime import timedelta
from unittest.mock import patch
from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.contrib.auth.tokens import default_token_generator
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from PIL import Image
from apps.accounts.models import User
from apps.core.uploads import validate_image, validate_document
from apps.core.limits import check_capacity
from apps.properties.models import Property
from apps.societies.models import Society
from apps.visitors.models import Visitor


class MigrationSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.s = Society.objects.create(name="Boundary Society")
        self.other = Society.objects.create(name="Hidden Society")
        self.password = "Secure-Testing-Password-2026!"
        self.user = User.objects.create_user(
            username="admin",
            email="admin@example.test",
            password=self.password,
            role="society_admin",
            society=self.s,
        )
        self.foreign = Property.objects.create(
            society=self.other, number="FOREIGN-PRIVATE"
        )
        self.client.force_login(self.user)

    def test_json_ui_never_exposes_password_hash(self):
        response = self.client.get(f"/api/ui/users/{self.user.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertNotIn(self.user.password, response.content.decode())
        self.assertNotIn("is_superuser", response.content.decode())
        self.assertIn("no-store", response["Cache-Control"])

    def test_legacy_html_endpoints_are_gone(self):
        self.assertEqual(self.client.get("/app/properties/").status_code, 404)
        self.assertEqual(
            self.client.get("/api/ui/app/properties/").json()["page"], "list"
        )

    def test_form_options_do_not_leak_other_society(self):
        data = self.client.get(
            "/api/ui/app/residents/new/?choices_field=property&choices_q=FOREIGN"
        ).json()
        options = next(
            f["choices"]
            for f in data["data"]["form"]["fields"]
            if f["name"] == "property"
        )
        self.assertNotIn(str(self.foreign.pk), json.dumps(options))

    def test_unknown_form_selection_does_not_crash(self):
        response = self.client.post(
            "/api/ui/app/residents/new/", {"property": "invalid-uuid", "name": "x"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(f["errors"] for f in response.json()["data"]["form"]["fields"])
        )

    def test_cross_society_record_is_not_found(self):
        self.assertEqual(
            self.client.get(f"/api/ui/app/properties/{self.foreign.pk}/").status_code,
            404,
        )

    def test_csrf_missing_rejected_and_valid_token_accepted(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post("/api/ui/logout/").status_code, 403)
        data = client.get("/api/ui/session/").json()
        response = client.post(
            "/api/ui/logout/", HTTP_X_CSRFTOKEN=data["session"]["csrf"]
        )
        self.assertEqual(response.status_code, 302)

    def test_cross_origin_csrf_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        token = client.get("/api/ui/session/").json()["session"]["csrf"]
        self.assertEqual(
            client.post(
                "/api/ui/logout/",
                HTTP_X_CSRFTOKEN=token,
                HTTP_ORIGIN="https://attacker.example",
            ).status_code,
            403,
        )

    @override_settings(REQUIRE_PROXY=True, PROXY_SECRET="a" * 48)
    def test_backend_proxy_boundary(self):
        self.assertEqual(self.client.get("/api/ui/session/").status_code, 403)
        self.assertEqual(
            self.client.get(
                "/api/ui/session/", HTTP_X_SOCIETYOS_PROXY_KEY="b" * 48
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/ui/session/", HTTP_X_SOCIETYOS_PROXY_KEY="a" * 48
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_body_limit_is_enforced(self):
        self.assertEqual(
            self.client.post(
                "/api/ui/profile/", {}, CONTENT_LENGTH=str(9 * 1024 * 1024)
            ).status_code,
            413,
        )

    def test_spoofed_forwarded_tls_header_is_ignored(self):
        with override_settings(
            SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")
        ):
            response = self.client.get(
                "/api/ui/session/", HTTP_X_FORWARDED_PROTO="https"
            )
            self.assertFalse(response.wsgi_request.is_secure())

    def test_token_expiry_and_rotation(self):
        old = Token.objects.create(user=self.user)
        Token.objects.filter(pk=old.pk).update(
            created=timezone.now() - timedelta(hours=25)
        )
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION="Token " + old.key)
        self.assertIn(api.get("/api/v1/profile/").status_code, (401, 403))
        self.assertFalse(Token.objects.filter(pk=old.pk).exists())
        api.credentials()
        first = api.post(
            "/api/v1/auth/token/",
            {"email": self.user.email, "password": self.password},
            format="json",
        ).json()["token"]
        second = api.post(
            "/api/v1/auth/token/",
            {"email": self.user.email, "password": self.password},
            format="json",
        ).json()["token"]
        self.assertNotEqual(first, second)
        self.assertFalse(Token.objects.filter(key=first).exists())

    def test_malformed_mobile_login_is_validation_error(self):
        api = APIClient()
        for data in ({"email": None, "password": []}, {"email": {}, "password": 1}):
            self.assertEqual(
                api.post("/api/v1/auth/token/", data, format="json").status_code, 400
            )

    def test_mobile_property_number_can_be_created(self):
        api = APIClient()
        api.force_authenticate(self.user)
        response = api.post(
            "/api/v1/properties/",
            {"number": "API-100", "kind": "house", "size": "100 sq yd"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["number"], "API-100")

    def test_invalid_workflow_shape_is_400(self):
        prop = Property.objects.create(society=self.s, number="A-001")
        api = APIClient()
        api.force_authenticate(self.user)
        for payload in (
            {"action": []},
            {"action": "cancel", "reason": None},
            {"action": "comment", "internal": "yes"},
        ):
            response = api.post(
                f"/api/v1/properties/{prop.pk}/workflow/", payload, format="json"
            )
            self.assertEqual(response.status_code, 400)

    def test_invalid_and_disguised_images_rejected(self):
        for name, body in [
            ("x.svg", b"<svg/>"),
            ("x.jpg", b"<script>alert(1)</script>"),
            ("x.html", b"\x89PNG\r\n"),
        ]:
            with self.assertRaises(ValidationError):
                validate_image(SimpleUploadedFile(name, body))
        stream = io.BytesIO()
        Image.new("RGB", (2, 2)).save(stream, format="PNG")
        validate_image(SimpleUploadedFile("valid.png", stream.getvalue()))
        with self.assertRaises(ValidationError):
            validate_document(SimpleUploadedFile("fake.pdf", b"<html>not a pdf</html>"))

    def test_visitor_upload_does_not_bypass_storage_quota(self):
        self.s.storage_limit_mb = 0
        self.s.save()
        with (
            tempfile.TemporaryDirectory() as folder,
            override_settings(MEDIA_ROOT=folder),
        ):
            with transaction.atomic(), self.assertRaises(ValidationError):
                check_capacity(self.s, "visitors", upload_size=1)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        PUBLIC_ORIGIN="https://app.example.test",
    )
    def test_reset_email_uses_public_frontend_origin(self):
        self.client.logout()
        response = self.client.post(
            "/api/ui/password-reset/", {"email": self.user.email}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://app.example.test/reset/", mail.outbox[0].body)
        self.assertNotIn("/api/ui/reset/", mail.outbox[0].body)

    def test_password_reset_revokes_mobile_token(self):
        token = Token.objects.create(user=self.user)
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        reset = default_token_generator.make_token(self.user)
        self.client.logout()
        initial = self.client.get(f"/api/ui/reset/{uid}/{reset}/")
        self.assertEqual(initial.status_code, 302)
        target = initial["Location"]
        response = self.client.post(
            target,
            {
                "new_password1": "A-New-Secure-Password-2026!",
                "new_password2": "A-New-Secure-Password-2026!",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("A-New-Secure-Password-2026!"))

    @override_settings(PUBLIC_ORIGIN="https://community.example.test")
    def test_qr_encodes_public_origin(self):
        prop = Property.objects.create(society=self.s, number="A-002")
        visitor = Visitor.objects.create(
            society=self.s,
            property=prop,
            host=self.user,
            name="Guest",
            phone="123",
            purpose="Visit",
            valid_from=timezone.now(),
            expires=timezone.now() + timedelta(hours=1),
        )
        with patch("qrcode.make") as make:
            response = self.client.get(f"/api/ui/qr/{visitor.pk}/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                make.call_args.args[0],
                "https://community.example.test/gate/?token=" + visitor.token,
            )

    def test_money_inputs_accept_decimal_amounts(self):
        response = self.client.get("/api/ui/app/payments/new/").json()
        amount = next(
            f for f in response["data"]["form"]["fields"] if f["name"] == "amount"
        )
        self.assertEqual(amount["step"], "0.01")
        self.assertEqual(float(amount["min"]), 0.01)
