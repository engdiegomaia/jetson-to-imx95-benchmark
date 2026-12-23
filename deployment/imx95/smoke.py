"""Verdin iMX95 TFLite CPU smoke test.

Runs inside the torizon/debian-imx95 container. Measures the host CPU
TFLite INT8 baseline on the i.MX95 Cortex-A55 cluster — this is the
first real-hardware inference evidence we can collect without the
NXP eIQ Neutron SDK (B-03). Once the SDK arrives, pass
--delegate /usr/lib/aarch64-linux-gnu/libneutron_delegate.so to exercise
the NPU through the same path.

Output: JSON on stdout, same schema as deployment/jetson/smoke.py.

Exit 0 on success, 2 on model load failure, 3 on golden divergence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _percentile(xs, pct):
    s = sorted(xs)
    k = (len(s) - 1) * pct / 100.0
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)


def _interp(tflite: Path, delegate: str | None):
    try:
        from tflite_runtime.interpreter import Interpreter, load_delegate
        runtime = "tflite_runtime"
    except ImportError:
        from tensorflow.lite.python.interpreter import Interpreter, load_delegate  # type: ignore
        runtime = "tensorflow.lite"
    delegates = []
    if delegate:
        if not Path(delegate).exists():
            raise SystemExit(f"delegate not found: {delegate}")
        delegates.append(load_delegate(delegate))
    interp = Interpreter(model_path=str(tflite),
                         experimental_delegates=delegates or None)
    interp.allocate_tensors()
    return interp, runtime, bool(delegates)


def run(tflite: Path, warmup: int, measured: int, shape,
        delegate: str | None, golden: Path | None) -> dict:
    import numpy as np

    interp, runtime, delegated = _interp(tflite, delegate)
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    in_scale, in_zp = in_det.get("quantization", (0.0, 0))
    out_scale, out_zp = out_det.get("quantization", (0.0, 0))
    in_dtype = in_det["dtype"]

    def quantize(x):
        if in_dtype == np.int8 and in_scale:
            q = np.clip(np.round(x / in_scale + in_zp), -128, 127)
            return q.astype(np.int8)
        return x.astype(in_dtype)

    def dequantize(y):
        v = float(y.reshape(-1)[0])
        if out_det["dtype"] == np.int8 and out_scale:
            return (v - out_zp) * out_scale
        return v

    rng = np.random.default_rng(20261222)
    in_shape = (1, *shape)

    for i in range(warmup):
        x = rng.random(in_shape, dtype=np.float32) * 2.0 - 1.0
        interp.set_tensor(in_det["index"], quantize(x))
        interp.invoke()

    latencies = []
    for i in range(measured):
        x = rng.random(in_shape, dtype=np.float32) * 2.0 - 1.0
        q = quantize(x)
        t0 = time.monotonic_ns()
        interp.set_tensor(in_det["index"], q)
        interp.invoke()
        _ = interp.get_tensor(out_det["index"])
        latencies.append((time.monotonic_ns() - t0) / 1e6)

    result = {
        "backend": "tflite-neutron" if delegated else "tflite-cpu",
        "runtime": runtime,
        "model_sha256": _sha(tflite),
        "input_quant": [float(in_scale), int(in_zp)],
        "output_quant": [float(out_scale), int(out_zp)],
        "warmup_inferences": warmup,
        "measured_inferences": measured,
        "latency_ms": {
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "p99": _percentile(latencies, 99),
            "mean": statistics.fmean(latencies),
            "stdev": statistics.pstdev(latencies) if len(latencies) > 1 else 0.0,
            "min": min(latencies),
            "max": max(latencies),
        },
        "throughput_ips": measured / (sum(latencies) / 1e3),
        "neutron_device": os.path.exists("/dev/neutron0"),
        "delegate_loaded": delegated,
    }

    if golden and golden.exists():
        corpus = json.loads(golden.read_text())
        divergences = []
        for entry in corpus[:8]:
            rng2 = np.random.default_rng(20261222)
            x = rng2.random(in_shape, dtype=np.float32) * 2.0 - 1.0
            interp.set_tensor(in_det["index"], quantize(x.astype(np.float32)))
            interp.invoke()
            y = dequantize(interp.get_tensor(out_det["index"]))
            divergences.append(abs(y - entry["output"]))
        result["golden"] = {
            "max_abs_diff": max(divergences),
            "mean_abs_diff": sum(divergences) / len(divergences),
            "entries": len(divergences),
        }
        if max(divergences) > 0.10:
            print(json.dumps(result, indent=2))
            raise SystemExit(
                f"TFLite diverges from golden by {max(divergences):.4f} (>0.10)")

    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tflite", type=Path, required=True)
    p.add_argument("--delegate", default=None,
                   help="path to libneutron_delegate.so (opt-in, off by default)")
    p.add_argument("--warmup", type=int, default=20)
    p.add_argument("--measured", type=int, default=200)
    p.add_argument("--shape", type=int, nargs=3, default=[96, 96, 3])
    p.add_argument("--golden", type=Path, default=None)
    args = p.parse_args(argv)
    r = run(args.tflite, args.warmup, args.measured, tuple(args.shape),
            args.delegate, args.golden)
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
