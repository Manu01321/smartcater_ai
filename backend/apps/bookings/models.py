"""Function booking, venue location, and menu selection models."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.common.models import TimeStampedUUIDModel


class FunctionCategory(models.TextChoices):
    WEDDING = "WEDDING", "Wedding"
    CORPORATE = "CORPORATE", "Corporate Event"
    BIRTHDAY = "BIRTHDAY", "Birthday Party"
    CONFERENCE = "CONFERENCE", "Conference / Seminar"
    FESTIVAL = "FESTIVAL", "Festival / Community"
    PRIVATE_DINNER = "PRIVATE_DINNER", "Private Dinner"
    OTHER = "OTHER", "Other"


class FoodCategory(models.TextChoices):
    VEG = "VEG", "Vegetarian"
    NON_VEG = "NON_VEG", "Non-Vegetarian"
    VEGAN = "VEGAN", "Vegan"
    MIXED = "MIXED", "Mixed (Veg & Non-Veg)"


class BookingStatus(models.TextChoices):
    PENDING = "PENDING", "Pending Caterer Review"
    APPROVED = "APPROVED", "Approved"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED", "Modification Requested"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


class MenuItem(TimeStampedUUIDModel):
    """Master catalog of dishes with complexity weight used by the ML engine."""

    name = models.CharField(max_length=150, unique=True)
    category = models.CharField(max_length=80, db_index=True)
    food_type = models.CharField(max_length=20, choices=FoodCategory.choices, default=FoodCategory.VEG)
    description = models.TextField(blank=True)
    complexity_score = models.PositiveSmallIntegerField(
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="1 (simple) to 5 (high culinary effort) for ML staffing estimates.",
    )
    prep_time_minutes = models.PositiveIntegerField(default=45)
    base_cost_per_plate = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "menu_items"
        ordering = ["category", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(complexity_score__gte=1) & Q(complexity_score__lte=5),
                name="chk_menu_complexity_range",
            ),
            models.CheckConstraint(
                condition=Q(base_cost_per_plate__gte=0),
                name="chk_menu_cost_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.food_type})"


class FunctionBooking(TimeStampedUUIDModel):
    """Core event booking entity submitted by Clients and controlled by Caterers."""

    booking_reference = models.CharField(max_length=32, unique=True, db_index=True)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="client_bookings",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_bookings",
    )
    function_name = models.CharField(max_length=200)
    function_category = models.CharField(
        max_length=30,
        choices=FunctionCategory.choices,
        default=FunctionCategory.OTHER,
        db_index=True,
    )
    event_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    expected_guest_count = models.PositiveIntegerField(validators=[MinValueValidator(10)])
    food_category = models.CharField(
        max_length=20,
        choices=FoodCategory.choices,
        default=FoodCategory.MIXED,
    )
    special_food_requirements = models.TextField(blank=True)
    additional_instructions = models.TextField(blank=True)
    requirements_attachment = models.FileField(
        upload_to="booking_requirements/",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=30,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING,
        db_index=True,
    )
    caterer_remarks = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    menu_items = models.ManyToManyField(
        MenuItem,
        through="BookingMenu",
        related_name="bookings",
    )

    class Meta:
        db_table = "function_bookings"
        ordering = ["-event_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(expected_guest_count__gt=0),
                name="chk_booking_positive_guests",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="chk_booking_valid_time_window",
            ),
        ]
        indexes = [
            models.Index(fields=["event_date", "status"], name="idx_booking_date_status"),
            models.Index(fields=["client", "status"], name="idx_booking_client_status"),
        ]

    def __str__(self) -> str:
        return f"{self.booking_reference} - {self.function_name} ({self.status})"


class FunctionLocation(TimeStampedUUIDModel):
    """Exact venue address and GPS coordinates for a FunctionBooking (1:1)."""

    booking = models.OneToOneField(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="location",
    )
    venue_name = models.CharField(max_length=200, blank=True)
    address_line = models.TextField()
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    landmark = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "function_locations"
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__gte=-90) & Q(latitude__lte=90),
                name="chk_location_valid_lat",
            ),
            models.CheckConstraint(
                condition=Q(longitude__gte=-180) & Q(longitude__lte=180),
                name="chk_location_valid_lng",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.city} ({self.latitude}, {self.longitude})"


class BookingMenu(TimeStampedUUIDModel):
    """Junction table linking FunctionBookings to selected MenuItems with serving quantities."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="booking_menus",
    )
    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.PROTECT,
        related_name="booking_entries",
    )
    servings_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    custom_notes = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "booking_menus"
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "menu_item"],
                name="uniq_booking_menu_item",
            ),
            models.CheckConstraint(
                condition=Q(servings_count__gt=0),
                name="chk_booking_menu_positive_servings",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.booking.booking_reference} -> {self.menu_item.name} x{self.servings_count}"
