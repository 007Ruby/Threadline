from django.core.exceptions import ValidationError
from rest_framework import serializers

from records.duplicates import find_duplicate
from records.event_types import label
from records.visibility import can_see
from records.models import Deadline, Event, Item
from records.selectors import item_tab


class EventSerializer(serializers.ModelSerializer):
    # Once chosen, a type can be changed but never emptied.
    type = serializers.ChoiceField(choices=Event.Type.choices, required=False)
    type_label = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = Event
        fields = ["id", "title", "description", "type", "type_label", "type_name", "occurred_on", "aware_on", "notice_not_needed", "first_step_not_needed",
                  "status", "binned_at"]
        read_only_fields = ["id", "binned_at"]


class EventSummarySerializer(EventSerializer):
    item_count = serializers.IntegerField(read_only=True)
    last_activity = serializers.DateTimeField(read_only=True)
    next_due = serializers.DateField(read_only=True)
    next_due_id = serializers.UUIDField(read_only=True)
    suggestion_count = serializers.IntegerField(read_only=True)
    where = serializers.SerializerMethodField()

    def get_where(self, event):
        """"In dispute" for any event, or where a variation is at, such as "Not agreed"."""
        if getattr(event, "in_dispute", False):
            return "In dispute"
        if event.type != Event.Type.VARIATION:
            return ""
        from tracking import variations  # Imported here: tracking builds on records.

        return variations.status(event.variation)

    class Meta(EventSerializer.Meta):
        fields = EventSerializer.Meta.fields + [
            "item_count", "last_activity", "next_due", "next_due_id", "suggestion_count", "where",
        ]


class ProjectEventField(serializers.Field):
    """Accept an event ID only from the current project. Others look nonexistent."""

    def to_internal_value(self, value):
        try:
            # Binned events can't be chosen. Restore one from the Bin first.
            # A payment's file can be chosen too: payment emails belong to their payment.
            return Event.files.get(pk=value, project=self.context["project"], binned_at__isnull=True)
        except (Event.DoesNotExist, ValueError, TypeError, ValidationError) as error:
            raise serializers.ValidationError("This event doesn't exist.") from error


class ItemWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=500)
    body = serializers.CharField(required=False, allow_blank=True, default="")
    occurred_on = serializers.DateField()


class EventCreateSerializer(EventSerializer):
    # Every new event says what caused it. A suggestion can leave it open, but a person can't.
    type = serializers.ChoiceField(choices=Event.Type.choices)
    # Set when the event comes from a suggested new event, so the suggestion is recorded as followed.
    suggestion_id = serializers.UUIDField(required=False, write_only=True)
    # What's known about a change to the work. Only used when the type is Variation.
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True, write_only=True)
    in_writing = serializers.BooleanField(required=False, write_only=True)
    instructed_on = serializers.DateField(required=False, allow_null=True, write_only=True)
    began = serializers.ChoiceField(choices=["instructed", "noticed", "requested"], required=False, write_only=True)

    class Meta(EventSerializer.Meta):
        fields = EventSerializer.Meta.fields + ["suggestion_id", "reference", "in_writing", "instructed_on", "began"]


def _suggested_events(suggestion):
    """Every event an existing-event suggestion names, main one first, skipping any deleted since."""
    if suggestion.type != "existing_event":
        return []
    ids = suggestion.payload.get("event_ids") or ([str(suggestion.event_id)] if suggestion.event_id else [])
    titles = dict(Event.files.filter(pk__in=ids, project_id=suggestion.project_id).values_list("pk", "title"))
    titles = {str(key): value for key, value in titles.items()}
    return [{"id": event_id, "title": titles[event_id]} for event_id in ids if event_id in titles]


# The inbox shows this much of an attachment's text. All of it is still given to the AI.
MAX_ATTACHMENT_TEXT = 20_000


class ItemSerializer(serializers.ModelSerializer):
    occurred_on = serializers.SerializerMethodField()
    event_id = serializers.SerializerMethodField()
    event_title = serializers.CharField(source="active_event_title", read_only=True)
    tab = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    suggestion = serializers.SerializerMethodField()
    events = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = [
            "id", "type", "title", "body", "occurred_on", "added_at", "event_id", "event_title", "tab", "email", "suggestion",
            "not_relevant", "events", "files", "suspicious_reason", "held", "references", "private", "owner", "mine",
            "duplicate", "duplicate_of", "project_id", "project_name",
        ]

    held = serializers.SerializerMethodField()

    def get_held(self, item):
        """The words that seem written to the AI, until someone has looked at it."""
        return item.held_for if item.held_for and item.looked_at is None else ""

    duplicate = serializers.SerializerMethodField()
    duplicate_of = serializers.SerializerMethodField()
    # Which project the item is in. The person's inbox also lists their emails waiting for a project and their
    # Not relevant emails from every project, so the app needs to know where each one lives.
    project_id = serializers.UUIDField(read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)

    def get_duplicate(self, item):
        """A visible item this unfiled email copies, so its owner can decide whether to file it anyway."""
        request = self.context.get("request")
        detail = getattr(item, "email", None)
        if request is None or item.duplicate_of_id or getattr(item, "active_event_id", None):
            return None
        if detail is None or detail.direction != "received":
            return None
        return find_duplicate(item, request.user)

    def get_duplicate_of(self, item):
        """What the owner marked this a copy of, if they can still see it."""
        request = self.context.get("request")
        if not item.duplicate_of_id or request is None or not can_see(request.user, item.duplicate_of):
            return None
        return {"item_id": str(item.duplicate_of_id), "title": item.duplicate_of.title}

    owner = serializers.SerializerMethodField()
    mine = serializers.SerializerMethodField()

    def get_owner(self, item):
        user = item.owner
        return (user.display_name or user.username) if user else ""

    def get_mine(self, item):
        """Whether the person asking owns it. Only the owner changes where it's filed or who sees it."""
        request = self.context.get("request")
        return bool(request and item.owner_id == request.user.pk)

    files = serializers.SerializerMethodField()

    def get_files(self, item):
        """Attachments as kept, with the text read from each. The file itself downloads through its own address."""
        return [
            {
                "id": str(a.pk), "filename": a.filename, "size": a.size, "text_source": a.text_source,
                "text": a.text[:MAX_ATTACHMENT_TEXT], "truncated": len(a.text) > MAX_ATTACHMENT_TEXT,
            }
            for a in item.attachments.all()
        ]

    def get_events(self, item):
        """Every event the item is filed under. event_id and event_title stay as the first, for older screens."""
        return [{"id": str(link.event_id), "title": link.event.title} for link in getattr(item, "active_links", [])]

    def get_email(self, item):
        detail = getattr(item, "email", None) if item.type == Item.Type.EMAIL else None
        if detail is None:
            return None
        people = detail.from_to_cc
        return {
            "direction": detail.direction, "from": people.get("from", ""), "to": people.get("to", []),
            "cc": people.get("cc", []), "attachments": people.get("attachments", []),
        }

    def get_suggestion(self, item):
        """The suggestion still waiting for a person, or the AI's Not relevant call while it stands."""
        for suggestion in getattr(item, "placement_suggestions", []):
            waiting = suggestion.status == "pending"
            auto_filed = suggestion.type == "not_relevant" and suggestion.decided_by_id is None and item.not_relevant
            if waiting or auto_filed:
                return {
                    "id": str(suggestion.pk), "type": suggestion.type, "reason": suggestion.reason,
                    "event_id": str(suggestion.event_id) if suggestion.event_id else None,
                    "event_title": suggestion.event.title if suggestion.event else None,
                    "title": suggestion.payload.get("title", ""), "description": suggestion.payload.get("description", ""),
                    "occurred_on": suggestion.payload.get("occurred_on"),
                    "events": _suggested_events(suggestion),
                    # What caused it, with the words that show it. Empty when the email doesn't say, so a person picks.
                    "cause": suggestion.payload.get("type"), "cause_label": label(suggestion.payload.get("type"), suggestion.payload.get("type_name", "")),
                    "cause_name": suggestion.payload.get("type_name", ""), "cause_quote": suggestion.payload.get("type_quote", ""),
                    "in_writing": suggestion.payload.get("in_writing", True), "began": suggestion.payload.get("began", "instructed"),
                }
        return None

    def get_occurred_on(self, item):
        return item.day

    def get_event_id(self, item):
        return str(item.active_event_id) if item.active_event_id else None

    def get_tab(self, item):
        return item_tab(item)


class LinkSerializer(serializers.Serializer):
    """One event (moves the record there) or several (files it under exactly those)."""

    event_id = ProjectEventField(required=False)
    event_ids = serializers.ListField(child=ProjectEventField(), required=False, max_length=20)
    # "Keep private". Left out, the item keeps its current setting; a newly filed item is shared.
    private = serializers.BooleanField(required=False)

    def validate(self, data):
        events = data.get("event_ids") or ([data["event_id"]] if "event_id" in data else [])
        if not events:
            raise serializers.ValidationError("Choose at least one event.")
        return {"events": list({event.pk: event for event in events}.values()), "private": data.get("private")}


class PrivacySerializer(serializers.Serializer):
    private = serializers.BooleanField()


class DuplicateSerializer(serializers.Serializer):
    of = serializers.UUIDField()



class UnlinkSerializer(serializers.Serializer):
    # Optional: remove from this event only. Without it, the record leaves every event.
    event_id = ProjectEventField(required=False)


class DeadlineCreateSerializer(serializers.ModelSerializer):
    # Optional: the record on this event that starts the period.
    source_item_id = serializers.UUIDField(required=False, write_only=True)

    class Meta:
        model = Deadline
        fields = ["action", "start_date", "period_days", "day_basis", "source_item_id"]


class DueDateChangesSerializer(serializers.ModelSerializer):
    """Details a person may change before confirming a suggested due date."""

    class Meta:
        model = Deadline
        fields = ["action", "start_date", "period_days", "day_basis"]
        extra_kwargs = {field: {"required": False} for field in fields}


class DeadlineUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Deadline
        fields = ["action", "start_date", "period_days", "day_basis", "status", "status_reason", "due_date_override", "override_reason"]
        extra_kwargs = {field: {"required": False} for field in fields}


class DeadlineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Deadline
        fields = [
            "id", "action", "start_date", "period_days", "day_basis", "due_date", "status", "status_reason",
            "calculated_due_date", "due_date_override", "override_reason",
        ]
