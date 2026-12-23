"""Validate a model bundle against its contract.

Checks:
  * model_contract.json loads and has required keys
  * every artifact file in contract["artifacts"] exists
  * every artifact file's SHA-256 matches the recorded digest
  * conversion records (if present) have path + sha256 + tool fields
  * TEST_ONLY bundles are flagged clearly

Exit codes:
  0 — bundle valid
  2 — bundle missing or incomplete
  3 — digest mismatch
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REQUIRED_CONTRACT_KEYS = ("model_id", "input", "output", "classes",
                          "artifacts", "preprocessing_version")
REQUIRED_INPUT_KEYS = ("shape", "dtype", "layout", "color")


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(bundle: Path) -> int:
    contract_path = bundle / "model_contract.json"
    if not contract_path.exists():
        print(f"FAIL: no model_contract.json under {bundle}", file=sys.stderr)
        return 2
    contract = json.loads(contract_path.read_text())

    missing_keys = [k for k in REQUIRED_CONTRACT_KEYS if k not in contract]
    if missing_keys:
        print(f"FAIL: contract missing keys: {missing_keys}", file=sys.stderr)
        return 2
    missing_input = [k for k in REQUIRED_INPUT_KEYS
                     if k not in contract["input"]]
    if missing_input:
        print(f"FAIL: contract.input missing: {missing_input}", file=sys.stderr)
        return 2

    errors: list[str] = []
    for name, meta in contract["artifacts"].items():
        p = bundle / meta["path"]
        if not p.exists():
            errors.append(f"artifact missing: {name} -> {p}")
            continue
        actual = _digest(p)
        if actual != meta["sha256"]:
            errors.append(
                f"digest mismatch for {name}: "
                f"contract={meta['sha256'][:16]} actual={actual[:16]}")

    for name, meta in contract.get("conversions", {}).items():
        for k in ("path", "sha256", "tool", "tool_version"):
            if k not in meta:
                errors.append(f"conversion {name} missing field: {k}")

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 3

    is_test = contract.get("test_only", False) or (bundle / "TEST_ONLY").exists()
    print(f"OK: {contract['model_id']}"
          + ("  [TEST_ONLY]" if is_test else "")
          + f"  artifacts={len(contract['artifacts'])}"
          + f"  conversions={len(contract.get('conversions', {}))}")
    for name, meta in contract["artifacts"].items():
        print(f"  {name:8s}  {meta['sha256'][:16]}  {meta['path']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, default=Path("models/parking/bundle"))
    args = p.parse_args(argv)
    return verify(args.bundle)


if __name__ == "__main__":
    sys.exit(main())
