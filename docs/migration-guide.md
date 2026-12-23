# Migration guide — Jetson Nano TensorRT → Verdin iMX95 Neutron

Opinionated, step-by-step walkthrough for teams moving a production Edge-AI workload off the Jetson Nano onto the Toradex Verdin iMX95 WB on Dahlia with the NXP Neutron NPU.

## Who this is for

- Edge-AI engineers who already run MobileNet-class models on a Jetson Nano and need JetPack-independent silicon.
- Integrators evaluating Toradex Torizon OS + Neutron NPU against an existing TensorRT baseline.
- Reviewers looking for a reproducible, hardware-grounded comparison rather than vendor-supplied numbers.

## The honest state of the pin

### Jetson side (frozen, by contract)

- JetPack 4.6.6 / L4T R32.7.6, kernel 4.9.337-tegra, Ubuntu 18.04.6.
- TensorRT 8.2.1.8, CUDA 10.2, Python 3.6.9.
- PyCUDA 2022.1 (built from source; no wheel exists for Py3.6 + CUDA 10.2).
- **No JetPack upgrade.** The edge-lab contract explicitly pins this stack.

### Verdin side

- Torizon OS 7.8.0+build.78 (scarthgap), kernel 6.6.157-7.8.0 aarch64.
- Docker 25.0.9 + Docker Compose v2.26.0 ship with the OS.
- Neutron NPU on `/dev/neutron0`; `torizon` is already in `video` and `docker`.
- **BSP vs. carrier mismatch (B-06):** device-tree `model` string reads "Verdin Development Board" even though the physical carrier is Dahlia. Use `imx95-verdin-wifi-dahlia.dtb` when a BSP re-flash becomes necessary.

## Phases

| Phase | Deliverable | Status |
|-------|-------------|--------|
| 0 — Inventory | Validated hardware + toolchain report per DUT. | Done (M0). |
| 1 — Host plumbing | `./lab test` + `./lab local` green on host coordinator. | Done (M1). |
| 2 — Simulated end-to-end | `./lab up sim` with both DUTs streaming scene changes. | Pending bench. |
| 3 — Data + training | PKLot manifest, MobileNetV2 FP32 Keras artefact. | Pending. |
| 4 — Conversion | ONNX → TensorRT engine on Nano; TFLite INT8 → Neutron bundle on Verdin. | Pending Neutron converter path (B-03). |
| 5 — Real deploy | `./lab up real` with native backends on both DUTs. | Pending Phase 4. |
| 6 — Benchmark | P50/P90/P95/P99 latency, throughput, utilization, accuracy, confusion matrix. | Pending. |

## Non-goals of this guide

- Vendor marketing. We publish the measurement contract; raw numbers come from `benchmarks/results/`.
- A "universal" edge platform. Both DUTs are real hardware with real constraints — this guide names them.
- A model zoo. One model (MobileNetV2 Smart Parking) is enough to compare two silicon paths honestly.

## Reference sections

- `docs/architecture.md` — host + DUT topology, data flow, device identity table.
- `docs/jetson-setup.md` — Nano bring-up, PyCUDA build.
- `docs/imx95-setup.md` — Verdin bring-up, Dahlia carrier caveats.
- `docs/model-conversion.md` — ONNX / TFLite / Neutron pipelines.
- `docs/benchmark-plan.md` — measurement contract, failure modes to reject.
- `docs/operational-runbook.md` — bring-up, teardown, troubleshooting at the bench.
