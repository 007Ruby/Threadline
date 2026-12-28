from django.urls import path

from contracts import api

urlpatterns = [
    path("contract/", api.ContractView.as_view()),
    path("contract/order/", api.PartOrderView.as_view()),
    path("contract/upload/", api.ContractUploadView.as_view()),
    path("contract/uploads/<uuid:version_id>/<slug:action>/", api.ContractCheckView.as_view()),
    path("contract/text/", api.ContractTextView.as_view()),
]
