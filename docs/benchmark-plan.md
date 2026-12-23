# Benchmark plan (M6)

## What we're measuring

Per `(DUT, backend, precision)` configuration:

| Metric | Shape | Why it matters |
|--------|-------|----------------|
| Latency | P50, P90, P95, P99 (ms) | Tails decide whether a real deployment misses a frame. The mean hides them. |
| Throughput | sustained inferences/s | Captures what the DUT sustains, not what it can burst. |
| CPU, memory | % and MiB sampled at 1 Hz | Shows whether the backend offloads cleanly. |
| NPU / GPU utilization | % sampled at 1 Hz | Evidence the accelerator is doing the work, not the CPU. |
| Package power | W sampled at 1 Hz where exposed | Energy per inference matters at the edge. |
| Accuracy | top-1 on held-out PKLot slice | Precision/recall gap after conversion is the headline risk. |
| Confusion matrix | 2×2 (occupied / empty) | Per-class failure, not just an overall number. |

## Run contract

- **≥ 1000 inferences** per run.
- **≥ 3 runs** per configuration — median is reported; min/max shown in error bars.
- First 50 inferences discarded (warm-up); timing excludes model load.
- Scene sequence is deterministic (`scenes.json`) and identical across backends.
- Same held-out PKLot test slice across both DUTs.

## Failure modes that invalidate a result

- Single-shot measurement.
- Timing includes model load, delegate init, or first-engine build.
- Synthetic inputs presented as real-data evidence.
- Silent CPU fallback on the Verdin side (Neutron delegate must load or the worker exits).
- "VERIFIED" written for a configuration that was only exercised via mocks when the campaign calls for real hardware.
- Numbers reported from a run where `./lab report` flagged a tunnel interruption.

## Export

`benchmarks/results/<ISO8601>-<dut>-<backend>.json` (canonical) + `-summary.csv` + `-report.md`. All three emitted by the same code path from the same `pilot.jsonl`. Any divergence is a bug.
