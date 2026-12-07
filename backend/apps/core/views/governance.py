from apps.core.ui import respond
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from apps.core.forms import (
    SettingsForm,
)
from apps.core.models import Audit
from apps.core.services import (
    audit,
    require,
)


@login_required
@transaction.atomic
def control(request):
    require(request.user, "users", "edit")
    initial = {
        "name": request.society.name,
        "contact": request.society.contact,
        "brand_color": request.society.brand_color,
        **request.society.config,
    }
    form = SettingsForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        society = request.society
        if form.cleaned_data.get("logo"):
            from apps.core.limits import check_capacity

            try:
                check_capacity(
                    request.society, "branding", form.cleaned_data["logo"].size
                )
            except ValidationError as exc:
                form.add_error("logo", exc)
                return respond(request, "control", {"form": form, "society": society})
            from apps.core.uploads import validate_image

            validate_image(form.cleaned_data["logo"])
            society.logo = form.cleaned_data["logo"]
        for k in ["name", "contact", "brand_color"]:
            setattr(society, k, form.cleaned_data[k])
        society.config = {
            k: v
            for k, v in form.cleaned_data.items()
            if k.startswith("approval_") or k == "complaint_sla_hours"
        }
        society.save()
        audit(request.user, "society.settings", society)
        messages.success(request, "Society settings updated.")
        return redirect("/control/")
    return respond(request, "control", {"form": form, "society": request.society})


@login_required
def platform(request):
    if request.user.role != "platform_admin":
        raise PermissionDenied()
    from apps.accounts.models import User
    from apps.core.platform_forms import ProvisionForm
    from apps.societies.models import Society

    form = ProvisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            society = form.save()
            user = User.objects.create_user(
                username=form.cleaned_data["admin_email"],
                email=form.cleaned_data["admin_email"],
                password=form.cleaned_data["admin_password"],
                first_name=form.cleaned_data["admin_name"],
                role="society_admin",
                society=society,
            )
            Audit.objects.create(
                society=society,
                action="platform.society_provisioned",
                detail={"platform_actor": str(request.user.pk), "admin": str(user.pk)},
            )
        return redirect("/platform/")
    return respond(
        request, "platform", {"societies": Society.objects.all(), "form": form}
    )


@login_required
@require_POST
def platform_toggle(request, pk):
    if request.user.role != "platform_admin":
        raise PermissionDenied()
    from apps.societies.models import Society

    society = get_object_or_404(Society, pk=pk)
    society.active = not society.active
    society.save()
    Audit.objects.create(
        society=society,
        action="platform.suspension_changed",
        detail={"active": society.active, "platform_actor": str(request.user.pk)},
    )
    return redirect("/platform/")


@login_required
def platform_edit(request, pk):
    if request.user.role != "platform_admin":
        raise PermissionDenied()
    from apps.societies.models import Society
    from apps.core.platform_forms import PlanForm

    society = get_object_or_404(Society, pk=pk)
    form = PlanForm(request.POST or None, instance=society)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            updated = form.save()
            Audit.objects.create(
                society=updated,
                action="platform.plan_updated",
                detail={
                    "platform_actor": str(request.user.pk),
                    "fields": form.changed_data,
                },
            )
        return redirect("/platform/")
    return respond(
        request,
        "form",
        {"title": "Plan and limits · " + society.name, "form": form},
    )
