"""Unit tests for training/pklot.py.

Generates a tiny synthetic PKLot tree (two acquisition dates, three
stalls per date, mixed labels) and exercises manifest building, the
scene-by-date split invariant, and the leakage detection guard.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from training import pklot  # noqa: E402


def _png_bytes(seed: int, w: int = 12, h: int = 12) -> bytes:
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (len(data).to_bytes(4, "big") + tag + data
                + zlib.crc32(tag + data).to_bytes(4, "big"))
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    r, g, b = seed & 0xFF, (seed >> 8) & 0xFF, (seed >> 16) & 0xFF
    raw = b"".join(b"\x00" + bytes((r, g, b)) * w for _ in range(h))
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return sig + ihdr + idat + iend


def _write_scene(root: Path, lot: str, weather: str, date: str,
                 image_idx: int, labels: list[str]) -> None:
    folder = root / "PKLot" / lot / weather / date
    folder.mkdir(parents=True, exist_ok=True)
    img = folder / f"image_{image_idx:02d}.jpg"
    # Seed derived from (date, idx) so each file across the tree has a
    # unique SHA-256 — otherwise the leakage guard (correctly) rejects
    # the whole fixture.
    seed = hash((date, image_idx)) & 0xFFFFFF
    img.write_bytes(_png_bytes(seed))  # pklot.py treats any JPG-named file as an image
    xml = folder / f"image_{image_idx:02d}.xml"
    spaces = "".join(
        f'<space id="{i+1}" occupied="{1 if lbl=="occupied" else 0}">'
        f'<rotatedRect><center x="10" y="10"/>'
        f'<size w="8" h="8"/></rotatedRect>'
        f'<contour><p x="6" y="6"/><p x="14" y="14"/></contour>'
        f'</space>'
        for i, lbl in enumerate(labels))
    xml.write_text(f"<parking>{spaces}</parking>")


@pytest.fixture()
def synthetic_pklot(tmp_path: Path) -> Path:
    root = tmp_path
    _write_scene(root, "UFPR04", "Cloudy", "2012-09-11", 7,
                 ["occupied", "empty", "occupied"])
    _write_scene(root, "UFPR04", "Cloudy", "2012-09-11", 8,
                 ["empty", "empty", "occupied"])
    _write_scene(root, "UFPR04", "Sunny", "2012-09-12", 9,
                 ["occupied", "occupied", "empty"])
    _write_scene(root, "UFPR04", "Sunny", "2012-09-13", 10,
                 ["empty", "occupied", "empty"])
    return root


def test_manifest_builds_and_splits_by_day(synthetic_pklot: Path, tmp_path: Path):
    out = tmp_path / "splits"
    manifest = pklot.build(synthetic_pklot, out)
    data = json.loads(Path(manifest).read_text())
    total = sum(s["records"] for s in data["stats"].values())
    assert total == 4 * 3  # 4 scenes × 3 stalls
    assert data["split_by"] == "acquisition_date"
    # each split's records must only reference days assigned to that split
    dates_seen: dict[str, set[str]] = {}
    for name in ("train", "val", "test"):
        path = out / f"{name}.jsonl"
        dates_seen[name] = {json.loads(ln)["acquisition_date"]
                            for ln in path.read_text().splitlines() if ln}
    # pairwise date disjointness is the core leakage guarantee
    assert dates_seen["train"].isdisjoint(dates_seen["val"])
    assert dates_seen["train"].isdisjoint(dates_seen["test"])
    assert dates_seen["val"].isdisjoint(dates_seen["test"])


def test_leakage_guard_rejects_cross_split_duplicates(tmp_path: Path):
    root = tmp_path
    # Same image content on two different dates would end up in different
    # splits and must trigger the SHA-256 leakage guard.
    _write_scene(root, "UFPR04", "Cloudy", "2012-09-11", 1, ["occupied"])
    # Clone the file to day 2 so the SHA-256 is identical.
    src = root / "PKLot/UFPR04/Cloudy/2012-09-11/image_01.jpg"
    dst_dir = root / "PKLot/UFPR04/Sunny/2012-09-12"
    dst_dir.mkdir(parents=True)
    (dst_dir / "image_01.jpg").write_bytes(src.read_bytes())
    (dst_dir / "image_01.xml").write_text(
        '<parking><space id="1" occupied="0">'
        '<rotatedRect><center x="10" y="10"/><size w="8" h="8"/></rotatedRect>'
        '<contour><p x="6" y="6"/><p x="14" y="14"/></contour>'
        '</space></parking>')
    # Force opposite splits by seeding both days
    _write_scene(root, "UFPR04", "Sunny", "2012-09-13", 2, ["empty"])
    _write_scene(root, "UFPR04", "Cloudy", "2012-09-14", 3, ["empty"])
    with pytest.raises(SystemExit, match="leakage"):
        pklot.build(root, tmp_path / "splits")


def test_xml_rotated_rect_extracted():
    xml_source = """
    <parking>
      <space id="42" occupied="1">
        <rotatedRect><center x="100" y="200"/><size w="50" h="30"/></rotatedRect>
        <contour><p x="80" y="180"/><p x="120" y="220"/></contour>
      </space>
    </parking>
    """
    from xml.etree.ElementTree import ParseError
    tmp = Path("/tmp/pklot_test_xml.xml")
    tmp.write_text(xml_source)
    rows = pklot._parse_xml(tmp)
    assert rows == [("42", "occupied")]
