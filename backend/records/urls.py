from django.urls import path

from records import api

urlpatterns = [
    path("events/", api.EventListView.as_view()),
    path("events/<uuid:event_id>/", api.EventDetailView.as_view()),
    path("events/<uuid:event_id>/actions/", api.EventActionView.as_view()),
    path("events/<uuid:event_id>/restore/", api.EventRestoreView.as_view()),
    path("events/<uuid:event_id>/facts/find/", api.EventFactFindView.as_view()),
    path("events/<uuid:event_id>/evidence-check/", api.EventEvidenceCheckView.as_view()),
    path("events/<uuid:event_id>/claim-pack/", api.EventClaimPackView.as_view()),
    path("facts/<uuid:fact_id>/", api.FactDecisionView.as_view()),
    path("events/<uuid:event_id>/deadlines/", api.EventDeadlineView.as_view()),
    path("events/<uuid:event_id>/suggest-due-dates/", api.EventDueDateCheckView.as_view()),
    path("deadlines/<uuid:deadline_id>/", api.DeadlineDetailView.as_view()),
    path("deadlines/<uuid:deadline_id>/source/", api.DeadlineSourceView.as_view()),
    path("due-date-suggestions/<uuid:suggestion_id>/confirm/", api.DueDateConfirmView.as_view()),
    path("due-date-suggestions/<uuid:suggestion_id>/dismiss/", api.DueDateDismissView.as_view()),
    path("items/", api.ItemListView.as_view()),
    path("items/<uuid:item_id>/", api.ItemDetailView.as_view()),
    path("items/<uuid:item_id>/link/", api.ItemLinkView.as_view()),
    path("items/<uuid:item_id>/restore/", api.ItemRestoreView.as_view()),
    path("items/<uuid:item_id>/attachments/<uuid:attachment_id>/", api.AttachmentDownloadView.as_view()),
    path("bin/", api.BinView.as_view()),
    path("items/<uuid:item_id>/relevant/", api.ItemRelevantView.as_view()),
    path("items/<uuid:item_id>/unlink/", api.ItemUnlinkView.as_view()),
    path("items/<uuid:item_id>/not-relevant/", api.ItemNotRelevantView.as_view()),
    path("items/<uuid:item_id>/privacy/", api.ItemPrivacyView.as_view()),
    path("items/<uuid:item_id>/duplicate/", api.ItemDuplicateView.as_view()),
    path("nudges/<uuid:nudge_id>/dismiss/", api.EvidenceNudgeDismissView.as_view()),
    path("brief/", api.BriefView.as_view()),
    path("calendar/", api.CalendarView.as_view()),
]
