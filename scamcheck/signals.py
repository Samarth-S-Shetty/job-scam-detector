"""Rule-based warning signs in a job message.

These run before the LLM. They are free, repeatable, and cannot be talked out of
a finding by text in the message itself.
"""

import re
from difflib import SequenceMatcher

from .models import Signal

FREE_MAIL = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "outlook.com",
    "hotmail.com", "live.com", "aol.com", "icloud.com", "proton.me",
    "protonmail.com", "gmx.com", "mail.com", "yandex.com", "rediffmail.com",
}  # fmt: skip

_EMAIL = re.compile(r"[\w.+-]+@((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)
_WEB = re.compile(r"(?:https?://|www\.)((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)
_RECIPIENT_LINE = re.compile(r"\s*(to|cc|bcc)\b", re.I)
_NEGATION = re.compile(r"\b(never|not|no|don't|won't|doesn't|cannot|without)\b[^.!?\n]*$", re.I)

# (title, detail, severity, pattern)
_RULES = [
    (
        "Asks you to pay",
        "Real employers don't charge you for a job, training, equipment or paperwork.",
        "high",
        r"\b(?:pay|send|transfer|deposit|remit)\b[^.\n]{0,50}\b(?:fees?|security deposit|refundable|registration|processing charges?)\b"
        r"|\b(?:registration|processing|training|onboarding|application|security|refundable)\s+(?:fees?|deposit|charges?)\b",
    ),
    (
        "Wants payment by gift card, crypto or wire",
        "These payments are nearly impossible to reverse, which is why scammers prefer them.",
        "high",
        r"\b(?:gift cards?|bitcoin|usdt|crypto(?:currency)?\s+(?:payment|wallet|transfer)|western union|moneygram|wire transfer)\b",
    ),
    (
        "Sends you a check to buy equipment",
        "In fake-check scams the check bounces after you have spent your own money.",
        "high",
        r"\b(?:cashier'?s?|mail|send|deposit)\b[^.\n]{0,40}\b(?:check|cheque)\b[^.\n]{0,80}\b(?:equipment|laptop|supplies|vendor|software)\b",
    ),
    (
        "Asks for sensitive details up front",
        "Bank and identity details should only be shared after a verified, signed offer.",
        "high",
        r"\b(?:send|provide|share|submit|reply with|confirm)\b[^.\n]{0,60}"
        r"\b(?:ssn|social security|bank (?:account|details)|aadhaar|pan card|passport|credit card|otp)\b",
    ),
    (
        "Offers the job without an interview",
        "Hiring someone without speaking to them is unusual for a genuine role.",
        "medium",
        r"\b(?:no interview|(?:selected |hired )?without (?:an? )?interview|(?:hired|start) immediately)\b",
    ),
    (
        "Moves the chat to a messaging app",
        "Scammers use these apps to avoid company email. Some real recruiters do too.",
        "medium",
        r"\b(?:telegram|whats\s?app|signal app|google hangouts)\b",
    ),
    (
        "Uses a shortened link",
        "A shortened link hides where it leads.",
        "medium",
        r"\b(?:bit\.ly|tinyurl\.com|t\.ly|cutt\.ly|rebrand\.ly|is\.gd)/\S+",
    ),
]
_COMPILED = [(t, d, s, re.compile(p, re.I)) for t, d, s, p in _RULES]


def base_domain(host: str) -> str:
    """`jobs.acme.co.uk` -> `acme.co.uk`. Good enough without a suffix list."""
    parts = host.lower().rstrip(".").split(".")
    second_level = {"co", "com", "org", "net", "ac", "gov", "edu"}
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in second_level else 2
    return ".".join(parts[-keep:])


def find_sender(message: str) -> re.Match | None:
    """Find the sender's address, taking care not to pick the recipient's own."""
    lines = [m for m in _EMAIL.finditer(message) if not _on_recipient_line(message, m.start())]
    for match in lines:
        line_start = message.rfind("\n", 0, match.start()) + 1
        if re.match(r"\s*(from|reply-to)\s*:", message[line_start:], re.I):
            return match
    for match in lines:
        if message[match.start() - 1 : match.start()] == "<":
            return match
    return lines[0] if len(lines) == 1 else None


def _on_recipient_line(message: str, pos: int) -> bool:
    return bool(_RECIPIENT_LINE.match(message[message.rfind("\n", 0, pos) + 1 : pos]))


def sender_domain(message: str) -> str:
    """The sender's company domain, or '' if unknown or a free mail provider."""
    match = find_sender(message)
    domain = base_domain(match.group(1)) if match else ""
    return "" if domain in FREE_MAIL else domain


def find_signals(message: str) -> list[Signal]:
    found = []
    for title, detail, severity, pattern in _COMPILED:
        for match in pattern.finditer(message):
            # "We never ask for a registration fee" is reassurance, not a demand.
            if _NEGATION.search(message[max(0, match.start() - 60) : match.start()]):
                continue
            quote = match.group(0).strip()
            found.append(Signal(title=title, detail=detail, severity=severity, quote=quote))
            break

    sender = find_sender(message)
    if sender:
        found += _check_sender(sender, message)
    return found


def _check_sender(sender: re.Match, message: str) -> list[Signal]:
    domain = base_domain(sender.group(1))
    if domain in FREE_MAIL:
        return [
            Signal(
                title="Sent from a personal email account",
                detail=f"The sender uses {domain} rather than a company address.",
                severity="medium",
                quote=sender.group(0),
            )
        ]
    for match in _WEB.finditer(message):
        site = base_domain(match.group(1))
        name, other = domain.split(".")[0], site.split(".")[0]
        if site != domain and SequenceMatcher(None, name, other).ratio() > 0.8:
            return [
                Signal(
                    title="Email and website domains don't match",
                    detail=f"The sender uses {domain} but the message links to {site}. "
                    "Check which one the company really owns.",
                    severity="medium",
                    quote=sender.group(0),
                )
            ]
    return []
