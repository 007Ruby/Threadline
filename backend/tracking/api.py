"""Contract dates: one row per rule, which anyone on the project can see and agree to."""
from django.db import transaction
from rest_framework.response import Response

from core.background import run_after_commit
from projects.access import ProjectAPIView, can_manage
from tracking import contract_dates
from tracking.prefill import prefill_contract_dates
from tracking.serializers import contract_date_data


def _preview(request):
    return request.query_params.get("preview") in {"1", "true"}


class ContractDatesView(ProjectAPIView):
    def get(self, request, project_id):
        rows = contract_dates.all_rows(self.project)
        return Response({"dates": [contract_date_data(date) for date in rows], "can_edit": can_manage(request.user, self.project)})


class ContractDateView(ProjectAPIView):
    def patch(self, request, project_id, rule):
        """A manager's own values. With ?preview=1, only lists the due dates that would move."""
        result = contract_dates.edit(request.user, self.project, rule, request.data, preview=_preview(request))
        return Response(result if _preview(request) else contract_date_data(result))


class AgreeView(ProjectAPIView):
    def post(self, request, project_id, rule):
        result = contract_dates.agree(request.user, self.project, rule, preview=_preview(request))
        return Response(result if _preview(request) else contract_date_data(result))


class AskManagerView(ProjectAPIView):
    def post(self, request, project_id, rule):
        return Response(contract_date_data(contract_dates.ask_manager(request.user, self.project, rule)))


class CheckContractView(ProjectAPIView):
    """Read the contract again for every rule. Confirmed rules only gain a suggested change, never a new value."""

    def post(self, request, project_id):
        if not can_manage(request.user, self.project):
            return Response({"detail": "Only a project manager can ask Threadline to read the contract again."}, status=403)
        with transaction.atomic():
            run_after_commit(prefill_contract_dates, self.project.pk)
        return Response(status=202)
