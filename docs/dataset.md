# Dataset — PKLot

Smart Parking classifier: **occupied** vs. **empty** stall crops.

## Source

- PKLot — Almeida, P.R.L., Oliveira, L.S., Britto Jr., A.S., Silva Jr., E.J., Koerich, A.L. (2015).
- Hosted by UFPR.
- **License: CC BY 4.0** — attribution is required in any derived report or benchmark result file.

## Local cache

- Path: `datasets/pklot/` (gitignored).
- Size: ~2 GB.
- Fetch: `training/pklot.py fetch` (M3; honours `PKLOT_URL` env override for mirror-based installs).

## Manifest schema (planned)

Each split (`train.jsonl`, `val.jsonl`, `test.jsonl`) is newline-delimited JSON:

```json
{"path": "pklot/UFPR04/Cloudy/2012-09-11/image_07.jpg",
 "stall_id": "A-14",
 "label": "occupied",
 "weather": "cloudy",
 "sha256": "..."}
```

## Class balance

Report `occupied : empty` ratio per split in `training/pklot.py fetch` output. Reject any split where either class is < 30 %.

## Not acceptable as evidence

- Replaying one scene 1 000 times and calling it a 1 000-shot run — M6 rejects it.
- A test-set slice overlapping train/val — `pklot.py` checks SHA-256 uniqueness per split.
- Synthetic images presented as real PKLot samples.
