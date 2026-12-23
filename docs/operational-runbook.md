# Operational runbook

Bench-side workflow for running, troubleshooting, and tearing down the lab.

## Bring-up (sim)

1. On the host, `cd arch/unpacked/edge-lab/`.
2. Confirm both DUTs are reachable: `ssh nano true && ssh verdin true`.
3. `./lab test` — host-local check (agro / pcb / parking fixtures).
4. `./lab local` — host coordinator + local sim workers. Open `http://127.0.0.1:8080/`. Ctrl-C when done.
5. `./lab deploy sim` — tar + push code to both DUTs under `$HOME/edge-lab/<release>/`.
6. `./lab up sim` — run workers on the DUTs with reverse tunnels. Open `http://127.0.0.1:8080/`.
7. `./lab display sim` — kiosk Chromium on Jetson HDMI pointing at `http://127.0.0.1:18081/jetson`.
8. Ctrl-C the `up` command to end the session cleanly.

## Bring-up (real)

Prerequisites: PKLot model trained + both backends converted (M3, M4). Otherwise `./lab deploy real` exits with `Faltam as cenas em images/parking` or `Converta o modelo Neutron primeiro.`

1. `./lab deploy real` — pushes model bundle + scenes.
2. `./lab up real` — same pattern as sim, but each DUT loads its native backend.
3. `./lab report` — emits JSON/CSV/Markdown from `pilot.jsonl`.

## Chaos tests (M2 + M8)

Reject a "VERIFIED" chaos result unless each of these ran green:

- Kill the Jetson worker mid-run — host coordinator stays up, Verdin keeps streaming.
- Kill the Verdin worker mid-run — mirror.
- Drop the SSH tunnel to one DUT (`sudo iptables -I OUTPUT -p tcp --dport 22 -d <DUT> -j DROP` on the host for 30 s; then remove). Worker reconnects without manual intervention.
- Reboot one DUT during the sim. `./lab up sim` survives, that DUT's panel shows "disconnected", resumes on reconnect.

## Teardown

- Ctrl-C `./lab up` — workers on both DUTs receive EOF on stdin and exit.
- `ssh <dut> rm -rf \$HOME/edge-lab/<release>` if a release needs to be reclaimed.

## Troubleshooting

| Symptom | First check | Likely cause |
|---------|-------------|--------------|
| `Coordenador indisponível` on launch | `ss -ltn \| grep -E '8080\|18080'` | Port collision with another server. |
| Jetson panel blank | `ssh nano chromium-browser --version` | Kiosk not auto-starting; HDMI not live. |
| Verdin panel blank | `ssh verdin docker ps` | Compose service not up — check `/dev/neutron0` group. |
| Neutron delegate not loading | `ssh verdin ls -l /dev/neutron0 \| awk '{print \$1, \$4}'` | Non-`video` group on the device node. |
| TRT engine build fails | `ssh nano /usr/src/tensorrt/bin/trtexec --help \| head -1` | `trtexec` missing (wrong JetPack image). |

## Hardware-touching actions require explicit approval

Flashing, erasing, fusing, bootloader writes, DT changes, partition changes, signing-key operations, persistent boot-environment writes — **do not run without per-command, per-target approval**, even if a similar action was approved earlier in the session.
