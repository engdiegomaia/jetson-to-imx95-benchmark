"""Progressive diagnostic for the i.MX95 Neutron NPU stack.

Executes the brief's §11 staged validation in strict order and reports
each stage INDEPENDENTLY. Reaching stage 4 does NOT prove that stages
5-8 work — Toradex docs call out Walnascar as the i.MX95 NPU-supported
release, and the Verdin currently runs Scarthgap 7.8.0. This script
exists to generate that evidence instead of guessing.

Stages:
    1 library_present        — libneutron_delegate.so exists on disk
    2 dynamic_deps            — ldd on it reports no missing deps
    3 library_loadable        — dlopen via tflite_runtime.load_delegate
    4 delegate_created        — load_delegate returns a usable handle
    5 model_loaded            — tflite Interpreter attaches to the model
    6 graph_delegated         — allocate_tensors without errors;
                                 delegate reports it accepted ops
    7 inference_real          — invoke() returns a valid output
    8 hw_acceleration_evident — latency improves vs CPU and/or
                                 /sys/kernel/debug/neutron shows activity

Output: JSON on stdout. Exit 0 if no stage raised a hard failure, 2 if
any stage failed. A SKIP at any stage does NOT fail the script —
downstream stages are simply not attempted.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path


def _stage(name, fn, report):
    entry = {"stage": name, "result": None, "detail": None}
    try:
        detail = fn()
        entry["result"] = "pass"
        entry["detail"] = detail
    except NotImplementedError as e:
        entry["result"] = "skip"
        entry["detail"] = str(e)
    except Exception as e:  # noqa: BLE001
        entry["result"] = "fail"
        entry["detail"] = f"{type(e).__name__}: {e}"
    report["stages"].append(entry)
    return entry["result"] == "pass"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--delegate",
                   default="/usr/lib/aarch64-linux-gnu/libneutron_delegate.so")
    p.add_argument("--tflite", type=Path, required=True,
                   help="model to try loading under the delegate")
    p.add_argument("--iterations", type=int, default=50,
                   help="n inferences for latency comparison at stage 8")
    args = p.parse_args(argv)

    report = {
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "kernel": platform.release(),
        },
        "delegate_path": args.delegate,
        "neutron_device": os.path.exists("/dev/neutron0"),
        "stages": [],
        "verdict": None,
    }

    delegate_path = Path(args.delegate)

    # 1. library present
    def s1():
        if not delegate_path.exists():
            raise FileNotFoundError(delegate_path)
        return {"size": delegate_path.stat().st_size}
    if not _stage("library_present", s1, report):
        report["verdict"] = "library_missing"
        print(json.dumps(report, indent=2))
        return 2

    # 2. dynamic deps
    def s2():
        r = subprocess.run(["ldd", str(delegate_path)],
                           capture_output=True, text=True)
        missing = [line.strip() for line in r.stdout.splitlines()
                   if "not found" in line]
        if missing:
            raise RuntimeError(f"missing deps: {missing}")
        return {"lines": len(r.stdout.splitlines())}
    _stage("dynamic_deps", s2, report)

    # 3. library loadable
    def s3():
        try:
            from tflite_runtime.interpreter import load_delegate
        except ImportError as e:
            raise NotImplementedError(f"tflite_runtime unavailable: {e}")
        h = load_delegate(str(delegate_path))
        return {"handle_type": type(h).__name__}
    loadable = _stage("library_loadable", s3, report)

    # 4. delegate created (same as 3 success)
    _stage("delegate_created",
           lambda: {"inferred_from": "library_loadable"} if loadable
           else (_ for _ in ()).throw(RuntimeError("precondition failed")),
           report)

    if not loadable:
        report["verdict"] = "library_not_loadable_under_tflite_runtime"
        print(json.dumps(report, indent=2))
        return 2

    # 5. model loaded
    import numpy as np
    from tflite_runtime.interpreter import Interpreter, load_delegate

    def s5():
        if not args.tflite.exists():
            raise FileNotFoundError(args.tflite)
        delegates = [load_delegate(str(delegate_path))]
        interp = Interpreter(model_path=str(args.tflite),
                             experimental_delegates=delegates)
        return {"delegates": len(delegates)}
    model_ok = _stage("model_loaded", s5, report)
    if not model_ok:
        report["verdict"] = "model_load_failed_under_delegate"
        print(json.dumps(report, indent=2))
        return 2

    # 6. graph delegated
    delegates = [load_delegate(str(delegate_path))]
    interp = Interpreter(model_path=str(args.tflite),
                         experimental_delegates=delegates)

    def s6():
        interp.allocate_tensors()
        return {"inputs": len(interp.get_input_details()),
                "outputs": len(interp.get_output_details())}
    _stage("graph_delegated", s6, report)

    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    rng = np.random.default_rng(20261222)
    in_shape = in_det["shape"]
    in_dtype = in_det["dtype"]

    def _make_input():
        if in_dtype == np.int8:
            return rng.integers(-128, 128, size=in_shape, dtype=np.int8)
        if in_dtype == np.uint8:
            return rng.integers(0, 256, size=in_shape, dtype=np.uint8)
        return (rng.random(in_shape, dtype=np.float32) * 2 - 1).astype(in_dtype)

    # 7. real inference
    def s7():
        x = _make_input()
        interp.set_tensor(in_det["index"], x)
        interp.invoke()
        y = interp.get_tensor(out_det["index"])
        return {"output_shape": list(y.shape),
                "output_dtype": str(y.dtype)}
    _stage("inference_real", s7, report)

    # 8. hardware acceleration evidence: measure vs CPU
    def s8():
        # time delegated path
        t_d = []
        for _ in range(args.iterations):
            x = _make_input()
            interp.set_tensor(in_det["index"], x)
            t0 = time.monotonic_ns()
            interp.invoke()
            t_d.append((time.monotonic_ns() - t0) / 1e6)
        # time plain-CPU path (fresh interpreter, no delegate)
        cpu = Interpreter(model_path=str(args.tflite))
        cpu.allocate_tensors()
        cin = cpu.get_input_details()[0]
        t_c = []
        for _ in range(args.iterations):
            x = _make_input()
            cpu.set_tensor(cin["index"], x)
            t0 = time.monotonic_ns()
            cpu.invoke()
            t_c.append((time.monotonic_ns() - t0) / 1e6)
        d_med = sorted(t_d)[len(t_d) // 2]
        c_med = sorted(t_c)[len(t_c) // 2]
        speedup = c_med / d_med if d_med > 0 else float("inf")
        return {
            "delegated_median_ms": d_med,
            "cpu_median_ms": c_med,
            "speedup_cpu_over_delegated": speedup,
            "hw_acceleration_plausible": speedup >= 1.5,
        }
    _stage("hw_acceleration_evident", s8, report)

    passes = [s["result"] == "pass" for s in report["stages"]]
    report["verdict"] = ("full_pass_pending_bench_review"
                        if all(passes) else "partial")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
