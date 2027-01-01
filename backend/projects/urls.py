from django.urls import path

from projects import api, forwarding_api

urlpatterns = [
    path("projects/", api.ProjectListView.as_view()),
    path("projects/deleted/", api.DeletedProjectListView.as_view()),
    path("projects/<uuid:project_id>/restore/", api.RestoreProjectView.as_view()),
    path("projects/<uuid:project_id>/", api.ProjectDetailView.as_view()),
    path("projects/<uuid:project_id>/members/", api.MemberListView.as_view()),
    path("projects/<uuid:project_id>/members/<uuid:membership_id>/", api.MemberDetailView.as_view()),
    path("projects/<uuid:project_id>/forwarding/", forwarding_api.ForwardingView.as_view()),
]
