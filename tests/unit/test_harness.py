"""Unit tests for benchmarks/harness.py — stat helpers + run loop."""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from benchmarks import harness  # noqa: E402


def test_percentile_matches_known_values():
    values = list(range(1, 101))
    assert harness._percentile(values, 50) == 50.5
    assert harness._percentile(values, 90) == 90.1
    assert harness._percentile(values, 95) == 95.05
    assert harness._percentile(values, 99) == 99.01


def test_percentile_handles_empty():
    assert harness._percentile([], 50) == 0.0


def test_summarize_computes_all_percentiles():
    s = harness.summarize([float(x) for x in range(1, 1001)])
    assert s["min"] == 1
    assert s["max"] == 1000
    assert 500 <= s["p50"] <= 501
    assert 950 <= s["p95"] <= 951
    assert 990 <= s["p99"] <= 991
    assert s["mean"] == 500.5


class _StubEngine:
    backend = "stub"
    precision = "none"

    def __init__(self) -> None:
        self.warmups = 0
        self.infers = 0

    def warmup(self, x) -> None:
        self.warmups += 1

    def infer(self, x) -> float:
        self.infers += 1
        return 0.0

    def close(self) -> None:
        pass


def test_run_counts_warmup_and_measured(tmp_path: Path):
    eng = _StubEngine()
    inputs = [i for i in range(60)]
    r = harness.run(eng, inputs, dut="host-test", warmup=10, measured=50)
    assert eng.warmups == 10
    assert eng.infers == 50
    assert r.measured_iterations == 50
    assert r.warmup_iterations == 10
    assert r.latency_ms["p50"] >= 0.0
    assert r.throughput_ips > 0
    out = harness.write_result(r, tmp_path)
    doc = json.loads(out.read_text())
    assert doc["dut"] == "host-test"
    assert doc["backend"] == "stub"


def test_run_rejects_undersized_inputs():
    import pytest
    eng = _StubEngine()
    with pytest.raises(ValueError, match="need"):
        harness.run(eng, [0], dut="x", warmup=10, measured=50)
