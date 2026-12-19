from rest_framework import serializers
from rest_framework.response import Response

from projects.access import ProjectAPIView
from projects.forwarding import issue_forwarding_token, stop_forwarding
from projects.models import MailboxConnection


class ForwardingSerializer(serializers.Serializer):
    address = serializers.EmailField()


class ForwardingView(ProjectAPIView):
    """Each member sets up forwarding for their own mailbox, and sees only their own."""

    def state(self):
        mailbox = MailboxConnection.objects.filter(project=self.project, user=self.request.user).first()
        return {"active": bool(mailbox and mailbox.inbound_token_hash), "address": mailbox.address if mailbox else ""}

    def get(self, request, project_id):
        return Response(self.state())

    def post(self, request, project_id):
        serializer = ForwardingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = issue_forwarding_token(request.user, self.project, serializer.validated_data["address"].lower())
        # The URL is shown once. Only its hash is kept, so a lost URL means issuing a new one.
        url = request.build_absolute_uri(f"/api/inbound/email/{token}/")
        return Response({**self.state(), "url": url}, status=201)

    def delete(self, request, project_id):
        stop_forwarding(request.user, self.project)
        return Response(self.state())
