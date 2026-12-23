"""Unit tests for tests/integration/scene_sweep.py validation rules.

Mocks the coordinator /state HTTP responses with a scripted sequence and
exercises the runner's assertions. No live coordinator required.
"""
from __future__ import annotations

import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "tests" / "integration"))

import scene_sweep  # noqa: E402


class _ScriptedCoordinator(BaseHTTPRequestHandler):
    """Serves /state from a replayable script, /select returns ack."""

    script: list[dict] = []
    cursor: int = 0

    def log_message(self, *a): pass

    def do_GET(self):
        if self.path == "/state":
            idx = min(self.cursor, len(self.script) - 1)
            body = json.dumps(self.script[idx]).encode()
            type(self).cursor += 1
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        body = json.dumps({"ok": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def coordinator():
    _ScriptedCoordinator.script = []
    _ScriptedCoordinator.cursor = 0
    srv = HTTPServer(("127.0.0.1", 8080), _ScriptedCoordinator)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield _ScriptedCoordinator
    srv.shutdown()
    srv.server_close()


def _scene(frame: int, n_slots: int = 8, mismatch: bool = False) -> dict:
    jetson_idx = frame + (100 if mismatch else 0)
    return {
        "id": "sess_abc",
        "phase": "display",
        "demo": "parking",
        "frame": frame,
        "error": "",
        "online": {"toradex": "sim", "jetson": "sim"},
        "shown": {
            "frame": frame,
            "results": {
                "toradex": {"index": frame, "slots": ["o"] * n_slots},
                "jetson": {"index": jetson_idx, "slots": ["o"] * n_slots},
            },
        },
    }


def test_sweep_pass_three_scenes(coordinator):
    coordinator.script = [
        {"online": {"toradex": "sim", "jetson": "sim"}, "id": "sess_abc",
         "phase": "idle", "frame": 0, "error": "", "shown": None},
        _scene(0), _scene(0), _scene(1), _scene(2),
        _scene(2),  # padding
    ]
    report = scene_sweep.sweep(n_scenes=3, deadline_s=5)
    assert report["passed"] is True
    assert report["n_scenes_observed"] == 3
    assert [f["frame"] for f in report["frames"]] == [0, 1, 2]


def test_sweep_detects_scene_index_mismatch(coordinator):
    coordinator.script = [
        {"online": {"toradex": "sim", "jetson": "sim"}, "id": "sess_abc",
         "phase": "idle", "frame": 0, "error": "", "shown": None},
        _scene(0, mismatch=True),
    ]
    report = scene_sweep.sweep(n_scenes=3, deadline_s=5)
    assert report["passed"] is False
    assert any("scene index mismatch" in e for e in report["errors"])


def test_sweep_detects_slot_count_mismatch(coordinator):
    bad = _scene(0)
    bad["shown"]["results"]["jetson"]["slots"] = ["o"] * 7  # 8 vs 7
    coordinator.script = [
        {"online": {"toradex": "sim", "jetson": "sim"}, "id": "sess_abc",
         "phase": "idle", "frame": 0, "error": "", "shown": None},
        bad,
    ]
    report = scene_sweep.sweep(n_scenes=3, deadline_s=5)
    assert report["passed"] is False
    assert any("slot count mismatch" in e for e in report["errors"])


def test_sweep_detects_coordinator_error(coordinator):
    err = _scene(0)
    err["error"] = "boom"
    coordinator.script = [
        {"online": {"toradex": "sim", "jetson": "sim"}, "id": "sess_abc",
         "phase": "idle", "frame": 0, "error": "", "shown": None},
        err,
    ]
    report = scene_sweep.sweep(n_scenes=3, deadline_s=5)
    assert report["passed"] is False
    assert any("coordinator error" in e for e in report["errors"])
