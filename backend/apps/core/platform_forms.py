from django import forms
from django.contrib.auth.password_validation import validate_password

from apps.accounts.models import User
from apps.societies.models import Society


class PlanForm(forms.ModelForm):
    plan = forms.ChoiceField(
        choices=[(p, p) for p in ["Starter", "Professional", "Enterprise"]]
    )

    class Meta:
        model = Society
        fields = [
            "name",
            "plan",
            "property_limit",
            "staff_limit",
            "storage_limit_mb",
            "monthly_visitor_limit",
            "contact",
        ]


class ProvisionForm(forms.ModelForm):
    admin_email = forms.EmailField()
    admin_name = forms.CharField(max_length=100)
    admin_password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = Society
        fields = [
            "name",
            "active",
            "plan",
            "property_limit",
            "contact",
            "admin_email",
            "admin_name",
            "admin_password",
        ]

    def clean_admin_email(self):
        value = self.cleaned_data["admin_email"].lower()
        if User.objects.filter(email=value).exists():
            raise forms.ValidationError("An account already uses this email.")
        return value

    def clean_admin_password(self):
        value = self.cleaned_data["admin_password"]
        validate_password(value)
        return value
