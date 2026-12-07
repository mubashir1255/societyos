from urllib.parse import urlsplit
from django.conf import settings
from django.contrib.auth import views as auth
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import JsonResponse, HttpResponseRedirect
from rest_framework.authtoken.models import Token
from apps.core.ui import respond
from .views import Login as BaseLogin


class LoginForm(AuthenticationForm):
    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.role != "platform_admin" and (
            not user.society or not user.society.active
        ):
            raise ValidationError("This account is unavailable.")


class JSONForm:
    page = "form"
    title = "Account"

    def render_to_response(self, context, **kwargs):
        context["title"] = self.title
        return respond(self.request, self.page, context, **kwargs)


class Login(JSONForm, BaseLogin):
    page = "registration/login"
    title = "Welcome back"
    authentication_form = LoginForm


class PasswordReset(JSONForm, auth.PasswordResetView):
    page = "registration/reset"
    title = "Reset your password"
    success_url = "/password-reset/done/"

    def post(self, request, *args, **kwargs):
        import hashlib

        key = (
            "reset:"
            + hashlib.sha256(request.META.get("REMOTE_ADDR", "").encode()).hexdigest()
        )
        cache.add(key, 0, 900)
        if cache.incr(key) > 5:
            return JsonResponse(
                {"detail": "Too many reset requests. Try again in 15 minutes."},
                status=429,
            )
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        form.save(
            use_https=settings.PUBLIC_ORIGIN.startswith("https://"),
            domain_override=urlsplit(settings.PUBLIC_ORIGIN).netloc,
            email_template_name="registration/reset_email.txt",
            subject_template_name="registration/reset_subject.txt",
            from_email=settings.DEFAULT_FROM_EMAIL,
            extra_email_context={"public_origin": settings.PUBLIC_ORIGIN},
            request=self.request,
        )
        return HttpResponseRedirect(self.success_url)


class PasswordResetConfirm(JSONForm, auth.PasswordResetConfirmView):
    page = "registration/reset"
    title = "Choose a new password"
    success_url = "/reset/done/"

    def form_valid(self, form):
        response = super().form_valid(form)
        Token.objects.filter(user=self.user).delete()
        return response


class PasswordChange(JSONForm, auth.PasswordChangeView):
    title = "Change your password"
    success_url = "/password-change/done/"

    def form_valid(self, form):
        response = super().form_valid(form)
        Token.objects.filter(user=self.request.user).delete()
        return response


def reset_done(request):
    return respond(
        request,
        "registration/reset_done",
        {
            "title": "Check your email",
            "message": "If the address matches an active account, a reset link has been sent.",
        },
    )


def reset_complete(request):
    return respond(
        request,
        "registration/reset_complete",
        {"title": "Password updated", "message": "Your new password is ready to use."},
    )
