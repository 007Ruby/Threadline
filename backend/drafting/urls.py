from django.urls import path

from drafting import api

urlpatterns = [
    path("events/<uuid:event_id>/drafts/", api.EventDraftsView.as_view()),
    path("items/<uuid:item_id>/responses/", api.ItemResponsesView.as_view()),
    path("drafts/<uuid:draft_id>/", api.DraftView.as_view()),
    path("drafts/<uuid:draft_id>/facts/<str:key>/", api.FactView.as_view()),
    path("drafts/<uuid:draft_id>/comments/", api.CommentsView.as_view()),
    path("drafts/<uuid:draft_id>/comments/<uuid:comment_id>/", api.CommentView.as_view()),
    path("drafts/<uuid:draft_id>/uploads/", api.UploadView.as_view()),
    path("drafts/<uuid:draft_id>/redraft/", api.RedraftView.as_view()),
    path("drafts/<uuid:draft_id>/stronger/", api.StrongerView.as_view()),
]
