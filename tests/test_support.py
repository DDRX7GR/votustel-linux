"""Tests for the fictional VOTUSTEL Support Centre logic."""

from __future__ import annotations

import inspect

import pytest

from votustel_core import support as support_module
from votustel_core.support import (
    AUTOMATED_REPLY_FOOTER,
    ISSUES,
    POINT_NEMO_AGENT_STATUS_LINES,
    POINT_NEMO_DROPPED,
    POINT_NEMO_HANG_UP,
    POINT_NEMO_LABEL,
    POINT_NEMO_NOTICE,
    POINT_NEMO_PING,
    POINT_NEMO_ROUTING,
    POINT_NEMO_TITLE,
    POINT_NEMO_WAIT,
    QUEUES,
    PointNemoCall,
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


def test_point_nemo_call_screen_content_is_exact_and_simulated():
    assert POINT_NEMO_LABEL == "Call International Call Centre (Point Nemo)"
    assert POINT_NEMO_TITLE == "International Call Centre (Point Nemo) (Simulated)"
    assert POINT_NEMO_ROUTING == (
        "Routing via submarine cable to Point Nemo (2,688 km from nearest land)..."
    )
    assert POINT_NEMO_PING == "Ping: 99,999 ms (Deep Sea Buoy Relay) | Signal: 0.0001 Bars"
    assert POINT_NEMO_WAIT == (
        "Estimated Wait Time: 47 days, 12 hours — Your call is very important to us."
    )
    assert POINT_NEMO_DROPPED == "Call Dropped (Error: Whale Interference)"
    assert POINT_NEMO_HANG_UP == "Hang Up / Close"
    assert "Please hold while an agent swims to the router..." in POINT_NEMO_AGENT_STATUS_LINES
    assert "(Simulated)" in POINT_NEMO_NOTICE
    assert "Nothing was dialled" in POINT_NEMO_NOTICE

    call = SupportSession(seed=1).call_point_nemo()
    assert isinstance(call, PointNemoCall)
    assert call.simulated is True
    assert "(Simulated)" in call.title
    assert "(Simulated)" in call.notice
    assert call.routing == POINT_NEMO_ROUTING
    assert call.ping == POINT_NEMO_PING
    assert call.wait == POINT_NEMO_WAIT
    assert call.dropped == POINT_NEMO_DROPPED
    assert call.hang_up_label == POINT_NEMO_HANG_UP
    assert call.agent_status in POINT_NEMO_AGENT_STATUS_LINES
    data = call.to_dict()
    assert data["simulated"] is True
    assert data["agent_status"] == call.agent_status
    assert data["dropped"] == "Call Dropped (Error: Whale Interference)"


def test_point_nemo_agent_status_is_seeded_and_random():
    first = SupportSession(seed=7).call_point_nemo()
    again = SupportSession(seed=7).call_point_nemo()
    assert first == again
    statuses = {
        SupportSession(seed=seed).call_point_nemo().agent_status for seed in range(40)
    }
    assert len(statuses) > 1
    assert statuses <= set(POINT_NEMO_AGENT_STATUS_LINES)


def test_point_nemo_easter_egg_uses_no_network_or_process():
    source = inspect.getsource(support_module)
    for forbidden in ("socket", "urllib", "subprocess", "pkexec", "http://", "https://"):
        assert forbidden not in source, f"support.py must not use {forbidden}"
