from django.contrib.auth import get_user_model
from rest_framework import serializers

from accounts.models import normalize_username

from projects.access import can_manage
from projects.models import Project, ProjectMembership


class ProjectSerializer(serializers.ModelSerializer):
    # Calculated for the requesting user, and never accepted from the request.
    my_role = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = ["id", "name", "employer_name", "contractor_name", "engineer_name", "mail_references", "currency", "my_role", "can_manage"]
        read_only_fields = ["id"]

    def get_my_role(self, project):
        membership = project.memberships.filter(user=self.context["request"].user).first()
        return membership.role if membership else None

    def get_can_manage(self, project):
        return can_manage(self.context["request"].user, project)


class MembershipSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(source="user.id")
    username = serializers.CharField(source="user.username")
    display_name = serializers.CharField(source="user.display_name")
    email = serializers.CharField(source="user.email")

    class Meta:
        model = ProjectMembership
        fields = ["id", "user_id", "username", "display_name", "email", "role"]


class AddMemberSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ProjectMembership.Role.choices, default=ProjectMembership.Role.MEMBER)
    username = serializers.CharField(max_length=30)

    def validate_username(self, value):
        from projects.policy import can_join

        user = get_user_model().objects.filter(username=normalize_username(value), is_active=True).first()
        # The same message for "doesn't exist" and "not allowed", so usernames can't be probed.
        if user is None or not can_join(user, self.context["project"]):
            raise serializers.ValidationError("No account with this username can be added.")
        self.context["user_to_add"] = user
        return value
