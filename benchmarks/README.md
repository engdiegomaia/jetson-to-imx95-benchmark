# benchmarks/

Reproducible head-to-head measurement harness for Jetson Nano + TensorRT vs Verdin iMX95 + Neutron NPU.

## Measurement contract (M6)

Per DUT × backend × precision:
- **≥ 1000 inferences** per run
- **≥ 3 runs** per configuration
- **Latency** reported as P50 / P90 / P95 / P99 (ms)
- **Throughput** reported as sustained inferences/sec over the 1000-shot window
- **Resource utilization** sampled during the run: CPU %, memory, NPU/GPU %, package power (where exposed)
- **Accuracy** reported against a held-out PKLot test slice with confusion matrix

## Export formats

- `benchmarks/results/<timestamp>-<dut>-<backend>.json` — canonical, machine-readable.
- `benchmarks/results/<timestamp>-summary.csv` — row-per-config, spreadsheet-friendly.
- `benchmarks/results/<timestamp>-report.md` — human-readable summary with charts.

All three generated from the same source; disagreement is a bug.

## Anti-patterns to reject

- Single-shot measurements.
- Timing that includes model load.
- Synthetic inputs presented as real-data evidence.
- "VERIFIED" labels on configs that were only exercised via mocks when hardware was required.
