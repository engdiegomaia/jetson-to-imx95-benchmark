# src/

Core Python modules shared by host coordinator and DUT workers.

## Target contents (migrated from `arch/unpacked/edge-lab/` during M9)

| Module | Role |
|--------|------|
| `server.py` | Host coordinator: serves `/state`, `/jetson`, `/toradex`, bridges reverse tunnels on 18080. |
| `worker.py` | DUT-side process: polls coordinator, drives inference backend (sim / jetson / neutron), posts results. |
| `run.py` | Inference runner selected per role/mode. |
| `check.py` | Static sanity checks (agro / pcb / parking fixtures). Backs `./lab test`. |
| `metrics.py` | Latency and throughput accumulation. |
| `report.py` | Post-run JSON/CSV/Markdown export from `pilot.jsonl`. |

## Status

Stubbed during M9 scaffold. Live code still lives under `arch/unpacked/edge-lab/` and is the source of truth until M9 cut-over.
