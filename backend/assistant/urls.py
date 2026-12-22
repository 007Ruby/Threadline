from django.urls import path

from assistant import api, chat_api

urlpatterns = [
    path("notes/", api.NoteListView.as_view()),
    path("notes/<uuid:note_id>/", api.NoteDetailView.as_view()),
    path("chats/", chat_api.ThreadListView.as_view()),
    path("chats/<uuid:thread_id>/", chat_api.ThreadDetailView.as_view()),
    path("chats/messages/<uuid:message_id>/rating/", chat_api.MessageRatingView.as_view()),
]
