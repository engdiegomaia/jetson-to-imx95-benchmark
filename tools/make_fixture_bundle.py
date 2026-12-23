"""Build a deterministic TEST_ONLY model bundle for pipeline validation.

Purpose
-------
This generates a *real* MobileNetV2-compatible bundle (net.keras, net.onnx,
net.tflite, model_contract.json) without requiring PKLot access. It lets
the downstream `conversion/convert.py` and `benchmarks/harness.py` be
exercised end-to-end on the host while the real dataset remains blocked
by sandbox network restrictions (B-08).

CRITICAL: the resulting bundle is labeled TEST_ONLY in the contract and
must NEVER be used to claim real-model accuracy, dataset validation, or
production readiness. Its only job is to prove the plumbing.

The training data here is a procedural "occupied vs empty" synthetic:
empty cells are a near-uniform asphalt gray with speckle; occupied cells
have a random car-shaped colored patch. The model learns this trivially
in one epoch and any reasonable sigmoid threshold separates the two
classes — exactly what we need to validate the conversion+bench chain.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger("fixture_bundle")

INPUT_SHAPE = (96, 96, 3)
CLASS_ORDER = ("empty", "occupied")
BUNDLE_VERSION = "parking-mnv2-TEST_ONLY-v1"
PREPROC_VERSION = "mnv2-preproc-v1"


def _synthetic(n_per_class: int, seed: int):
    import numpy as np

    rng = np.random.default_rng(seed)
    xs = np.empty((2 * n_per_class, *INPUT_SHAPE), dtype=np.float32)
    ys = np.empty((2 * n_per_class,), dtype=np.float32)
    for i in range(n_per_class):
        # empty: asphalt gray + speckle
        base = rng.normal(loc=80, scale=15, size=INPUT_SHAPE).clip(0, 255)
        xs[i] = base
        ys[i] = 0.0
    for i in range(n_per_class):
        # occupied: gray backdrop with a colored rectangular "car"
        base = rng.normal(loc=80, scale=15, size=INPUT_SHAPE).clip(0, 255)
        cx = int(rng.integers(20, 76))
        cy = int(rng.integers(20, 76))
        w = int(rng.integers(30, 55))
        h = int(rng.integers(20, 40))
        color = rng.uniform(40, 220, size=3)
        y0, y1 = max(cy - h // 2, 0), min(cy + h // 2, 96)
        x0, x1 = max(cx - w // 2, 0), min(cx + w // 2, 96)
        base[y0:y1, x0:x1] = color
        xs[n_per_class + i] = base
        ys[n_per_class + i] = 1.0
    # shuffle
    idx = rng.permutation(len(xs))
    return xs[idx].astype(np.float32), ys[idx].astype(np.float32)


def _normalize(xs):
    return xs / 127.5 - 1.0


def _model():
    import tensorflow as tf
    base = tf.keras.applications.MobileNetV2(
        input_shape=INPUT_SHAPE, include_top=False,
        weights=None,  # ImageNet weights unnecessary and avoids a network fetch
        alpha=0.35,
    )
    base.trainable = True  # tiny subset; keep base trainable for 1-epoch fit
    inp = tf.keras.Input(shape=INPUT_SHAPE)
    x = tf.keras.layers.Rescaling(scale=1.0 / 127.5, offset=-1.0)(inp)
    x = base(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.2)(x)
    out = tf.keras.layers.Dense(1, activation="sigmoid")(x)
    return tf.keras.Model(inp, out, name="parking_mnv2_fixture")


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, default=Path("models/parking/bundle"))
    p.add_argument("--n-per-class", type=int, default=128)
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--seed", type=int, default=20261222)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    import numpy as np
    import tensorflow as tf
    import tf2onnx

    tf.keras.utils.set_random_seed(args.seed)

    logger.info("generating %d synthetic samples per class", args.n_per_class)
    x_train, y_train = _synthetic(args.n_per_class, args.seed)
    x_val, y_val = _synthetic(args.n_per_class // 4, args.seed + 1)

    model = _model()
    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-3),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    logger.info("training %d epochs on %d samples", args.epochs, len(x_train))
    history = model.fit(x_train, y_train, batch_size=32,
                        validation_data=(x_val, y_val),
                        epochs=args.epochs, verbose=2)

    args.bundle.mkdir(parents=True, exist_ok=True)
    keras_path = args.bundle / "net.keras"
    onnx_path = args.bundle / "net.onnx"
    tflite_path = args.bundle / "net.tflite"

    model.save(keras_path)
    logger.info("saved keras %s", keras_path)

    spec = (tf.TensorSpec((None, *INPUT_SHAPE), tf.float32, name="input"),)
    tf2onnx.convert.from_keras(model, input_signature=spec, opset=13,
                               output_path=str(onnx_path))
    logger.info("saved onnx %s", onnx_path)

    # INT8 TFLite with the SAME preprocessing used at inference: pass raw
    # [0, 255] float32 to the model, which contains the Rescaling layer
    # that converts to [-1, 1]. The TFLite representative dataset must
    # mirror what harness.py will pass.
    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8
    rng = np.random.default_rng(args.seed + 2)

    def rep():
        for _ in range(64):
            yield [rng.random((1, *INPUT_SHAPE), dtype=np.float32).astype(np.float32) * 2.0 - 1.0]
    conv.representative_dataset = rep
    tflite_path.write_bytes(conv.convert())
    logger.info("saved tflite %s", tflite_path)

    contract = {
        "model_id": BUNDLE_VERSION,
        "test_only": True,
        "fixture_seed": args.seed,
        "source_sha256": _digest(keras_path),
        "input": {
            "shape": list(INPUT_SHAPE),
            "dtype": "float32",
            "layout": "NHWC",
            "color": "RGB",
            "normalization": "model-embedded Rescaling; harness passes [-1, 1] float32",
        },
        "output": {
            "shape": [1],
            "dtype": "float32",
            "activation": "sigmoid",
            "threshold": 0.5,
        },
        "classes": list(CLASS_ORDER),
        "preprocessing_version": PREPROC_VERSION,
        "runtime_requirements": {
            "tflite": {"min_version": "2.14.0", "ops": "TFLITE_BUILTINS_INT8"},
            "onnx": {"opset": 13},
            "tensorrt": {"min_version": "8.2.1"},
        },
        "artifacts": {
            "keras": {"path": "net.keras", "sha256": _digest(keras_path)},
            "onnx": {"path": "net.onnx", "sha256": _digest(onnx_path)},
            "tflite": {"path": "net.tflite", "sha256": _digest(tflite_path)},
        },
        "history": {k: [float(v) for v in vs] for k, vs in history.history.items()},
        "warning": "SYNTHETIC FIXTURE — DO NOT USE FOR ACCURACY CLAIMS",
    }
    (args.bundle / "model_contract.json").write_text(json.dumps(contract, indent=2))
    (args.bundle / "classes.json").write_text(json.dumps(list(CLASS_ORDER)))
    (args.bundle / "TEST_ONLY").write_text(
        "This bundle was produced from synthetic data for pipeline "
        "validation ONLY. Do not use it for accuracy claims.\n")
    logger.info("fixture bundle complete at %s", args.bundle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
