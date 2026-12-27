"""Where records live: an event or a payment. Every link to one is built here."""


def home_of(event):
    """{"kind", "id", "title", "link"} for an event, or for the payment whose file it is."""
    if event.is_payment:
        payment = event.payment
        return {"kind": "payment", "id": str(payment.pk), "title": payment.title, "link": f"/payments?payment={payment.pk}"}
    return {"kind": "event", "id": str(event.pk), "title": event.title, "link": f"/events/{event.pk}"}


def record_link(home, item_id):
    """The home's page, opened at one of its records."""
    return f"{home['link']}{'&' if '?' in home['link'] else '?'}item={item_id}"


def reference(event):
    """An event reference for the app. A payment also carries its own ID, which the app opens instead."""
    home = home_of(event)
    ref = {"id": str(event.pk), "title": event.title}
    return ref if home["kind"] == "event" else {**ref, f"{home['kind']}_id": home["id"]}
