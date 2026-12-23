"""MobileNetV2 Smart Parking trainer + multi-backend exporter.

Reads the manifest produced by `training/pklot.py manifest`, trains a
binary classifier (occupied/empty) on crops extracted from each labeled
stall, and emits the reference model bundle under
`models/parking/bundle/`:

    net.keras           — Keras source of truth (FP32)
    net.onnx            — ONNX export (Jetson/TensorRT input)
    net.tflite          — TFLite INT8 (Verdin/Neutron input, pre-delegate)
    classes.json        — class label mapping
    scenes.json         — ordered scene list for the live sweep
    model_contract.json — frozen input/output contract for cross-backend
                          validation (see docs/model-conversion.md)

Separation of concerns:
    * Dataset handling is done via streamed TF Datasets so training does
      not need the entire PKLot crop set in memory.
    * The INT8 quantization calibration set is drawn from the *training*
      split and never touches val/test.
    * The post-training TFLite conversion runs in the same process as
      the Keras training so artifact digests can be stamped together.

This module intentionally does nothing GPU-vendor-specific. Jetson
TensorRT + Verdin Neutron are downstream converters in `conversion/`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("train_export")

INPUT_SHAPE = (96, 96, 3)
CLASS_ORDER = ("empty", "occupied")   # index 0 = empty, index 1 = occupied
BUNDLE_VERSION = "parking-mnv2-v1"
PREPROC_VERSION = "mnv2-preproc-v1"   # x/127.5 - 1.0
POSTPROC_VERSION = "sigmoid-threshold-v1"


@dataclass(frozen=True)
class CropSpec:
    """Axis-aligned bounding box in source image coordinates."""
    x: int
    y: int
    w: int
    h: int

    def pad(self, margin: float, img_w: int, img_h: int) -> "CropSpec":
        dx, dy = int(self.w * margin), int(self.h * margin)
        return CropSpec(
            x=max(self.x - dx, 0),
            y=max(self.y - dy, 0),
            w=min(self.w + 2 * dx, img_w - max(self.x - dx, 0)),
            h=min(self.h + 2 * dy, img_h - max(self.y - dy, 0)),
        )


def _xml_crops(xml_path: Path) -> dict[str, CropSpec]:
    """Extract axis-aligned bounding boxes keyed by stall id.

    PKLot XMLs use either:
      <space id="..."><contour><point x="" y=""/>...</contour></space>
      <space id="..."><rotatedRect>
          <center x="" y=""/><size w="" h=""/><angle d=""/>
      </rotatedRect></space>

    For rotatedRect we cannot just scan descendants with x/y attrs: only
    <center> has them, and <size> uses w/h — the old code silently emitted
    a degenerate w=0,h=0 bbox for every rotatedRect stall, which training
    then dropped. The correct AABB is the axis-aligned hull of the four
    corners derived from (center, size, angle).
    """
    import math

    tree = ET.parse(xml_path)
    out: dict[str, CropSpec] = {}
    for sp in tree.getroot().findall(".//space"):
        sid = sp.attrib.get("id")
        if sid is None:
            continue
        rr = sp.find("rotatedRect")
        contour = sp.find("contour")
        pts: list[tuple[float, float]] = []
        if rr is not None:
            c = rr.find("center")
            s = rr.find("size")
            a = rr.find("angle")
            if c is not None and s is not None:
                try:
                    cx = float(c.attrib["x"]); cy = float(c.attrib["y"])
                    sw = float(s.attrib["w"]); sh = float(s.attrib["h"])
                    ang = math.radians(float(a.attrib["d"])) if a is not None else 0.0
                except (KeyError, ValueError):
                    pts = []
                else:
                    cos_a, sin_a = math.cos(ang), math.sin(ang)
                    for dx, dy in ((-sw / 2, -sh / 2), (sw / 2, -sh / 2),
                                   (sw / 2, sh / 2), (-sw / 2, sh / 2)):
                        pts.append((cx + dx * cos_a - dy * sin_a,
                                    cy + dx * sin_a + dy * cos_a))
        if not pts and contour is not None:
            for pt in contour.findall(".//point"):
                try:
                    pts.append((float(pt.attrib["x"]), float(pt.attrib["y"])))
                except (KeyError, ValueError):
                    continue
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        x0, y0 = int(min(xs)), int(min(ys))
        x1, y1 = int(math.ceil(max(xs))), int(math.ceil(max(ys)))
        if x1 <= x0 or y1 <= y0:
            continue
        out[sid] = CropSpec(x=x0, y=y0, w=x1 - x0, h=y1 - y0)
    return out


def _load_split(split_path: Path) -> list[dict]:
    return [json.loads(line) for line in split_path.read_text().splitlines() if line]


def _model(dropout: float = 0.2):
    """Return a MobileNetV2 transfer-learning model.

    Imported lazily so the module can be imported in environments without
    TensorFlow (e.g. the Nano, which never runs this step).
    """
    import tensorflow as tf

    base = tf.keras.applications.MobileNetV2(
        input_shape=INPUT_SHAPE, include_top=False,
        weights="imagenet", alpha=0.35,
    )
    base.trainable = False
    inputs = tf.keras.Input(shape=INPUT_SHAPE, name="input")
    x = tf.keras.layers.Rescaling(scale=1.0 / 127.5, offset=-1.0)(inputs)
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(dropout)(x)
    out = tf.keras.layers.Dense(1, activation="sigmoid", name="occupancy")(x)
    return tf.keras.Model(inputs, out, name="parking_mnv2")


def _dataset(root: Path, records: list[dict], batch: int, shuffle: bool):
    import tensorflow as tf
    import numpy as np
    from PIL import Image

    xml_cache: dict[Path, dict[str, CropSpec]] = {}

    def gen():
        idx = list(range(len(records)))
        if shuffle:
            rng = np.random.default_rng(20261222)
            rng.shuffle(idx)
        for i in idx:
            rec = records[i]
            xml_path = root / rec["xml_source"]
            img_path = root / rec["image_path"]
            if xml_path not in xml_cache:
                try:
                    xml_cache[xml_path] = _xml_crops(xml_path)
                except ET.ParseError:
                    xml_cache[xml_path] = {}
            crops = xml_cache[xml_path]
            crop = crops.get(rec["stall_id"])
            if crop is None:
                continue
            try:
                img = Image.open(img_path).convert("RGB")
            except (FileNotFoundError, OSError):
                continue
            pad = crop.pad(0.05, *img.size)
            if pad.w <= 0 or pad.h <= 0:
                continue
            region = img.crop((pad.x, pad.y, pad.x + pad.w, pad.y + pad.h))
            region = region.resize(INPUT_SHAPE[:2], Image.BILINEAR)
            arr = np.asarray(region, dtype=np.float32)
            y = 1 if rec["label"] == "occupied" else 0
            yield arr, np.float32(y)

    sig = (
        tf.TensorSpec(shape=INPUT_SHAPE, dtype=tf.float32),
        tf.TensorSpec(shape=(), dtype=tf.float32),
    )
    ds = tf.data.Dataset.from_generator(gen, output_signature=sig)
    return ds.batch(batch).prefetch(tf.data.AUTOTUNE)


def _tflite_int8(keras_path: Path, calib_records: list[dict],
                 root: Path, out_path: Path) -> None:
    import tensorflow as tf
    import numpy as np
    from PIL import Image

    model = tf.keras.models.load_model(keras_path)
    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8

    xml_cache: dict[Path, dict[str, CropSpec]] = {}

    def representative():
        for rec in calib_records[:200]:
            xml_path = root / rec["xml_source"]
            if xml_path not in xml_cache:
                try:
                    xml_cache[xml_path] = _xml_crops(xml_path)
                except ET.ParseError:
                    xml_cache[xml_path] = {}
            crop = xml_cache[xml_path].get(rec["stall_id"])
            img_path = root / rec["image_path"]
            if crop is None or not img_path.exists():
                continue
            img = Image.open(img_path).convert("RGB")
            pad = crop.pad(0.05, *img.size)
            if pad.w <= 0 or pad.h <= 0:
                continue
            region = img.crop((pad.x, pad.y, pad.x + pad.w, pad.y + pad.h))
            region = region.resize(INPUT_SHAPE[:2], Image.BILINEAR)
            arr = np.asarray(region, dtype=np.float32)[None, ...]
            yield [arr]

    conv.representative_dataset = representative
    out_path.write_bytes(conv.convert())


def _onnx(keras_path: Path, out_path: Path) -> None:
    import tensorflow as tf
    import tf2onnx

    model = tf.keras.models.load_model(keras_path)
    spec = (tf.TensorSpec((None, *INPUT_SHAPE), tf.float32, name="input"),)
    tf2onnx.convert.from_keras(model, input_signature=spec, opset=13,
                               output_path=str(out_path))


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pklot-root", default="datasets/pklot", type=Path)
    p.add_argument("--splits", default="datasets/pklot/splits", type=Path)
    p.add_argument("--bundle", default="models/parking/bundle", type=Path)
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--smoke", action="store_true",
                   help="train one epoch on a tiny subset; used by CI")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    train = _load_split(args.splits / "train.jsonl")
    val = _load_split(args.splits / "val.jsonl")
    if args.smoke:
        train, val = train[:256], val[:64]
        args.epochs = 1

    args.bundle.mkdir(parents=True, exist_ok=True)
    import tensorflow as tf  # import here so --help works without TF
    tf.keras.utils.set_random_seed(20261222)

    model = _model()
    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-3),
        loss="binary_crossentropy",
        metrics=["accuracy",
                 tf.keras.metrics.Precision(name="precision"),
                 tf.keras.metrics.Recall(name="recall")],
    )
    history = model.fit(
        _dataset(args.pklot_root, train, args.batch, shuffle=True),
        validation_data=_dataset(args.pklot_root, val, args.batch, shuffle=False),
        epochs=args.epochs,
    )

    keras_path = args.bundle / "net.keras"
    onnx_path = args.bundle / "net.onnx"
    tflite_path = args.bundle / "net.tflite"
    model.save(keras_path)
    _onnx(keras_path, onnx_path)
    _tflite_int8(keras_path, train, args.pklot_root, tflite_path)

    contract = {
        "model_id": BUNDLE_VERSION,
        "source_sha256": _digest(keras_path),
        "input": {
            "shape": list(INPUT_SHAPE),
            "dtype": "float32",
            "layout": "NHWC",
            "color": "RGB",
            "normalization": "x/127.5 - 1.0",
        },
        "output": {
            "shape": [1],
            "dtype": "float32",
            "activation": "sigmoid",
            "threshold": 0.5,
        },
        "classes": list(CLASS_ORDER),
        "preprocessing_version": PREPROC_VERSION,
        "postprocessing_version": POSTPROC_VERSION,
        "runtime_requirements": {
            "tflite": {"min_version": "2.14.0", "ops": "TFLITE_BUILTINS_INT8"},
            "onnx": {"opset": 13},
            "tensorrt": {"min_version": "8.2.1"},
            "neutron": {"target": "imx95", "sdk": "eiq-neutron-sdk>=3.0.1"},
        },
        "artifacts": {
            "keras": {"path": "net.keras", "sha256": _digest(keras_path)},
            "onnx": {"path": "net.onnx", "sha256": _digest(onnx_path)},
            "tflite": {"path": "net.tflite", "sha256": _digest(tflite_path)},
        },
        "history": {k: [float(v) for v in vs] for k, vs in history.history.items()},
    }
    (args.bundle / "model_contract.json").write_text(json.dumps(contract, indent=2))
    (args.bundle / "classes.json").write_text(json.dumps(list(CLASS_ORDER)))
    logger.info("bundle written to %s", args.bundle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
