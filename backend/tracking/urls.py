from django.urls import path

from tracking import api, trail_api

urlpatterns = [
    path("contract-dates/", api.ContractDatesView.as_view()),
    path("contract-dates/check/", api.CheckContractView.as_view()),
    path("contract-dates/<str:rule>/", api.ContractDateView.as_view()),
    path("contract-dates/<str:rule>/agree/", api.AgreeView.as_view()),
    path("contract-dates/<str:rule>/ask/", api.AskManagerView.as_view()),
    path("events/<uuid:event_id>/sent/", trail_api.EventSentView.as_view()),
    path("sent/<uuid:sent_id>/", trail_api.SentView.as_view()),
    path("events/<uuid:event_id>/milestones/", trail_api.EventMilestonesView.as_view()),
    path("milestones/<uuid:milestone_id>/", trail_api.MilestoneView.as_view()),
]
