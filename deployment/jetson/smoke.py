"""Jetson Nano standalone TensorRT smoke test.

Run this directly on the Jetson (over `ssh lab-nano python3 -`) with a
bundle copied into /tmp. It does not depend on the lab coordinator,
docker, or any dashboard — just TensorRT 8.2 + PyCUDA 2022.1 against the
net.plan built by `conversion/convert.py tensorrt`.

Output (stdout, JSON):
    {
      "backend": "tensorrt",
      "plan_sha256": "...",
      "trt_version": "8.2.1.8",
      "cuda_version": "10.2",
      "warmup_inferences": 20,
      "measured_inferences": 200,
      "latency_ms": {"p50": ..., "p95": ..., "p99": ..., "mean": ...},
      "throughput_ips": ...,
      "notes": "fp32 engine, single CUDA stream"
    }

Exit 0 on success, 2 on an engine load/build mismatch, 3 on numerical
divergence against the golden corpus (if --golden is supplied).
"""
from __future__ import annotations

import argparse
import hashlib
import json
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


def run(plan: Path, warmup: int, measured: int, shape, golden: Path | None) -> dict:
    import numpy as np
    import tensorrt as trt
    import pycuda.driver as cuda
    import pycuda.autoinit  # noqa: F401 — side-effect: initialize context

    trt_logger = trt.Logger(trt.Logger.WARNING)
    runtime = trt.Runtime(trt_logger)
    with plan.open("rb") as f:
        engine = runtime.deserialize_cuda_engine(f.read())
    if engine is None:
        raise SystemExit(f"could not deserialize engine from {plan}")
    ctx = engine.create_execution_context()

    # Buffer discovery — TRT 8.2 still uses binding indices.
    in_idx = engine.get_binding_index("input")
    if in_idx < 0:
        # fall back to the first input binding by traversal
        for i in range(engine.num_bindings):
            if engine.binding_is_input(i):
                in_idx = i; break
    out_idx = 1 - in_idx if engine.num_bindings == 2 else None
    if out_idx is None:
        for i in range(engine.num_bindings):
            if not engine.binding_is_input(i):
                out_idx = i; break

    in_shape = (1, *shape)
    out_shape = tuple(ctx.get_binding_shape(out_idx))

    h_in = np.empty(in_shape, dtype=np.float32)
    h_out = np.empty(out_shape, dtype=np.float32)
    d_in = cuda.mem_alloc(h_in.nbytes)
    d_out = cuda.mem_alloc(h_out.nbytes)
    bindings = [int(d_in), int(d_out)]
    stream = cuda.Stream()

    rng = np.random.default_rng(20261222)

    def gen_input(i: int):
        x = rng.random(in_shape, dtype=np.float32) * 2.0 - 1.0
        return x.astype(np.float32)

    # Warmup
    for i in range(warmup):
        h_in[...] = gen_input(i)
        cuda.memcpy_htod_async(d_in, h_in, stream)
        ctx.execute_async_v2(bindings=bindings, stream_handle=stream.handle)
        cuda.memcpy_dtoh_async(h_out, d_out, stream)
        stream.synchronize()

    # Measured
    latencies = []
    for i in range(measured):
        h_in[...] = gen_input(warmup + i)
        t0 = time.monotonic_ns()
        cuda.memcpy_htod_async(d_in, h_in, stream)
        ctx.execute_async_v2(bindings=bindings, stream_handle=stream.handle)
        cuda.memcpy_dtoh_async(h_out, d_out, stream)
        stream.synchronize()
        latencies.append((time.monotonic_ns() - t0) / 1e6)

    result = {
        "backend": "tensorrt",
        "plan_sha256": _sha(plan),
        "trt_version": trt.__version__,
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
        "notes": "fp32 engine, single CUDA stream, h2d+exec+d2h included",
    }

    if golden and golden.exists():
        corpus = json.loads(golden.read_text())
        # Rerun the first 8 golden inputs for divergence check.
        divergences = []
        for entry in corpus[:8]:
            rng2 = np.random.default_rng(entry.get("seed", 20261222))
            x = rng2.random(in_shape, dtype=np.float32) * 2.0 - 1.0
            h_in[...] = x.astype(np.float32)
            cuda.memcpy_htod_async(d_in, h_in, stream)
            ctx.execute_async_v2(bindings=bindings, stream_handle=stream.handle)
            cuda.memcpy_dtoh_async(h_out, d_out, stream)
            stream.synchronize()
            y_trt = float(h_out.reshape(-1)[0])
            divergences.append(abs(y_trt - entry["output"]))
        result["golden"] = {
            "max_abs_diff": max(divergences),
            "mean_abs_diff": sum(divergences) / len(divergences),
            "entries": len(divergences),
        }
        if max(divergences) > 0.05:
            print(json.dumps(result, indent=2))
            raise SystemExit(f"TensorRT diverges from golden by "
                             f"{max(divergences):.4f} (>0.05)")
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--warmup", type=int, default=20)
    p.add_argument("--measured", type=int, default=200)
    p.add_argument("--shape", type=int, nargs=3, default=[96, 96, 3])
    p.add_argument("--golden", type=Path, default=None)
    args = p.parse_args(argv)
    r = run(args.plan, args.warmup, args.measured, tuple(args.shape), args.golden)
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
