"""What has changed since the practice contract was signed: its price and date, one signed amendment, and one still to add."""
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from contracts import services as contracts
from core.simple_pdf import simple_pdf
from records import services
from records.models import AISuggestion, Attachment
from tracking import contract_changes, contract_dates, suggestions

EVENT = "Reporting and reply times, contract amendment (practice)"
FIRST = ["AMENDMENT NO. 1", "This Amendment No. 1 to the Contract Agreement is signed by the Employer and the Contractor.",
         "20.1 Reply to a claim. The Engineer shall respond to each fully detailed claim within 42 days after receiving it.",
         "All other terms of the Contract stay as they are.", "Signed for the Employer: SAMA Real Estate Development LLC. Signed for the Contractor: BuildCo Contracting LLC."]
SECOND = ["AMENDMENT NO. 2", "This Amendment No. 2 to the Contract Agreement is signed by the Employer and the Contractor.",
          "14.3 Monthly applications. The Contractor shall submit each Statement within 10 days after the end of each month.",
          "All other terms of the Contract stay as they are.", "Signed for the Employer: SAMA Real Estate Development LLC. Signed for the Contractor: BuildCo Contracting LLC."]


def seed(user, project):
    today = timezone.localdate()
    contract_changes.set_basics(user, project, "150000000", date(2027, 10, 31))
    event = services.create_event(user, project, title=EVENT, type="other", type_name="Contract terms", description="Both sides agreed to fix two reply times the contract left open.")

    # The first is in place. It gives a time the contract never did, which a manager still has to accept.
    held = contracts.upload(user, project, SimpleUploadedFile("Amendment No. 1.pdf", simple_pdf([FIRST])), amendment=True, event_id=event.pk)
    used = contracts.use(user, project, held, signed_on=(today - timedelta(days=20)).isoformat(), signed=True, read=False)  # Its date is filled in below.
    chunk = used.chunks.get(clause_refs__contains=["20.1"])
    row = contract_dates.row(project, "engineer_reply")
    row.suggested = {"state": "period", "period_days": 42, "day_basis": "calendar", "counted_from": "claim_received", "chunk_id": str(chunk.pk), "label": f"{chunk.part.name}, {chunk.heading}"[:300],
                     "quote": "The Engineer shall respond to each fully detailed claim within 42 days after receiving it", "reason": "The amendment sets a time the contract didn't."}
    row.save()

    # The second has only just arrived.
    email = services.create_manual_item(user, project, "Amendment No. 2, signed by both parties", "Please find attached Amendment No. 2, signed by both parties today.", today - timedelta(days=1))
    data = simple_pdf([SECOND])
    attachment = Attachment(item=email, filename="Amendment No. 2.pdf", content_type="application/pdf", size=len(data), sha256="", text="\n".join(SECOND), text_source="text", pages=1)
    attachment.file.save("Amendment No. 2.pdf", ContentFile(data), save=False)
    attachment.save()
    services.file_item(user, email, [event])
    suggestions.propose(event, AISuggestion.Type.AMENDMENT, sources=[{"item_id": str(email.pk), "quote": "Please find attached Amendment No. 2, signed by both parties"}],
                        reason="It says both sides signed it, and it's attached.", key=f"amendment-{email.pk}")
