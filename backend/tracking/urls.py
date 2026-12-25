from django.urls import path

from tracking import api

urlpatterns = [
    path("contract-dates/", api.ContractDatesView.as_view()),
    path("contract-dates/check/", api.CheckContractView.as_view()),
    path("contract-dates/<str:rule>/", api.ContractDateView.as_view()),
    path("contract-dates/<str:rule>/agree/", api.AgreeView.as_view()),
    path("contract-dates/<str:rule>/ask/", api.AskManagerView.as_view()),
]
