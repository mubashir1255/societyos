"""Validated JSON view models consumed by the Next.js UI; never HTML fragments."""

import datetime, decimal, uuid
from collections.abc import Iterable
from django import forms
from django.contrib.messages import get_messages
from django.core.paginator import Page
from django.db import models
from django.db.models.fields.files import FieldFile
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.html import strip_tags
from .context import navigation
from .registry import REGISTRY
from .permissions import allowed


def record(obj):
    module = next((k for k, m in REGISTRY.items() if isinstance(obj, m)), None)
    data = {"id": str(obj.pk), "label": str(obj)}
    if module:
        data["url"] = (
            f"/users/{obj.pk}/" if module == "users" else f"/app/{module}/{obj.pk}/"
        )
    for name in (
        "name",
        "title",
        "body",
        "message",
        "status",
        "priority",
        "email",
        "role",
        "number",
        "reference",
        "amount",
        "created_at",
        "starts",
        "ends",
        "expires",
        "valid_from",
        "entered_at",
        "exited_at",
        "purpose",
        "kind",
        "plan",
        "active",
        "property_limit",
        "staff_limit",
        "storage_limit_mb",
        "monthly_visitor_limit",
        "capacity",
        "price",
        "opens",
        "closes",
        "rules",
        "max_duration_minutes",
        "cancellation_hours",
    ):
        if hasattr(obj, name):
            data[name] = encode(getattr(obj, name))
    if module in {"invoices", "payments", "visitors", "complaints", "vehicles"}:
        data["pdf_url"] = f"/api/ui/pdf/{module}/{obj.pk}/"
    if module == "invoices":
        data.update(
            total=str(obj.total),
            outstanding=str(obj.outstanding),
            due_date=str(obj.due_date),
        )
    if getattr(obj, "property_id", None):
        data["property_label"] = str(obj.property)
    return data


def encode(value):
    if isinstance(value, models.Model):
        return record(value)
    if isinstance(value, Page):
        return {
            "number": value.number,
            "pages": value.paginator.num_pages,
            "count": value.paginator.count,
            "has_next": value.has_next(),
            "has_previous": value.has_previous(),
        }
    if isinstance(value, FieldFile):
        return None
    if isinstance(value, dict):
        return {str(k): encode(v) for k, v in value.items()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, (decimal.Decimal, uuid.UUID)):
        return str(value)
    if isinstance(value, Iterable):
        return [encode(v) for v in value]
    return str(value)


def form_schema(form, request):
    fields = []
    for name, field in form.fields.items():
        bound = form[name]
        value = bound.value()
        kind = "text"
        choices = None
        if isinstance(field, forms.ModelChoiceField):
            kind = "select"
            qs = field.queryset
            query = request.GET.get("choices_q", "")[:100]
            if request.GET.get("choices_field") == name and query:
                from django.db.models import Q

                filters = Q()
                for f in qs.model._meta.fields:
                    if f.name in {
                        "name",
                        "email",
                        "number",
                        "reference",
                        "title",
                        "registration",
                    }:
                        filters |= Q(**{f.name + "__icontains": query})
                qs = qs.filter(filters)
            objects = list(qs[:100])
            selected = str(getattr(value, "pk", value) or "")
            if selected and not any(str(o.pk) == selected for o in objects):
                try:
                    obj = field.queryset.filter(pk=selected).first()
                    if obj:
                        objects.insert(0, obj)
                except (ValueError, TypeError, forms.ValidationError):
                    pass
            choices = [[str(o.pk), str(o)] for o in objects]
        elif isinstance(field, forms.MultipleChoiceField):
            kind = "multiselect"
            choices = [[str(k), str(v)] for k, v in field.choices]
        elif isinstance(field, forms.ChoiceField):
            kind = "select"
            choices = [[str(k), str(v)] for k, v in field.choices]
        elif isinstance(field, forms.BooleanField):
            kind = "checkbox"
        elif isinstance(field, forms.FileField):
            kind = "file"
            value = None
        elif isinstance(field.widget, forms.PasswordInput):
            kind = "password"
            value = ""
        elif isinstance(field, forms.DateTimeField):
            kind = "datetime-local"
            if isinstance(value, datetime.datetime):
                if timezone.is_aware(value):
                    value = timezone.localtime(value)
                value = value.strftime("%Y-%m-%dT%H:%M")
        elif isinstance(field, forms.DateField):
            kind = "date"
        elif isinstance(field, forms.TimeField):
            kind = "time"
        elif isinstance(
            field, (forms.IntegerField, forms.DecimalField, forms.FloatField)
        ):
            kind = "number"
        elif isinstance(field, forms.EmailField):
            kind = "email"
        elif isinstance(field.widget, forms.Textarea):
            kind = "textarea"
        fields.append(
            {
                "name": bound.html_name,
                "label": str(field.label or name.replace("_", " ").title()),
                "type": kind,
                "required": field.required,
                "value": encode(value),
                "choices": choices,
                "searchable": isinstance(field, forms.ModelChoiceField),
                "help": strip_tags(str(field.help_text)),
                "errors": [str(e) for e in bound.errors],
                "max_length": getattr(field, "max_length", None),
                "min": encode(getattr(field, "min_value", None)),
                "max": encode(getattr(field, "max_value", None)),
                "step": "0.01"
                if isinstance(field, forms.DecimalField)
                else "any"
                if isinstance(field, forms.FloatField)
                else "1"
                if isinstance(field, forms.IntegerField)
                else "any",
            }
        )
    return {
        "fields": fields,
        "errors": [str(e) for e in form.non_field_errors()],
        "bound": form.is_bound,
    }


def session_data(request):
    u = request.user
    if not u.is_authenticated:
        return {
            "user": None,
            "society": None,
            "navigation": [],
            "csrf": get_token(request),
            "permissions": {},
        }
    nav = navigation(request)
    return {
        "user": {
            "id": u.pk,
            "name": u.get_full_name() or u.email,
            "email": u.email,
            "role": u.role,
            "email_verified": u.email_verified,
        },
        "society": {
            "name": request.society.name,
            "color": nav["brand_color"],
            "logo": "/api/ui/brand/logo/" if request.society.logo else None,
        }
        if request.society
        else None,
        "navigation": nav["app_links"],
        "csrf": get_token(request),
        "permissions": {
            key: {
                act: allowed(u, key, act)
                for act in ["view", "create", "edit", "export", "gate"]
            }
            for key in REGISTRY
        },
    }


def respond(request, page, context=None, status=200, **kwargs):
    context = context or {}
    data = {}
    for key, value in context.items():
        if isinstance(value, forms.BaseForm):
            data[key] = form_schema(value, request)
        elif isinstance(value, forms.BaseFormSet):
            data[key] = {
                "template": form_schema(value.empty_form, request),
                "forms": [form_schema(f, request) for f in value],
                "prefix": value.prefix,
                "errors": [str(e) for e in value.non_form_errors()],
            }
        elif key not in {"view", "user", "request"}:
            data[key] = encode(value)
    obj = context.get("obj")
    module = context.get("module")
    if obj and module:
        if page == "print":
            from .views.shared import EXCLUDE_DISPLAY

            data["fields"] = [
                [f.verbose_name.title(), encode(getattr(obj, f.name))]
                for f in obj._meta.fields
                if f.name
                not in EXCLUDE_DISPLAY
                | {"society", "identity", "host", "reporter", "recorded_by"}
            ]
            if module == "invoices":
                data["fields"] += [
                    ["Total", str(obj.total)],
                    ["Paid", str(obj.paid)],
                    ["Outstanding", str(obj.outstanding)],
                ]
        data["attachments"] = [
            {
                "label": name.title(),
                "url": f"/api/ui/media/{module}/{obj.pk}/{name}/",
                "image": name == "photo",
            }
            for name in ["photo", "attachment", "evidence"]
            if getattr(obj, name, None)
        ]
        if module == "invoices":
            data["items"] = [
                {
                    "description": i.description,
                    "quantity": i.quantity,
                    "unit_price": str(i.unit_price),
                    "amount": str(i.amount),
                }
                for i in obj.items.all()
            ]
        if module == "visitors":
            data["pass_token"] = obj.token
        if module == "bookings" and obj.invoice_id:
            data["invoice_url"] = f"/app/invoices/{obj.invoice_id}/"
    response = JsonResponse(
        {
            "page": page,
            "data": data,
            "session": session_data(request),
            "messages": [
                {"level": m.tags, "text": str(m)} for m in get_messages(request)
            ],
        },
        status=status,
    )
    response["Cache-Control"] = "private, no-store"
    return response
