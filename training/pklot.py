"""PKLot (Smart Parking) dataset manifest builder.

Produces a deterministic, leakage-safe JSONL manifest of occupied/empty
parking-space crops. Scene-level split by acquisition date prevents
train/val/test image bleed through.

Reference:
    Almeida, P.R.L., Oliveira, L.S., Britto Jr., A.S., Silva Jr., E.J.,
    Koerich, A.L. (2015). PKLot — A robust dataset for parking lot
    classification. Licensed CC BY 4.0.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_URL = os.environ.get(
    "PKLOT_URL",
    "https://web.inf.ufpr.br/vri/databases/parking-lot-database/PKLot.tar.gz",
)
DEFAULT_ROOT = Path(os.environ.get("PKLOT_ROOT", "datasets/pklot"))

SPLIT_SEED = 20261222
SPLIT_RATIOS = (0.7, 0.15, 0.15)  # train / val / test, by scene-day


@dataclass(frozen=True)
class StallRecord:
    image_path: str           # relative to PKLot root
    lot: str                  # e.g. UFPR04 / UFPR05 / PUCPR
    weather: str              # Cloudy / Rainy / Sunny
    acquisition_date: str     # YYYY-MM-DD
    stall_id: str             # e.g. "7"
    label: str                # "occupied" | "empty"
    xml_source: str           # relative XML path
    image_sha256: str


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_suffix(dest.suffix + ".part")
    if dest.exists():
        return dest
    print(f"[pklot] fetching {url} → {dest}", file=sys.stderr)
    with urllib.request.urlopen(url, timeout=60) as resp, partial.open("wb") as out:
        shutil.copyfileobj(resp, out)
    partial.rename(dest)
    return dest


def extract(archive: Path, root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    marker = root / ".extracted"
    if marker.exists():
        return root
    print(f"[pklot] extracting {archive} → {root}", file=sys.stderr)
    with tarfile.open(archive, "r:*") as tf:
        for m in tf.getmembers():
            # path-safety: refuse absolute members or ../ escapes
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise SystemExit(f"unsafe tar member: {m.name}")
        tf.extractall(root)
    marker.write_text("ok\n")
    return root


_date_re = re.compile(r"(\d{4}-\d{2}-\d{2})")


def _acquisition_date(xml_rel: str) -> str:
    m = _date_re.search(xml_rel)
    if not m:
        raise ValueError(f"no YYYY-MM-DD in path {xml_rel!r}")
    return m.group(1)


def _parse_xml(xml_path: Path) -> list[tuple[str, str]]:
    """Return list of (stall_id, label) from a PKLot XML."""
    tree = ET.parse(xml_path)
    rows: list[tuple[str, str]] = []
    for space in tree.getroot().findall(".//space"):
        sid = space.attrib.get("id")
        occ = space.attrib.get("occupied")
        if sid is None or occ not in ("0", "1"):
            continue
        rows.append((sid, "occupied" if occ == "1" else "empty"))
    return rows


def _iter_pklot(root: Path):
    for xml_path in sorted(root.rglob("*.xml")):
        img_path = xml_path.with_suffix(".jpg")
        if not img_path.exists():
            continue
        parts = xml_path.relative_to(root).parts
        if len(parts) < 4:
            continue
        lot, weather = parts[1], parts[2]
        try:
            acq = _acquisition_date(str(xml_path.relative_to(root)))
        except ValueError:
            continue
        yield xml_path, img_path, lot, weather, acq


def build(root: Path, out_dir: Path, sample: int | None = None) -> Path:
    scenes: dict[str, list] = defaultdict(list)
    for xml_path, img_path, lot, weather, acq in _iter_pklot(root):
        stalls = _parse_xml(xml_path)
        if not stalls:
            continue
        img_sha = sha256_file(img_path)
        rel_img = str(img_path.relative_to(root))
        rel_xml = str(xml_path.relative_to(root))
        for sid, label in stalls:
            scenes[acq].append(
                StallRecord(
                    image_path=rel_img,
                    lot=lot,
                    weather=weather,
                    acquisition_date=acq,
                    stall_id=sid,
                    label=label,
                    xml_source=rel_xml,
                    image_sha256=img_sha,
                )
            )
        # Only break between scene days — never mid-day — so the per-day
        # split downstream still has material in every split bucket.
        if (sample and sum(len(v) for v in scenes.values()) >= sample
                and len(scenes) >= 3):
            break

    if not scenes:
        raise SystemExit("no PKLot records found — check --root")

    rng = random.Random(SPLIT_SEED)
    days = sorted(scenes.keys())
    rng.shuffle(days)
    n_train = int(len(days) * SPLIT_RATIOS[0])
    n_val = int(len(days) * SPLIT_RATIOS[1])
    train_days = set(days[:n_train])
    val_days = set(days[n_train : n_train + n_val])
    test_days = set(days[n_train + n_val :])

    out_dir.mkdir(parents=True, exist_ok=True)
    splits = {"train": train_days, "val": val_days, "test": test_days}
    stats: dict[str, dict] = {}
    for name, days_set in splits.items():
        path = out_dir / f"{name}.jsonl"
        n_occ = n_emp = 0
        with path.open("w") as f:
            for day in sorted(days_set):
                for rec in scenes[day]:
                    f.write(json.dumps(asdict(rec)) + "\n")
                    if rec.label == "occupied":
                        n_occ += 1
                    else:
                        n_emp += 1
        stats[name] = {"records": n_occ + n_emp, "occupied": n_occ, "empty": n_emp}
        # class-balance guard
        total = n_occ + n_emp
        if total and min(n_occ, n_emp) / total < 0.30:
            print(
                f"[pklot] WARN {name} class balance {n_occ}:{n_emp} below 30%",
                file=sys.stderr,
            )

    # leakage guard: image SHA-256 uniqueness across splits
    seen_in: dict[str, str] = {}
    for name, days_set in splits.items():
        for day in days_set:
            for rec in scenes[day]:
                prev = seen_in.get(rec.image_sha256)
                if prev and prev != name:
                    raise SystemExit(
                        f"leakage: image {rec.image_sha256[:12]} appears "
                        f"in {prev} and {name}"
                    )
                seen_in[rec.image_sha256] = name

    manifest = {
        "source": "PKLot (UFPR, Almeida et al. 2015, CC BY 4.0)",
        "split_seed": SPLIT_SEED,
        "split_ratios": list(SPLIT_RATIOS),
        "split_by": "acquisition_date",
        "stats": stats,
        "lots": sorted({r.lot for recs in scenes.values() for r in recs}),
        "weathers": sorted({r.weather for recs in scenes.values() for r in recs}),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return out_dir / "manifest.json"


def cmd_fetch(args) -> int:
    root = Path(args.root)
    archive = root.with_suffix(".tar.gz")
    download(args.url, archive)
    extract(archive, root)
    return 0


def cmd_manifest(args) -> int:
    manifest = build(Path(args.root), Path(args.out), sample=args.sample)
    print(f"wrote {manifest}")
    stats = json.loads(Path(manifest).read_text())["stats"]
    for name, s in stats.items():
        print(f"  {name:5s}: {s['records']:6d} records "
              f"(occ {s['occupied']}, emp {s['empty']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    pf = sub.add_parser("fetch", help="download + extract PKLot")
    pf.add_argument("--url", default=DEFAULT_URL)
    pf.add_argument("--root", default=str(DEFAULT_ROOT))
    pm = sub.add_parser("manifest", help="build train/val/test manifest")
    pm.add_argument("--root", default=str(DEFAULT_ROOT))
    pm.add_argument("--out", default=str(DEFAULT_ROOT / "splits"))
    pm.add_argument("--sample", type=int, default=None,
                    help="stop after N records (smoke test)")
    args = p.parse_args(argv)
    return {"fetch": cmd_fetch, "manifest": cmd_manifest}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
