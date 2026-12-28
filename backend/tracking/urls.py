from django.urls import path

from tracking import api, dispute_api, issue_api, payment_api, suggestion_api, trail_api, variation_api

urlpatterns = [
    path("contract-dates/", api.ContractDatesView.as_view()),
    path("contract-dates/agree-all/", api.AgreeAllView.as_view()),
    path("contract-dates/check/", api.CheckContractView.as_view()),
    path("dispute-route/", dispute_api.DisputeRouteView.as_view()),
    path("dispute-route/agree/", dispute_api.AgreeRouteView.as_view()),
    path("contract-dates/<str:rule>/", api.ContractDateView.as_view()),
    path("contract-dates/<str:rule>/agree/", api.AgreeView.as_view()),
    path("contract-dates/<str:rule>/ask/", api.AskManagerView.as_view()),
    path("events/<uuid:event_id>/sent/", trail_api.EventSentView.as_view()),
    path("sent/<uuid:sent_id>/", trail_api.SentView.as_view()),
    path("events/<uuid:event_id>/milestones/", trail_api.EventMilestonesView.as_view()),
    path("milestones/<uuid:milestone_id>/", trail_api.MilestoneView.as_view()),
    path("events/<uuid:event_id>/issues/", issue_api.EventIssuesView.as_view()),
    path("issues/<uuid:issue_id>/<str:action>/", issue_api.IssueActionView.as_view()),
    path("today/", suggestion_api.TodayView.as_view()),
    path("events/<uuid:event_id>/move-to-payment/", suggestion_api.EventMoveView.as_view()),
    path("events/<uuid:event_id>/next/", suggestion_api.EventNextView.as_view()),
    path("suggestions/<uuid:suggestion_id>/<str:action>/", suggestion_api.SuggestionActionView.as_view()),
    path("payments/", payment_api.PaymentsView.as_view()),
    path("payments/<uuid:payment_id>/", payment_api.PaymentView.as_view()),
    path("payments/<uuid:event_id>/sent/", trail_api.PaymentSentView.as_view()),
    path("payments/<uuid:event_id>/milestones/", trail_api.PaymentMilestonesView.as_view()),
    path("payments/<uuid:event_id>/actions/", payment_api.PaymentNoteView.as_view()),
    path("payments/<uuid:event_id>/deadlines/", payment_api.PaymentDueDateView.as_view()),
    path("payments/<uuid:payment_id>/receipts/<uuid:receipt_id>/", payment_api.PaymentReceiptView.as_view()),
    path("payments/<uuid:payment_id>/<str:action>/", payment_api.PaymentActionView.as_view()),
    path("events/<uuid:event_id>/variation/", variation_api.VariationView.as_view()),
    path("events/<uuid:event_id>/variation/<str:action>/", variation_api.VariationActionView.as_view()),
]
