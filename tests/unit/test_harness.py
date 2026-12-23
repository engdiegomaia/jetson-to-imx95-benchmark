"""Unit tests for benchmarks/harness.py — stat helpers + run loop."""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from benchmarks import harness  # noqa: E402


def test_percentile_matches_known_values():
    values = list(range(1, 101))
    assert harness._percentile(values, 50) == 50.5
    assert harness._percentile(values, 90) == 90.1
    assert harness._percentile(values, 95) == 95.05
    assert harness._percentile(values, 99) == 99.01


def test_percentile_handles_empty():
    assert harness._percentile([], 50) == 0.0


def test_summarize_computes_all_percentiles():
    s = harness.summarize([float(x) for x in range(1, 1001)])
    assert s["min"] == 1
    assert s["max"] == 1000
    assert 500 <= s["p50"] <= 501
    assert 950 <= s["p95"] <= 951
    assert 990 <= s["p99"] <= 991
    assert s["mean"] == 500.5


class _StubEngine:
    backend = "stub"
    precision = "none"

    def __init__(self) -> None:
        self.warmups = 0
        self.infers = 0

    def warmup(self, x) -> None:
        self.warmups += 1

    def infer(self, x) -> float:
        self.infers += 1
        return 0.0

    def close(self) -> None:
        pass


def test_run_counts_warmup_and_measured(tmp_path: Path):
    eng = _StubEngine()
    inputs = [i for i in range(60)]
    r = harness.run(eng, inputs, dut="host-test", warmup=10, measured=50)
    assert eng.warmups == 10
    assert eng.infers == 50
    assert r.measured_iterations == 50
    assert r.warmup_iterations == 10
    assert r.latency_ms["p50"] >= 0.0
    assert r.throughput_ips > 0
    out = harness.write_result(r, tmp_path)
    doc = json.loads(out.read_text())
    assert doc["dut"] == "host-test"
    assert doc["backend"] == "stub"


def test_run_rejects_undersized_inputs():
    import pytest
    eng = _StubEngine()
    with pytest.raises(ValueError, match="need"):
        harness.run(eng, [0], dut="x", warmup=10, measured=50)


def test_tflite_engine_quantizes_float_input_for_int8_model(tmp_path: Path):
    """Regression: harness used to pass float32 to an int8 TFLite model and
    crash in set_tensor. Now it must honor the model's input dtype and
    quantization (scale, zero_point) transparently."""
    try:
        import tensorflow as tf
    except ImportError:
        import pytest
        pytest.skip("tensorflow not available")
    import numpy as np

    # Build the smallest possible int8-quantized TFLite model: a single
    # Dense(1, sigmoid) on a 4-element float32 input.
    inp = tf.keras.Input(shape=(4,), dtype=tf.float32)
    out = tf.keras.layers.Dense(1, activation="sigmoid")(inp)
    m = tf.keras.Model(inp, out)
    conv = tf.lite.TFLiteConverter.from_keras_model(m)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8

    def rep():
        rng = np.random.default_rng(0)
        for _ in range(8):
            yield [rng.random((1, 4), dtype=np.float32).astype(np.float32)]
    conv.representative_dataset = rep

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "net.tflite").write_bytes(conv.convert())
    (bundle / "model_contract.json").write_text(json.dumps({
        "artifacts": {"tflite": {"path": "net.tflite"}},
        "input": {"shape": [4]},
    }))

    eng = harness._make_tflite_engine(bundle, precision="int8")
    x = np.zeros((1, 4), dtype=np.float32)
    # Must not raise despite float32 input to an int8 model.
    eng.warmup(x)
    y = eng.infer(x)
    assert isinstance(y, float)
    assert 0.0 <= y <= 1.0  # sigmoid output, dequantized


def test_tflite_engine_passthrough_for_float32_model(tmp_path: Path):
    try:
        import tensorflow as tf
    except ImportError:
        import pytest
        pytest.skip("tensorflow not available")
    import numpy as np

    inp = tf.keras.Input(shape=(4,), dtype=tf.float32)
    out = tf.keras.layers.Dense(1, activation="sigmoid")(inp)
    m = tf.keras.Model(inp, out)
    tfl = tf.lite.TFLiteConverter.from_keras_model(m).convert()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "net.tflite").write_bytes(tfl)
    (bundle / "model_contract.json").write_text(json.dumps({
        "artifacts": {"tflite": {"path": "net.tflite"}},
        "input": {"shape": [4]},
    }))
    eng = harness._make_tflite_engine(bundle, precision="fp32")
    x = np.zeros((1, 4), dtype=np.float32)
    y = eng.infer(x)
    assert isinstance(y, float)
