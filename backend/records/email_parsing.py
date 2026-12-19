"""Read a raw email (.eml / MIME) into the fields Threadline stores. Uses only Python's standard library."""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone as dt_timezone
from email import policy
from email.parser import BytesParser
from email.utils import formataddr, getaddresses, parsedate_to_datetime
from html.parser import HTMLParser

MAX_BODY_CHARS = 100_000
MESSAGE_ID = re.compile(r"<([^<>\s]+)>")


class UnreadableEmail(Exception):
    pass


@dataclass
class ParsedEmail:
    message_id: str
    subject: str
    sender: str
    sender_address: str
    to: list[str]
    cc: list[str]
    sent_at: datetime
    body: str
    # Message IDs this email replies to, nearest first.
    replies_to: list[str] = field(default_factory=list)
    attachments: list[str] = field(default_factory=list)
    # The attachments themselves: (file name, content type, bytes).
    attachment_files: list[tuple[str, str, bytes]] = field(default_factory=list)


class _TextFromHtml(HTMLParser):
    """Keeps the words of an HTML email. Scripts and styles are dropped, never run."""

    BLOCKS = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
    SKIP = {"script", "style", "head"}

    def __init__(self):
        super().__init__()
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html):
    parser = _TextFromHtml()
    parser.feed(html)
    return "".join(parser.parts)


def _addresses(message, header):
    return [formataddr(pair) for pair in getaddresses([str(message.get(header, ""))]) if pair[1]]


def _body(message):
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        text = part.get_content()
    except (LookupError, UnicodeDecodeError):
        # An unknown character set: keep what can be read.
        text = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        text = html_to_text(text)
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
    return text[:MAX_BODY_CHARS]


def _sent_at(message):
    try:
        sent = parsedate_to_datetime(str(message.get("Date", "")))
    except (TypeError, ValueError, IndexError):
        return datetime.now(dt_timezone.utc)
    return sent if sent.tzinfo else sent.replace(tzinfo=dt_timezone.utc)


def parse_email(raw):
    if not raw or not raw.strip():
        raise UnreadableEmail("The email is empty.")
    message = BytesParser(policy=policy.default).parsebytes(raw)
    senders = getaddresses([str(message.get("From", ""))])
    if not senders or not senders[0][1]:
        raise UnreadableEmail("The email has no sender.")
    name, address = senders[0]
    ids = MESSAGE_ID.findall(str(message.get("Message-ID", "")))
    # Without a Message-ID, the content itself identifies the email, so a resend is still a duplicate.
    message_id = ids[0] if ids else "sha256:" + hashlib.sha256(raw).hexdigest()[:40]
    replies_to = MESSAGE_ID.findall(str(message.get("In-Reply-To", "")))
    replies_to += reversed(MESSAGE_ID.findall(str(message.get("References", ""))))
    return ParsedEmail(
        message_id=message_id[:500],
        subject=(str(message.get("Subject", "")).strip() or "(no subject)")[:500],
        sender=formataddr((name, address)),
        sender_address=address.lower(),
        to=_addresses(message, "To"),
        cc=_addresses(message, "Cc"),
        sent_at=_sent_at(message),
        body=_body(message),
        replies_to=list(dict.fromkeys(replies_to)),
        attachments=[part.get_filename() for part in message.iter_attachments() if part.get_filename()],
        attachment_files=[
            (part.get_filename(), part.get_content_type(), part.get_payload(decode=True) or b"")
            for part in message.iter_attachments() if part.get_filename()
        ],
    )
