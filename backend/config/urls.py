from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.views import SpectacularAPIView
from apps.accounts import views as accounts, web as identity
from apps.api import views as api, mobile
from apps.billing import views as billing
from apps.complaints import views as complaints
from apps.core import views, http

router = DefaultRouter()
for module in api.SAFE_FIELDS:
    router.register(module, api.make_view(module), basename=module)
router.register("owners", api.OwnersViewSet, basename="owners")
router.register("tenants", api.TenantsViewSet, basename="tenants")
ui_patterns = [
    path("", views.dashboard, name="dashboard"),
    path("api-docs/", http.api_docs),
    path("session/", http.session),
    path("login/", identity.Login.as_view(), name="login"),
    path("logout/", accounts.signout, name="logout"),
    path("profile/", accounts.profile),
    path("verify-email/", accounts.verification_confirm),
    path("verify-email/send/", accounts.verification_send),
    path("password-reset/", identity.PasswordReset.as_view(), name="password_reset"),
    path("password-reset/done/", identity.reset_done, name="password_reset_done"),
    path(
        "reset/<uidb64>/<token>/",
        identity.PasswordResetConfirm.as_view(),
        name="password_reset_confirm",
    ),
    path("reset/done/", identity.reset_complete, name="password_reset_complete"),
    path("password-change/", identity.PasswordChange.as_view(), name="password_change"),
    path("password-change/done/", identity.reset_complete, name="password_change_done"),
    path("billing/bulk/", billing.bulk),
    path("billing/reminders/", billing.reminders),
    path("complaints/<uuid:pk>/comment/", complaints.comment),
    path("app/<str:module>/", views.listing),
    path("app/<str:module>/new/", views.create),
    path("app/<str:module>/export/", views.export),
    path("app/<str:module>/<uuid:pk>/", views.detail),
    path("app/<str:module>/<uuid:pk>/edit/", views.edit),
    path("app/<str:module>/<uuid:pk>/action/", views.action),
    path("users/<int:pk>/", views.detail, {"module": "users"}),
    path("users/<int:pk>/edit/", views.edit, {"module": "users"}),
    path("gate/", views.gate),
    path("qr/<uuid:pk>/", views.qr),
    path("download/<uuid:pk>/", views.download),
    path("media/<str:module>/<uuid:pk>/<str:field>/", views.media),
    path("brand/logo/", views.logo),
    path("control/", views.control),
    path("search/", views.search),
    path("reports/", views.reports),
    path("reports/operations/", views.operations),
    path("facilities/<uuid:pk>/availability/", views.facility_availability),
    path("print/<str:module>/<uuid:pk>/", views.print_record),
    path("pdf/<str:module>/<uuid:pk>/", views.pdf_record),
    path("platform/", views.platform),
    path("platform/<uuid:pk>/toggle/", views.platform_toggle),
    path("platform/<uuid:pk>/edit/", views.platform_edit),
]
urlpatterns = [
    path("api/health/", http.health),
    path("api/ui/", include(ui_patterns)),
    path("api/v1/auth/token/", api.token_login),
    path("api/v1/auth/logout/", api.token_logout),
    path("api/v1/profile/", api.profile),
    path(
        "api/v1/schema/",
        SpectacularAPIView.as_view(permission_classes=[IsAuthenticated]),
        name="api-schema",
    ),
    path("api/v1/societies/", mobile.society),
    path("api/v1/billing/", mobile.billing),
    path("api/v1/passes/lookup/", mobile.pass_lookup),
    path("api/v1/passes/<uuid:pk>/", mobile.pass_detail),
    path("api/v1/passes/<uuid:pk>/qr/", mobile.pass_qr),
    path("api/v1/documents/<uuid:pk>/download/", mobile.document_download),
    path("api/v1/media/<str:module>/<uuid:pk>/<str:field>/", mobile.record_media),
    path("api/v1/facilities/<uuid:pk>/availability/", mobile.availability),
    path("api/v1/", include(router.urls)),
]
handler400 = http.bad_request
handler403 = http.forbidden
handler404 = http.not_found
handler500 = http.server_error

# Hosts without Node.js (PythonAnywhere): Django serves the exported frontend
# for every non-API path. See apps/core/static_site.py.
from django.conf import settings as _settings

if getattr(_settings, "SPA_ROOT", None):
    from django.urls import re_path

    from apps.core import static_site

    urlpatterns.append(re_path(r"^(?!api/)(?P<path>.*)$", static_site.spa))
