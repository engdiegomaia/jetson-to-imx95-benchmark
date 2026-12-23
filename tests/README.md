# tests/

Unit and integration tests. **Does not** include hardware benchmarks — those live under `benchmarks/`.

## Layout

- `tests/unit/` — pure Python: metric aggregation, report formatting, manifest validation.
- `tests/integration/` — host coordinator + sim workers over real sockets (what `./lab test` + `./lab local` exercise).
- `tests/fixtures/` — small deterministic assets (no model binaries, no dataset slices).

## Coverage

Target 80 % for `src/` (common rule). Hardware-gated paths are allowed to miss coverage only when the alternative is faking the device — see `docs/validation-labels.md`.

## Labels

Every test asserts under exactly one validation label, per AGENTS.md:
- `host` — runs on the WSL dev host.
- `simulator` — stubbed DUT roles, no hardware.
- `HIL` — host + at least one real DUT reachable.
- `hardware` — runs *on* the DUT.

A `host` passing test is not evidence of peripheral behavior.
