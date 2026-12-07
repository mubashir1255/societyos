from functools import lru_cache
from drf_spectacular.utils import extend_schema_view
from .schema import (
    extend_schema,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    ProfileResponse,
    WorkflowRequest,
)
from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, serializers, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    action,
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.core.models import Approval
from apps.core.permissions import RESIDENT_ROLES, allowed
from apps.core.registry import REGISTRY
from apps.core.scope import property_ids, scoped
from apps.core.services import (
    approval_needed,
    audit,
    book_facility,
    booking_decision,
    cancel_invoice,
    cancel_pass,
    submit_approval,
    issue_invoice,
    complaint_transition,
    gate_action,
    record_payment,
    reverse_payment,
)


class Access(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        request.society = request.user.society
        if not request.society or not request.society.active:
            return False
        operation = {
            "list": "view",
            "retrieve": "view",
            "create": "create",
            "update": "edit",
            "partial_update": "edit",
            "destroy": "delete",
            "workflow": "view",
        }.get(view.action, "view")
        if view.action == "destroy":
            return False
        return allowed(request.user, view.module, operation)


SAFE_FIELDS = {
    "properties": ["id", "number", "kind", "size", "status", "structure"],
    "residents": [
        "id",
        "name",
        "property",
        "relationship",
        "phone",
        "email",
        "move_in",
        "move_out",
        "status",
    ],
    "invoices": [
        "id",
        "number",
        "property",
        "period",
        "issue_date",
        "due_date",
        "tax",
        "discount",
        "penalty",
        "status",
        "total",
        "paid",
        "outstanding",
    ],
    "payments": [
        "id",
        "invoice",
        "reference",
        "amount",
        "method",
        "transaction_reference",
        "reversed",
        "created_at",
    ],
    "visitors": [
        "id",
        "name",
        "phone",
        "vehicle",
        "kind",
        "purpose",
        "property",
        "valid_from",
        "expires",
        "status",
        "entered_at",
        "exited_at",
    ],
    "complaints": [
        "id",
        "property",
        "title",
        "description",
        "category",
        "priority",
        "status",
        "expected_resolution",
        "resolved_at",
    ],
    "facilities": [
        "id",
        "name",
        "capacity",
        "price",
        "opens",
        "closes",
        "rules",
        "approval_required",
    ],
    "bookings": ["id", "facility", "starts", "ends", "guests", "status"],
    "vehicles": [
        "id",
        "property",
        "registration",
        "make",
        "model",
        "color",
        "status",
        "expires",
    ],
    "notices": [
        "id",
        "title",
        "body",
        "priority",
        "target_role",
        "publish_at",
        "expires",
    ],
    "notifications": ["id", "title", "message", "read", "created_at"],
    "documents": ["id", "title", "property", "expires", "file", "size_bytes"],
    "blackouts": ["id", "facility", "starts", "ends", "reason"],
    "charges": ["id", "name", "amount", "recurring"],
    "households": ["id", "resident", "name", "relation", "phone", "access"],
    "domestic": [
        "id",
        "property",
        "name",
        "kind",
        "identity",
        "phone",
        "working_days",
        "access_hours",
        "expires",
        "status",
    ],
}

for _module in ["properties", "residents", "visitors", "vehicles", "domestic"]:
    SAFE_FIELDS[_module].append("photo")
SAFE_FIELDS["complaints"].append("evidence")
SAFE_FIELDS["notices"].append("attachment")
SAFE_FIELDS["facilities"] += ["max_duration_minutes", "cancellation_hours"]
SAFE_FIELDS["notices"] += ["target_structure", "target_user"]
SAFE_FIELDS["bookings"] += ["invoice", "decision_note"]


class ScopedSerializer(serializers.ModelSerializer):
    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request:
            for name, field in fields.items():
                if (
                    isinstance(field, serializers.PrimaryKeyRelatedField)
                    and field.queryset is not None
                ):
                    field.queryset = field.queryset.filter(
                        society=getattr(request.user, "society", None)
                    )
                    if (
                        getattr(request.user, "role", None) in RESIDENT_ROLES
                        and field.queryset.model == REGISTRY["residents"]
                    ):
                        field.queryset = field.queryset.filter(user=request.user)
                    if (
                        getattr(request.user, "role", None) in RESIDENT_ROLES
                        and name == "property"
                    ):
                        field.queryset = field.queryset.filter(
                            pk__in=property_ids(request.user)
                        )
            if (
                self.Meta.model == REGISTRY["complaints"]
                and getattr(request.user, "role", None) in RESIDENT_ROLES
            ):
                fields["expected_resolution"].required = False
        return fields

    def validate(self, data):
        if self.Meta.model == REGISTRY["visitors"]:
            start = data.get("valid_from")
            end = data.get("expires")
            if start and end and (start >= end or end <= timezone.now()):
                raise serializers.ValidationError("Invalid pass validity.")
        if self.Meta.model == REGISTRY["documents"] and "file" in data:
            from apps.core.views.shared import validate_upload

            try:
                validate_upload(data["file"])
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"file": exc.messages})
        for upload_name in ["attachment", "evidence"]:
            if data.get(upload_name):
                from apps.core.views.shared import validate_upload

                try:
                    validate_upload(data[upload_name])
                except DjangoValidationError as exc:
                    raise serializers.ValidationError({upload_name: exc.messages})
        return data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for name in ["photo", "attachment", "evidence"]:
            if data.get(name):
                data[name] = (
                    f"/api/v1/media/{next(k for k, v in REGISTRY.items() if v == self.Meta.model)}/{instance.pk}/{name}/"
                )
        if self.Meta.model == REGISTRY["documents"]:
            data["file"] = f"/api/v1/documents/{instance.pk}/download/"
        return data


class TenantViewSet(viewsets.ModelViewSet):
    permission_classes = [Access]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return REGISTRY[self.module].objects.none()
        return scoped(self.request, self.module).order_by("-created_at")

    def create(self, request, *args, **kwargs):
        if self.module == "invoices":
            serializer = InvoiceCreateSerializer(
                data=request.data, context={"request": request}
            )
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            try:
                invoice = issue_invoice(
                    request.user,
                    data["property"],
                    data["period"],
                    data["due_date"],
                    [
                        (i["description"], i["quantity"], i["unit_price"])
                        for i in data["items"]
                    ],
                    data.get("tax", 0),
                    data.get("discount", 0),
                    data.get("penalty", 0),
                )
            except DjangoValidationError as exc:
                raise serializers.ValidationError(exc.messages)
            return Response(self.get_serializer(invoice).data, status=201)
        if self.module in {"payments", "notifications"}:
            return Response(
                {
                    "detail": "Use the documented workflow endpoint or authenticated upload form."
                },
                status=405,
            )
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):
        request = self.request
        data = serializer.validated_data
        try:
            from apps.core.limits import check_capacity

            check_capacity(
                request.society,
                self.module,
                sum(
                    upload.size
                    for name in ["file", "photo", "attachment", "evidence"]
                    if (upload := request.FILES.get(name))
                ),
            )
            if self.module == "bookings":
                serializer.instance = book_facility(
                    request.user,
                    data["facility"],
                    data["starts"],
                    data["ends"],
                    data.get("guests", 1),
                )
                return
            kwargs = {"society": request.society}
            if self.module == "documents":
                kwargs.update(owner=request.user, size_bytes=data["file"].size)
            if self.module == "visitors":
                kwargs.update(
                    host=request.user,
                    status="pending"
                    if approval_needed(request.user, "visitors")
                    else "approved",
                )
            if self.module == "complaints":
                from datetime import timedelta

                kwargs.update(reporter=request.user, status="open")
                if getattr(request.user, "role", None) in RESIDENT_ROLES:
                    kwargs["expected_resolution"] = timezone.now() + timedelta(
                        hours=request.society.config.get("complaint_sla_hours", 48)
                    )
            if self.module in {"vehicles", "domestic"}:
                kwargs["status"] = (
                    "pending"
                    if approval_needed(request.user, self.module)
                    else "approved"
                )
            if self.module == "residents":
                kwargs["status"] = (
                    "pending"
                    if approval_needed(request.user, "residents")
                    else "approved"
                )
            if self.module == "properties":
                from apps.societies.models import Society

                society = Society.objects.select_for_update().get(pk=request.society.pk)
                if (
                    REGISTRY["properties"].objects.filter(society=society).count()
                    >= society.property_limit
                ):
                    raise serializers.ValidationError("Property plan limit reached.")
            if self.module == "blackouts":
                from apps.facilities.models import Facility

                Facility.objects.select_for_update().get(
                    pk=data["facility"].pk, society=request.society
                )
            obj = serializer.save(**kwargs)
            if (
                self.module in {"visitors", "vehicles", "domestic", "residents"}
                and obj.status == "pending"
            ):
                submit_approval(request.user, self.module, {"id": str(obj.pk)})
            audit(request.user, self.module + ".api_created", obj)
            if self.module == "notices":
                from apps.community.jobs import broadcast_notices

                broadcast_notices(request.user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(str(exc))

    def partial_update(self, request, *args, **kwargs):
        if self.module in {
            "invoices",
            "payments",
            "visitors",
            "complaints",
            "bookings",
            "notifications",
            "documents",
        }:
            return Response({"detail": "Use audited workflow actions."}, status=405)
        return super().partial_update(request, *args, **kwargs)

    @transaction.atomic
    def perform_update(self, serializer):
        try:
            from apps.core.limits import check_capacity

            if self.request.FILES:
                check_capacity(
                    self.request.society,
                    self.module,
                    sum(file.size for file in self.request.FILES.values()),
                )
            if self.module == "blackouts":
                from apps.facilities.models import Facility

                facility = serializer.validated_data.get(
                    "facility", serializer.instance.facility
                )
                Facility.objects.select_for_update().get(
                    pk=facility.pk, society=self.request.society
                )
            obj = serializer.save()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        audit(self.request.user, self.module + ".api_updated", obj)

    @extend_schema(
        request=WorkflowRequest,
        responses={200: dict, 202: dict, 400: MessageResponse, 403: MessageResponse},
    )
    @action(detail=True, methods=["post"])
    def workflow(self, request, pk=None):
        obj = self.get_object()
        payload = WorkflowRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        command = data["action"]
        try:
            if self.module == "invoices" and command == "payment":
                result = record_payment(
                    request.user,
                    obj,
                    data.get("amount", 0),
                    data.get("method", "cash"),
                    data.get("reference", ""),
                )
                return Response(
                    {
                        "id": str(result.pk),
                        "status": "pending"
                        if isinstance(result, Approval)
                        else "recorded",
                    }
                )
            if self.module == "payments" and command == "reverse":
                result = reverse_payment(request.user, obj, data.get("reason", ""))
                if isinstance(result, Approval):
                    return Response(
                        {"approval": str(result.pk), "status": "pending"}, status=202
                    )
            elif self.module == "invoices" and command == "cancel":
                result = cancel_invoice(request.user, obj, data.get("reason", ""))
                if isinstance(result, Approval):
                    return Response(
                        {"approval": str(result.pk), "status": "pending"}, status=202
                    )
            elif self.module == "bookings" and command in {
                "approved",
                "rejected",
                "cancel",
            }:
                booking_decision(
                    request.user,
                    obj,
                    "cancelled" if command == "cancel" else command,
                    data.get("reason", ""),
                )
            elif self.module == "visitors" and command == "cancel":
                cancel_pass(request.user, obj, data.get("reason", ""))
            elif self.module == "visitors" and command in {"entry", "exit", "deny"}:
                gate_action(
                    request.user,
                    obj,
                    command,
                    data.get("gate", "Main gate"),
                    data.get("reason", ""),
                )
            elif self.module == "complaints" and command == "transition":
                complaint_transition(
                    request.user,
                    obj,
                    data.get("status"),
                    data.get("note", ""),
                )
            elif self.module == "complaints" and command == "comment":
                from apps.complaints.models import Activity

                note = str(data.get("note", "")).strip()
                internal = data.get("internal", False)
                if not isinstance(internal, bool) or not note or len(note) > 4000:
                    raise DjangoValidationError(
                        "Provide a comment up to 4000 characters and a boolean internal flag."
                    )
                if internal and request.user.role in RESIDENT_ROLES:
                    raise PermissionDenied()
                event = Activity.objects.create(
                    society=request.society,
                    complaint=obj,
                    author=request.user,
                    message=note,
                    internal=internal,
                )
                audit(
                    request.user, "complaint.comment_added", obj, {"internal": internal}
                )
                return Response(
                    {"id": str(event.pk), "message": note, "internal": internal},
                    status=201,
                )
            elif self.module == "notifications" and command == "read":
                obj.read = True
                obj.save()
            else:
                return Response({"detail": "Unsupported workflow"}, status=400)
            obj.refresh_from_db()
            return Response(self.get_serializer(obj).data)
        except (DjangoValidationError, ValueError) as exc:
            return Response({"detail": str(exc)}, status=400)
        except PermissionDenied:
            return Response({"detail": "Permission denied"}, status=403)


@lru_cache(maxsize=None)
def make_view(module):
    model = REGISTRY[module]

    class Serializer(ScopedSerializer):
        class Meta:
            fields = SAFE_FIELDS[module]
            read_only_fields = (
                [
                    "id",
                    "status",
                    "reversed",
                    "entered_at",
                    "exited_at",
                    "resolved_at",
                    "created_at",
                    "reference",
                    "total",
                    "paid",
                    "outstanding",
                    "size_bytes",
                    "decision_note",
                ]
                + (["invoice"] if module == "bookings" else [])
                + (["number"] if module == "invoices" else [])
            )

    Serializer.Meta.model = model
    Serializer.__name__ = module.title() + "Serializer"
    view = type(
        module.title() + "ViewSet",
        (TenantViewSet,),
        {"module": module, "serializer_class": Serializer},
    )
    annotations = {}
    if module == "invoices":
        annotations["create"] = extend_schema(
            request=InvoiceCreateSerializer, responses={201: Serializer}
        )
    elif module in {"payments", "notifications"}:
        annotations["create"] = extend_schema(exclude=True)
    if module in {
        "invoices",
        "payments",
        "visitors",
        "complaints",
        "bookings",
        "notifications",
        "documents",
    }:
        annotations["partial_update"] = extend_schema(exclude=True)
    return extend_schema_view(**annotations)(view)


@extend_schema(
    request=LoginRequest,
    responses={200: LoginResponse, 400: MessageResponse, 429: MessageResponse},
)
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@throttle_classes([AnonRateThrottle])
def token_login(request):
    import hashlib
    from datetime import timedelta

    from apps.accounts.models import LoginAttempt

    login_data = LoginRequest(data=request.data)
    login_data.is_valid(raise_exception=True)
    identity = login_data.validated_data["email"].strip().lower()
    keys = [
        hashlib.sha256(value.encode()).hexdigest()
        for value in [
            "account:" + identity,
            "ip:" + request.META.get("REMOTE_ADDR", ""),
        ]
    ]
    if LoginAttempt.objects.filter(
        key__in=keys, failures__gte=5, expires__gt=timezone.now()
    ).exists():
        return Response({"detail": "Try again in 15 minutes"}, status=429)
    user = authenticate(
        request, username=identity, password=login_data.validated_data["password"]
    )
    if not user or not user.is_active or not user.society or not user.society.active:
        with transaction.atomic():
            for key in keys:
                attempt, _ = LoginAttempt.objects.select_for_update().get_or_create(
                    key=key,
                    defaults={"expires": timezone.now() + timedelta(minutes=15)},
                )
                if attempt.expires < timezone.now():
                    attempt.failures = 0
                    attempt.expires = timezone.now() + timedelta(minutes=15)
                attempt.failures += 1
                attempt.save()
        return Response({"detail": "Invalid credentials"}, status=400)
    LoginAttempt.objects.filter(key=keys[0]).delete()
    with transaction.atomic():
        from apps.accounts.models import User

        User.objects.select_for_update().get(pk=user.pk)
        Token.objects.filter(user=user).delete()
        token = Token.objects.create(user=user)
    return Response(
        {
            "token": token.key,
            "user": {
                "email": user.email,
                "role": user.role,
                "society": str(user.society_id),
            },
        }
    )


@extend_schema(request=None, responses=MessageResponse)
@api_view(["POST"])
def token_logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response({"detail": "Tokens revoked"})


@extend_schema(responses=ProfileResponse)
@api_view(["GET"])
def profile(request):
    from .mobile import tenant

    tenant(request)
    return Response(
        {
            "email": request.user.email,
            "name": request.user.get_full_name(),
            "role": request.user.role,
            "society": str(request.user.society_id),
        }
    )


class InvoiceLineSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=160)
    quantity = serializers.IntegerField(min_value=1)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class InvoiceCreateSerializer(serializers.Serializer):
    property = serializers.PrimaryKeyRelatedField(
        queryset=REGISTRY["properties"].objects.none()
    )
    period = serializers.RegexField(r"^\d{4}-(0[1-9]|1[0-2])$")
    due_date = serializers.DateField()
    items = InvoiceLineSerializer(many=True, allow_empty=False, max_length=50)
    tax = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )
    discount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )
    penalty = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        self.fields["property"].queryset = REGISTRY["properties"].objects.filter(
            society=getattr(getattr(request, "user", None), "society", None),
            active=True,
        )


class OwnersViewSet(make_view("residents")):
    def perform_create(self, serializer):
        serializer.validated_data["relationship"] = "owner"
        super().perform_create(serializer)

    def get_queryset(self):
        return super().get_queryset().filter(relationship="owner")


class TenantsViewSet(make_view("residents")):
    def perform_create(self, serializer):
        serializer.validated_data["relationship"] = "tenant"
        super().perform_create(serializer)

    def get_queryset(self):
        return super().get_queryset().filter(relationship="tenant")
