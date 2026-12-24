"""Which email domains are a company's own, and so which records only its own team has seen ("internal").

A record is internal when everyone who sent or received it is at one of the company's domains. Records typed into
Threadline (notes, actions, uploads) are internal too. When the app can't tell, it says internal: the label is a
warning against quoting private discussion to the other side, so erring towards it is the safe way round.
"""
from email.utils import getaddresses

from projects.models import MailboxConnection

# Addresses at these domains belong to people, not companies, so they never make a domain the company's own.
PUBLIC_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "yahoo.com", "icloud.com",
    "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "yandex.com", "zoho.com",
}


def domain_of(address):
    return address.rsplit("@", 1)[-1].strip().lower() if "@" in address else ""


def suggested_domains(company):
    """The domains of the company's members' mailbox addresses, leaving out public email providers."""
    addresses = MailboxConnection.objects.filter(user__company=company).values_list("address", flat=True)
    return sorted({domain_of(a) for a in addresses if domain_of(a) and domain_of(a) not in PUBLIC_DOMAINS})


def company_addresses(company):
    """Members' own mailbox addresses. They're the company's people even at a public provider, such as gmail.com."""
    return {a.lower() for a in MailboxConnection.objects.filter(user__company=company).values_list("address", flat=True)}


def company_domains(company):
    """The saved list, or the suggestion while none has been saved."""
    # Public providers never count, even if one was saved before they were refused.
    return [d for d in company.email_domains if d not in PUBLIC_DOMAINS] or suggested_domains(company)


def _people(email):
    people = email.from_to_cc or {}
    listed = [people.get("from", "")]
    for field in ("to", "cc"):
        value = people.get(field) or []
        listed += value if isinstance(value, list) else [value]
    return [address.lower() for _, address in getaddresses([p for p in listed if p]) if "@" in address]


def is_internal(item, domains, addresses=frozenset()):
    """True when only the company's own people sent and received it, or it was typed into Threadline.

    The company's people are anyone at its domains, and its members' own mailbox addresses.
    """
    email = getattr(item, "email", None)
    if email is None:
        return True
    people = _people(email)
    if not domains or not people:
        return True  # Can't tell, so say internal.
    return all(domain_of(address) in domains or address in addresses for address in people)
