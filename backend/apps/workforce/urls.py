"""URL routes for workforce recommendations and assignments."""

from django.urls import path

from apps.workforce.views import (
    BookingRecommendationsView,
    ChefAssignmentListCreateView,
    ChefLocationUpdateView,
    RespondChefAssignmentView,
    RespondSupplierAssignmentView,
    SupplierAssignmentListCreateView,
)

urlpatterns = [
    path("bookings/<uuid:booking_id>/recommendations/", BookingRecommendationsView.as_view(), name="workforce-recommendations"),
    path("assignments/chef/", ChefAssignmentListCreateView.as_view(), name="chef-assignments"),
    path("assignments/chef/<uuid:pk>/respond/", RespondChefAssignmentView.as_view(), name="chef-assignment-respond"),
    path("assignments/chef/<uuid:pk>/location/", ChefLocationUpdateView.as_view(), name="chef-assignment-location"),
    path("assignments/supplier/", SupplierAssignmentListCreateView.as_view(), name="supplier-assignments"),
    path("assignments/supplier/<uuid:pk>/respond/", RespondSupplierAssignmentView.as_view(), name="supplier-assignment-respond"),
]
