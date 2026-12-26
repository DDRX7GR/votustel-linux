"""Real HTTP speed test.

This module measures real latency, jitter, probe loss, download speed, and
upload speed against a configurable HTTPS endpoint. The default endpoint is
Cloudflare's public speed-test service. No result is fabricated: if the
network is unreachable, SpeedTestError is raised instead.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Callable, Protocol
from urllib.parse import urlencode

DEFAULT_BASE_URL = "https://speed.cloudflare.com"
DEFAULT_DOWNLOAD_BYTES = 10_000_000
DEFAULT_UPLOAD_BYTES = 2_000_000
DEFAULT_LATENCY_SAMPLES = 6
USER_AGENT = "votustel-speed-test/1.0"

REAL_NOTICE = "REAL MEASUREMENT - these numbers came from this speed test"
COMMENTARY_NOTICE = (
    "FICTIONAL COMMENTARY (SATIRE) - the joke below does not change the real measurements"
)


class TransportError(RuntimeError):
    """Raised when a single network request fails."""


class Transport(Protocol):
    def request(
        self, method: str, url: str, *, data: bytes | None = None, timeout: float = 20.0
    ) -> tuple[int, bytes]: ...


class SpeedTestError(RuntimeError):
    """Raised when the speed test cannot produce real measurements."""


class UrllibTransport:
    """Minimal HTTPS transport using only the Python standard library."""

    def request(
        self, method: str, url: str, *, data: bytes | None = None, timeout: float = 20.0
    ) -> tuple[int, bytes]:
        headers = {"User-Agent": USER_AGENT, "Cache-Control": "no-cache"}
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError) as exc:
            raise TransportError(str(exc)) from exc


@dataclass(frozen=True)
class SpeedTestResult:
    server: str
    measured_at: str
    download_mbps: float
    upload_mbps: float
    latency_avg_ms: float
    latency_min_ms: float
    jitter_ms: float
    packet_loss_percent: float
    latency_samples: int
    successful_latency_probes: int
    download_bytes: int
    upload_bytes: int
    download_seconds: float
    upload_seconds: float
    simulated: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def compute_metrics(
    latencies_ms: list[float], total_probes: int
) -> tuple[float, float, float, float, int]:
    """Return (average, minimum, jitter, loss percent, successful count).

    Jitter is the mean absolute difference between consecutive successful
    latency probes. Loss is the share of HTTPS latency probes that failed; it
    is not an ICMP or UDP measurement.
    """
    successful = len(latencies_ms)
    loss = ((total_probes - successful) / total_probes * 100.0) if total_probes else 100.0
    if not latencies_ms:
        return 0.0, 0.0, 0.0, round(loss, 1), 0
    average = sum(latencies_ms) / successful
    minimum = min(latencies_ms)
    if successful > 1:
        jitter = sum(
            abs(latencies_ms[i] - latencies_ms[i - 1]) for i in range(1, successful)
        ) / (successful - 1)
    else:
        jitter = 0.0
    return round(average, 2), round(minimum, 2), round(jitter, 2), round(loss, 1), successful


def satirical_commentary(result: SpeedTestResult) -> str:
    """Return a joke about a real result. Always clearly satire."""
    down = result.download_mbps
    if down >= 500:
        text = (
            "Our fictional marketing team has run out of adjectives and is simply "
            "calling this 'yes'."
        )
    elif down >= 100:
        text = (
            "The fictional brochure has already renamed this connection "
            "'Multi-Gig Ultra Experience Plus'."
        )
    elif down >= 25:
        text = "In the fictional VOTUSTEL catalogue, this is legally described as 'fast'."
    elif down >= 5:
        text = "A perfectly respectable speed for a 2011 video call, according to our pretend historian."
    else:
        text = (
            "Our fictional engineers describe this as 'character-building' and "
            "suggest clearing a browser tab or two."
        )
    if result.jitter_ms >= 30:
        text += " The simulated graph is jittery enough to be used as a paint mixer."
    if result.packet_loss_percent > 0:
        text += (
            f" The fiction desk notes that {result.packet_loss_percent:.1f}% of HTTPS "
            "probes went missing and has opened a pretend incident."
        )
    return text


class SpeedTester:
    """Measure real speed using an injectable transport and clock."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        download_bytes: int = DEFAULT_DOWNLOAD_BYTES,
        upload_bytes: int = DEFAULT_UPLOAD_BYTES,
        latency_samples: int = DEFAULT_LATENCY_SAMPLES,
        timeout: float = 20.0,
        transport: Transport | None = None,
        clock: Callable[[], float] | None = None,
        now: Callable[[], datetime] | None = None,
        on_phase: Callable[[str], None] | None = None,
    ) -> None:
        if download_bytes <= 0 or upload_bytes <= 0:
            raise ValueError("download_bytes and upload_bytes must be positive")
        if latency_samples <= 0:
            raise ValueError("latency_samples must be positive")
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.download_bytes = download_bytes
        self.upload_bytes = upload_bytes
        self.latency_samples = latency_samples
        self.timeout = timeout
        self.transport = transport or UrllibTransport()
        self.clock = clock or time.perf_counter
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.on_phase = on_phase

    def _phase(self, message: str) -> None:
        if self.on_phase is not None:
            self.on_phase(message)

    def run(self) -> SpeedTestResult:
        base = self.base_url
        zero_url = f"{base}/__down?{urlencode({'bytes': 0})}"
        latencies: list[float] = []
        self._phase("Measuring latency with HTTPS probes...")
        # One unmeasured warm-up request avoids charging TLS setup to the first
        # latency sample. Its result is intentionally ignored.
        try:
            self.transport.request("GET", zero_url, timeout=self.timeout)
        except TransportError:
            pass
        for _ in range(self.latency_samples):
            start = self.clock()
            try:
                self.transport.request("GET", zero_url, timeout=self.timeout)
            except TransportError:
                continue
            latencies.append((self.clock() - start) * 1000.0)

        if not latencies:
            raise SpeedTestError(
                f"All {self.latency_samples} latency probes to {base} failed. "
                "Check your real connection or try a different server."
            )
        avg_ms, min_ms, jitter_ms, loss_percent, ok = compute_metrics(
            latencies, self.latency_samples
        )

        self._phase(f"Measuring real download speed ({self.download_bytes / 1_000_000:.1f} MB)...")
        down_url = f"{base}/__down?{urlencode({'bytes': self.download_bytes})}"
        start = self.clock()
        try:
            _, download_body = self.transport.request(
                "GET", down_url, timeout=max(self.timeout, 30.0)
            )
        except TransportError as exc:
            raise SpeedTestError(f"Download measurement failed: {exc}") from exc
        download_seconds = self.clock() - start
        received = len(download_body)
        if received <= 0 or download_seconds <= 0:
            raise SpeedTestError("Download measurement returned no usable data.")
        download_mbps = round(received * 8.0 / download_seconds / 1_000_000.0, 2)

        self._phase(f"Measuring real upload speed ({self.upload_bytes / 1_000_000:.1f} MB)...")
        up_url = f"{base}/__up"
        payload = b"\x00" * self.upload_bytes
        start = self.clock()
        try:
            self.transport.request(
                "POST", up_url, data=payload, timeout=max(self.timeout, 30.0)
            )
        except TransportError as exc:
            raise SpeedTestError(f"Upload measurement failed: {exc}") from exc
        upload_seconds = self.clock() - start
        if upload_seconds <= 0:
            raise SpeedTestError("Upload measurement returned no usable timing data.")
        upload_mbps = round(self.upload_bytes * 8.0 / upload_seconds / 1_000_000.0, 2)

        self._phase("Finished. Measurements are real.")
        return SpeedTestResult(
            server=base,
            measured_at=self.now().astimezone(timezone.utc).isoformat(timespec="seconds"),
            download_mbps=download_mbps,
            upload_mbps=upload_mbps,
            latency_avg_ms=avg_ms,
            latency_min_ms=min_ms,
            jitter_ms=jitter_ms,
            packet_loss_percent=loss_percent,
            latency_samples=self.latency_samples,
            successful_latency_probes=ok,
            download_bytes=received,
            upload_bytes=self.upload_bytes,
            download_seconds=round(download_seconds, 4),
            upload_seconds=round(upload_seconds, 4),
        )


def result_as_json(result: SpeedTestResult) -> str:
    return json.dumps(result.to_dict(), indent=2)
