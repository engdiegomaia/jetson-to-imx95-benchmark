"""Backend-specific converters driven by the model contract.

Reads `models/parking/bundle/model_contract.json` produced by
`training/train_export.py` and dispatches to the appropriate backend
toolchain. Each backend records its output digest and tool version
back into the contract so cross-backend comparison is trustworthy.

Supported backends:

    onnxrt   - host CPU/GPU via ONNX Runtime; also used to build the
               golden-output corpus for numerical cross-backend checks.
    tflite   - host CPU TFLite FP32/INT8 reference.
    tensorrt - run *on the Jetson* via `trtexec`; builds net.plan next
               to net.onnx in the bundle.
    neutron  - run on the host using the NXP eIQ Neutron SDK; writes
               imx95.tflite ready for the Verdin delegate container.

The Neutron converter is NXP-login-gated and NOT bundled in this repo.
Operator must drop the SDK under `tools/eiq-neutron-sdk/` (gitignored).
See `docs/model-conversion.md`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

CONTRACT_NAME = "model_contract.json"
DEFAULT_BUNDLE = Path("models/parking/bundle")
NEUTRON_SDK_DIR = Path(os.environ.get(
    "EIQ_NEUTRON_SDK", "tools/eiq-neutron-sdk"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _load_contract(bundle: Path) -> dict:
    return json.loads((bundle / CONTRACT_NAME).read_text())


def _save_contract(bundle: Path, contract: dict) -> None:
    (bundle / CONTRACT_NAME).write_text(json.dumps(contract, indent=2))


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(shlex.quote(c) for c in cmd), file=sys.stderr)
    return subprocess.run(cmd, check=True, **kw)


def _record(contract: dict, backend: str, out: Path, tool: str,
            tool_version: str, extra: dict | None = None) -> None:
    contract.setdefault("conversions", {})
    contract["conversions"][backend] = {
        "path": out.name,
        "sha256": _sha256(out),
        "tool": tool,
        "tool_version": tool_version,
        **(extra or {}),
    }


# ---------------------------------------------------------------------- onnxrt

def convert_onnxrt(bundle: Path) -> None:
    """Validate the ONNX export loads under onnxruntime and emit a golden corpus."""
    import numpy as np
    import onnxruntime as ort

    contract = _load_contract(bundle)
    onnx_path = bundle / contract["artifacts"]["onnx"]["path"]
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    rng = np.random.default_rng(20261222)
    corpus = []
    for i in range(16):
        x = rng.random((1, *contract["input"]["shape"]), dtype=np.float32)
        x = x * 255.0
        inputs = {sess.get_inputs()[0].name:
                  (x / 127.5 - 1.0).astype(np.float32)}
        y = sess.run(None, inputs)[0]
        corpus.append({"seed": 20261222, "idx": i,
                       "input_sha256": hashlib.sha256(x.tobytes()).hexdigest(),
                       "output": float(y.reshape(-1)[0])})
    golden = bundle / "golden.onnxrt.json"
    golden.write_text(json.dumps(corpus, indent=2))
    _record(contract, "onnxrt", golden, "onnxruntime", ort.__version__,
            {"provider": "CPUExecutionProvider",
             "corpus_entries": len(corpus)})
    _save_contract(bundle, contract)


# ---------------------------------------------------------------------- tflite

def convert_tflite_validate(bundle: Path) -> None:
    """Load net.tflite under the host runtime and emit a golden corpus."""
    try:
        from tflite_runtime.interpreter import Interpreter
        runtime = "tflite_runtime"
    except ImportError:
        from tensorflow.lite.python.interpreter import Interpreter  # type: ignore
        runtime = "tensorflow.lite"
    import numpy as np
    import importlib.metadata as im

    contract = _load_contract(bundle)
    tfl_path = bundle / contract["artifacts"]["tflite"]["path"]
    interp = Interpreter(model_path=str(tfl_path))
    interp.allocate_tensors()
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    rng = np.random.default_rng(20261222)
    corpus = []
    scale, zp = in_det.get("quantization", (0.0, 0))
    for i in range(16):
        x_f32 = rng.random((1, *contract["input"]["shape"]), dtype=np.float32) * 255.0
        x_norm = x_f32 / 127.5 - 1.0
        if in_det["dtype"] == np.int8 and scale:
            q = np.clip(np.round(x_norm / scale + zp), -128, 127).astype(np.int8)
        else:
            q = x_norm.astype(in_det["dtype"])
        interp.set_tensor(in_det["index"], q)
        interp.invoke()
        y = interp.get_tensor(out_det["index"])
        o_scale, o_zp = out_det.get("quantization", (0.0, 0))
        if out_det["dtype"] == np.int8 and o_scale:
            y_f = (y.astype(np.float32) - o_zp) * o_scale
        else:
            y_f = y.astype(np.float32)
        corpus.append({"idx": i,
                       "input_sha256": hashlib.sha256(x_f32.tobytes()).hexdigest(),
                       "output": float(y_f.reshape(-1)[0])})
    golden = bundle / "golden.tflite.json"
    golden.write_text(json.dumps(corpus, indent=2))
    try:
        version = im.version(runtime.split(".")[0])
    except im.PackageNotFoundError:
        version = "unknown"
    _record(contract, "tflite", golden, runtime, version,
            {"input_quant": list(in_det.get("quantization", (0, 0))),
             "output_quant": list(out_det.get("quantization", (0, 0))),
             "corpus_entries": len(corpus)})
    _save_contract(bundle, contract)


# -------------------------------------------------------------------- neutron

def convert_neutron(bundle: Path, sdk: Path = NEUTRON_SDK_DIR,
                    target: str = "imx95") -> None:
    """Shell out to NXP's `neutron-converter` from the local eIQ SDK."""
    contract = _load_contract(bundle)
    tfl_in = bundle / contract["artifacts"]["tflite"]["path"]
    tfl_out = bundle / "imx95.tflite"
    converter = sdk / "bin" / "neutron-converter"
    if not converter.exists():
        raise SystemExit(
            f"neutron-converter not found at {converter}. "
            "Download NXP eIQ Neutron SDK (login required) and extract to "
            f"{sdk} — see docs/model-conversion.md.")
    _run([str(converter),
          "--input", str(tfl_in),
          "--output", str(tfl_out),
          "--target", target])
    sdk_version = "unknown"
    version_file = sdk / "VERSION"
    if version_file.exists():
        sdk_version = version_file.read_text().strip()
    _record(contract, "neutron", tfl_out, "neutron-converter", sdk_version,
            {"target": target})
    _save_contract(bundle, contract)


# -------------------------------------------------------------------- tensorrt

def convert_tensorrt(bundle: Path, remote_user_host: str,
                     workspace_mb: int = 256, precision: str = "fp32") -> None:
    """Build the TensorRT engine on the Jetson via `trtexec`.

    Executes over SSH so the engine is Tegra-specific. The resulting
    `net.plan` is cached in the bundle for deployment.
    """
    contract = _load_contract(bundle)
    onnx_name = contract["artifacts"]["onnx"]["path"]
    plan_name = "net.plan"
    remote_dir = f"/tmp/tensorrt-build-{os.getpid()}"
    local_plan = bundle / plan_name
    tr = ["--fp16"] if precision == "fp16" else []
    _run(["ssh", remote_user_host, f"rm -rf {remote_dir} && mkdir -p {remote_dir}"])
    _run(["scp", str(bundle / onnx_name),
          f"{remote_user_host}:{remote_dir}/{onnx_name}"])
    _run(["ssh", remote_user_host,
          f"cd {remote_dir} && /usr/src/tensorrt/bin/trtexec "
          f"--onnx={onnx_name} --saveEngine={plan_name} "
          f"--workspace={workspace_mb} {' '.join(tr)} --verbose 2>&1 | tail -40"])
    _run(["scp", f"{remote_user_host}:{remote_dir}/{plan_name}", str(local_plan)])
    _run(["ssh", remote_user_host, f"rm -rf {remote_dir}"])
    trt_version = subprocess.run(
        ["ssh", remote_user_host,
         "/usr/src/tensorrt/bin/trtexec --version 2>/dev/null | head -1 || true"],
        capture_output=True, text=True).stdout.strip() or "unknown"
    _record(contract, "tensorrt", local_plan, "trtexec", trt_version,
            {"precision": precision, "workspace_mb": workspace_mb,
             "host": remote_user_host})
    _save_contract(bundle, contract)


# ----------------------------------------------------------------- entrypoint

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    sub = p.add_subparsers(dest="backend", required=True)
    sub.add_parser("onnxrt")
    sub.add_parser("tflite")
    pn = sub.add_parser("neutron")
    pn.add_argument("--sdk", type=Path, default=NEUTRON_SDK_DIR)
    pn.add_argument("--target", default="imx95")
    pt = sub.add_parser("tensorrt")
    pt.add_argument("--host", required=True,
                    help="SSH alias / user@host for the Jetson")
    pt.add_argument("--precision", choices=("fp32", "fp16"), default="fp32")
    pt.add_argument("--workspace-mb", type=int, default=256)
    args = p.parse_args(argv)

    dispatch = {
        "onnxrt": lambda: convert_onnxrt(args.bundle),
        "tflite": lambda: convert_tflite_validate(args.bundle),
        "neutron": lambda: convert_neutron(args.bundle, args.sdk, args.target),
        "tensorrt": lambda: convert_tensorrt(
            args.bundle, args.host, args.workspace_mb, args.precision),
    }
    dispatch[args.backend]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
