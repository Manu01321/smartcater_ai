"""Custom User model (RBAC) and the four role-specific profile tables."""

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedUUIDModel


class UserRole(models.TextChoices):
    """Supported RBAC roles across SMARTCATER AI."""

    CATERER = "CATERER", "Caterer (Super Admin)"
    CLIENT = "CLIENT", "Client"
    HEAD_CHEF = "HEAD_CHEF", "Head Chef"
    SUPPLIER = "SUPPLIER", "Supplier"


class UserManager(BaseUserManager):
    """Custom manager using email as the unique authentication identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", UserRole.CLIENT)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", UserRole.CATERER)
        extra_fields.setdefault("is_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Core authentication table storing role and verified contact identity."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.CLIENT,
        db_index=True,
    )
    phone_number = models.CharField(max_length=20, blank=True)
    is_verified = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        db_table = "users"
        indexes = [
            models.Index(fields=["role", "is_active"], name="idx_user_role_active"),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.role})"


class ClientProfile(TimeStampedUUIDModel):
    """Extended profile for Clients who book catering events."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="client_profile")
    organization_name = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    default_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    default_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    preferences_note = models.TextField(blank=True)

    class Meta:
        db_table = "client_profiles"

    def __str__(self) -> str:
        return f"ClientProfile: {self.user.email}"


class CatererProfile(TimeStampedUUIDModel):
    """Extended profile for the primary Caterer (Super Admin) organization."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="caterer_profile")
    business_name = models.CharField(max_length=200)
    license_number = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    service_radius_km = models.PositiveIntegerField(default=50)
    base_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    base_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_primary_admin = models.BooleanField(default=True)

    class Meta:
        db_table = "caterer_profiles"

    def __str__(self) -> str:
        return f"CatererProfile: {self.business_name}"


class HeadChefProfile(TimeStampedUUIDModel):
    """Operational profile for Head Chefs used by the workforce matching engine."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="head_chef_profile")
    skills = models.JSONField(default=list, blank=True, help_text="List of culinary skills/cuisines.")
    specialties = models.CharField(max_length=255, blank=True)
    experience_years = models.PositiveSmallIntegerField(default=0)
    max_guest_capacity = models.PositiveIntegerField(
        default=200,
        validators=[MinValueValidator(10)],
    )
    is_available = models.BooleanField(default=True, db_index=True)
    unavailable_dates = models.JSONField(
        default=list,
        blank=True,
        help_text="ISO date strings (YYYY-MM-DD) when chef is unavailable.",
    )
    base_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    base_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=5.00,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    completed_events_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "head_chef_profiles"
        constraints = [
            models.CheckConstraint(
                condition=Q(average_rating__gte=0) & Q(average_rating__lte=5),
                name="chk_chef_rating_range",
            ),
        ]
        indexes = [
            models.Index(fields=["is_available", "max_guest_capacity"], name="idx_chef_avail_cap"),
        ]

    def __str__(self) -> str:
        return f"HeadChef: {self.user.full_name} ({self.experience_years}y)"


class SupplierProfile(TimeStampedUUIDModel):
    """Operational profile for Ingredient/Equipment Suppliers."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="supplier_profile")
    business_name = models.CharField(max_length=200, db_index=True)
    contact_person = models.CharField(max_length=150, blank=True)
    daily_delivery_capacity = models.PositiveIntegerField(
        default=5,
        help_text="Maximum simultaneous event deliveries supported per day.",
    )
    service_radius_km = models.PositiveIntegerField(default=40)
    address = models.TextField(blank=True)
    base_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    base_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_available = models.BooleanField(default=True, db_index=True)
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=5.00,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    completed_orders_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "supplier_profiles"
        constraints = [
            models.CheckConstraint(
                condition=Q(average_rating__gte=0) & Q(average_rating__lte=5),
                name="chk_supplier_rating_range",
            ),
        ]
        indexes = [
            models.Index(fields=["is_available", "daily_delivery_capacity"], name="idx_sup_avail_cap"),
        ]

    def __str__(self) -> str:
        return f"Supplier: {self.business_name}"
