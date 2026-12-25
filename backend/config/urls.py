from django.urls import include, path

from core.views import HealthView
from records.inbound import inbound_email
from reports.urls import project_urlpatterns as report_urls, staff_urlpatterns as review_urls

urlpatterns = [
    path("api/health/", HealthView.as_view()),
    path("api/inbound/email/<str:token>/", inbound_email),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("projects.urls")),
    path("api/items/", include("records.user_urls")),
    path("api/projects/<uuid:project_id>/", include("records.urls")),
    path("api/projects/<uuid:project_id>/", include("assistant.urls")),
    path("api/projects/<uuid:project_id>/", include("contracts.urls")),
    path("api/projects/<uuid:project_id>/", include("drafting.urls")),
    path("api/projects/<uuid:project_id>/", include("tracking.urls")),
    path("api/projects/<uuid:project_id>/", include(report_urls)),
    path("api/review/", include(review_urls)),
]
