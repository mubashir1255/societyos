from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.accounts.models import User

from .permissions import RESIDENT_ROLES
from .registry import LABELS, REGISTRY
from .scope import property_ids
from .uploads import validate_image

EXCLUDE = {
    "id",
    "society",
    "created_at",
    "updated_at",
    "token",
    "entered_at",
    "exited_at",
    "host",
    "reporter",
    "recorded_by",
    "reversed",
    "reversal_reason",
    "recipient",
    "owner",
    "reported_by",
    "resolved_at",
}
SPECIAL = {
    "visitors": {"status"},
    "complaints": {"status", "assigned_to"},
    "vehicles": {"status"},
    "domestic": {"status"},
    "residents": {"status"},
    "bookings": {"status", "resident", "invoice", "decision_note"},
    "documents": set(),
}


def model_form(request, module, instance=None):
    model = REGISTRY[module]
    fields = [
        f.name
        for f in model._meta.fields
        if f.editable and f.name not in EXCLUDE | SPECIAL.get(module, set())
    ]
    if module == "complaints" and request.user.role in RESIDENT_ROLES:
        fields = [f for f in fields if f != "expected_resolution"]
    Form = forms.modelform_factory(model, fields=fields)
    form = Form(request.POST or None, request.FILES or None, instance=instance)
    if module == "notices":
        form.fields["target_role"] = forms.ChoiceField(
            choices=[("", "Entire society")]
            + [
                (k, v)
                for k, v in User._meta.get_field("role").choices
                if k != "platform_admin"
            ],
            required=False,
        )
        form.fields["priority"] = forms.ChoiceField(
            choices=[
                ("normal", "Normal"),
                ("important", "Important"),
                ("emergency", "Emergency alert"),
            ]
        )
    for name, field in form.fields.items():
        if isinstance(field, forms.ModelChoiceField):
            field.queryset = field.queryset.filter(society=request.society)
            if field.queryset.model == User:
                field.queryset = (
                    field.queryset.exclude(
                        role__in=["platform_admin", "resident", "tenant"]
                    )
                    if name == "assigned_to"
                    else field.queryset.exclude(role="platform_admin")
                )
            if request.user.role in RESIDENT_ROLES:
                if name == "property":
                    field.queryset = field.queryset.filter(
                        pk__in=property_ids(request.user)
                    )
                if name == "resident":
                    field.queryset = field.queryset.filter(user=request.user)
        if isinstance(field, forms.DateTimeField):
            field.widget = forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            )
        elif isinstance(field, forms.DateField):
            field.widget = forms.DateInput(attrs={"type": "date"})
        elif isinstance(field, forms.TimeField):
            field.widget = forms.TimeInput(attrs={"type": "time"})
        if isinstance(field.widget, forms.Textarea):
            field.widget.attrs["rows"] = 4
    return form


class InvoiceForm(forms.Form):
    property = forms.ModelChoiceField(queryset=REGISTRY["properties"].objects.none())
    period = forms.RegexField(
        regex=r"^\d{4}-(0[1-9]|1[0-2])$", max_length=7, help_text="YYYY-MM"
    )
    due_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(max_length=160)
    quantity = forms.IntegerField(min_value=1, initial=1)
    unit_price = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2)
    tax = forms.DecimalField(min_value=0, initial=0)
    discount = forms.DecimalField(min_value=0, initial=0)
    penalty = forms.DecimalField(min_value=0, initial=0)


class PaymentForm(forms.Form):
    invoice = forms.ModelChoiceField(queryset=REGISTRY["invoices"].objects.none())
    amount = forms.DecimalField(min_value=0.01, max_digits=12, decimal_places=2)
    method = forms.ChoiceField(
        choices=REGISTRY["payments"]._meta.get_field("method").choices
    )
    transaction_reference = forms.CharField(required=False)


from .permissions import MODULES

PERMISSION_CHOICES = [
    (
        module + "." + action,
        LABELS.get(module, module.title()) + " · " + action.replace("_", " ").title(),
    )
    for module in MODULES
    if module not in {"users", "audit", "approvals"}
    for action in [
        "view",
        "create",
        "edit",
        "export",
        "approve",
        "cancel",
        "reverse",
        "gate",
    ]
    if not (action == "reverse" and module != "payments")
    and not (action == "gate" and module != "visitors")
]


class UserForm(forms.ModelForm):
    grants = forms.MultipleChoiceField(
        choices=PERMISSION_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Additional permissions",
    )
    denials = forms.MultipleChoiceField(
        choices=PERMISSION_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Restricted permissions",
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput,
        required=False,
        help_text="Required for a new account. Leave blank to retain existing password.",
    )

    class Meta:
        model = User
        fields = [
            "email",
            "username",
            "first_name",
            "last_name",
            "phone",
            "role",
            "is_active",
            "grants",
            "denials",
        ]

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [
            (k, v) for k, v in self.fields["role"].choices if k != "platform_admin"
        ]
        self.actor = actor

    def clean_new_password(self):
        password = self.cleaned_data["new_password"]
        if not self.instance.pk and not password:
            raise ValidationError("Provide a password.")
        if password:
            validate_password(password, self.instance)
        return password

    def clean(self):
        data = super().clean()
        for key in ["grants", "denials"]:
            if not isinstance(data.get(key, []), list) or any(
                not isinstance(v, str) for v in data.get(key, [])
            ):
                self.add_error(key, "Enter a JSON array of permission strings.")
        if self.instance.pk == self.actor.pk and (
            data.get("role") != "society_admin" or not data.get("is_active")
        ):
            raise ValidationError("You cannot remove your own administrator access.")
        if (
            self.instance.pk
            and self.instance.role == "society_admin"
            and (data.get("role") != "society_admin" or not data.get("is_active"))
            and not User.objects.filter(
                society=self.actor.society, role="society_admin", is_active=True
            )
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError(
                "At least one active society administrator is required."
            )
        return data


class SettingsForm(forms.Form):
    logo = forms.ImageField(required=False, validators=[validate_image])
    complaint_sla_hours = forms.IntegerField(min_value=1, max_value=720, initial=48)
    name = forms.CharField(max_length=160)
    contact = forms.CharField(max_length=240, required=False)
    brand_color = forms.RegexField(regex=r"^#[0-9a-fA-F]{6}$")
    approval_payment = forms.BooleanField(required=False)
    approval_visitors = forms.BooleanField(required=False)
    approval_vehicles = forms.BooleanField(required=False)
    approval_residents = forms.BooleanField(required=False)
    approval_domestic = forms.BooleanField(required=False)
    approval_transfer = forms.BooleanField(required=False)
    approval_reversal = forms.BooleanField(required=False)
    approval_invoice_cancel = forms.BooleanField(required=False)
    approval_complaint_close = forms.BooleanField(required=False)
    approval_chain = forms.ChoiceField(
        choices=[
            ("admin", "Society administrator"),
            ("manager_admin", "Manager then society administrator"),
        ],
        required=False,
    )


class InvoiceLineForm(forms.Form):
    description = forms.CharField(max_length=160)
    quantity = forms.IntegerField(min_value=1, initial=1)
    unit_price = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2)


InvoiceLineSet = forms.formset_factory(
    InvoiceLineForm, extra=0, max_num=20, validate_max=True
)
