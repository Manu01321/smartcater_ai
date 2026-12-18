"""Serializers for JWT auth, role registration, and role-specific profiles."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.accounts.models import (
    CatererProfile,
    ClientProfile,
    HeadChefProfile,
    SupplierProfile,
    UserRole,
)

User = get_user_model()

PUBLIC_REGISTERABLE_ROLES = {
    UserRole.CLIENT,
    UserRole.HEAD_CHEF,
    UserRole.SUPPLIER,
}


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Embed role and user identity metadata inside JWT claims and login payload."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["full_name"] = user.full_name
        token["email"] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = {
            "id": str(self.user.id),
            "email": self.user.email,
            "full_name": self.user.full_name,
            "role": self.user.role,
            "phone_number": self.user.phone_number,
        }
        return data


class RegisterSerializer(serializers.ModelSerializer):
    """Registers a new Client, Head Chef, or Supplier and creates their profile."""

    password = serializers.CharField(write_only=True, min_length=8)
    business_name = serializers.CharField(required=False, allow_blank=True, write_only=True)
    city = serializers.CharField(required=False, allow_blank=True, write_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone_number",
            "role",
            "password",
            "business_name",
            "city",
        ]
        read_only_fields = ["id"]

    def validate_role(self, value: str) -> str:
        if value not in PUBLIC_REGISTERABLE_ROLES:
            raise serializers.ValidationError(
                "Public registration is restricted to CLIENT, HEAD_CHEF, or SUPPLIER roles."
            )
        return value

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        business_name = validated_data.pop("business_name", "")
        city = validated_data.pop("city", "")
        password = validated_data.pop("password")

        user = User.objects.create_user(password=password, **validated_data)

        if user.role == UserRole.CLIENT:
            ClientProfile.objects.create(
                user=user,
                organization_name=business_name,
                city=city,
            )
        elif user.role == UserRole.HEAD_CHEF:
            HeadChefProfile.objects.create(user=user)
        elif user.role == UserRole.SUPPLIER:
            SupplierProfile.objects.create(
                user=user,
                business_name=business_name or user.full_name,
            )

        return user


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "phone_number", "is_verified", "is_active"]
        read_only_fields = ["id", "email", "role", "is_verified"]


class ClientProfileSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = ClientProfile
        fields = [
            "id",
            "user",
            "organization_name",
            "address",
            "city",
            "default_latitude",
            "default_longitude",
            "preferences_note",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "updated_at"]


class CatererProfileSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = CatererProfile
        fields = [
            "id",
            "user",
            "business_name",
            "license_number",
            "address",
            "service_radius_km",
            "base_latitude",
            "base_longitude",
            "is_primary_admin",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "is_primary_admin", "updated_at"]


class HeadChefProfileSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = HeadChefProfile
        fields = [
            "id",
            "user",
            "skills",
            "specialties",
            "experience_years",
            "max_guest_capacity",
            "is_available",
            "unavailable_dates",
            "base_latitude",
            "base_longitude",
            "average_rating",
            "completed_events_count",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "average_rating", "completed_events_count", "updated_at"]


class SupplierProfileSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = SupplierProfile
        fields = [
            "id",
            "user",
            "business_name",
            "contact_person",
            "daily_delivery_capacity",
            "service_radius_km",
            "address",
            "base_latitude",
            "base_longitude",
            "is_available",
            "average_rating",
            "completed_orders_count",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "average_rating", "completed_orders_count", "updated_at"]
