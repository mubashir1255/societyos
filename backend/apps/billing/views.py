from apps.core.ui import respond
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect

from apps.core.services import require
from apps.properties.models import Structure

from .jobs import dispatch_reminders, generate_monthly


class BulkForm(forms.Form):
    period = forms.RegexField(regex=r"^\d{4}-(0[1-9]|1[0-2])$", help_text="YYYY-MM")
    due_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    structure = forms.ModelChoiceField(
        queryset=Structure.objects.none(),
        required=False,
        help_text="Optional phase, block or street; includes all descendants.",
    )
    category = forms.CharField(required=False, max_length=60)


@login_required
def bulk(request):
    require(request.user, "invoices", "create")
    form = BulkForm(request.POST or None)
    form.fields["structure"].queryset = Structure.objects.filter(
        society=request.society
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            created = generate_monthly(request.user, **data)
            messages.success(
                request,
                str(len(created))
                + " invoices created. Existing property/period invoices skipped.",
            )
            return redirect("/app/invoices/")
        except ValidationError as exc:
            form.add_error(None, str(exc))
    return respond(
        request,
        "form",
        {
            "form": form,
            "title": "Bulk recurring invoices",
            "subtitle": "Uses recurring charge catalogue entries. Repeat runs do not duplicate billed periods.",
        },
    )


@login_required
def reminders(request):
    require(request.user, "invoices", "export")
    if request.method == "POST":
        messages.success(
            request, str(dispatch_reminders(request.user)) + " reminders sent."
        )
        return redirect("/reports/")
    return respond(request, "reminders")
