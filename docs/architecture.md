# Architecture

## Topology

```
+---------------------------+                   +--------------------------+
|   WSL2 host (Arch)        |   SSH -R 18081    |  Jetson Nano P3450       |
|                           +<------------------+                          |
|  server.py                |                   |  worker.py (jetson role) |
|   :8080 (UI)              |                   |   TensorRT 8.2.1.8       |
|   :18080 (worker bridge)  |                   |   /usr/src/tensorrt/...  |
|                           |                   |                          |
|  dashboard/ (offline)     |   SSH -R 18082    +--------------------------+
|                           +<------------------+ Verdin iMX95 WB / Dahlia |
|                           |                   |  worker.py (toradex)     |
|                           |                   |  docker compose:         |
|                           |                   |   /dev/neutron0 (no priv)|
+---------------------------+                   +--------------------------+
```

- Reverse SSH tunnels keep both DUTs from needing inbound network. Only the host listens on wire-level ports.
- Worker bridge port `18080` is coordinator-internal; `18081` and `18082` are the per-DUT remote-forwarded sockets.
- Dashboard serves on `127.0.0.1:8080` and is offline-first — no CDN, no external fonts.

## Data flow per inference

1. Coordinator selects the next scene from `scenes.json`.
2. Scene descriptor and image handle delivered to both DUT workers over the bridge.
3. Each DUT runs its native backend (TensorRT engine / Neutron delegate) and posts result + metrics.
4. Coordinator appends a row to `pilot.jsonl`.
5. Dashboard polls `/state` to render the live view.

## Hardware identity tables

| DUT | Hostname | SSH alias | Device node | Accelerator |
|-----|----------|-----------|-------------|-------------|
| A — Verdin iMX95 WB on Dahlia | `verdin-imx95-08928457.local` | `verdin` / `lab-verdin` | `/dev/neutron0` | NXP Neutron NPU via `libneutron_delegate.so` |
| B — Jetson Nano P3450 | `diego-desktop.local` | `nano` / `lab-nano` | `/dev/nvhost-*` | NVIDIA GPU via TensorRT + CUDA 10.2 |

See `AGENTS.md` and project memory `dut-hardware.md` for the full BSP / DTB mismatch caveat on the Verdin.
