# conversion/

Backend-specific model conversion. Each path is reproducible from the same Keras FP32 source.

## Jetson Nano (TensorRT)

- Input: `models/parking/bundle/net.onnx` (FP32).
- Tool: `/usr/src/tensorrt/bin/trtexec` on the Jetson (L4T R32.7.6, TensorRT 8.2.1.8, CUDA 10.2).
- Output: `net.plan` cached on the DUT under `$HOME/edge-lab/<release>/models/`.
- Driven by `deployment/jetson/build-engine.sh`.

## Verdin iMX95 (Neutron NPU)

- Input: `models/parking/bundle/net.tflite` (INT8).
- Tool: Toradex-supplied `neutron-converter` (**B-03** — path to be provided by operator / Toradex docs before M4).
- Output: `models/parking/bundle/imx95.tflite` (annotated for the delegate).
- Runtime: `libneutron_delegate.so` on `/dev/neutron0` via the container defined in `deployment/imx95/compose.yaml`.

## Reproducibility

Each run records tool version, input artifact digest, output digest, and host/DUT identity under `.antness/results/` via `antness evidence`.
