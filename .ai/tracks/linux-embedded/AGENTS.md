# Embedded Linux Project Guidance

Before changing the BSP, identify the exact module/SoC and revision, boot chain, storage
layout, device-tree sources, power states, update mechanism, and recovery path from project
files or vendor documentation. Mark unavailable facts as unknown; never guess register
values, pin assignments, or board wiring.

Keep Yocto layers, Buildroot releases, kernel trees, toolchains, and image inputs pinned.
Do not change a revision as a side effect of another task. Preserve boot-chain and update
rollback paths. Treat storage writes, bootloader changes, signing keys, partition changes,
and fleet deployment as destructive operations requiring per-command approval.

Separate static configuration inspection, host checks, simulator runs, HIL, and physical
target validation in reports. State exactly which layer ran and retain image/artifact
digests, target identity, procedure, observations, and recovery information.

## Skills

Pick the matching skill from `.ai/skills/README.md` before acting and load only that
`SKILL.md`; read its `references/` files only when the skill points to them.
