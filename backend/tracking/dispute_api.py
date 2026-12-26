"""How this project's contract settles a dispute: read it, accept the AI's reading, or enter it by hand."""
from rest_framework.response import Response

from projects.access import ProjectAPIView
from tracking import dispute_route
from tracking.prefill import read_once


class DisputeRouteView(ProjectAPIView):
    def get(self, request, project_id):
        read_once(self.project)
        return Response(dispute_route.data(self.project, request.user))

    def patch(self, request, project_id):
        given = request.data
        dispute_route.edit(request.user, self.project, given.get("steps"), given.get("decider"), given.get("final"))
        return Response(dispute_route.data(self.project, request.user))


class AgreeRouteView(ProjectAPIView):
    def post(self, request, project_id):
        dispute_route.agree(request.user, self.project)
        return Response(dispute_route.data(self.project, request.user))
