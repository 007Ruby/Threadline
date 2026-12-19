"""Simple checks for emails that look like phishing. They back up the AI's own judgement, and never depend on it.

An email is flagged when it pretends to be a well-known service from another domain while asking the reader to sign
in or follow a link, or when it pairs a link to a different domain with a request to sign in and pressure to act.
"""
import re
from email.utils import parseaddr

# Services often impersonated, and the domains their real emails come from.
BRANDS = {
    "docusign": ("docusign.com", "docusign.net"),
    "microsoft": ("microsoft.com", "microsoftonline.com", "office.com"),
    "outlook": ("microsoft.com", "outlook.com"),
    "office 365": ("microsoft.com", "office.com"),
    "dropbox": ("dropbox.com",),
    "wetransfer": ("wetransfer.com",),
    "dhl": ("dhl.com",),
    "aramex": ("aramex.com",),
}
SIGN_IN = re.compile(r"\b(sign in|log ?in|verify your|confirm your (?:account|details)|password|review and sign)\b", re.I)
PRESSURE = re.compile(r"\b(within \d+ hours|immediately|urgent|will be (?:cancelled|canceled|suspended|deleted)|final notice|expires? today)\b", re.I)
LINK = re.compile(r"https?://([a-z0-9.-]+\.[a-z]{2,})|\b(?:at|visit|go to)\s+((?:[a-z0-9-]+\.)+[a-z]{2,})\b", re.I)


def _domain(address):
    return parseaddr(address)[1].rsplit("@", 1)[-1].lower()


def _same_site(domain, sender_domain):
    return domain == sender_domain or domain.endswith("." + sender_domain) or sender_domain.endswith("." + domain)


def check(sender, subject, body):
    """A one-sentence reason when the email looks like phishing, or an empty string."""
    sender_domain = _domain(sender)
    text = f"{subject}\n{body}"
    links = {(a or b).lower() for a, b in LINK.findall(text)}
    foreign = sorted(domain for domain in links if not _same_site(domain, sender_domain))
    name_and_subject = f"{parseaddr(sender)[0]} {subject}".lower()
    for brand, domains in BRANDS.items():
        if brand in name_and_subject and not any(_same_site(sender_domain, real) for real in domains):
            if foreign or SIGN_IN.search(text):
                return f"It claims to be from {brand.title()} but was sent from {sender_domain or 'an unknown address'}."
    if foreign and SIGN_IN.search(text) and PRESSURE.search(text):
        return f"It pressures you to sign in quickly through a link to {foreign[0]}, which isn't the sender's domain."
    return ""
