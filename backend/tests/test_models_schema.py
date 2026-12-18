"""Schema, relationship, and database constraint verification tests for Phase 3."""

from datetime import date, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import (
    CatererProfile,
    ClientProfile,
    HeadChefProfile,
    SupplierProfile,
    UserRole,
)
from apps.bookings.models import (
    BookingMenu,
    FoodCategory,
    FunctionBooking,
    FunctionCategory,
    FunctionLocation,
    MenuItem,
)
from apps.common.models import AuditLog
from apps.ml_engine.models import MLWorkforcePrediction
from apps.notifications.models import Notification
from apps.procurement.models import (
    DeliveryTracking,
    IngredientRequirement,
    ProcurementOrder,
    SupplierInventory,
)
from apps.reports.models import Payment, Review
from apps.tracking.models import EventProgress, EventStage
from apps.workforce.models import AssignmentStatus, ChefAssignment, SupplierAssignment

User = get_user_model()


class DatabaseSchemaTests(TestCase):
    """Verify all 21 tables, relationships, and DB constraints behave accurately."""

    def setUp(self):
        self.caterer = User.objects.create_superuser(
            email="caterer@smartcater.ai",
            password="StrongPassword123!",
            full_name="Lead Caterer",
        )
        self.client_user = User.objects.create_user(
            email="client@example.com",
            password="StrongPassword123!",
            full_name="Priya Sharma",
            role=UserRole.CLIENT,
        )
        self.chef_user = User.objects.create_user(
            email="chef@example.com",
            password="StrongPassword123!",
            full_name="Chef Arjun",
            role=UserRole.HEAD_CHEF,
        )
        self.supplier_user = User.objects.create_user(
            email="supplier@example.com",
            password="StrongPassword123!",
            full_name="FreshFarms Supply",
            role=UserRole.SUPPLIER,
        )

        CatererProfile.objects.create(user=self.caterer, business_name="Royal SmartCater")
        ClientProfile.objects.create(user=self.client_user, city="Bengaluru")
        self.chef_profile = HeadChefProfile.objects.create(
            user=self.chef_user,
            skills=["North Indian", "Banquet"],
            experience_years=8,
            max_guest_capacity=500,
        )
        self.supplier_profile = SupplierProfile.objects.create(
            user=self.supplier_user,
            business_name="FreshFarms Wholesale",
            daily_delivery_capacity=10,
        )

        self.menu_item = MenuItem.objects.create(
            name="Paneer Tikka Platter",
            category="Starters",
            food_type=FoodCategory.VEG,
            complexity_score=3,
            base_cost_per_plate=Decimal("220.00"),
        )
        self.booking = FunctionBooking.objects.create(
            booking_reference="SC-2026-0001",
            client=self.client_user,
            function_name="Sharma Wedding Reception",
            function_category=FunctionCategory.WEDDING,
            event_date=date(2026, 12, 25),
            start_time=time(18, 0),
            end_time=time(23, 0),
            expected_guest_count=300,
            food_category=FoodCategory.VEG,
        )

    def test_end_to_end_relational_graph(self):
        location = FunctionLocation.objects.create(
            booking=self.booking,
            venue_name="Emerald Lawn",
            address_line="12 MG Road",
            city="Bengaluru",
            latitude=Decimal("12.971599"),
            longitude=Decimal("77.594563"),
        )
        BookingMenu.objects.create(
            booking=self.booking,
            menu_item=self.menu_item,
            servings_count=300,
        )
        prediction = MLWorkforcePrediction.objects.create(
            booking=self.booking,
            predicted_head_chefs=1,
            predicted_assistant_chefs=4,
            predicted_kitchen_workers=6,
            predicted_serving_staff=12,
            explanation={"guests": "300 guests baseline"},
        )
        chef_assign = ChefAssignment.objects.create(
            booking=self.booking,
            head_chef=self.chef_profile,
            assigned_by=self.caterer,
            recommendation_score=Decimal("92.50"),
            status=AssignmentStatus.ACCEPTED,
        )
        sup_assign = SupplierAssignment.objects.create(
            booking=self.booking,
            supplier=self.supplier_profile,
            assigned_by=self.caterer,
            recommendation_score=Decimal("88.00"),
            status=AssignmentStatus.ACCEPTED,
        )
        IngredientRequirement.objects.create(
            booking=self.booking,
            ingredient_name="Paneer",
            predicted_quantity=Decimal("45.00"),
            unit="kg",
        )
        SupplierInventory.objects.create(
            supplier=self.supplier_profile,
            ingredient_name="Paneer",
            available_quantity=Decimal("100.00"),
            unit="kg",
            unit_price=Decimal("380.00"),
        )
        order = ProcurementOrder.objects.create(
            order_number="PO-2026-0001",
            booking=self.booking,
            supplier=self.supplier_profile,
            supplier_assignment=sup_assign,
            items_summary=[{"ingredient": "Paneer", "qty": 45, "unit": "kg"}],
            total_amount=Decimal("17100.00"),
        )
        tracking = DeliveryTracking.objects.create(
            procurement_order=order,
            driver_name="Ramesh",
            is_location_sharing_enabled=False,
        )
        progress = EventProgress.objects.create(
            booking=self.booking,
            stage_number=EventStage.BOOKING_SUBMITTED,
            stage_name=EventStage.BOOKING_SUBMITTED.label,
            updated_by=self.client_user,
        )
        notif = Notification.objects.create(
            recipient=self.chef_user,
            booking=self.booking,
            title="New Duty",
            message="You were assigned to SC-2026-0001",
        )
        payment = Payment.objects.create(
            booking=self.booking,
            payer=self.client_user,
            amount=Decimal("25000.00"),
            transaction_reference="TXN-0001",
        )
        review = Review.objects.create(
            booking=self.booking,
            client=self.client_user,
            overall_rating=5,
            comment="Seamless service!",
        )
        audit = AuditLog.objects.create(
            actor=self.caterer,
            action="BOOKING_CREATED_TEST",
            target_model="FunctionBooking",
            target_id=str(self.booking.id),
        )

        self.assertEqual(location.booking, self.booking)
        self.assertEqual(self.booking.menu_items.count(), 1)
        self.assertEqual(prediction.predicted_serving_staff, 12)
        self.assertEqual(chef_assign.status, AssignmentStatus.ACCEPTED)
        self.assertFalse(tracking.is_location_sharing_enabled)
        self.assertEqual(progress.stage_number, 1)
        self.assertFalse(notif.is_read)
        self.assertEqual(payment.amount, Decimal("25000.00"))
        self.assertEqual(review.overall_rating, 5)
        self.assertEqual(audit.actor, self.caterer)

    def test_booking_invalid_time_window_rejected_by_db(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                FunctionBooking.objects.create(
                    booking_reference="SC-2026-BAD1",
                    client=self.client_user,
                    function_name="Invalid Time Event",
                    event_date=date(2026, 12, 26),
                    start_time=time(20, 0),
                    end_time=time(18, 0),
                    expected_guest_count=50,
                )

    def test_duplicate_active_chef_assignment_rejected_by_db(self):
        ChefAssignment.objects.create(
            booking=self.booking,
            head_chef=self.chef_profile,
            assigned_by=self.caterer,
            status=AssignmentStatus.PENDING_RESPONSE,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ChefAssignment.objects.create(
                    booking=self.booking,
                    head_chef=self.chef_profile,
                    assigned_by=self.caterer,
                    status=AssignmentStatus.ACCEPTED,
                )

    def test_duplicate_stage_rejected_by_db(self):
        EventProgress.objects.create(
            booking=self.booking,
            stage_number=1,
            stage_name="Booking Submitted",
            updated_by=self.client_user,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EventProgress.objects.create(
                    booking=self.booking,
                    stage_number=1,
                    stage_name="Booking Submitted",
                    updated_by=self.client_user,
                )
