# Project Agent Skills

Load the one skill whose condition matches the task before acting; add a second only
when the task genuinely spans two. Each skill keeps detailed `references/` files that
are read only when its `SKILL.md` points to them. Skills are guidance, not an
authorization boundary: review any bundled script before running it.

Add project-specific skills as `<scope>/<skill-name>/SKILL.md`.

## Shared (`shared/`)

| Skill | Load when |
|---|---|
| `cpu-architecture-riscv-dsp` | CPU pipeline/cache architecture, RISC-V ISA/extensions, DSP datapaths, or memory ordering |
| `cross-compilation` | Toolchain, sysroot, CMake toolchain file, ABI mismatch, host contamination |
| `fpga-soc-design` | FPGA-based SoC partitioning, RTL implementation tradeoffs, AXI/DMA/coherency, or hardware acceleration architecture |
| `hardware-board-bringup` | Designing or bringing up a board: architecture choices, sensors and ADC paths, KiCad schematic/PCB review, first power-on, rework, Linux add-on board prototyping |
| `hardware-lab-safety` | **Before instructing any physical procedure** — power, probing, irreversible ops |
| `requirements-traceability` | The product is in a regulated scope (safety, medical, automotive, CRA, 62443) |
| `serial-console-debug` | No console output, garbage output, setting up a new board's console |

## Embedded Linux (`linux-embedded/`)

| Skill | Load when |
|---|---|
| `android-aosp` | `Android.bp`, `device/<vendor>/` present |
| `armv8-reverse-engineering` | Inspecting AArch64 ELF binaries, disassembly, calling conventions, exception levels or dynamic analysis |
| `board-bringup` | New board or new SoM, first boot, no console, DDR issues |
| `buildroot-development` | `configs/*_defconfig`, `package/*/Config.in` present |
| `device-tree` | Any `*.dts`, `*.dtsi`, `*.dtso` change; a peripheral that will not enumerate |
| `embedded-linux-applications` | Building/deploying Linux user-space Python, Qt or Rust apps, process/IPC design, container delivery or networked services |
| `embedded-linux-bsp` | Building a BSP from source: toolchain, U-Boot, kernel and DT boot, rootfs/initramfs, flash filesystems, init systems, image customization, OTA, power management |
| `embedded-linux-perf-debug` | Performance, latency, crash or hang on a Linux target: GDB/gdbserver, perf, ftrace, LTTng, eBPF, PREEMPT_RT latency, Valgrind/sanitizers, core dumps |
| `embedded-linux-security` | Product security design or review: threat model, secure boot chain, dm-verity, LUKS/dm-crypt, TPM2, update integrity, debug/USB/CAN exposure, build hardening |
| `kernel-driver-development` | Kernel source, out-of-tree module, `obj-m` |
| `linux-device-drivers` | Kernel driver work in depth: device model, platform/I2C/SPI clients, regmap/MFD, IRQ, DMA, GPIO/pinctrl, IIO, input, CCF, ASoC, V4L2, PCI, nvmem/watchdog, runtime PM |
| `linux-edge-ai` | ONNX Runtime, TFLite delegate, NPU/GPU/VPU inference on the target |
| `linux-testing` | `testimage`, ptest, kselftest, Labgrid, boot-time or soak testing |
| `torizon-os` | Toradex module with containers, `tcbuild.yaml`, TorizonCore Builder |
| `yocto-openembedded` | `bblayers.conf`, `*.bb`, `*.bbappend`, `kas*.yml` present |
