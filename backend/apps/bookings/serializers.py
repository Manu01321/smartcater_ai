"""Role-scoped serializers for menus, booking submission, and caterer review."""

from rest_framework import serializers

from apps.bookings.models import (
    BookingMenu,
    BookingStatus,
    FunctionBooking,
    FunctionLocation,
    MenuItem,
)


class MenuItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuItem
        fields = [
            "id",
            "name",
            "category",
            "food_type",
            "description",
            "complexity_score",
            "prep_time_minutes",
            "base_cost_per_plate",
            "is_active",
        ]
        read_only_fields = ["id"]


class FunctionLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = FunctionLocation
        fields = [
            "venue_name",
            "address_line",
            "city",
            "state",
            "postal_code",
            "latitude",
            "longitude",
            "landmark",
        ]

    def validate_latitude(self, value):
        if not (-90 <= float(value) <= 90):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return value

    def validate_longitude(self, value):
        if not (-180 <= float(value) <= 180):
            raise serializers.ValidationError("Longitude must be between -180 and 180.")
        return value


class BookingMenuInputSerializer(serializers.Serializer):
    menu_item_id = serializers.UUIDField()
    servings_count = serializers.IntegerField(min_value=1)
    custom_notes = serializers.CharField(required=False, allow_blank=True, default="")


class BookingMenuReadSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source="menu_item.name", read_only=True)
    category = serializers.CharField(source="menu_item.category", read_only=True)
    food_type = serializers.CharField(source="menu_item.food_type", read_only=True)

    class Meta:
        model = BookingMenu
        fields = ["id", "menu_item", "menu_item_name", "category", "food_type", "servings_count", "custom_notes"]


class FunctionBookingCreateSerializer(serializers.ModelSerializer):
    """Validates nested venue location and menu items submitted by a Client."""

    location = FunctionLocationSerializer()
    menus = BookingMenuInputSerializer(many=True, required=False, default=list)

    class Meta:
        model = FunctionBooking
        fields = [
            "function_name",
            "function_category",
            "event_date",
            "start_time",
            "end_time",
            "expected_guest_count",
            "food_category",
            "special_food_requirements",
            "additional_instructions",
            "requirements_attachment",
            "location",
            "menus",
        ]

    def validate(self, attrs):
        if attrs["end_time"] <= attrs["start_time"]:
            raise serializers.ValidationError({"end_time": "Ending time must be after starting time."})
        menu_ids = [item["menu_item_id"] for item in attrs.get("menus", [])]
        if len(menu_ids) != len(set(menu_ids)):
            raise serializers.ValidationError({"menus": "Duplicate menu items are not allowed in one booking."})
        if menu_ids:
            existing_count = MenuItem.objects.filter(id__in=menu_ids, is_active=True).count()
            if existing_count != len(menu_ids):
                raise serializers.ValidationError({"menus": "One or more selected menu items do not exist or are inactive."})
        return attrs


class ClientBookingSerializer(serializers.ModelSerializer):
    """Client-safe booking representation hiding internal admin/ML operations."""

    location = FunctionLocationSerializer(read_only=True)
    booking_menus = BookingMenuReadSerializer(many=True, read_only=True)
    assigned_head_chefs = serializers.SerializerMethodField()
    assigned_suppliers = serializers.SerializerMethodField()
    current_stage = serializers.SerializerMethodField()

    class Meta:
        model = FunctionBooking
        fields = [
            "id",
            "booking_reference",
            "function_name",
            "function_category",
            "event_date",
            "start_time",
            "end_time",
            "expected_guest_count",
            "food_category",
            "special_food_requirements",
            "additional_instructions",
            "status",
            "caterer_remarks",
            "approved_at",
            "location",
            "booking_menus",
            "assigned_head_chefs",
            "assigned_suppliers",
            "current_stage",
            "created_at",
        ]
        read_only_fields = fields

    def get_assigned_head_chefs(self, obj):
        accepted = obj.chef_assignments.filter(status="ACCEPTED").select_related("head_chef__user")
        return [
            {
                "name": item.head_chef.user.full_name,
                "specialties": item.head_chef.specialties,
                "experience_years": item.head_chef.experience_years,
                "average_rating": str(item.head_chef.average_rating),
            }
            for item in accepted
        ]

    def get_assigned_suppliers(self, obj):
        accepted = obj.supplier_assignments.filter(status="ACCEPTED").select_related("supplier")
        return [
            {
                "business_name": item.supplier.business_name,
                "average_rating": str(item.supplier.average_rating),
            }
            for item in accepted
        ]

    def get_current_stage(self, obj):
        latest = obj.progress_stages.order_by("-stage_number").first()
        if not latest:
            return None
        return {"stage_number": latest.stage_number, "stage_name": latest.stage_name}


class CatererBookingSerializer(ClientBookingSerializer):
    """Full administrative booking representation for the Caterer (Super Admin)."""

    client_email = serializers.EmailField(source="client.email", read_only=True)
    client_name = serializers.CharField(source="client.full_name", read_only=True)
    client_phone = serializers.CharField(source="client.phone_number", read_only=True)

    class Meta(ClientBookingSerializer.Meta):
        fields = ClientBookingSerializer.Meta.fields + [
            "client_name",
            "client_email",
            "client_phone",
            "reviewed_by",
            "updated_at",
        ]


class BookingReviewActionSerializer(serializers.Serializer):
    ACTION_APPROVE = "APPROVE"
    ACTION_REJECT = "REJECT"
    ACTION_REQUEST_MODIFICATION = "REQUEST_MODIFICATION"

    action = serializers.ChoiceField(
        choices=[
            (ACTION_APPROVE, "Approve"),
            (ACTION_REJECT, "Reject"),
            (ACTION_REQUEST_MODIFICATION, "Request Modifications"),
        ]
    )
    remarks = serializers.CharField(required=False, allow_blank=True, default="")
