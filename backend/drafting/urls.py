from django.urls import path

from drafting import api

urlpatterns = [
    path("events/<uuid:event_id>/drafts/", api.EventDraftsView.as_view()),
    path("payments/<uuid:payment_id>/drafts/", api.PaymentDraftsView.as_view()),
    path("variations/<uuid:variation_id>/drafts/", api.VariationDraftsView.as_view()),
    path("variations/<uuid:variation_id>/published/", api.VariationPublishedView.as_view()),
    path("items/<uuid:item_id>/responses/", api.ItemResponsesView.as_view()),
    path("drafts/<uuid:draft_id>/", api.DraftView.as_view()),
    path("drafts/<uuid:draft_id>/facts/<str:key>/", api.FactView.as_view()),
    path("drafts/<uuid:draft_id>/comments/", api.CommentsView.as_view()),
    path("drafts/<uuid:draft_id>/comments/<uuid:comment_id>/", api.CommentView.as_view()),
    path("drafts/<uuid:draft_id>/uploads/", api.UploadView.as_view()),
    path("drafts/<uuid:draft_id>/redraft/", api.RedraftView.as_view()),
    path("drafts/<uuid:draft_id>/stronger/", api.StrongerView.as_view()),
    path("drafts/<uuid:draft_id>/publish/", api.PublishView.as_view()),
    path("drafts/<uuid:draft_id>/approval/", api.DraftApprovalView.as_view()),
    path("drafts/<uuid:draft_id>/copy/", api.CopyView.as_view()),
    path("published/<uuid:publication_id>/approval/", api.PublicationApprovalView.as_view()),
    path("drafts/<uuid:draft_id>/history/", api.HistoryView.as_view()),
    path("events/<uuid:event_id>/published/", api.EventPublishedView.as_view()),
    path("payments/<uuid:payment_id>/published/", api.PaymentPublishedView.as_view()),
    path("published/<uuid:publication_id>/", api.PublicationView.as_view()),
    path("published/<uuid:publication_id>/sent-version/", api.SentVersionView.as_view()),
    path("published/<uuid:publication_id>/download/", api.DownloadView.as_view()),
    path("published/<uuid:publication_id>/download/manifest/", api.ManifestView.as_view()),
]
