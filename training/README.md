# training/

MobileNetV2 transfer-learning pipeline for the Smart Parking binary classifier (PKLot — occupied/empty).

## Target contents

| Module | Role |
|--------|------|
| `pklot.py` | PKLot manifest builder (train / val / test splits, class balance checks). |
| `train_export.py` | Keras FP32 training → ONNX + TFLite INT8 export, with pinned deps. |
| `test_data.py` | Deterministic fixture generation for `check.py`. |

## Target outputs (gitignored under `datasets/` and `models/`)

- `models/parking/bundle/net.onnx` — FP32 ONNX for Jetson/TensorRT.
- `models/parking/bundle/net.tflite` — INT8 TFLite baseline.
- `models/parking/bundle/imx95.tflite` — Neutron-converter output (M4).

## Host constraint (B-05)

WSL2 host has no GPU. CPU training is the default; batch size + epochs tuned for pilot budget.
