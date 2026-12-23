# dashboard/

Offline-capable operator dashboard. Renders live state from the host coordinator and post-run benchmark artefacts.

## Target contents

- `index.html` — kiosk entry point, 1920×1080, English copy.
- Static assets — no CDN dependency; everything needed for the demo ships with the repo.

## Modes

- **Live**: polls `http://127.0.0.1:8080/state` for coordinator + worker telemetry.
- **Replay**: loads `pilot.jsonl` from a completed run.
- **Report**: renders the Markdown export from `benchmarks/results/`.

## Constraints

- No external network at runtime (offline demo).
- Latency panels must survive a tunnel interruption without crashing the view.
- Both Jetson and Verdin panels animate independently of each other.
