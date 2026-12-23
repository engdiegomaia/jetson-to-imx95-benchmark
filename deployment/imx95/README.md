# deployment/imx95/

Toradex Verdin iMX95 WB (Wi-Fi) SoM on Dahlia carrier. Torizon OS 7.8.0+build.78 (scarthgap), kernel 6.6.157-7.8.0 aarch64.

## Target contents

| File | Role |
|------|------|
| `compose.yaml` | Docker Compose for the simulation + neutron services. **Must** map `/dev/neutron0` as a device, **never** run `--privileged`. |
| `.dockerignore` | Keeps local build context minimal. |
| `Dockerfile.neutron` | Neutron delegate runtime image (NXP `libneutron_delegate.so`). |

## Hardware pin

- SoM: Verdin iMX95 WB, carrier: **Dahlia** (physical) even though shipped BSP reports `/proc/device-tree/model = "Verdin Development Board"`. BSP not re-flashed for Dahlia yet — tracked as blocker **B-06** (LOW, non-blocking for compute).
- When a BSP change becomes necessary, use `imx95-verdin-wifi-dahlia.dtb`. **Never** use the Aquila DTB.
- NPU: `/dev/neutron0` (`crw-rw---- root video`); `torizon` user is already in `video` + `docker`, no sudo needed.

## Security invariants

- Container runs as a non-root user with `video` group access to `/dev/neutron0`.
- No `--privileged`, no `--cap-add`, no `--security-opt` relaxations.
- No persistent writes outside the compose project volume.
