# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Canonical guidance

Read [`AGENTS.md`](./AGENTS.md) first — it is the Antness-generated, tool-agnostic project guidance (hardware safety, track selection, validation discipline, allowed/denied actions). All agent tools in this repo — Claude Code, Codex, Gemini, Copilot — follow that file.

## Claude Code specifics

- Use the `antness` CLI (installed via `uv tool install ~/tools/antness`) for project inspection: `antness --project . doctor`, `antness --project . project`, `antness --project . evidence`.
- Hardware actions (flash, erase, fuse, bootloader, partitioning, key signing, persistent boot-env writes, deployment) require explicit per-command, per-target approval — do not infer authorization from earlier approvals.
- Record any benchmark output under `.antness/results/` so it is addressable through `antness evidence` / `antness report`.
- When adding build/test/run commands, update this file and `AGENTS.md` *Project context* together; do not drift them apart.
