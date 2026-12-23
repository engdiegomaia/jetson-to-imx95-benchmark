# Verdin iMX95 setup

## Hardware

- SoM: Toradex Verdin iMX95 WB (Wi-Fi).
- Carrier: **Dahlia** (physical). See the DT caveat below.
- Torizon OS 7.8.0+build.78 (scarthgap), kernel 6.6.157-7.8.0 aarch64, variant Docker.
- Hostname `verdin-imx95-08928457.local`, user `torizon`.

## Device-tree vs. reality (B-06, LOW)

```
$ ssh verdin cat /proc/device-tree/model
Verdin Development Board
```

The shipped BSP was not re-flashed for Dahlia. The physical carrier is Dahlia regardless of what the DT `model` string reports.

- When a BSP change becomes necessary, use `imx95-verdin-wifi-dahlia.dtb`.
- **Never** apply the Aquila DTB.
- Flag this before any proposed DTB work in a review.

Non-blocking for compute benchmarks; filed as B-06 in `docs/execution-status.md`.

## Runtime

```
$ ssh verdin docker --version
Docker version 25.0.9, build ...
$ ssh verdin docker compose version
Docker Compose version v2.26.0
$ ssh verdin ls -l /dev/neutron0
crw-rw---- 1 root video 240, 0 ... /dev/neutron0
$ ssh verdin id
uid=1000(torizon) gid=1000(torizon) groups=1000(torizon),44(video),...,999(docker)
```

`torizon` is in `video` and `docker`, so the Neutron device node and Docker socket are reachable **without sudo**.

## Compose contract

- `deployment/imx95/compose.yaml` must map `/dev/neutron0` as a device, run as a non-root user, and **not** use `--privileged`, `--cap-add`, or `--security-opt` relaxations.
- Neutron delegate: NXP `libneutron_delegate.so` loaded by the container.

## SSH

Key-only login.

```
$ ssh verdin uname -srm
Linux 6.6.157-7.8.0 aarch64
```

SSH alias `verdin` in `~/.ssh/config`; `lab-verdin` in `arch/unpacked/edge-lab/config/ssh`.

## Recovery

- Serial console on the Dahlia UART.
- `./lab` scripts **never** touch eMMC, U-Boot, DT, network config, or sshd.
