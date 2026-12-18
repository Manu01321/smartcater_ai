"""URL routes for payments, financial reports, reviews, and audit logs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.reports.views import (
    AuditLogListView,
    FinancialSummaryView,
    PaymentViewSet,
    ReviewViewSet,
)

router = DefaultRouter()
router.register("payments", PaymentViewSet, basename="payments")
router.register("reviews", ReviewViewSet, basename="reviews")

urlpatterns = [
    path("financial-summary/", FinancialSummaryView.as_view(), name="financial-summary"),
    path("audit-logs/", AuditLogListView.as_view(), name="audit-logs"),
    path("", include(router.urls)),
]
