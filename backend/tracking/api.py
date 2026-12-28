"""Contract dates: one row per rule, which anyone on the project can see and agree to."""
from rest_framework import serializers
from rest_framework.response import Response

from contracts.search import current_chunks
from projects.access import ProjectAPIView, can_manage
from tracking import contract_changes, contract_dates
from tracking.prefill import read_once, reading_data, start_reading
from tracking.serializers import contract_date_data


def _preview(request):
    return request.query_params.get("preview") in {"1", "true"}


class ContractChangesView(ProjectAPIView):
    """What has changed since the contract was signed. A manager can accept or correct the signed price and completion date."""

    def get(self, request, project_id):
        return Response(contract_changes.data(self.project, request.user))

    def post(self, request, project_id):
        if not current_chunks(self.project).exists():
            raise serializers.ValidationError({"detail": "Add the signed contract first, so these can be checked against it."})
        ends = serializers.DateField(allow_null=True).run_validation(request.data.get("completion_on") or None)
        contract_changes.set_basics(request.user, self.project, request.data.get("price"), ends)
        return Response(contract_changes.data(self.project, request.user))


class ContractDatesView(ProjectAPIView):
    def get(self, request, project_id):
        read_once(self.project)
        return Response(self.data(request))

    def data(self, request):
        rows = contract_dates.all_rows(self.project)
        return {"dates": [contract_date_data(date) for date in rows], "can_edit": can_manage(request.user, self.project),
                "reading": reading_data(self.project)}


class AgreeAllView(ContractDatesView):
    """Accept every date nobody has confirmed yet, in one go. Changes to confirmed dates are still decided one by one."""

    http_method_names = ["post", "options"]

    def post(self, request, project_id):
        contract_dates.agree_all(request.user, self.project)
        return Response(self.data(request))


class ContractDateView(ProjectAPIView):
    def patch(self, request, project_id, rule):
        """A manager's own values. With ?preview=1, only lists the due dates that would move."""
        result = contract_dates.edit(request.user, self.project, rule, request.data, preview=_preview(request))
        return Response(result if _preview(request) else contract_date_data(result))


class AgreeView(ProjectAPIView):
    def post(self, request, project_id, rule):
        result = contract_dates.agree(request.user, self.project, rule, preview=_preview(request), pick=request.data.get("chunk_id"))
        return Response(result if _preview(request) else contract_date_data(result))


class AskManagerView(ProjectAPIView):
    def post(self, request, project_id, rule):
        return Response(contract_date_data(contract_dates.ask_manager(request.user, self.project, rule)))


class CheckContractView(ProjectAPIView):
    """Read the contract again for every rule. Confirmed rules only gain a suggested change, never a new value."""

    def post(self, request, project_id):
        if not can_manage(request.user, self.project):
            return Response({"detail": "Only a project manager can ask Threadline to read the contract again."}, status=403)
        start_reading(self.project)
        return Response(reading_data(self.project), status=202)
