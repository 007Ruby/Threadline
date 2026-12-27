"""Load a scenario of events, emails, actions, due dates and notes into a project.

A scenario is a module of plain data (see demo_data.py and practice_data.py). Days are counted
back from the day it loads, so the records always look recent. seed_demo and seed_practice use this.
"""
from datetime import datetime, time, timedelta, timezone as dt_timezone
from pathlib import Path

from assistant.services import create_note
from contracts.models import ContractPart
from contracts.search import current_chunks
from contracts.services import ingest_contract
from records import services
from core.simple_pdf import simple_pdf
from records.attachments import store_attachments
from records.models import AISuggestion, EmailDetail, Item
from records.quotes import quote_in
from records.references import refresh_references

CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "fixtures" / "sama_buildco_contract.pdf"


def _fill(addresses, you):
    """Put the project's own address in place of "{you}", in one address or a list of them."""
    if isinstance(addresses, list):
        return [a.replace("{you}", you) for a in addresses]
    return addresses.replace("{you}", you)


def site_photo(width=320, height=200):
    """A small real PNG (a grey site-coloured block), so the PDF can place it like any photo."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    row = b"\x00" + bytes((150, 140, 120)) * width
    raw = zlib.compress(row * height)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


class ScenarioError(Exception):
    """The scenario's data doesn't match the contract, so it was not loaded."""


def load_contract(user, project, part_priority):
    """The SAMA/BuildCo sample contract, with its parts ranked and the ranking confirmed."""
    ingest_contract(user, project, CONTRACT.read_bytes(), "SAMA / BuildCo Contract Agreement", file_path=CONTRACT.name)
    for rank, name in enumerate(part_priority, start=1):
        ContractPart.objects.filter(project=project, name=name).update(precedence_rank=rank, rank_confirmed_by=user)


class Scenario:
    def __init__(self, data, user, project, mailbox, today, id_prefix, mailboxes=None):
        """mailboxes maps an email's "owner" ("noor", say) to that person's mailbox. Emails without one are the user's."""
        self.data, self.user, self.project, self.mailbox = data, user, project, mailbox
        self.mailboxes = {"you": mailbox, **(mailboxes or {})}
        self.today, self.id_prefix = today, id_prefix
        self.events, self.items = {}, {}

    def day(self, days_ago):
        return self.today - timedelta(days=days_ago)

    def load(self):
        self.load_events()
        self.load_payments()
        self.load_emails()
        self.load_payment_steps()
        self.load_actions()
        self.load_deadlines()
        self.load_suggestions()
        for spec in self.data.NOTES:
            create_note(self.user, self.project, spec["note_type"], spec["text"])

    def load_events(self):
        for spec in self.data.EVENTS:
            self.events[spec["key"]] = services.create_event(
                self.user, self.project, title=spec["title"], description=spec["description"],
                occurred_on=self.day(spec["days_ago"]), type=spec["type"], type_name=spec.get("type_name", ""),
            )

    def load_payments(self):
        """A payment's emails are filed under the payment itself, through its file."""
        from tracking.models import Payment
        from tracking.payments import month_start

        for spec in getattr(self.data, "PAYMENTS", []):
            month = month_start(month_start(self.day(spec["statement_days_ago"])) - timedelta(days=1))
            self.events[spec["key"]] = Payment.objects.create(project=self.project, month=month).file

    def load_payment_steps(self):
        """How far a payment has got, for scenarios that say. Each step goes through the same code as the app."""
        from tracking import payments

        for spec in getattr(self.data, "PAYMENTS", []):
            if "statement" not in spec:
                continue  # Its own seed records the steps.
            payment = self.events[spec["key"]].payment
            payments.record_statement(self.user, payment, self.day(spec["statement_days_ago"]), spec["asked"], self.items[spec["statement"]])
            payments.statement_received(self.user, payment, self.day(spec["received_days_ago"]))
            payments.record_ipc(self.user, payment, self.day(spec["certified_days_ago"]), spec["certified"], spec["lines"])
            sent = spec["invoice"]
            payments.record_invoice(self.user, payment, self.day(sent["days_ago"]), number=sent["number"], amount=sent["amount"])

    def load_emails(self):
        for spec in self.data.EMAILS:
            # Without that person's mailbox (the triage evaluation, say), their history belongs to the user.
            mailbox = self.mailboxes.get(spec.get("owner", "you"), self.mailbox)
            you, owner = mailbox.address, mailbox.user
            item = Item.objects.create(
                project=self.project, owner=owner, type=Item.Type.EMAIL, title=spec["subject"], body=spec["body"],
                occurred_at=datetime.combine(self.day(spec["days_ago"]), time(9), tzinfo=dt_timezone.utc),
                responds_to=self.items.get(spec.get("responds_to")),
            )
            self.items[spec["key"]] = item
            EmailDetail.objects.create(
                item=item, mailbox=mailbox, graph_message_id=f"{self.id_prefix}-{spec['key']}", direction=spec["direction"],
                # Test emails reply to these IDs, so they join the right thread.
                internet_message_id=f"{self.id_prefix}-{spec['key']}@buildco.example",
                # "{you}" stands for the project's own address, so sent emails come from it.
                # Recipients are a list, as the real intake stores them.
                from_to_cc={"from": _fill(spec["from"], you), "to": _fill(spec["to"] if isinstance(spec["to"], list) else [spec["to"]], you)},
            )
            if spec.get("attachment"):
                name, lines = spec["attachment"]
                store_attachments(item, [(name, "application/pdf", simple_pdf([lines]))])
            refresh_references(item)
            if spec.get("event"):
                # Filed by its owner, shared unless the scenario keeps it private.
                services.file_item(owner, item, [self.events[spec["event"]]], private=bool(spec.get("private")))
            elif spec.get("not_relevant"):
                services.mark_not_relevant(owner, item)

    def load_actions(self):
        for spec in self.data.ACTIONS:
            item = services.record_action(
                self.user, self.events[spec["event"]], spec["title"], spec["body"], self.day(spec["days_ago"])
            )
            if spec.get("photo"):  # A site photo on a note typed into Threadline, for trying appendix picking.
                store_attachments(item, [(spec["photo"], "image/png", site_photo())])
            self.items[spec["title"]] = item

    def load_deadlines(self):
        for spec in self.data.DEADLINES:
            chunk = self.clause(*spec["clause"], spec["quote"])
            if spec.get("from_ai"):
                suggestion = self.suggest(spec, chunk)
                deadline = services.confirm_due_date(self.user, suggestion, start_date=self.day(spec["start_days_ago"]))
            else:
                deadline = services.add_deadline(
                    self.user, self.events[spec["event"]], action=spec["action"],
                    start_date=self.day(spec["start_days_ago"]), period_days=spec["period_days"],
                    source_item=self.items[spec["start"]], source_chunk=chunk,
                    source_label=f"{chunk.part.name}, {chunk.heading}", source_quote=spec["quote"],
                )
            if spec["status"] != "open":
                services.update_deadline(self.user, deadline, status=spec["status"])

    def load_suggestions(self):
        for spec in self.data.SUGGESTED_DUE_DATES:
            self.suggest(spec, self.clause(*spec["clause"], spec["quote"]))

    def clause(self, part_name, ref, quote):
        """Find a clause, and refuse to load a quote that isn't really in it."""
        chunk = current_chunks(self.project).filter(part__name=part_name, clause_refs__contains=[ref]).first()
        if chunk is None or not quote_in(chunk.text, quote):
            raise ScenarioError(f"The quote for {ref} isn't in {part_name}.")
        return chunk

    def suggest(self, spec, chunk):
        item = self.items[spec["start"]]
        return AISuggestion.objects.create(
            project=self.project, event=self.events[spec["event"]], item=item, type=AISuggestion.Type.DUE_DATE,
            reason=spec["reason"],
            payload={
                "action": spec["action"], "start_date": item.occurred_at.date().isoformat(),
                "period_days": spec["period_days"], "day_basis": "calendar", "chunk_id": str(chunk.pk),
                "clause_label": f"{chunk.part.name}, {chunk.heading}", "quote": spec["quote"],
            },
        )
