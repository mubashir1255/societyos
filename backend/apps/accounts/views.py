from apps.core.ui import respond
import hashlib
from datetime import timedelta

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.services import audit

from .models import LoginAttempt


class Login(LoginView):
    template_name = "registration/login"

    def dispatch(self, request, *args, **kwargs):
        identity = request.POST.get("username", "").strip().lower()
        ip = request.META.get("REMOTE_ADDR", "")
        self.keys = [
            hashlib.sha256(value.encode()).hexdigest()
            for value in ["account:" + identity, "ip:" + ip]
        ]
        if (
            request.method == "POST"
            and LoginAttempt.objects.filter(
                key__in=self.keys, failures__gte=5, expires__gt=timezone.now()
            ).exists()
        ):
            return respond(
                request, "registration/login", {"throttled": True}, status=429
            )
        return super().dispatch(request, *args, **kwargs)

    @transaction.atomic
    def form_invalid(self, form):
        for key in self.keys:
            attempt, _ = LoginAttempt.objects.select_for_update().get_or_create(
                key=key, defaults={"expires": timezone.now() + timedelta(minutes=15)}
            )
            if attempt.expires < timezone.now():
                attempt.failures = 0
                attempt.expires = timezone.now() + timedelta(minutes=15)
            attempt.failures += 1
            attempt.save()
        return super().form_invalid(form)

    def form_valid(self, form):
        LoginAttempt.objects.filter(key=self.keys[0]).delete()
        response = super().form_valid(form)
        if self.request.user.society:
            audit(self.request.user, "auth.login", self.request.user)
        return response


@login_required
@require_POST
def signout(request):
    if request.user.society:
        audit(request.user, "auth.logout", request.user)
    logout(request)
    return redirect("/login/")


@login_required
def profile(request):
    from django import forms

    from apps.accounts.models import User

    Form = forms.modelform_factory(User, fields=["first_name", "last_name", "phone"])
    form = Form(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("/profile/")
    return respond(
        request,
        "form",
        {"form": form, "title": "Your profile", "subtitle": request.user.email},
    )


@login_required
@require_POST
def verification_send(request):
    from django.conf import settings
    from django.core import signing
    from django.core.mail import send_mail

    from django.core.cache import cache
    from django.http import JsonResponse

    if not cache.add(f"verify-email:{request.user.pk}", True, 60):
        return JsonResponse(
            {"detail": "Wait one minute before requesting another verification email."},
            status=429,
        )
    token = signing.dumps(
        {"user": request.user.pk, "email": request.user.email}, salt="habitat-verify"
    )
    url = settings.PUBLIC_ORIGIN + "/verify-email/?token=" + token
    send_mail(
        "Verify your SocietyOS email",
        "Confirm your email: " + url,
        settings.DEFAULT_FROM_EMAIL,
        [request.user.email],
    )
    return redirect("/profile/")


@login_required
def verification_confirm(request):
    from django.contrib import messages
    from django.core import signing

    try:
        data = signing.loads(
            request.GET.get("token", ""), salt="habitat-verify", max_age=86400
        )
        if data["user"] != request.user.pk or data["email"] != request.user.email:
            raise signing.BadSignature()
        request.user.email_verified = True
        request.user.save(update_fields=["email_verified"])
        messages.success(request, "Email verified.")
    except signing.BadSignature:
        messages.error(request, "Verification link is invalid or expired.")
    return redirect("/profile/")
