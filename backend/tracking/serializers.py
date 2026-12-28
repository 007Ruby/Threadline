"""How tracking records are sent to the app."""
from tracking import contract_dates
from tracking.rules import BY_KEY, STARTS, sentence


def _person(user):
    return (user.display_name or user.username) if user else None


def contract_date_data(date):
    rule = BY_KEY[date.rule]
    suggested = date.suggested or {}
    data = {
        "rule": date.rule, "label": rule.label, "status": contract_dates.status(date),
        "state": date.state or None, "period_days": date.period_days, "day_basis": date.day_basis,
        "counted_from": date.counted_from or rule.start, "counted_from_label": STARTS[date.counted_from or rule.start],
        "clause": date.clause,
        "confirmed_by": _person(date.confirmed_by), "confirmed_at": date.confirmed_at, "entered_by_hand": date.entered_by_hand,
        # A person's own number of days, where the contract gives none.
        "target": {"days": date.target[0], "basis": date.target[1], "by": date.set_by} if date.target else None,
        "can_target": date.rule not in contract_dates.NO_TARGET,
        "asked_by": _person(date.asked_by), "asked_at": date.asked_at,
        "suggested": None,
    }
    if suggested:
        start = suggested.get("counted_from") or rule.start
        data["suggested"] = {
            "state": suggested.get("state"), "period_days": suggested.get("period_days"), "day_basis": suggested.get("day_basis", "calendar"),
            "counted_from": start, "counted_from_label": STARTS.get(start, start), "reason": suggested.get("reason", ""),
            "clause": {"chunk_id": suggested.get("chunk_id"), "label": suggested.get("label", ""), "quote": suggested.get("quote", "")}
            if suggested.get("quote") else None,
            "question": sentence(date.rule, suggested["period_days"], suggested.get("day_basis"), start)
            if suggested.get("state") == "period" and suggested.get("period_days") else None,
            "check": suggested.get("check"),
        }
    return data
