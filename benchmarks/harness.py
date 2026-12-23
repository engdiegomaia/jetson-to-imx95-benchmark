"""Reproducible measurement harness for the Jetson-vs-Verdin benchmark.

Reads `models/parking/bundle/model_contract.json` and the appropriate
backend artifact, then drives per-backend inference over a fixed input
sequence. Measurements follow the contract in `docs/benchmark-plan.md`:

    >=50 warm-up inferences (discarded)
    >=1000 measured inferences per run
    >=3 runs per config (caller loops)
    monotonic timing, batch=1
    sysfs sampling at 1Hz on a separate thread while measurements run

Backends plug in via the `InferenceEngine` protocol and are selected by
name on the CLI. Each run emits a canonical JSON blob under
`benchmarks/results/<timestamp>-<dut>-<backend>.json`.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import logging
import os
import platform
import statistics
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Protocol

logger = logging.getLogger("benchmarks.harness")

RESULTS_DIR = Path(os.environ.get("BENCH_RESULTS", "benchmarks/results"))


class InferenceEngine(Protocol):
    name: str
    backend: str
    precision: str

    def warmup(self, x) -> None: ...
    def infer(self, x) -> float: ...
    def close(self) -> None: ...


@dataclass
class RunResult:
    dut: str
    backend: str
    precision: str
    model_id: str
    model_sha256: str
    runtime_version: str
    host: dict
    warmup_iterations: int
    measured_iterations: int
    latency_ms: dict = field(default_factory=dict)
    throughput_ips: float = 0.0
    utilization: list = field(default_factory=list)
    started_at: str = ""
    duration_s: float = 0.0
    valid: bool = True
    notes: str = ""


# ---------------------------------------------------------- sysfs sampler

class SysSampler(threading.Thread):
    """Lightweight 1 Hz CPU/mem sampler — accelerator telemetry is
    backend-specific and lives beside this module."""

    def __init__(self, hz: float = 1.0) -> None:
        super().__init__(daemon=True)
        self._hz = hz
        self._stop_evt = threading.Event()
        self.samples: list[dict] = []

    def _snapshot(self) -> dict:
        try:
            with open("/proc/stat") as f:
                cpu = f.readline().split()
            with open("/proc/meminfo") as f:
                mem = {k.strip(": "): v for k, v in
                       (line.split(maxsplit=1) for line in f)}
            return {"t": time.monotonic(),
                    "cpu_jiffies": [int(v) for v in cpu[1:8]],
                    "mem_free_kb": int(mem.get("MemFree", "0 kB").split()[0]),
                    "mem_avail_kb": int(mem.get("MemAvailable", "0 kB").split()[0])}
        except (OSError, ValueError):
            return {"t": time.monotonic()}

    def run(self) -> None:
        while not self._stop_evt.is_set():
            self.samples.append(self._snapshot())
            self._stop_evt.wait(1.0 / self._hz)

    def stop(self) -> None:
        self._stop_evt.set()
        self.join(timeout=2)


# ---------------------------------------------------------- stat helpers

def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct / 100.0
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(latencies_ms: list[float]) -> dict:
    if not latencies_ms:
        return {}
    return {
        "p50": _percentile(latencies_ms, 50),
        "p90": _percentile(latencies_ms, 90),
        "p95": _percentile(latencies_ms, 95),
        "p99": _percentile(latencies_ms, 99),
        "mean": statistics.fmean(latencies_ms),
        "stdev": statistics.pstdev(latencies_ms) if len(latencies_ms) > 1 else 0.0,
        "min": min(latencies_ms),
        "max": max(latencies_ms),
    }


# ---------------------------------------------------------- core loop

def run(engine: InferenceEngine, inputs: Iterable, *,
        dut: str, warmup: int = 50, measured: int = 1000,
        notes: str = "", model_id: str = "", model_sha256: str = "",
        runtime_version: str = "") -> RunResult:
    seq = list(inputs)
    if len(seq) < warmup + measured:
        raise ValueError(
            f"need >= {warmup + measured} inputs, got {len(seq)}")
    for i in range(warmup):
        engine.warmup(seq[i])
    sampler = SysSampler()
    sampler.start()
    t0 = time.monotonic()
    latencies: list[float] = []
    for i in range(warmup, warmup + measured):
        s = time.monotonic_ns()
        engine.infer(seq[i])
        latencies.append((time.monotonic_ns() - s) / 1e6)
    total_s = time.monotonic() - t0
    sampler.stop()
    engine.close()

    r = RunResult(
        dut=dut, backend=engine.backend, precision=engine.precision,
        model_id=model_id, model_sha256=model_sha256,
        runtime_version=runtime_version,
        host={"platform": platform.platform(), "python": sys.version.split()[0]},
        warmup_iterations=warmup, measured_iterations=measured,
        latency_ms=summarize(latencies),
        throughput_ips=measured / total_s if total_s else 0.0,
        utilization=sampler.samples,
        started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - total_s)),
        duration_s=total_s, notes=notes,
    )
    return r


def write_result(result: RunResult, results_dir: Path = RESULTS_DIR) -> Path:
    results_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{result.started_at.replace(':','')}-{result.dut}-{result.backend}-{result.precision}"
    out = results_dir / f"{stem}.json"
    out.write_text(json.dumps(asdict(result), indent=2))
    return out


# ---------------------------------------------------------- CLI dispatch

def _make_tflite_engine(bundle: Path, precision: str) -> InferenceEngine:
    import numpy as np
    try:
        from tflite_runtime.interpreter import Interpreter, load_delegate
    except ImportError:
        from tensorflow.lite.python.interpreter import Interpreter, load_delegate  # type: ignore

    contract = json.loads((bundle / "model_contract.json").read_text())
    tfl = bundle / contract["artifacts"]["tflite"]["path"]
    delegates: list = []
    env_delegate = os.environ.get("DELEGATE")
    if env_delegate and Path(env_delegate).exists():
        delegates.append(load_delegate(env_delegate))
    interp = Interpreter(model_path=str(tfl), experimental_delegates=delegates or None)
    interp.allocate_tensors()
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    name = "tflite-neutron" if delegates else "tflite-cpu"

    in_dtype = in_det["dtype"]
    in_scale, in_zp = in_det.get("quantization", (0.0, 0))
    out_dtype = out_det["dtype"]
    out_scale, out_zp = out_det.get("quantization", (0.0, 0))

    def _quantize(x):
        if in_dtype == np.int8 and in_scale:
            q = np.round(x / in_scale + in_zp)
            return np.clip(q, -128, 127).astype(np.int8)
        if in_dtype == np.uint8 and in_scale:
            q = np.round(x / in_scale + in_zp)
            return np.clip(q, 0, 255).astype(np.uint8)
        return x.astype(in_dtype)

    def _dequantize(y) -> float:
        v = float(y.reshape(-1)[0])
        if out_dtype in (np.int8, np.uint8) and out_scale:
            return (v - out_zp) * out_scale
        return v

    _precision_arg = precision  # class body scope cannot read same-named function arg

    class _Eng:
        backend = name
        precision = _precision_arg

        def warmup(self, x) -> None:
            interp.set_tensor(in_det["index"], _quantize(x))
            interp.invoke()

        def infer(self, x) -> float:
            interp.set_tensor(in_det["index"], _quantize(x))
            interp.invoke()
            return _dequantize(interp.get_tensor(out_det["index"]))

        def close(self) -> None:
            pass

    return _Eng()  # type: ignore[return-value]


def _generate_inputs(contract: dict, n: int):
    import numpy as np
    rng = np.random.default_rng(20261222)
    shape = tuple(contract["input"]["shape"])
    for _ in range(n):
        yield (rng.random((1, *shape), dtype=np.float32) * 255.0 / 127.5 - 1.0
               ).astype(np.float32)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, default=Path("models/parking/bundle"))
    p.add_argument("--dut", required=True,
                   help="dut label, e.g. jetson-nano, verdin-imx95")
    p.add_argument("--backend", required=True,
                   choices=("tflite-cpu", "tflite-neutron"))
    p.add_argument("--precision", default="int8")
    p.add_argument("--warmup", type=int, default=50)
    p.add_argument("--measured", type=int, default=1000)
    p.add_argument("--notes", default="")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    contract = json.loads((args.bundle / "model_contract.json").read_text())
    engine = _make_tflite_engine(args.bundle, args.precision)
    if args.backend == "tflite-neutron" and "neutron" not in engine.backend:
        raise SystemExit("requested tflite-neutron but DELEGATE env not set "
                         "to a loadable libneutron_delegate.so")

    result = run(
        engine, _generate_inputs(contract, args.warmup + args.measured),
        dut=args.dut, warmup=args.warmup, measured=args.measured,
        notes=args.notes,
        model_id=contract.get("model_id", "unknown"),
        model_sha256=contract.get("source_sha256", ""),
        runtime_version=sys.version.split()[0],
    )
    out = write_result(result)
    logger.info("wrote %s", out)
    logger.info("latency p50=%.3f p95=%.3f p99=%.3f ms  throughput=%.1f ips",
                result.latency_ms["p50"], result.latency_ms["p95"],
                result.latency_ms["p99"], result.throughput_ips)
    return 0


if __name__ == "__main__":
    sys.exit(main())
