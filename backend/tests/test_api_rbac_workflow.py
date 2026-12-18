"""End-to-end API, RBAC security, and workflow integration tests for Phase 4."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import CatererProfile, HeadChefProfile, SupplierProfile, UserRole
from apps.bookings.models import MenuItem
from apps.procurement.models import SupplierInventory

User = get_user_model()


class SmartCaterPhase4WorkflowTests(APITestCase):
    """Exercise all 4 roles, RBAC blocks, ML baseline, fallback matching, procurement, and tracking."""

    def setUp(self):
        self.caterer = User.objects.create_superuser(
            email="admin@smartcater.ai",
            password="StrongPassword123!",
            full_name="Main Caterer",
        )
        CatererProfile.objects.create(user=self.caterer, business_name="SmartCater HQ")

        self.menu_item = MenuItem.objects.create(
            name="Royal Veg Biryani",
            category="Main Course",
            food_type="VEG",
            complexity_score=3,
            base_cost_per_plate=Decimal("250.00"),
        )

    def _register_and_login(self, email: str, full_name: str, role: str, extra: dict | None = None):
        payload = {
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword123!",
            "role": role,
            **(extra or {}),
        }
        res = self.client.post("/api/v1/auth/register/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        return res.data["user"], res.data["access"], res.data["refresh"]

    def _login(self, email: str, password: str = "StrongPassword123!") -> str:
        res = self.client.post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        return res.data["access"]

    def _auth(self, token: str):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_public_caterer_registration_blocked_and_logout_blacklists_token(self):
        res = self.client.post(
            "/api/v1/auth/register/",
            {
                "email": "fakeadmin@example.com",
                "full_name": "Fake Admin",
                "password": "StrongPassword123!",
                "role": UserRole.CATERER,
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        _, access, refresh = self._register_and_login("client1@example.com", "Client One", UserRole.CLIENT)
        self._auth(access)
        logout_res = self.client.post("/api/v1/auth/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        refresh_res = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_complete_11_stage_catering_lifecycle_and_rbac_isolation(self):
        # 1. Register Client A, Client B, Head Chef 1, Head Chef 2, and Supplier 1
        _, client_a_token, _ = self._register_and_login("clienta@example.com", "Aarav Mehta", UserRole.CLIENT)
        _, client_b_token, _ = self._register_and_login("clientb@example.com", "Neha Kapoor", UserRole.CLIENT)
        chef1_user, chef1_token, _ = self._register_and_login("chef1@example.com", "Chef Vikram", UserRole.HEAD_CHEF)
        chef2_user, chef2_token, _ = self._register_and_login("chef2@example.com", "Chef Meera", UserRole.HEAD_CHEF)
        sup_user, sup_token, _ = self._register_and_login(
            "sup1@example.com",
            "GreenValley Farms",
            UserRole.SUPPLIER,
            extra={"business_name": "GreenValley Wholesale"},
        )
        caterer_token = self._login("admin@smartcater.ai")

        # Configure Chef 1, Chef 2, and Supplier 1 profiles + inventory
        chef1_profile = HeadChefProfile.objects.get(user_id=chef1_user["id"])
        chef1_profile.skills = ["VEG", "WEDDING"]
        chef1_profile.experience_years = 10
        chef1_profile.max_guest_capacity = 500
        chef1_profile.base_latitude = Decimal("12.971600")
        chef1_profile.base_longitude = Decimal("77.594600")
        chef1_profile.save()

        chef2_profile = HeadChefProfile.objects.get(user_id=chef2_user["id"])
        chef2_profile.skills = ["VEG", "Banquet"]
        chef2_profile.experience_years = 7
        chef2_profile.max_guest_capacity = 400
        chef2_profile.base_latitude = Decimal("12.980000")
        chef2_profile.base_longitude = Decimal("77.600000")
        chef2_profile.save()

        sup_profile = SupplierProfile.objects.get(user_id=sup_user["id"])
        sup_profile.base_latitude = Decimal("12.965000")
        sup_profile.base_longitude = Decimal("77.580000")
        sup_profile.save()

        self._auth(sup_token)
        inv_res = self.client.post(
            "/api/v1/procurement/inventory/",
            {
                "ingredient_name": "Basmati Rice & Grains",
                "category": "Grains",
                "available_quantity": "200.00",
                "unit": "kg",
                "unit_price": "120.00",
            },
            format="json",
        )
        self.assertEqual(inv_res.status_code, status.HTTP_201_CREATED)

        # 2. Client A creates a booking -> Stage 1
        self._auth(client_a_token)
        booking_res = self.client.post(
            "/api/v1/bookings/",
            {
                "function_name": "Mehta Anniversary Dinner",
                "function_category": "WEDDING",
                "event_date": "2026-12-28",
                "start_time": "18:00:00",
                "end_time": "22:30:00",
                "expected_guest_count": 200,
                "food_category": "VEG",
                "special_food_requirements": "Low spice options for elders",
                "additional_instructions": "Setup by 5 PM",
                "location": {
                    "venue_name": "Lotus Banquet Hall",
                    "address_line": "42 Residency Road",
                    "city": "Bengaluru",
                    "latitude": "12.971800",
                    "longitude": "77.595000",
                },
                "menus": [{"menu_item_id": str(self.menu_item.id), "servings_count": 200}],
            },
            format="json",
        )
        self.assertEqual(booking_res.status_code, status.HTTP_201_CREATED, booking_res.data)
        booking_id = booking_res.data["id"]
        self.assertEqual(booking_res.data["status"], "PENDING")
        self.assertEqual(booking_res.data["current_stage"]["stage_number"], 1)

        # 3. RBAC checks: Client A cannot self-approve or read ML predictions; Client B cannot read Client A's booking
        self.assertEqual(
            self.client.post(f"/api/v1/bookings/{booking_id}/review/", {"action": "APPROVE"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/ml/bookings/{booking_id}/prediction/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self._auth(client_b_token)
        self.assertEqual(
            self.client.get(f"/api/v1/bookings/{booking_id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # 4. Caterer approves booking -> Stage 2 + automatic ML baseline prediction (Stage 3)
        self._auth(caterer_token)
        approve_res = self.client.post(
            f"/api/v1/bookings/{booking_id}/review/",
            {"action": "APPROVE", "remarks": "Approved for execution."},
            format="json",
        )
        self.assertEqual(approve_res.status_code, status.HTTP_200_OK, approve_res.data)
        self.assertEqual(approve_res.data["status"], "APPROVED")
        self.assertEqual(approve_res.data["current_stage"]["stage_number"], 3)

        ml_res = self.client.get(f"/api/v1/ml/bookings/{booking_id}/prediction/")
        self.assertEqual(ml_res.status_code, status.HTTP_200_OK)
        self.assertIn(ml_res.data["prediction_source"], ("RULE_BASELINE", "ML_MODEL"))
        self.assertIn("factors", ml_res.data["explanation"])

        # 5. Caterer fetches recommendations and assigns Chef 1 & Supplier 1
        rec_res = self.client.get(f"/api/v1/workforce/bookings/{booking_id}/recommendations/")
        self.assertEqual(rec_res.status_code, status.HTTP_200_OK)
        self.assertEqual(rec_res.data["head_chefs"][0]["head_chef_id"], str(chef1_profile.id))
        self.assertEqual(rec_res.data["suppliers"][0]["supplier_id"], str(sup_profile.id))

        chef1_assign = self.client.post(
            "/api/v1/workforce/assignments/chef/",
            {"booking_id": booking_id, "head_chef_id": str(chef1_profile.id), "recommendation_score": "92.00"},
            format="json",
        )
        self.assertEqual(chef1_assign.status_code, status.HTTP_201_CREATED)

        sup1_assign = self.client.post(
            "/api/v1/workforce/assignments/supplier/",
            {"booking_id": booking_id, "supplier_id": str(sup_profile.id), "recommendation_score": "88.00"},
            format="json",
        )
        self.assertEqual(sup1_assign.status_code, status.HTTP_201_CREATED)

        # 6. Chef 1 rejects -> fallback returns Chef 2 -> Caterer assigns Chef 2 -> Chef 2 accepts (Stage 4)
        self._auth(chef1_token)
        rej_res = self.client.post(
            f"/api/v1/workforce/assignments/chef/{chef1_assign.data['id']}/respond/",
            {"decision": "REJECT", "note": "Family emergency"},
            format="json",
        )
        self.assertEqual(rej_res.status_code, status.HTTP_200_OK)
        self.assertEqual(rej_res.data["fallback_candidates"][0]["head_chef_id"], str(chef2_profile.id))

        self._auth(caterer_token)
        chef2_assign = self.client.post(
            "/api/v1/workforce/assignments/chef/",
            {"booking_id": booking_id, "head_chef_id": str(chef2_profile.id), "recommendation_score": "84.00"},
            format="json",
        )
        self.assertEqual(chef2_assign.status_code, status.HTTP_201_CREATED)

        self._auth(chef2_token)
        acc_chef = self.client.post(
            f"/api/v1/workforce/assignments/chef/{chef2_assign.data['id']}/respond/",
            {"decision": "ACCEPT"},
            format="json",
        )
        self.assertEqual(acc_chef.status_code, status.HTTP_200_OK)

        # 7. Supplier 1 accepts (Stage 5) -> Caterer creates order -> Supplier prepares (Stage 6) & dispatches (Stage 7)
        self._auth(sup_token)
        acc_sup = self.client.post(
            f"/api/v1/workforce/assignments/supplier/{sup1_assign.data['id']}/respond/",
            {"decision": "ACCEPT"},
            format="json",
        )
        self.assertEqual(acc_sup.status_code, status.HTTP_200_OK)

        self._auth(caterer_token)
        order_res = self.client.post(
            "/api/v1/procurement/orders/",
            {
                "booking_id": booking_id,
                "supplier_id": str(sup_profile.id),
                "items_summary": [
                    {"ingredient_name": "Basmati Rice & Grains", "quantity": "35.00", "unit": "kg", "unit_price": "120.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(order_res.status_code, status.HTTP_201_CREATED, order_res.data)
        order_id = order_res.data["id"]

        self._auth(sup_token)
        self.assertEqual(
            self.client.post(f"/api/v1/procurement/orders/{order_id}/status/", {"status": "ACCEPTED"}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/procurement/orders/{order_id}/status/", {"status": "PREPARING"}, format="json").status_code,
            status.HTTP_200_OK,
        )
        inv = SupplierInventory.objects.get(supplier=sup_profile, ingredient_name="Basmati Rice & Grains")
        self.assertEqual(inv.available_quantity, Decimal("165.00"))

        self.assertEqual(
            self.client.post(f"/api/v1/procurement/orders/{order_id}/status/", {"status": "DISPATCHED"}, format="json").status_code,
            status.HTTP_200_OK,
        )

        # Privacy check: Client sees None before sharing enabled, and sees coords once Supplier opts in
        self._auth(client_a_token)
        client_order_before = self.client.get(f"/api/v1/procurement/orders/{order_id}/")
        self.assertIsNone(client_order_before.data["delivery_tracking"]["current_latitude"])

        self._auth(sup_token)
        self.client.post(
            f"/api/v1/procurement/orders/{order_id}/location/",
            {
                "is_location_sharing_enabled": True,
                "current_latitude": "12.968000",
                "current_longitude": "77.590000",
                "driver_name": "Kiran",
            },
            format="json",
        )

        self._auth(client_a_token)
        client_order_after = self.client.get(f"/api/v1/procurement/orders/{order_id}/")
        self.assertEqual(client_order_after.data["delivery_tracking"]["current_latitude"], "12.968000")

        # 8. Head Chef 2 advances Stages 8, 9, 10; Caterer marks Stage 11 COMPLETED
        self._auth(chef2_token)
        for stage in (8, 9, 10):
            res = self.client.post(
                f"/api/v1/tracking/bookings/{booking_id}/advance-stage/",
                {"stage_number": stage},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        # Client cannot review before Stage 11
        self._auth(client_a_token)
        early_review = self.client.post(
            "/api/v1/reports/reviews/",
            {"booking": booking_id, "overall_rating": 5},
            format="json",
        )
        self.assertEqual(early_review.status_code, status.HTTP_400_BAD_REQUEST)

        self._auth(caterer_token)
        stage11 = self.client.post(
            f"/api/v1/tracking/bookings/{booking_id}/advance-stage/",
            {"stage_number": 11, "notes": "Event wrapped cleanly."},
            format="json",
        )
        self.assertEqual(stage11.status_code, status.HTTP_201_CREATED)

        # 9. Client submits review + Caterer records payment & inspects financial summary and audit logs
        self._auth(client_a_token)
        review_res = self.client.post(
            "/api/v1/reports/reviews/",
            {
                "booking": booking_id,
                "overall_rating": 5,
                "head_chef_rating": 5,
                "supplier_rating": 4,
                "comment": "Outstanding food and timely delivery!",
            },
            format="json",
        )
        self.assertEqual(review_res.status_code, status.HTTP_201_CREATED)

        self._auth(caterer_token)
        pay_res = self.client.post(
            "/api/v1/reports/payments/",
            {
                "booking": booking_id,
                "amount": "50000.00",
                "payment_type": "FINAL",
                "status": "COMPLETED",
                "transaction_reference": "PAY-SC-001",
            },
            format="json",
        )
        self.assertEqual(pay_res.status_code, status.HTTP_201_CREATED)

        fin_res = self.client.get("/api/v1/reports/financial-summary/")
        self.assertEqual(fin_res.status_code, status.HTTP_200_OK)
        self.assertEqual(fin_res.data["total_revenue_collected"], "50000.00")
        self.assertEqual(fin_res.data["total_procurement_cost"], "4200.00")

        audit_res = self.client.get("/api/v1/reports/audit-logs/")
        self.assertEqual(audit_res.status_code, status.HTTP_200_OK)
        self.assertGreater(audit_res.data["count"], 0)
