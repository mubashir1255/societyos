"""Explicit schemas for workflow bodies and non-resource endpoints."""

from drf_spectacular.utils import extend_schema as extend_schema
from rest_framework import serializers


class LoginRequest(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class ProfileResponse(serializers.Serializer):
    email = serializers.EmailField()
    name = serializers.CharField()
    role = serializers.CharField()
    society = serializers.UUIDField()


class LoginResponse(serializers.Serializer):
    token = serializers.CharField()
    user = serializers.DictField()


class MessageResponse(serializers.Serializer):
    detail = serializers.CharField()


class StrictBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if not isinstance(data, bool):
            self.fail("invalid", input=data)
        return data


class WorkflowRequest(serializers.Serializer):
    action = serializers.CharField(max_length=32)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    method = serializers.CharField(max_length=32, required=False)
    reference = serializers.CharField(max_length=160, required=False, allow_blank=True)
    reason = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    gate = serializers.CharField(max_length=100, required=False, allow_blank=True)
    status = serializers.CharField(max_length=32, required=False)
    note = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    internal = StrictBooleanField(required=False)


class SocietyResponse(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    brand_color = serializers.CharField()
    contact = serializers.CharField()
    plan = serializers.CharField()


class BillingResponse(serializers.Serializer):
    outstanding = serializers.DecimalField(max_digits=16, decimal_places=2)
    invoice_count = serializers.IntegerField()


class PassLookupRequest(serializers.Serializer):
    token = serializers.CharField()


class PassResponse(serializers.Serializer):
    id = serializers.UUIDField()
    token = serializers.CharField()
    status = serializers.CharField()
    expires = serializers.DateTimeField()
    qr_url = serializers.CharField()


class UnavailableSlot(serializers.Serializer):
    starts = serializers.DateTimeField()
    ends = serializers.DateTimeField()
    kind = serializers.CharField()


class AvailabilityResponse(serializers.Serializer):
    facility = serializers.UUIDField()
    opens = serializers.TimeField()
    closes = serializers.TimeField()
    max_duration_minutes = serializers.IntegerField()
    cancellation_hours = serializers.IntegerField()
    unavailable = UnavailableSlot(many=True)
