from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from assistant import services
from assistant.models import Note
from projects.access import ProjectAPIView


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Note
        fields = ["id", "note_type", "text"]
        read_only_fields = ["id"]


class NoteUpdateSerializer(serializers.Serializer):
    text = serializers.CharField()


def visible_notes(project, user):
    """This project's statements, plus only this user's own preferences, which are the same in all their projects."""
    return Note.objects.filter(
        Q(note_type=Note.NoteType.CONTRACT_STATEMENT, project=project) | Q(note_type=Note.NoteType.PREFERENCE, user=user)
    )


class NoteListView(ProjectAPIView):
    def get(self, request, project_id):
        notes = visible_notes(self.project, request.user).order_by("created_at")
        return Response(NoteSerializer(notes, many=True).data)

    def post(self, request, project_id):
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = services.create_note(request.user, self.project, **serializer.validated_data)
        return Response(NoteSerializer(note).data, status=201)


class NoteDetailView(ProjectAPIView):
    def get_note(self, note_id):
        return get_object_or_404(visible_notes(self.project, self.request.user), pk=note_id)

    def patch(self, request, project_id, note_id):
        serializer = NoteUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = services.update_note(request.user, self.get_note(note_id), serializer.validated_data["text"])
        return Response(NoteSerializer(note).data)

    def delete(self, request, project_id, note_id):
        services.delete_note(request.user, self.get_note(note_id))
        return Response(status=204)
