# Validation labels

Every test and every benchmark row must declare a validation label. This is a discipline, not a formality — the labels are what keep the campaign honest.

## Labels

| Label | What it means | Evidence shape |
|-------|---------------|----------------|
| `host` | Runs on the WSL dev host. No DUT needed. | CPU of the dev machine. |
| `simulator` | Stubbed DUT roles. Real sockets, fake inference. | Workers run but backends are mocked. |
| `HIL` | Host + at least one real DUT reachable over SSH. | SSH reachability log + DUT identity capture. |
| `hardware` | Runs on the DUT itself. | Captured from the DUT's own `/proc`, `uname`, `trtexec`, `/dev/neutron0`. |

## Rules

- A `host` passing test is **not** evidence of peripheral behavior.
- A `simulator` passing test is **not** evidence that the accelerator runs the model.
- `HIL` requires both ends — the campaign rejects "HIL" labels captured while a DUT was offline.
- `hardware` requires a DUT identity tuple (`hostname`, `kernel`, `BSP/L4T version`) attached to the artefact.

## In the report

The `pilot.jsonl` writer records a `label` per row; `./lab report` refuses to produce an aggregate summary unless every row carries a label. Rows without a label are dropped and counted as an integrity failure.
