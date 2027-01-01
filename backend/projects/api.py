from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from projects import services
from projects.access import get_manageable_project, get_member_project
from projects.models import Project, ProjectMembership
from projects.serializers import AddMemberSerializer, MembershipSerializer, ProjectSerializer


class ProjectListView(APIView):
    def get(self, request):
        # Projects the user belongs to, from any company. Administrators also see their company's.
        projects = Project.objects.live().filter(memberships__user=request.user)
        if request.user.role == User.Role.ADMIN:
            projects = projects | Project.objects.live().for_company(request.user.company)
        projects = projects.distinct()
        serializer = ProjectSerializer(projects.order_by("name"), many=True, context={"request": request})
        return Response(serializer.data)

    def post(self, request):
        serializer = ProjectSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        project = services.create_project(request.user, **serializer.validated_data)
        return Response(ProjectSerializer(project, context={"request": request}).data, status=201)


class ProjectDetailView(APIView):
    def get(self, request, project_id):
        project = get_member_project(request.user, project_id)
        return Response(ProjectSerializer(project, context={"request": request}).data)

    def patch(self, request, project_id):
        project = get_manageable_project(request.user, project_id)
        serializer = ProjectSerializer(project, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        project = services.update_project(request.user, project, **serializer.validated_data)
        return Response(ProjectSerializer(project, context={"request": request}).data)

    def delete(self, request, project_id):
        services.delete_project(request.user, get_manageable_project(request.user, project_id))
        return Response(status=204)


class DeletedProjectListView(APIView):
    """Deleted projects the person could restore: ones they manage, or any of their company's for an administrator."""

    def get(self, request):
        mine = Q(memberships__user=request.user, memberships__role=ProjectMembership.Role.MANAGER)
        if request.user.role == User.Role.ADMIN:
            mine |= Q(company=request.user.company)
        projects = Project.objects.filter(mine, deleted_at__isnull=False).select_related("deleted_by").distinct()
        return Response([
            {
                "id": str(project.pk), "name": project.name, "deleted_at": project.deleted_at,
                "deleted_by": (project.deleted_by.display_name or project.deleted_by.username) if project.deleted_by else "",
            }
            for project in projects.order_by("-deleted_at")
        ])


class RestoreProjectView(APIView):
    def post(self, request, project_id):
        project = services.restore_project(request.user, get_manageable_project(request.user, project_id, deleted=True))
        return Response(ProjectSerializer(project, context={"request": request}).data)


class MemberListView(APIView):
    def get(self, request, project_id):
        project = get_manageable_project(request.user, project_id)
        memberships = project.memberships.select_related("user").order_by("user__display_name")
        return Response(MembershipSerializer(memberships, many=True).data)

    def post(self, request, project_id):
        project = get_manageable_project(request.user, project_id)
        context = {"project": project}
        serializer = AddMemberSerializer(data=request.data, context=context)
        serializer.is_valid(raise_exception=True)
        membership = services.add_member(
            request.user, project, context["user_to_add"], serializer.validated_data["role"]
        )
        return Response(MembershipSerializer(membership).data, status=201)


class MemberDetailView(APIView):
    def delete(self, request, project_id, membership_id):
        project = get_manageable_project(request.user, project_id)
        membership = get_object_or_404(ProjectMembership, pk=membership_id, project=project)
        services.remove_member(request.user, membership)
        return Response(status=204)
