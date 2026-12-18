"""Root URL configuration for SMARTCATER AI REST API v1."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.bookings.urls")),
    path("api/v1/ml/", include("apps.ml_engine.urls")),
    path("api/v1/workforce/", include("apps.workforce.urls")),
    path("api/v1/procurement/", include("apps.procurement.urls")),
    path("api/v1/tracking/", include("apps.tracking.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/reports/", include("apps.reports.urls")),
]
