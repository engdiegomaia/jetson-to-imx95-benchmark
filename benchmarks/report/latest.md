# Benchmark report

| DUT | Backend | Precision | p50 ms | p95 ms | p99 ms | ips | n | notes |
|---|---|---|---:|---:|---:|---:|---:|---|
| host-cpu | tflite-cpu | int8 | 0.53 | 0.73 | 0.88 | 1811 | 500 | fixture bundle TEST_ONLY |
| host-cpu | tflite-cpu | int8 | 0.53 | 0.75 | 0.95 | 1735 | 1000 |  |

## Measurement contract

- Warmup inferences discarded (see n_warmup in CSV).
- Timing via `time.monotonic_ns`, host-side only; on-DUT smoke
  scripts measure full set_tensor + invoke + get_tensor on int8
  TFLite and full h2d + execute + d2h on TensorRT.
- `ips` = `n_measured / sum(latencies)` — lower bound on steady-state throughput.

## Not an apples-to-apples claim

- Jetson TensorRT runs in FP32/FP16 vs Verdin TFLite INT8 — precision affects accuracy and timing.
- Jetson uses PyCUDA explicit h2d/d2h transfer; Verdin TFLite is zero-copy.
- Compare backends within one DUT for runtime comparisons; compare DUTs with matched precision only.
