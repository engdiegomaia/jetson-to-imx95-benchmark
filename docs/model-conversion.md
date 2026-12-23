# Model conversion

One Keras FP32 source, two backend-specific binaries.

## Common source

`training/train_export.py` emits:

- `models/parking/bundle/net.onnx` — FP32 ONNX (Jetson/TensorRT input).
- `models/parking/bundle/net.tflite` — INT8 TFLite (Verdin/Neutron input, pre-delegate).
- `models/parking/bundle/classes.json` — class label mapping.
- `models/parking/bundle/scenes.json` — ordered scene list for the Smart Parking sweep.

All artefacts are recorded under `.antness/results/` with SHA-256 so results can be re-derived.

## Jetson — TensorRT

Driven by `deployment/jetson/build-engine.sh`:

```
trtexec \
  --onnx=net.onnx \
  --saveEngine=net.plan \
  --workspace=256 \
  --fp16          # when the accuracy drop is acceptable; FP32 is the default baseline
```

- Engine is **DUT-specific** (Tegra X1). Never ship a pre-built engine from another Jetson generation.
- Rebuild on first deploy per release, not on every run — `./lab deploy real` triggers this.

## Verdin — Neutron NPU

**Blocker B-03:** the `neutron-converter` binary path and licensing is Toradex-supplied and not part of this repo. Operator must provide it before M4.

Expected pipeline:

```
neutron-converter \
  --input net.tflite \
  --output imx95.tflite \
  --target imx95
```

Runtime consumes `imx95.tflite` through `libneutron_delegate.so` on `/dev/neutron0`. Inference host container is defined in `deployment/imx95/compose.yaml`.

## Fallback policy

If the Neutron delegate fails to load at runtime, the worker **must** report the failure and exit — not silently fall back to CPU. M5 explicitly rejects silent fallback as evidence.
