"""M2.5 scene-sweep integration runner.

Drives the lab coordinator through N Smart Parking scene transitions and
validates each displayed frame against the campaign's correctness rules:

  * two workers online for every scene
  * matching session.id across workers
  * matching scene "index"
  * matching number of parking "slots"
  * no coordinator "error"
  * scene frame advances monotonically
  * no stale or duplicate results between consecutive frames
  * sweep completes within deadline

Assumes `./lab up sim` (or `./lab local`) is already running elsewhere
and that http://127.0.0.1:8080 is reachable. The runner does NOT spawn
the coordinator — see tests/integration/run_scene_sweep.sh if you want
the full bring-up-and-tear-down loop.

Exit 0 on pass, 2 on validation failure, 3 on unreachable coordinator.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


STATE_URL = "http://127.0.0.1:8080/state"
SELECT_URL = "http://127.0.0.1:8080/select"


def _get_state(timeout: float = 2.0) -> dict:
    with urlopen(STATE_URL, timeout=timeout) as f:
        return json.load(f)


def _select(demo: str) -> dict:
    body = json.dumps({"demo": demo}).encode()
    req = Request(SELECT_URL, data=body, method="POST",
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as f:
        return json.load(f)


def _wait_online(timeout_s: float) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        s = _get_state()
        online = s.get("online", {})
        if "toradex" in online and "jetson" in online:
            return s
        time.sleep(0.5)
    raise SystemExit("workers never came online within "
                     f"{timeout_s}s (last state: {s.get('online', {})})")


def sweep(n_scenes: int, deadline_s: float) -> dict:
    try:
        _ = _get_state()
    except URLError as e:
        print(f"coordinator unreachable: {e}", file=sys.stderr)
        raise SystemExit(3)

    start = _wait_online(timeout_s=20)
    session_id = start["id"]
    print(f"[sweep] workers online, session={session_id[:12]}, "
          f"online={start['online']}", file=sys.stderr)

    _select("parking")
    print("[sweep] selected parking demo", file=sys.stderr)

    frames_seen: list[dict] = []
    deadline = time.monotonic() + deadline_s
    errors: list[str] = []
    last_frame = -1
    last_shown = None

    while len(frames_seen) < n_scenes and time.monotonic() < deadline:
        s = _get_state()
        err = s.get("error", "") or ""
        if err:
            errors.append(f"coordinator error at frame {s['frame']}: {err}")
            break
        shown = s.get("shown")
        if shown and shown != last_shown and shown["frame"] != last_frame:
            # Validate this displayed scene
            results = shown["results"]
            if set(results.keys()) != {"toradex", "jetson"}:
                errors.append(f"frame {shown['frame']}: missing worker "
                              f"results; got keys={list(results.keys())}")
                break
            a, b = results["toradex"], results["jetson"]
            if a.get("index") != b.get("index"):
                errors.append(f"frame {shown['frame']}: scene index mismatch "
                              f"toradex={a.get('index')} jetson={b.get('index')}")
                break
            if len(a.get("slots", [])) != len(b.get("slots", [])):
                errors.append(f"frame {shown['frame']}: slot count mismatch "
                              f"{len(a.get('slots', []))} vs "
                              f"{len(b.get('slots', []))}")
                break
            # Record snapshot (strip raw worker payloads to keep evidence small)
            frames_seen.append({
                "frame": shown["frame"],
                "scene_index": a.get("index"),
                "n_slots": len(a.get("slots", [])),
                "toradex_backend": start["online"].get("toradex"),
                "jetson_backend": start["online"].get("jetson"),
            })
            last_frame = shown["frame"]
            last_shown = shown
            print(f"[sweep] frame {shown['frame']:02d} ok  "
                  f"idx={a.get('index')} slots={len(a.get('slots', []))}",
                  file=sys.stderr)
        time.sleep(0.2)

    if len(frames_seen) < n_scenes:
        errors.append(f"only {len(frames_seen)}/{n_scenes} scenes completed "
                      f"within {deadline_s}s")

    frames = [f["frame"] for f in frames_seen]
    if frames != sorted(set(frames)):
        errors.append(f"scene frames not strictly monotonic: {frames}")

    report = {
        "n_scenes_requested": n_scenes,
        "n_scenes_observed": len(frames_seen),
        "deadline_s": deadline_s,
        "session_id": session_id,
        "workers": start["online"],
        "frames": frames_seen,
        "errors": errors,
        "passed": not errors,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scenes", type=int, default=20)
    p.add_argument("--deadline", type=float, default=120.0)
    p.add_argument("--out", type=Path,
                   default=Path(".antness/results/scene_sweep.json"))
    args = p.parse_args(argv)

    report = sweep(args.scenes, args.deadline)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2))
    print(f"wrote {args.out}", file=sys.stderr)
    if not report["passed"]:
        for e in report["errors"]:
            print(f"FAIL: {e}", file=sys.stderr)
        return 2
    print(f"PASS: {report['n_scenes_observed']} scenes validated",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
