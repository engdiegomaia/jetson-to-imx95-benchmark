# deployment/jetson/

Jetson Nano P3450 (JetPack 4.6.6 / L4T R32.7.6) deployment assets.

## Target contents

| File | Role |
|------|------|
| `display.sh` | Launches `chromium-browser` in kiosk mode on HDMI pointing at the local coordinator (`http://127.0.0.1:18081/jetson`). |
| `build-engine.sh` | Builds the TensorRT engine from `net.onnx` via `/usr/src/tensorrt/bin/trtexec`. |

## Hardware pin

- Board: P3450 dev kit, t210ref, SoC Tegra X1.
- OS: Ubuntu 18.04.6 LTS, kernel 4.9.337-tegra aarch64.
- Runtime: Python 3.6.9.
- TensorRT 8.2.1.8 + CUDA 10.2 + PyCUDA 2022.1 (built from source, see `docs/jetson-setup.md`).
- **Do not upgrade JetPack** — the lab contract pins to L4T R32.7.6.

## Sessão gráfica

`./lab display sim` expects HDMI live, keyboard attached, and the user autologged into the desktop. Headless boot will fail the display step.
