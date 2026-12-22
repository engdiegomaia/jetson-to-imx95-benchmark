# jetson-to-imx95-benchmark

Benchmark comparison between NVIDIA Jetson and NXP i.MX 95 platforms.

> **Status:** project bootstrap. No benchmark workloads committed yet — the scope (CPU, GPU/NPU, memory, ML inference, power, I/O), target boards, and runtime are still being defined.

## Repository layout

The repo is set up with the [Antness](https://github.com/engdiegomaia/antness) embedded engineering environment (track: `linux`):

- `AGENTS.md` — canonical agent/contributor guidance (Antness-generated).
- `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md` — agent-tool pointers to `AGENTS.md`.
- `.antness/project.json` — project configuration consumed by the `antness` CLI.
- `.ai/` — shared + linux-embedded skills and rules (hardware safety, BSP, drivers, perf/debug, security, Yocto, Torizon, etc.).

## Toolchain

| Tool | Purpose | Install |
|------|---------|---------|
| `antness` | Project framework, doctor, workflows, evidence | `uv tool install ~/tools/antness` |
| `kas` | Yocto/OE build config orchestration | `uv tool install kas` |
| `bitbake` | Yocto image builds (optional) | clone `poky`, `source oe-init-build-env` |

Check the host setup at any time:

```bash
antness --project . doctor
antness --project . project
```

## Next steps

1. Decide target boards (e.g. Jetson Orin Nano Super vs. Verdin iMX95) and lock them in `AGENTS.md` under *Project context*.
2. Decide the benchmark categories (CPU, memory, GPU/NPU, ML inference, I/O, power).
3. Add the runner (Python orchestration + C/C++ microbench is the likely shape) in a `benchmarks/` directory.
4. Record results as Antness evidence (`.antness/results/`) so `antness evidence` and `antness report` can summarise runs.

## License

TBD.
