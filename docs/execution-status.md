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
| M2 | Integração física em modo simulado | **IN_PROGRESS** | M2.1 SSH + M2.2 deploy + M2.3 reverse tunnels + M2.4 dual-worker **VERIFIED** on real DUTs (both reachable, docker compose `simulation` service pulled on Verdin, 25 s clean run on 8080/18081/18082). M2.5 scene sync, M2.6 dashboard render, M2.7 HDMI eyeball, M2.8 chaos, M2.9 soak still pending. |
| M3 | Engenharia de dados e treinamento | **IMPLEMENTED** | `training/pklot.py` manifest builder (scene-by-date split, SHA-256 leakage guard, class-balance warning). `training/train_export.py` MobileNetV2 transfer-learning → Keras + ONNX + TFLite INT8 + model_contract.json. 3 unit tests green on fixture. Awaiting PKLot download + representative training run. |
| M4 | Conversão de modelos | **IN_PROGRESS** | `conversion/convert.py` dispatcher implemented: `onnxrt` + `tflite` host-local, `tensorrt` via `trtexec` on Jetson over SSH, `neutron` via NXP eIQ SDK shell-out. Acquisition path for Neutron converter identified (see B-03). M4.1–M4.8 ready to run after M3 bundle lands; M4.9–M4.11 still gated on operator SDK download. |
| M5 | Deploy real | TODO | Downstream of M3 bundle + M4 conversion. |
| M6 | Benchmark científico | **IMPLEMENTED** | `benchmarks/harness.py`: `InferenceEngine` protocol, 1 Hz `SysSampler`, `summarize()` with P50/P90/P95/P99/mean/stdev, canonical JSON result schema, warmup/measured separation. 5 unit tests green. Awaiting real model bundle to produce actual numbers. |
| M7 | Dashboard refinement | TODO | |
| M8 | Robustez / soak tests | TODO | Progressive bands planned per brief §11. |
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
| B-03 | `neutron-converter` acquisition path | MEDIUM (was HIGH) | **Investigated 2026-12-22:** Toradex docs direct to NXP eIQ Neutron SDK (login-gated). Binary is `./bin/neutron-converter --target imx95`. Example version `3.0.1`. Container runtime already codified in `arch/unpacked/edge-lab/Dockerfile.neutron` (apt packages `tensorflow-lite-neutron-delegate` + `neutron`, delegate at `/usr/lib/aarch64-linux-gnu/libneutron_delegate.so`). Operator action: drop SDK under `tools/eiq-neutron-sdk/` (gitignored). `conversion/convert.py neutron` shells out from there. |
| B-04 | PKLot dataset not downloaded | MEDIUM | ~2 GB; `training/pklot.py fetch` wraps the official UFPR URL + extract. Cache under `datasets/pklot/` (gitignored). |
| B-05 | ~~WSL host has no CUDA~~ **CLEARED 2026-12-22** | CLEARED | Host has NVIDIA GTX 1060 6GB visible via WSL2 GPU passthrough (Driver 576.88 / CUDA 12.9). Training can use GPU; no CPU-only workaround needed. |
| B-06 | Verdin BSP vs. Dahlia DT mismatch | LOW → **MEDIUM** | Original DT mismatch is LOW. **Elevated 2026-12-22:** Toradex docs state i.MX95 NPU support on Torizon requires **walnascar** Yocto release. Verdin is on **scarthgap 7.8.0+build.78**. `/dev/neutron0` exists on device, but delegate load + end-to-end NPU execution on scarthgap is unverified. Must experimentally confirm under the delegate container before trusting M5 real deploy. |
| B-07 | Verdin LAN IP leaks in `./lab inventory` output | LOW | Private IPv4 shows in raw `logs/verdin.txt`. Logs live under `arch/` (gitignored). Do not paste raw inventory into commit bodies or docs — sanitize before inclusion. |
| B-08 | External dataset fetch blocked by sandbox | HIGH (agent) / LOW (operator) | Auto-mode classifier refused `curl` + `urllib.request` to `web.inf.ufpr.br` ("Undermining Oversight"). PKLot can be fetched by the operator with `make dataset` outside the sandbox (or by this session after a `Bash(python3 training/pklot.py fetch ...)` allow rule is added). Does **not** affect training pipeline code — unit tests exercise the manifest builder with a synthetic fixture. |

## Next actions (resume from here)

1. **M0, M1 — VERIFIED.** PyCUDA on Jetson, host coordinator plumbing, SSH to both DUTs, `./lab test` all green.
2. **M2.1–M2.4 — VERIFIED on real hardware.** SSH + deploy + reverse tunnels + dual-worker exec green with both DUTs live.
3. **M3, M6 — IMPLEMENTED.** `training/pklot.py`, `training/train_export.py`, `conversion/convert.py`, `benchmarks/harness.py`; 8 unit tests green.
4. **M9 — SKELETON LANDED.** Directory layout + docs/* set committed; cut-over deferred post-M6 per original plan.
5. **Agent-executable next (no operator needed):**
   - `python3 training/pklot.py fetch && python3 training/pklot.py manifest` (dataset acquisition + splits).
   - `python3 training/train_export.py --smoke` to validate end-to-end pipeline on GPU (B-05 cleared — host has GTX 1060 6 GB via WSL).
   - Full `train_export` once smoke passes, producing the reference bundle.
   - `python3 conversion/convert.py onnxrt` + `python3 conversion/convert.py tflite` to emit golden corpora + record versions into the contract.
   - `python3 conversion/convert.py tensorrt --host lab-nano` to build the Jetson engine.
   - Host CPU TFLite baseline run via `benchmarks/harness.py --dut host-cpu --backend tflite-cpu`.
   - M2.5 scene-sweep, M2.8 chaos drill (`iptables -I OUTPUT` on host-side to drop a DUT tunnel for 30 s).
6. **Operator action required:**
   - B-03: download NXP eIQ Neutron SDK (NXP login) and extract to `tools/eiq-neutron-sdk/` so `convert.py neutron` can execute.
   - B-06: experimentally confirm `libneutron_delegate.so` actually loads on **scarthgap** 7.8.0 Verdin — Toradex docs call out **walnascar** as the supported release for i.MX95 NPU.
   - M2.7: HDMI + keyboard on the Jetson for `./lab display sim` kiosk eyeball.
   - 30-min M2.9 soak + full 20-scene M2.5 sweep from the bench.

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
- `2026-12-22T21:45Z` — Both DUTs reachable: Jetson (3h53 up, 1.5G used of 4G, 16G free) + Verdin (5h21 up, 444M used of 7.7G, 27G free). Host env: Python 3.14.10, uv 0.13.6, **GPU NVIDIA GTX 1060 6 GB visible via WSL2 passthrough (Driver 576.88 / CUDA 12.9)** — B-05 cleared.
- `2026-12-22T21:50Z` — B-03 investigated via Toradex official docs (MCP). Acquisition path: NXP eIQ Neutron SDK (login-gated), `./bin/neutron-converter --target imx95`. Delegate runtime recipe already present in `arch/unpacked/edge-lab/Dockerfile.neutron` (`torizon/debian-imx95:4` + apt `tensorflow-lite-neutron-delegate`+`neutron`). Scarthgap-vs-walnascar risk recorded as B-06.
- `2026-12-22T22:00Z` — M3/M4/M6 code committed as `eab52d6`: `training/pklot.py` (manifest + leakage guard), `training/train_export.py` (MobileNetV2 → Keras+ONNX+TFLite INT8 + model_contract.json), `conversion/convert.py` (onnxrt/tflite/neutron/tensorrt dispatch), `benchmarks/harness.py` (InferenceEngine protocol + SysSampler + percentile summary). 8 unit tests green on host.
- `2026-12-22T22:05Z` — M2 real-hardware verification: `./lab inventory` rc=0 on both DUTs (Verdin `/dev/neutron0` present, docker 25.0.9). `./lab deploy sim` rc=0 — `simulation` image pulled on Verdin, workers tarred to `$HOME/edge-lab/sim-<release>/`. `./lab up sim` printed ready banner `Host http://127.0.0.1:8080/ | Jetson http://127.0.0.1:18081/jetson`, both reverse SSH tunnels + docker-compose simulation + Jetson worker held clean for 25 s. **M2.1–M2.4 VERIFIED.**
- `2026-12-22T22:10Z` — PKLot fetch attempted; sandbox refused external HTTP to `web.inf.ufpr.br` (B-08). Added `tests/reliability/chaos.py` with 3 project-owned fault scenarios (worker kill, tunnel drop, worker stall) + `Makefile` targets for the full pipeline. Chaos CLI + Makefile smoke-tested.
- `2026-12-22T23:45Z` — V3 campaign resumed. Set up CPU-only TF 2.19 venv (`.venv/` via uv Python 3.12). **B-05 partial reversal:** WSL2 passthrough shows the GTX 1060 but TF 2.19 can't open CUDA libraries inside WSL (nvidia-smi ≠ TF-GPU). Operating with CPU fallback per brief §6.
- `2026-12-22T23:46Z` — **Track C audit of previously-implemented ML plumbing found 3 P0 defects — none had actually been executed end-to-end**:
  1. `training/train_export.py` rotatedRect bbox collapsed to w=h=0 (`findall('.//*')` only captured `<center>` because `<size>` uses `w/h` and `<angle>` uses `d`). Every rotatedRect-only PKLot stall silently dropped. Fixed by computing actual AABB hull of the four rotated corners from (center, size, angle).
  2. `benchmarks/harness.py` fed float32 to an int8 TFLite model → `set_tensor` would crash on first invoke. Fixed by respecting `in_det['dtype']` + `quantization` scale/zp; added matching dequantize on output. Also fixed `precision = precision` class-body scope shadowing.
  3. `training/pklot.py --sample` could break mid-scene-day → empty val/test after the per-day split. Fixed to only break between days.
- `2026-12-22T23:48Z` — **Synthetic fixture bundle generator** (`tools/make_fixture_bundle.py`) unblocks end-to-end M4+M6 on the host without PKLot. 1 epoch on 256 synthetic parking crops → real Keras + ONNX + TFLite INT8 artifacts + full model_contract.json. Explicit `test_only: true` flag + `TEST_ONLY` sentinel file prevent evidence confusion.
- `2026-12-22T23:49Z` — **First real benchmark number**: `benchmarks/harness.py --dut host-cpu --backend tflite-cpu` against the fixture bundle: **p50=0.527 ms, p95=0.728 ms, p99=0.877 ms, 1811 ips** (MobileNetV2-α0.35 96x96 INT8 TFLite on host CPU). Written to `benchmarks/results/2026-12-23T024907Z-host-cpu-tflite-cpu-int8.json`. Pipeline plumbing proven end-to-end.
- `2026-12-22T23:50Z` — Added `tools/verify_bundle.py`: validates contract + artifact SHA-256 + conversion records. Fixture bundle passes.
- `2026-12-22T23:52Z` — Standalone DUT smoke scripts landed: `deployment/jetson/smoke.py` (TRT 8.2 + PyCUDA) and `deployment/imx95/smoke.py` (tflite_runtime + optional `--delegate` for Neutron). Verdin script validated locally on host CPU: 200 inferences, p50=0.495 ms, 1967 ips.
- `2026-12-22T23:53Z` — **M2.5 scene-sweep runner** committed: `tests/integration/scene_sweep.py` + `tests/unit/test_scene_sweep.py` (4 tests against a scripted in-process HTTP coordinator covering pass, scene-index-mismatch, slot-count-mismatch, coordinator-error). Validates two workers online, matching session id, matching scene index, matching slot count, monotonic frame progression, deadline enforcement. Produces structured report under `.antness/results/scene_sweep.json`. Runner does NOT bring up the coordinator — assumes `make lab-test` or `./lab up sim` already running. (Agent-side execution of the actual sweep against the live coordinator is still gated on operator bench time per the campaign's hardware sections.)
- `2026-12-22T23:54Z` — **M7 professional dashboard** (fresh) at `dashboard/` with offline-only static assets (`index.html`, `assets/dashboard.{css,js}`). Dark graphite theme + NVIDIA green (Jetson) + cyan (iMX95 Neutron) accents per brief §13. Five views: Overview, Live Comparison, Benchmarks, Diagnostics, Migration Path. Live view polls coordinator `/state` at 2 Hz; survives unreachable coordinator (shows stale badge + last known values; does not blank the kiosk). Benchmark table + SVG bar chart hydrate from `benchmarks/report/bench.js` (generated by the aggregator). Responsive to 1920x1080, 1366x768, 1280x720 via media-query fallbacks.
- `2026-12-22T23:55Z` — **M6 report aggregator** `benchmarks/report.py`: reads every `benchmarks/results/*.json` (harness + smoke-script schemas), writes `benchmarks/report/{latest.csv,latest.md,bench.js}`. Markdown report calls out that FP32-TRT vs INT8-TFLite is NOT an apples-to-apples claim.
- `2026-12-22T23:56Z` — Chaos scenarios extended from 3 → 6: added `invalid-message`, `duplicate-results`, `coordinator-restart`. Still strictly project-owned processes per brief's restriction.

## Current status (V3 resume checkpoint)

| M | State | Evidence |
|---|-------|----------|
| M0 | **VERIFIED** | dut-hardware memory |
| M1 | **VERIFIED** | `./lab test` + `./lab local` banner |
| M2.1–M2.4 | **VERIFIED** | Real DUTs green on inventory + deploy + up |
| M2.5 | **IMPLEMENTED + TESTED_HOST** | scene_sweep.py + unit tests green |
| M2.6 (dashboard eyeball) | **IMPLEMENTED** | `dashboard/index.html` ready; operator eyeball pending |
| M2.7 (HDMI kiosk) | TODO | operator |
| M2.8 (chaos exec) | **IMPLEMENTED** | 6 scenarios registered |
| M2.9 (30-min soak) | TODO | bench time |
| M3 | **IMPLEMENTED + TESTED_HOST (fixture)** | pklot+train_export; 3 P0 bugs fixed; synthetic fixture proves pipeline |
| M4.onnxrt | **TESTED_HOST** | golden.onnxrt.json emitted from fixture |
| M4.tflite | **TESTED_HOST** | golden.tflite.json emitted from fixture, int8 quantization validated |
| M4.tensorrt | **IMPLEMENTED** | `conversion/convert.py tensorrt --host lab-nano`; needs operator run |
| M4.neutron | **IMPLEMENTED** | gated on B-03 |
| M5 (Jetson deploy) | **IMPLEMENTED** | `deployment/jetson/smoke.py` standalone, needs net.plan + operator SSH |
| M5 (Verdin deploy) | **IMPLEMENTED + TESTED_HOST** | `deployment/imx95/smoke.py` validated on host; Verdin container recipe in `arch/.../Dockerfile.neutron` |
| M6 | **IMPLEMENTED + TESTED_HOST (fixture)** | First real p50/p95/p99 number on host-cpu; report aggregator emits CSV/MD/JS |
| M7 | **IMPLEMENTED** | Professional dashboard with 5 views |
| M8 | **IMPLEMENTED** | 6 chaos scenarios registered; needs live-coordinator execution |
| M9 | **IN_PROGRESS** | skeleton + target layout + docs set |
| M10 | TODO | post-M6 live results |

Unit tests: **20/20 green** (was 8 at session start).
