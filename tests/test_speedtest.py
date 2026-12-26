"""Tests for the real speed-test engine using a fake transport and clock."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from votustel_core.speedtest import (
    SpeedTester,
    SpeedTestError,
    TransportError,
    compute_metrics,
    satirical_commentary,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeTransport:
    """Deterministic stand-in for HTTPS; never touches the network."""

    def __init__(
        self,
        clock: FakeClock,
        *,
        zero_outcomes=(0.01, 0.050, 0.060, 0.070),
        download_seconds: float = 0.5,
        upload_seconds: float = 0.25,
        fail_download: bool = False,
        fail_upload: bool = False,
    ) -> None:
        self.clock = clock
        self.zero_outcomes = list(zero_outcomes)
        self.download_seconds = download_seconds
        self.upload_seconds = upload_seconds
        self.fail_download = fail_download
        self.fail_upload = fail_upload
        self.calls: list[tuple[str, str, int]] = []
        self._zero_index = 0

    def request(self, method, url, *, data=None, timeout=20.0):
        parsed = urlparse(url)
        if parsed.path == "/__down":
            size = int(parse_qs(parsed.query).get("bytes", ["0"])[0])
            self.calls.append((method, parsed.path, size))
        else:
            self.calls.append((method, parsed.path, len(data or b"")))
        if parsed.path == "/__down":
            if size == 0:
                index = self._zero_index
                self._zero_index += 1
                outcome = self.zero_outcomes[index] if index < len(self.zero_outcomes) else 0.050
                if outcome == "fail":
                    raise TransportError("simulated probe failure")
                self.clock.advance(float(outcome))
                return 200, b""
            if self.fail_download:
                raise TransportError("simulated download failure")
            self.clock.advance(self.download_seconds)
            return 200, b"x" * size
        if parsed.path == "/__up":
            if self.fail_upload:
                raise TransportError("simulated upload failure")
            self.clock.advance(self.upload_seconds)
            return 200, b""
        raise AssertionError(f"unexpected URL {url}")


def _tester(transport, clock, **overrides):
    params = dict(
        base_url="https://speed.example.test",
        download_bytes=2_000_000,
        upload_bytes=1_000_000,
        latency_samples=3,
        transport=transport,
        clock=clock,
        now=lambda: datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc),
    )
    params.update(overrides)
    return SpeedTester(**params)


def test_metrics_average_min_jitter_and_loss():
    avg, minimum, jitter, loss, ok = compute_metrics([10.0, 20.0, 50.0, 40.0], 5)
    assert avg == 30.0
    assert minimum == 10.0
    assert jitter == 16.67  # mean of |20-10|, |50-20|, |40-50| = 50/3
    assert loss == 20.0
    assert ok == 4
    assert compute_metrics([], 4) == (0.0, 0.0, 0.0, 100.0, 0)


def test_full_test_with_one_lost_probe():
    clock = FakeClock()
    # zero-call #0 is the unmeasured warm-up; #1..#3 are samples:
    transport = FakeTransport(clock, zero_outcomes=(0.020, 0.050, "fail", 0.070))
    phases: list[str] = []
    result = _tester(transport, clock, on_phase=phases.append).run()

    assert result.server == "https://speed.example.test"
    assert result.simulated is False
    assert result.latency_samples == 3
    assert result.successful_latency_probes == 2
    assert result.latency_avg_ms == 60.0
    assert result.latency_min_ms == 50.0
    assert result.jitter_ms == 20.0
    assert result.packet_loss_percent == 33.3
    # 2,000,000 bytes in 0.5 s = 32 Mbps; 1,000,000 bytes in 0.25 s = 32 Mbps.
    assert result.download_mbps == 32.0
    assert result.upload_mbps == 32.0
    assert result.download_bytes == 2_000_000
    assert result.upload_bytes == 1_000_000
    assert result.measured_at.startswith("2026-05-01T10:00:00")
    assert len(phases) == 4
    assert phases[0].startswith("Measuring latency")
    assert phases[-1].startswith("Finished")
    # One warm-up zero probe + three measured zero probes + one download + one upload.
    zero_calls = [c for c in transport.calls if c[1] == "/__down" and c[2] == 0]
    assert len(zero_calls) == 4
    assert ("POST", "/__up", 1_000_000) in transport.calls


def test_all_probes_failing_raises_and_does_not_invent_results():
    clock = FakeClock()
    transport = FakeTransport(clock, zero_outcomes=("fail", "fail", "fail", "fail"))
    with pytest.raises(SpeedTestError, match="latency probes"):
        _tester(transport, clock).run()
    assert [c[1] for c in transport.calls] == ["/__down"] * 4


def test_download_and_upload_failures_are_reported_not_faked():
    clock = FakeClock()
    with pytest.raises(SpeedTestError, match="Download measurement failed"):
        _tester(FakeTransport(clock, fail_download=True), clock).run()
    clock = FakeClock()
    with pytest.raises(SpeedTestError, match="Upload measurement failed"):
        _tester(FakeTransport(clock, fail_upload=True), clock).run()


def test_invalid_sizes_are_rejected():
    with pytest.raises(ValueError):
        SpeedTester(download_bytes=0)
    with pytest.raises(ValueError):
        SpeedTester(latency_samples=0)


def _result_with(**values):
    from votustel_core.speedtest import SpeedTestResult

    base = dict(
        server="https://speed.example.test",
        measured_at="2026-05-01T10:00:00+00:00",
        download_mbps=50.0,
        upload_mbps=20.0,
        latency_avg_ms=20.0,
        latency_min_ms=15.0,
        jitter_ms=2.0,
        packet_loss_percent=0.0,
        latency_samples=6,
        successful_latency_probes=6,
        download_bytes=10_000_000,
        upload_bytes=2_000_000,
        download_seconds=1.0,
        upload_seconds=0.8,
    )
    base.update(values)
    return SpeedTestResult(**base)


def test_commentary_is_satire_only_and_varies_with_real_values():
    fast = satirical_commentary(_result_with(download_mbps=650))
    mid = satirical_commentary(_result_with(download_mbps=120))
    slow = satirical_commentary(_result_with(download_mbps=2, jitter_ms=45, packet_loss_percent=16.7))
    assert "fictional" in fast.lower()
    assert "fictional" in mid.lower()
    assert "character-building" in slow
    assert "paint mixer" in slow
    assert "16.7%" in slow
    assert fast != mid
