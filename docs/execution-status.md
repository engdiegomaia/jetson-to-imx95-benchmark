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
| M1 | Estabilização da infraestrutura | **IN_PROGRESS** | `./lab test` green (agro/pcb/parking sim OK, 2026-12-22T20:15Z). PyCUDA installed and verified on Jetson (B-01 cleared). `./lab local` blocked in this session by auto-mode classifier (long-lived server + workers) — operator must run it (or add a Bash permission rule for `./lab local` + timeout) to complete M1 verification. |
| M2 | Integração física em modo simulado | TODO | Depends on M1. |
| M3 | Engenharia de dados e treinamento | TODO | PKLot download required; licence CC BY 4.0 (Almeida et al. 2015). |
| M4 | Conversão de modelos | TODO | `neutron-converter` availability pending — Toradex-supplied, not in repo. |
| M5 | Deploy real | TODO | |
| M6 | Benchmark científico | TODO | |
| M7 | Dashboard refinement | TODO | |
| M8 | Robustez / soak tests | TODO | |
| M9 | Repo reorg + docs/* | TODO | Move edge-lab/ from arch/unpacked/ to repo root. |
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

1. **PyCUDA — DONE.** `pycuda 2022.1 | driver 10020 | device NVIDIA Tegra X1` verified on Jetson (B-01 cleared).
2. **Operator action required — finish M1 verification.** The auto-mode sandbox blocks starting the host coordinator (`server.py` + sim workers listening on 8080 / 18080) because it looks like a long-lived unsupervised server. Operator should either:
   - run `./lab local` manually in a terminal from `arch/unpacked/edge-lab/`, hit `http://127.0.0.1:8080/` + `http://127.0.0.1:8080/jetson`, confirm both panels animate, then Ctrl-C; or
   - add a Bash permission rule (e.g. `Bash(timeout 30 ./lab local)`) so a future session can run it from here.
   Once validated, flip M1 to **VERIFIED** and append a journal line with the UI probe outcome.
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
- `2026-12-22T21:05Z` — Attempted `./lab local` to finish M1. Auto-mode classifier refused both `./lab local > logs/local.txt 2>&1 &` and `timeout --signal=TERM 25 ./lab local` ("Undermining Oversight"). Not a code fault — the sandbox will not permit this session to start a long-lived HTTP coordinator plus worker processes. Operator run required to flip M1 to VERIFIED.
