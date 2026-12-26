"""Tests for the fictional VOTUSTEL Support Centre logic."""

from __future__ import annotations

import pytest

from votustel_core.support import (
    AUTOMATED_REPLY_FOOTER,
    ISSUES,
    QUEUES,
    SupportSession,
    banner_lines,
    classify_message,
    queue_by_id,
)


def test_queues_are_unique_and_named_as_fiction():
    ids = [q.id for q in QUEUES]
    assert len(ids) == len(set(ids))
    assert "outages" in ids
    assert queue_by_id("OUTAGES").id == "outages"
    with pytest.raises(ValueError):
        queue_by_id("real-customer-service")


def test_join_queue_is_seeded_bounded_and_labelled_simulated():
    a = SupportSession(seed=42).join_queue("residential")
    b = SupportSession(seed=42).join_queue("residential")
    c = SupportSession(seed=43).join_queue("residential")
    assert a == b
    assert a != c
    queue = queue_by_id("residential")
    assert 11 <= a.position <= 487
    assert queue.min_wait <= a.wait_minutes <= queue.max_wait
    assert a.reference.startswith("SIM-Q-RES-")
    assert a.simulated is True
    assert "SIMULATED" in a.notice
    assert "real support queue" in a.notice


def test_refresh_ticket_stays_positive_and_explains_change():
    session = SupportSession(seed=3)
    ticket = session.join_queue("billing")
    previous = ticket
    for _ in range(30):
        current = session.refresh_ticket(previous)
        assert current.position >= 1
        assert current.wait_minutes >= 5
        assert current.reference == ticket.reference
        assert current.simulated is True
        assert current.notice != ticket.notice
        assert (
            "moved backwards" in current.notice
            or "still mostly a queue" in current.notice
        )
        previous = current


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("hello there", "greeting"),
        ("I want to speak to a human", "human"),
        ("please cancel my plan", "cancel"),
        ("why is this bill so high", "billing"),
        ("my internet is down again", "outage"),
        ("my streaming is buffering", "slow"),
        ("I have no bars", "signal"),
        ("the cat sat on the router", "fallback"),
    ],
)
def test_classify_message(message, category):
    assert classify_message(message) == category


def test_automated_reply_is_seeded_and_always_marked_fictional():
    a = SupportSession(seed=11).automated_reply("my internet is down")
    b = SupportSession(seed=11).automated_reply("my internet is down")
    assert a == b
    assert a.endswith(AUTOMATED_REPLY_FOOTER)
    assert "Fictional automated reply" in a
    assert "real support agent" in a


def test_every_category_has_replies():
    session = SupportSession(seed=5)
    for message in (
        "hello",
        "human",
        "cancel",
        "bill",
        "outage",
        "slow",
        "signal",
        "anything else",
    ):
        reply = session.automated_reply(message)
        assert reply.endswith(AUTOMATED_REPLY_FOOTER)
        assert len(reply) > 40


def test_troubleshooting_plans_are_complete_and_satirical():
    session = SupportSession(seed=1)
    for issue in ISSUES:
        plan = session.troubleshoot(issue)
        assert plan.issue == issue
        assert plan.simulated is True
        assert "SATIRE" in plan.notice
        assert len(plan.steps) >= 5
        assert plan.closing
        text = " ".join(plan.steps).lower()
        assert "fictional" in text or "simulated" in text or "imaginary" in text
    # Real emergency advice must remain honest.
    mobile = session.troubleshoot("mobile-signal")
    assert any("000" in step for step in mobile.steps)
    no_net = session.troubleshoot("no-internet")
    assert any("real provider" in step for step in no_net.steps)
    with pytest.raises(ValueError):
        session.troubleshoot("make my real internet faster")


def test_banner_is_clear_about_satire():
    text = "\n".join(banner_lines())
    assert "SATIRE ONLY" in text
    assert "cannot open, change, or fix a real" in text
