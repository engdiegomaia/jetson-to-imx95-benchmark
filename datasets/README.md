# datasets/

Dataset payloads are **not** committed. This README is the only tracked file here; everything else is gitignored.

## PKLot (Smart Parking)

- Source: Almeida et al., UFPR, 2015.
- License: **CC BY 4.0** — attribution required in `docs/dataset.md` and any derived report.
- Size on disk: ~2 GB.
- Local cache path: `datasets/pklot/` (gitignored).
- Fetch script: `training/pklot.py fetch` (planned — M3).

## Not acceptable as evidence

- Synthetic images presented as real PKLot samples.
- A single scene replayed 1 000 times — distribution matters for M6.

See `docs/dataset.md` for manifest schema and class-balance expectations.
