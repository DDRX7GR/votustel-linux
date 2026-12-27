"""Votustel Support Centre: a fictional, satirical support desk.

There is no real support queue, no network service, and no AI. Everything is
generated locally from templates and a seeded random number generator so that
the humour can be tested and the app cannot mislead anyone about real support.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .identity import SATIRE_NOTICE

AUTOMATED_REPLY_FOOTER = (
    "\n\n[Fictional automated reply. No real support agent or AI saw this message.]"
)

# Support Centre easter egg: the simulated International Call Centre at Point Nemo.
# Nothing is dialled; every line below is local template text.
POINT_NEMO_LABEL = "Call International Call Centre (Point Nemo)"
POINT_NEMO_TITLE = "International Call Centre (Point Nemo) (Simulated)"
POINT_NEMO_ROUTING = (
    "Routing via submarine cable to Point Nemo (2,688 km from nearest land)..."
)
POINT_NEMO_PING = "Ping: 99,999 ms (Deep Sea Buoy Relay) | Signal: 0.0001 Bars"
POINT_NEMO_WAIT = (
    "Estimated Wait Time: 47 days, 12 hours — Your call is very important to us."
)
POINT_NEMO_DROPPED = "Call Dropped (Error: Whale Interference)"
POINT_NEMO_HANG_UP = "Hang Up / Close"
POINT_NEMO_NOTICE = (
    "(Simulated) Nothing was dialled. No real call, network or telephone service is used."
)
POINT_NEMO_AGENT_STATUS_LINES: tuple[str, ...] = (
    "Please hold while an agent swims to the router...",
    "An agent has reached the buoy and is looking for the handset...",
    "Your call is travelling through 2,688 km of very patient cable...",
    "A simulated agent is putting on flippers before answering...",
    "The Point Nemo desk is currently closed for a whale crossing...",
    "An agent is negotiating with a seabird for the last working handset...",
)


@dataclass(frozen=True)
class SupportQueue:
    id: str
    name: str
    description: str
    min_wait: int
    max_wait: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class QueueTicket:
    queue_id: str
    queue_name: str
    position: int
    wait_minutes: int
    reference: str
    joined_at: str
    simulated: bool = True
    notice: str = "SIMULATED QUEUE - there is no real support queue"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TroubleshootingPlan:
    issue: str
    title: str
    steps: tuple[str, ...]
    closing: str
    simulated: bool = True
    notice: str = SATIRE_NOTICE

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PointNemoCall:
    """Simulated call screen for the Point Nemo easter egg. Nothing is dialled."""

    title: str
    routing: str
    ping: str
    wait: str
    agent_status: str
    dropped: str
    hang_up_label: str
    simulated: bool = True
    notice: str = POINT_NEMO_NOTICE

    def to_dict(self) -> dict:
        return asdict(self)


QUEUES: tuple[SupportQueue, ...] = (
    SupportQueue(
        "residential",
        "Residential Fibre",
        "For fictional fibre, pretend fibre boxes, and routers with one blinking light.",
        24,
        187,
    ),
    SupportQueue(
        "mobile",
        "Mobile Data & Signal",
        "For simulated bars, imaginary coverage maps, and 'have you tried a window?'.",
        12,
        142,
    ),
    SupportQueue(
        "outages",
        "Outages (Unplanned)",
        "For fictional cables that are having a lie down.",
        8,
        96,
    ),
    SupportQueue(
        "billing",
        "Billing & Apologies",
        "For made-up charges, loyalty discounts, and hold music with a saxophone.",
        31,
        214,
    ),
    SupportQueue(
        "retention",
        "Loyalty & Retention",
        "For customers who want to cancel a service that does not exist.",
        45,
        320,
    ),
)


def queue_by_id(queue_id: str) -> SupportQueue:
    normalized = queue_id.strip().lower()
    for queue in QUEUES:
        if queue.id == normalized or queue.name.lower() == normalized:
            return queue
    valid = ", ".join(q.id for q in QUEUES)
    raise ValueError(f"Unknown fictional queue {queue_id!r}. Choose one of: {valid}")


REPLY_BANK: dict[str, tuple[str, ...]] = {
    "outage": (
        "Thanks for reporting the outage. Our fictional outages team has confirmed "
        "that the service is indeed experiencing the outage you reported. "
        "This is logged as SIM-OUT-{n}.",
        "I have checked the fictional outage board. It says 'investigating' in a "
        "confident font. Please allow 2 to 4 fictional hours.",
        "Have you tried turning the fictional router off and on again, preferably "
        "while standing near a window and holding a clipboard?",
    ),
    "slow": (
        "Speeds 'up to' a number are a premium feature. Our fictional brochure "
        "calls this 'variable velocity'.",
        "I have run a fictional line test. The line is perfect, which is how we "
        "know the problem is definitely not ours.",
        "Peak-hour congestion is expected between 7 am and midnight. Off-peak hours "
        "are available on request, subject to availability.",
    ),
    "signal": (
        "Please move to a window, then to a different postcode. If the simulated "
        "bars do not appear, the simulation suggests holding the phone higher.",
        "Our fictional coverage map is fully teal, so the map is working perfectly. "
        "We cannot comment on the imaginary bars on your device.",
        "Have you tried resetting the pretend network settings? In the simulation, "
        "this fixes 100% of problems that are also simulated.",
    ),
    "billing": (
        "Your loyalty discount has been applied to a different account, probably "
        "one belonging to a fictional person named Bruce.",
        "The charge is correct because the system generated it. The system is "
        "never wrong, except when it is, which is a billing matter.",
        "I can waive the made-up fee. I have replaced it with a smaller made-up "
        "fee called an 'administration adjustment'.",
    ),
    "cancel": (
        "We value your fictional loyalty. A retention specialist will contact you "
        "after the heat death of the universe, which is sooner than it sounds.",
        "To cancel, please confirm your account number, your date of birth, the "
        "name of your first pet, and your favourite colour of hold music.",
        "Your imaginary service has been retained. A fictional win for everyone, "
        "except possibly you.",
    ),
    "human": (
        "I am transferring you to a fictional human. They are currently in a "
        "meeting about a different meeting.",
        "Your call is important to us. It is currently number 4,812 in our queue, "
        "which is also imaginary.",
        "A real human is not available. A pretend supervisor named 'Deb' has been "
        "notified and is having a cup of tea.",
    ),
    "greeting": (
        "Hello! I am VOTUSTEL's fictional automated assistant. I have been trained "
        "on a pamphlet and two hold messages.",
        "Welcome to the VOTUSTEL Support Centre. Your simulated call is very "
        "important to us. Please continue holding in your imagination.",
    ),
    "fallback": (
        "I am sorry, I did not understand that. I have logged it as 'router "
        "problem' and opened a fictional ticket, SIM-TKT-{n}.",
        "That sounds like a billing issue, a network issue, or possibly a plant. "
        "I have added it to the queue for a fictional specialist to consider.",
        "Your call is important to us. It is currently number 4,812 in our queue. "
        "We are experiencing high fictional call volumes.",
        "Let me repeat that back to you in a slightly different font: 'please "
        "restart your router'. Thank you for choosing VOTUSTEL.",
    ),
}


def classify_message(message: str) -> str:
    text = message.lower()
    if any(word in text for word in ("human", "agent", "person", "supervisor", "manager", "speak")):
        return "human"
    if any(word in text for word in ("cancel", "leaving", "leave", "quit", "goodbye")):
        return "cancel"
    if any(word in text for word in ("bill", "charge", "fee", "invoice", "price", "cost", "money")):
        return "billing"
    if any(word in text for word in ("outage", "down", "offline", "disconnected", "broken")):
        return "outage"
    if any(word in text for word in ("slow", "speed", "lag", "buffer", "stream")):
        return "slow"
    if any(word in text for word in ("signal", "bars", "coverage", "reception", "wifi", "wi-fi")):
        return "signal"
    if any(word in text for word in ("hello", "hi", "hey", "help", "g'day", "good morning")):
        return "greeting"
    return "fallback"


ISSUE_ALIASES: dict[str, str] = {
    "no-internet": "no-internet",
    "internet": "no-internet",
    "offline": "no-internet",
    "slow": "slow-speeds",
    "slow-speeds": "slow-speeds",
    "speed": "slow-speeds",
    "signal": "mobile-signal",
    "mobile-signal": "mobile-signal",
    "mobile": "mobile-signal",
    "bill": "bill-shock",
    "bill-shock": "bill-shock",
    "billing": "bill-shock",
    "cancel": "cancel",
    "cancellation": "cancel",
}

ISSUES: tuple[str, ...] = ("no-internet", "slow-speeds", "mobile-signal", "bill-shock", "cancel")


class SupportSession:
    """A local, fictional support session. No network access is used."""

    def __init__(self, seed: int | None = None, now: datetime | None = None) -> None:
        self.rng = random.Random(seed)
        self._now = now or (lambda: datetime.now(timezone.utc))

    def list_queues(self) -> list[SupportQueue]:
        return list(QUEUES)

    def join_queue(self, queue_id: str) -> QueueTicket:
        queue = queue_by_id(queue_id)
        position = self.rng.randint(11, 487)
        wait = self.rng.randint(queue.min_wait, queue.max_wait)
        reference = f"SIM-Q-{queue.id[:3].upper()}-{self.rng.randint(10000, 99999)}"
        return QueueTicket(
            queue_id=queue.id,
            queue_name=queue.name,
            position=position,
            wait_minutes=wait,
            reference=reference,
            joined_at=self._now().astimezone(timezone.utc).isoformat(timespec="seconds"),
        )

    def refresh_ticket(self, ticket: QueueTicket) -> QueueTicket:
        """Simulate the queue moving... or not."""
        if self.rng.random() < 0.2:
            extra = self.rng.randint(1, 18)
            position = ticket.position + self.rng.randint(1, 9)
            wait = ticket.wait_minutes + extra
            reason = "Queue moved backwards. A fictional manager has been notified."
        else:
            drop = self.rng.randint(0, 7)
            position = max(1, ticket.position - drop)
            wait = max(5, ticket.wait_minutes - self.rng.randint(0, 19))
            reason = (
                "A fictional agent answered a call. The queue is still mostly a queue."
            )
        return QueueTicket(
            queue_id=ticket.queue_id,
            queue_name=ticket.queue_name,
            position=position,
            wait_minutes=wait,
            reference=ticket.reference,
            joined_at=ticket.joined_at,
            simulated=ticket.simulated,
            notice=ticket.notice + " | " + reason,
        )

    def automated_reply(self, message: str) -> str:
        category = classify_message(message)
        template = self.rng.choice(REPLY_BANK[category])
        return template.format(n=self.rng.randint(10000, 99999)) + AUTOMATED_REPLY_FOOTER

    def troubleshoot(self, issue: str) -> TroubleshootingPlan:
        key = ISSUE_ALIASES.get(issue.strip().lower())
        if key is None:
            raise ValueError(
                f"Unknown issue {issue!r}. Choose one of: {', '.join(ISSUES)}"
            )
        return _TROUBLESHOOTING[key]

    def call_point_nemo(self) -> PointNemoCall:
        """Return the simulated Point Nemo call screen with a random agent line."""
        return PointNemoCall(
            title=POINT_NEMO_TITLE,
            routing=POINT_NEMO_ROUTING,
            ping=POINT_NEMO_PING,
            wait=POINT_NEMO_WAIT,
            agent_status=self.rng.choice(POINT_NEMO_AGENT_STATUS_LINES),
            dropped=POINT_NEMO_DROPPED,
            hang_up_label=POINT_NEMO_HANG_UP,
        )


_TROUBLESHOOTING: dict[str, TroubleshootingPlan] = {
    "no-internet": TroubleshootingPlan(
        issue="no-internet",
        title="The Fictional No-Internet Assistant",
        steps=(
            "Check whether the little light on the router is green, amber, or lying.",
            "Turn the router off. Count to thirty. Turn it back on. Feel a sense of purpose.",
            "In the simulation, unplug the cable and plug it back in with more confidence.",
            "Open the fictional VOTUSTEL app and confirm that the pretend outage is still pretend.",
            "If this were a real problem, contact your real provider. This app cannot fix real services.",
        ),
        closing="Fictional outcome: 94% of simulated problems are resolved by step 2. The rest are upgraded to step 2.",
    ),
    "slow-speeds": TroubleshootingPlan(
        issue="slow-speeds",
        title="The Fictional Speed Improvement Wizard",
        steps=(
            "Close 37 browser tabs. Reopen them immediately because you needed them.",
            "Move closer to the Wi-Fi router, or move the router closer to you. Both are valid.",
            "Run the real VOTUSTEL Speed Test so you have real numbers to compare with the fictional excuse.",
            "Wait until after 11 pm, when the fictional network stops watching videos.",
            "Remember: 'up to' a speed is a direction, not a promise.",
        ),
        closing="Fictional outcome: your speed is now described as 'up to' a larger number.",
    ),
    "mobile-signal": TroubleshootingPlan(
        issue="mobile-signal",
        title="The Fictional Bars Recovery Programme",
        steps=(
            "Hold the phone near a window. If possible, choose a window with a nicer view.",
            "Try a different postcode. The simulation recommends one with a taller imaginary tower.",
            "Toggle airplane mode. The aeroplane is fictional and will not be disturbed.",
            "Consult the fictional coverage map. It is entirely teal, so it is working perfectly.",
            "If a real emergency exists, call 000 on a real phone. Do not use this satire app for emergencies.",
        ),
        closing="Fictional outcome: the bars return when the simulation feels ready. No real signal was measured by this assistant.",
    ),
    "bill-shock": TroubleshootingPlan(
        issue="bill-shock",
        title="The Fictional Bill Calming Assistant",
        steps=(
            "Locate the largest number on the fictional bill. That is the one we will discuss.",
            "Check whether a loyalty discount was applied to a different fictional account.",
            "Add the 'Administration Adjustment Fee' to the 'Fee Administration Charge' and see what happens.",
            "Ask for a supervisor named Deb. Deb is fictional but very reasonable.",
            "For real bills, speak to your real provider. VOTUSTEL cannot change real charges.",
        ),
        closing="Fictional outcome: the bill is unchanged, but you now have a satirical explanation.",
    ),
    "cancel": TroubleshootingPlan(
        issue="cancel",
        title="The Fictional Retention Obstacle Course",
        steps=(
            "Press 1 to stay. Press 2 to stay. Press 3 to hear about a fictional loyalty discount.",
            "Explain your reason for leaving to a fictional retention specialist named Bruce.",
            "Accept a made-up discount on a service that does not exist.",
            "Attempt to cancel again. The hold music has a saxophone now.",
            "If you genuinely want to cancel a real service, contact your real provider directly.",
        ),
        closing="Fictional outcome: your imaginary service has been retained. Congratulations, probably.",
    ),
}


def banner_lines() -> list[str]:
    return [
        "=" * 64,
        SATIRE_NOTICE,
        "This support desk is a local parody. It is not connected to any real",
        "provider and cannot open, change, or fix a real service request.",
        "=" * 64,
    ]
