# Jetson Nano setup

## Hardware

- NVIDIA Jetson Nano P3450 dev kit, t210ref, SoC Tegra X1.
- Ubuntu 18.04.6 LTS, kernel 4.9.337-tegra aarch64.
- JetPack 4.6.6 / L4T R32.7.6, Python 3.6.9.
- Hostname `diego-desktop.local`, user `diego`.

## Pinned toolchain — do not change

| Component | Version | Notes |
|-----------|---------|-------|
| TensorRT | 8.2.1.8 | `libnvinfer{,8,-bin,-dev,-plugin*,-samples}`, `python3-libnvinfer` |
| CUDA | 10.2.300-1 | `cudart` |
| trtexec | `/usr/src/tensorrt/bin/trtexec` | engine build + micro-benchmark |
| `nvidia-l4t-core` | 32.7.6 | |
| PyCUDA | 2022.1 | built from source (see below) |

`dpkg -l nvidia-jetpack` returns nothing because the metapackage is missing; the underlying components are present. Do **not** attempt to re-install the metapackage.

## PyCUDA from source

No wheel exists for Python 3.6 + CUDA 10.2. Build steps (one-time):

```bash
sudo apt install python3-pip python3-dev libboost-python-dev
CUDA_ROOT=/usr/local/cuda-10.2 pip3 install --user "pycuda==2022.1"
```

Verify:

```bash
python3 -c 'import pycuda, pycuda.autoinit, pycuda.driver as d; \
            print("pycuda", pycuda.VERSION_TEXT, "| driver", d.get_driver_version(), "| device", d.Device(0).name())'
# pycuda 2022.1 | driver 10020 | device NVIDIA Tegra X1
```

## SSH

Key-only login. See `docs/operational-runbook.md` for key rotation.

```
$ ssh nano hostnamectl --static
diego-desktop
```

The SSH alias `nano` is defined in `~/.ssh/config`; `lab-nano` in `arch/unpacked/edge-lab/config/ssh` is used by `./lab` and intentionally does not read `~/.ssh/config`.

## Known warnings

- "Not using a post-quantum key exchange algorithm" is expected — OpenSSH on 18.04 is pre-PQ-KEX. Not actionable.
- Docker daemon is **down** by default on the Nano (tracked as B-02). The lab does not need it; leave it stopped.

## What not to do

- Do **not** upgrade JetPack.
- Do **not** swap `trtexec` for any newer TensorRT.
- Do **not** install PyCUDA via a system package manager — the ABI will not match.
