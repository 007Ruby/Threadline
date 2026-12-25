"""Moving one of your own emails to another of your projects. Only its owner can, and only to their own projects."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from projects.models import Project
from records import project_placement
from records.models import Item


class MoveSerializer(serializers.Serializer):
    project_id = serializers.UUIDField()
    preview = serializers.BooleanField(default=False)
    # For an undo: the events the email left, to file it back under.
    relink_event_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=20)


class MoveItemView(APIView):
    def post(self, request, item_id):
        # Someone else's email is "not found", so its existence isn't revealed.
        item = get_object_or_404(Item, pk=item_id, owner=request.user, binned_at__isnull=True)
        serializer = MoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project = project_placement.member_projects(request.user).filter(pk=data["project_id"]).first()
        if project is None:
            project = get_object_or_404(Project.objects.none())
        if data["preview"]:
            return Response(project_placement.preview(request.user, item, project))
        undo = project_placement.move(request.user, item, project, relink=data["relink_event_ids"])
        return Response({"undo": undo, "project_id": str(project.pk), "project_name": project.name})
