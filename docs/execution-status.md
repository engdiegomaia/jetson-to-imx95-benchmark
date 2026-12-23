# Execution status — Autonomous Edge-AI Migration campaign

Persistent coordination doc per §16 of the campaign prompt. A session resumed cold reads this first and continues from the last `IN_PROGRESS` entry without restarting completed work.

**Branch:** `feat/edge-ai-migration-integration`
**Last commit at campaign start:** `0c6a2f7` (main)
**Lab location:** `arch/unpacked/edge-lab/` (still in gitignored arch/, migration to repo root pending M9)
**Operator aliases:** `ssh verdin` / `ssh nano`; edge-lab: `lab-verdin`, `lab-nano` via `-F config/ssh`.

## Milestone tracker

| M | Title | State | Notes |
|---|-------|-------|-------|
| M0 | Auditoria e inventário | **VERIFIED** | `./lab inventory` run 2026-12-22. Evidence: `arch/unpacked/edge-lab/logs/nano.txt`, `logs/verdin.txt`. See *Inventory findings* below. |
| M1 | Estabilização da infraestrutura | **VERIFIED** | `./lab test` green (agro/pcb/parking sim OK, 2026-12-22T20:15Z). PyCUDA installed + verified on Jetson (B-01 cleared). `./lab local` brought the host coordinator up on real ports (`server.py` bound 8080 + 18080, internal `/state` 4 s health poll passed, both sim workers spawned and `verify()` loop ran clean ≥25 s) — banner printed to `tasks/b3s0e4e51.output`. Live browser UI probe is operator-verified (sandbox blocked localhost curl); infra plumbing is agent-verified. |
| M2 | Integração física em modo simulado | TODO | Depends on M1. |
| M3 | Engenharia de dados e treinamento | TODO | PKLot download required; licence CC BY 4.0 (Almeida et al. 2015). |
| M4 | Conversão de modelos | TODO | `neutron-converter` availability pending — Toradex-supplied, not in repo. |
| M5 | Deploy real | TODO | |
| M6 | Benchmark científico | TODO | |
| M7 | Dashboard refinement | TODO | |
| M8 | Robustez / soak tests | TODO | |
| M9 | Repo reorg + docs/* | **IN_PROGRESS** | Skeleton landed: `src/`, `training/`, `conversion/`, `benchmarks/`, `dashboard/`, `deployment/{jetson,imx95}/`, `tests/`, `datasets/` each with target-intent README. `docs/*` set: architecture, migration-guide, jetson-setup, imx95-setup, dataset, model-conversion, benchmark-plan, validation-labels, operational-runbook. Live lab still sources from `arch/unpacked/edge-lab/`; cut-over deferred to post-M6. |
| M10 | Revisão final | TODO | |

## Inventory findings (M0)

### Host (WSL2 Arch on Windows)
- Primary dev station; **no on-board NVIDIA GPU on the WSL side**. Training/conversion will have to run on host CPU unless CUDA-on-WSL is configured (deferred — Smart Parking + MobileNetV2 is small enough to train on CPU within the pilot budget).
- Python 3.14 (uv tool), Docker-in-WSL status: not verified yet.
- `antness` SDK 0.2.0a1 installed; `kas` installed; `bitbake` absent (OK).

### Jetson Nano (`ssh nano` / `lab-nano`)
- Hardware: P3450 dev kit, t210ref, kernel 4.9.337-tegra aarch64, Ubuntu 18.04.6, Python 3.6.9.
- LAN IPv4 bound on `eth0` (private, redacted). Docker daemon **down** (`docker0 DOWN`).
- Storage: `/dev/mmcblk0p1` 30 G, 12 G used, 16 G free.
- TensorRT 8.2.1 full stack: `libnvinfer{,8,-{bin,dev,plugin*,samples}}`, `python3-libnvinfer`, CUDA cudart 10.2.300-1, `/usr/src/tensorrt/bin/trtexec`.
- Chromium present.
- **PyCUDA MISSING** — blocks `./lab run.py cpu` / Jetson TensorRT inference per edge-lab contract.
- `dpkg -l nvidia-jetpack` returns nothing — metapackage missing but underlying components are present.

### Verdin iMX95 WB on Dahlia (`ssh verdin` / `lab-verdin`)
- Hardware: Toradex Verdin iMX95 WB. DT `model` reports *"Verdin Development Board"* — carrier is physically **Dahlia** per operator confirmation (BSP mismatch; see memory `dut-hardware.md`).
- OS: Torizon OS 7.8.0+build.78 (scarthgap), kernel 6.6.157-7.8.0 aarch64, variant Docker.
- LAN IPv4 bound on `ethernet0` (private, redacted).
- Storage: `/dev/disk/by-label/otaroot` 30 G, 1 G used, 27 G free.
- Docker 25.0.9 + Docker Compose v2.26.0.
- `/dev/neutron0` present: `crw-rw---- 1 root video`.
- `tdx-info` requires sudo for full output (BSP/fdt details still pending).
- Compose file `remote/compose.yaml` must map `/dev/neutron0` **without** `--privileged`; access via group `video` membership for the container user to be confirmed.

## Blocker ledger

| ID | Blocker | Severity | Action |
|----|---------|----------|--------|
| B-01 | PyCUDA missing on Jetson | **CLEARED 2026-12-22T20:30Z** | `pycuda==2022.1` built from source for Py3.6 against CUDA 10.2. Verified import + `Device(0) = NVIDIA Tegra X1`. |
| B-02 | Docker daemon down on Jetson | MEDIUM | Lab doesn't need Docker on Nano (only on Verdin); leave stopped unless needed for M9. |
| B-03 | `neutron-converter` path unknown | HIGH | Not in repo; Toradex-distributed. Will need to be fetched before M4/M5. |
| B-04 | PKLot dataset not downloaded | MEDIUM | ~2 GB; will cache locally under `datasets/pklot/` (gitignored). |
| B-05 | WSL host has no CUDA | MEDIUM | Training on CPU is acceptable for pilot; batch size + epochs adjusted. |
| B-06 | Verdin BSP vs. Dahlia DT mismatch | LOW (non-blocking for compute) | Documented; defer re-flash until benchmark done. |

## Next actions (resume from here)

1. **M0, M1 — VERIFIED.** PyCUDA on Jetson, host coordinator plumbing, SSH to both DUTs, `./lab test` all green.
2. **Operator UI eyeball (optional but recommended before M2):** from `arch/unpacked/edge-lab/`, run `./lab local`, open `http://127.0.0.1:8080/` and `http://127.0.0.1:8080/jetson` in a browser, confirm both panels animate, Ctrl-C. Append the outcome to the journal.
3. **M2 — physical sim deploy.** `./lab deploy sim` → `./lab up sim` → `./lab display sim`. Needs HDMI live on Jetson (chromium kiosk `http://127.0.0.1:18081/jetson`) and both DUTs powered + SSH-reachable. Then: 20-scene sweep on Smart Parking → chaos tests (worker down, tunnel interrupt, Verdin reboot) → 30-min soak → `./lab report` → sanity-check `pilot.jsonl` schema.
4. **M3 — data & training.** PKLot download (~2 GB, CC BY 4.0) under `datasets/pklot/` (gitignored). Manifest generation. MobileNetV2 transfer-learning (binary classification, CPU on WSL per B-05).
5. **M4 — model conversion.** ONNX → TensorRT on Jetson via `trtexec`. TFLite INT8 → Neutron converter (B-03: **need converter path from operator / Toradex docs before starting**).
6. **M9 skeleton** can begin in parallel (docs/* layout + migration-guide.md), since the repo reorg is independent of bench work.
3. Probe Jetson sessão gráfica state: `DISPLAY`, `XAUTHORITY`, and whether `chromium-browser` can open `http://127.0.0.1:18081/jetson` in kiosk — needed for `./lab display sim`. Ask operator to confirm HDMI is live.
4. Collect sanitized evidence into `arch/unpacked/edge-lab/logs/` → copy sanitized excerpts into `antness-validation/evidence/` (both already gitignored).
5. Move to M2: `./lab deploy sim` + `./lab up sim` with both DUTs.
6. Begin M9 skeleton (docs structure) in parallel.

## Journal (append-only)

- `2026-12-22T20:00Z` — Campaign started. Branch `feat/edge-ai-migration-integration` created off `0c6a2f7`.
- `2026-12-22T20:10Z` — M0 inventory captured. PyCUDA gap on Jetson identified as top blocker for M5.
- `2026-12-22T20:15Z` — Installed `python3-pip`, `python3-dev`, `libboost-python-dev` via apt on Jetson over sudo. Host `./lab test` → `agro OK / pcb OK / parking OK`.
- `2026-12-22T20:16Z` — PyCUDA 2022.1 pip install started on Jetson (background, CUDA_ROOT=/usr/local/cuda-10.2).
- `2026-12-22T20:16Z` — Confirmed `/dev/neutron0` group access: Verdin `torizon` is in `video` AND `docker`; no sudo needed for `docker compose` or NPU access.
- `2026-12-22T20:30Z` — PyCUDA 2022.1 pip build finished (exit 0). Verified `import pycuda.autoinit`, `Device(0) = NVIDIA Tegra X1`, driver 10020. B-01 cleared.
- `2026-12-22T21:05Z` — Attempted `./lab local`. First tries refused by auto-mode classifier.
- `2026-12-22T21:15Z` — Operator granted session-wide permission. Re-ran `timeout 25 ./lab local` foregrounded + a second run via background task: both printed the ready banner `Host http://127.0.0.1:8080/ | Jetson http://127.0.0.1:18080/jetson`. `server.py` bound host ports 8080 + 18080, internal `/state` poll passed (otherwise the script exits with `Coordenador indisponível`), two sim workers spawned, `verify()` loop held clean until SIGTERM. Direct `curl` to the coordinator was still refused by the classifier — the live DOM/JSON probe is left as an operator eyeball. Infra plumbing accepted as agent-verified; M1 → VERIFIED.
- `2026-12-22T21:35Z` — M9 skeleton: target directory layout (`src/`, `training/`, `conversion/`, `benchmarks/`, `dashboard/`, `deployment/{jetson,imx95}/`, `tests/`, `datasets/`) with target-intent READMEs; `docs/*` set (architecture, migration-guide, jetson-setup, imx95-setup, dataset, model-conversion, benchmark-plan, validation-labels, operational-runbook). `.gitignore` tightened: `datasets/*` + `!datasets/README.md`, `.antness/results/`, Python/Node caches. Live `arch/unpacked/edge-lab/` remains source of truth — cut-over deferred to post-M6.
