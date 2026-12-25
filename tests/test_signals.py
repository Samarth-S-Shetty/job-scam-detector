import html
import re
from pathlib import Path

import pytest

from scamcheck.signals import base_domain, find_signals, sender_domain


def titles(message):
    return {s.title for s in find_signals(message)}


@pytest.mark.parametrize(
    ("message", "title"),
    [
        ("Please pay the registration fee today", "Asks you to pay"),
        ("A refundable security deposit of $200 is required", "Asks you to pay"),
        ("Buy two gift cards", "Wants payment by gift card, crypto or wire"),
        ("We will mail you a check to buy your laptop", "Sends you a check to buy equipment"),
        ("Reply with your bank account number", "Asks for sensitive details up front"),
        ("You are selected without interview", "Offers the job without an interview"),
        ("Message me on WhatsApp", "Moves the chat to a messaging app"),
        ("Apply at https://bit.ly/abc123", "Uses a shortened link"),
        ("From: HR <acme.hr@gmail.com>", "Sent from a personal email account"),
        (
            "From: Jo <jo@acme-staffing.com>\nwww.acmestaffing.com",
            "Email and website domains don't match",
        ),
    ],
)
def test_detects(message, title):
    assert title in titles(message)


@pytest.mark.parametrize(
    "message",
    [
        "",
        "We never ask for a registration fee.",
        "From: Jo <jo@acme.com>\nTo: me@gmail.com\nSee https://careers.acme.com and linkedin.com",
        "Send your most updated resume and expected rate.",
        "You will build crypto trading systems and check equipment logs.",
        "We offer training and onboarding. Interviews start next week.",
    ],
)
def test_ignores_normal_text(message):
    assert find_signals(message) == []


def test_negation_does_not_hide_a_later_demand():
    assert "Asks you to pay" in titles("There is no registration fee. Just pay the training fee.")


def test_quotes_are_verbatim():
    message = "Hi 👋 PAY the Registration Fee now on Telegram"
    assert all(s.quote in message for s in find_signals(message))


def test_sender_domain():
    assert sender_domain("From: Jo <jo@mail.acme.co.uk>") == "acme.co.uk"
    assert sender_domain("To: Me <me@corp.com>\nJo <jo@acme.com>") == "acme.com"
    assert sender_domain("From: x@gmail.com") == ""
    assert sender_domain("a@one.com or b@two.com") == ""


def test_base_domain():
    assert base_domain("jobs.acme.com") == "acme.com"
    assert base_domain("acme.io") == "acme.io"


def test_homepage_example_highlights_what_the_rules_find():
    page = (Path(__file__).parent.parent / "static/index.html").read_text(encoding="utf-8")
    example = re.search(r'id="example-text">(.*?)</blockquote>', page, re.S).group(1)
    marked = {html.unescape(m) for m in re.findall(r"<mark>(.*?)</mark>", example, re.S)}
    message = html.unescape(re.sub(r"</?mark>", "", example))
    assert {s.quote for s in find_signals(message)} == marked
