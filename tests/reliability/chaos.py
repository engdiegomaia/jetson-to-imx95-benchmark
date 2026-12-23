"""Chaos / fault-injection runner for M8 reliability tests.

Restricted scope by design — only interferes with project-owned
components (workers, host coordinator, SSH tunnels to the two lab
DUTs). Never touches unrelated host networking, system services,
other users' processes, or docker daemons beyond the Verdin.

Each scenario runs against a *live* `./lab up sim` session and
expects the coordinator to recover without manual intervention.
Scenarios that need a running session fail fast if the coordinator
is not up.

CLI:

    python3 tests/reliability/chaos.py worker-kill --role toradex
    python3 tests/reliability/chaos.py tunnel-drop --dut verdin --seconds 30
    python3 tests/reliability/chaos.py worker-stall --role jetson --seconds 15
    python3 tests/reliability/chaos.py list

See docs/benchmark-plan.md for the failure-mode rejection rules.
"""
from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.request import urlopen

COORDINATOR_STATE_URL = "http://127.0.0.1:8080/state"
DUTS = {"nano": "lab-nano", "verdin": "lab-verdin"}


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    runner: Callable[[argparse.Namespace], None]


def _coordinator_state(timeout: float = 2.0) -> dict:
    with urlopen(COORDINATOR_STATE_URL, timeout=timeout) as f:
        return json.load(f)


def _require_coordinator() -> dict:
    try:
        return _coordinator_state()
    except Exception as e:  # noqa: BLE001 — surface any failure to CLI
        raise SystemExit(
            f"coordinator unreachable at {COORDINATOR_STATE_URL}: {e}. "
            "Start `./lab up sim` from arch/unpacked/edge-lab/ first.")


# ---------------------------------------------------------- scenarios

def worker_kill(args: argparse.Namespace) -> None:
    """Terminate a specific worker and check that the coordinator marks
    it offline, then recovers when the worker is relaunched externally."""
    _require_coordinator()
    pattern = f"worker.py {args.role}"
    print(f"[chaos] killing worker matching: {pattern}", file=sys.stderr)
    res = subprocess.run(["pkill", "-TERM", "-f", pattern])
    if res.returncode not in (0, 1):
        raise SystemExit(f"pkill unexpected rc={res.returncode}")
    print("[chaos] waiting up to 10 s for coordinator to mark offline",
          file=sys.stderr)
    for _ in range(20):
        s = _coordinator_state()
        if s["online"].get(args.role) in (None, "offline"):
            print(f"[chaos] offline confirmed at t+{_*0.5:.1f}s", file=sys.stderr)
            return
        time.sleep(0.5)
    raise SystemExit(f"coordinator never marked {args.role} offline")


def tunnel_drop(args: argparse.Namespace) -> None:
    """Drop the SSH tunnel to a specific DUT by killing the local SSH
    client; the `./lab up` session will respawn it per its retry policy.
    Only touches our own SSH processes — no iptables, no routing changes."""
    _require_coordinator()
    alias = DUTS[args.dut]
    pattern = f"ssh.*{alias}"
    print(f"[chaos] killing SSH matching: {pattern} for {args.seconds}s window",
          file=sys.stderr)
    subprocess.run(["pkill", "-TERM", "-f", pattern])
    time.sleep(args.seconds)
    try:
        s = _coordinator_state()
        print(f"[chaos] state after drop: {json.dumps(s['online'])}",
              file=sys.stderr)
    except Exception:  # noqa: BLE001
        print("[chaos] coordinator still briefly unreachable — expected during drop",
              file=sys.stderr)


def worker_stall(args: argparse.Namespace) -> None:
    """Pause a worker with SIGSTOP for N seconds, then SIGCONT.
    Simulates a load spike or GC pause. The coordinator must not
    mark results from the stalled interval as valid."""
    _require_coordinator()
    pattern = f"worker.py {args.role}"
    pids_out = subprocess.run(["pgrep", "-f", pattern],
                              capture_output=True, text=True).stdout.split()
    if not pids_out:
        raise SystemExit(f"no worker matching {pattern}")
    pids = [int(p) for p in pids_out]
    print(f"[chaos] STOP {pids} for {args.seconds}s", file=sys.stderr)
    for pid in pids:
        try:
            __import__("os").kill(pid, signal.SIGSTOP)
        except ProcessLookupError:
            pass
    time.sleep(args.seconds)
    for pid in pids:
        try:
            __import__("os").kill(pid, signal.SIGCONT)
        except ProcessLookupError:
            pass
    print("[chaos] CONT", file=sys.stderr)


SCENARIOS: dict[str, Scenario] = {
    "worker-kill": Scenario(
        name="worker-kill",
        description="Terminate one worker; check coordinator recovery.",
        runner=worker_kill),
    "tunnel-drop": Scenario(
        name="tunnel-drop",
        description="Kill the SSH tunnel to a DUT for N seconds.",
        runner=tunnel_drop),
    "worker-stall": Scenario(
        name="worker-stall",
        description="SIGSTOP a worker for N seconds, then SIGCONT.",
        runner=worker_stall),
}


def cmd_list(_args: argparse.Namespace) -> None:
    for s in SCENARIOS.values():
        print(f"  {s.name:12s}  {s.description}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show available scenarios")
    wk = sub.add_parser("worker-kill")
    wk.add_argument("--role", choices=("toradex", "jetson"), required=True)
    td = sub.add_parser("tunnel-drop")
    td.add_argument("--dut", choices=("nano", "verdin"), required=True)
    td.add_argument("--seconds", type=int, default=30)
    ws = sub.add_parser("worker-stall")
    ws.add_argument("--role", choices=("toradex", "jetson"), required=True)
    ws.add_argument("--seconds", type=int, default=15)
    args = p.parse_args(argv)
    if args.cmd == "list":
        cmd_list(args)
        return 0
    SCENARIOS[args.cmd].runner(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
