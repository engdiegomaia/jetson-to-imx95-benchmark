"""Regression tests for training/train_export.py XML crop extraction.

These tests do not require TensorFlow — they target the pure-Python crop
geometry logic, which previously emitted a degenerate (w=0, h=0) bounding
box for every PKLot rotatedRect because `findall(".//*")` only picked up
<center> (which has x/y attrs); <size> uses w/h and <angle> uses d. Every
rotated-rect-only stall was silently dropped by the training loop.
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from training import train_export  # noqa: E402


def _write(tmp_path: Path, xml: str) -> Path:
    p = tmp_path / "scene.xml"
    p.write_text(xml)
    return p


def test_rotated_rect_axis_aligned_bbox(tmp_path: Path):
    """A 50x30 rotatedRect centered at (100,200) at angle=0 must yield
    bbox x=75,y=185,w=50,h=30 — not the old w=0,h=0 degenerate."""
    xml = _write(tmp_path, """
        <parking>
          <space id="1">
            <rotatedRect>
              <center x="100" y="200"/>
              <size w="50" h="30"/>
              <angle d="0"/>
            </rotatedRect>
          </space>
        </parking>""")
    crops = train_export._xml_crops(xml)
    assert "1" in crops
    c = crops["1"]
    assert c.x == 75 and c.y == 185
    assert c.w == 50 and c.h == 30


def test_rotated_rect_with_angle_hull(tmp_path: Path):
    """A rotatedRect at 45° has its AABB inflated by sqrt(2)/2 * (w+h).
    Ensure we don't collapse to degenerate — any strictly positive AABB
    that contains the center is acceptable."""
    xml = _write(tmp_path, """
        <parking>
          <space id="A">
            <rotatedRect>
              <center x="200" y="200"/>
              <size w="40" h="40"/>
              <angle d="45"/>
            </rotatedRect>
          </space>
        </parking>""")
    crops = train_export._xml_crops(xml)
    c = crops["A"]
    # 40x40 at 45° → hull ≈ 57x57 centered on (200,200)
    assert c.w >= 50 and c.h >= 50
    assert c.x <= 200 <= c.x + c.w
    assert c.y <= 200 <= c.y + c.h


def test_contour_fallback_when_rotated_rect_absent(tmp_path: Path):
    xml = _write(tmp_path, """
        <parking>
          <space id="7">
            <contour>
              <point x="10" y="20"/>
              <point x="90" y="20"/>
              <point x="90" y="60"/>
              <point x="10" y="60"/>
            </contour>
          </space>
        </parking>""")
    crops = train_export._xml_crops(xml)
    c = crops["7"]
    assert c.x == 10 and c.y == 20
    assert c.w == 80 and c.h == 40


def test_rotated_rect_prefers_over_contour(tmp_path: Path):
    """When both are present, rotatedRect wins (contour in PKLot is
    sometimes a looser polygon than the actual stall)."""
    xml = _write(tmp_path, """
        <parking>
          <space id="9">
            <rotatedRect>
              <center x="100" y="100"/>
              <size w="20" h="20"/>
              <angle d="0"/>
            </rotatedRect>
            <contour>
              <point x="0" y="0"/>
              <point x="500" y="500"/>
            </contour>
          </space>
        </parking>""")
    c = train_export._xml_crops(xml)["9"]
    assert c.w == 20 and c.h == 20  # not 500


def test_malformed_space_rejected_not_crashed(tmp_path: Path):
    xml = _write(tmp_path, """
        <parking>
          <space id="bad"><rotatedRect><center x="X" y="Y"/><size w="1" h="1"/></rotatedRect></space>
          <space id="good">
            <rotatedRect>
              <center x="50" y="50"/>
              <size w="10" h="10"/>
              <angle d="0"/>
            </rotatedRect>
          </space>
        </parking>""")
    crops = train_export._xml_crops(xml)
    assert "bad" not in crops
    assert "good" in crops


def test_cropspec_pad_stays_inside_image():
    c = train_export.CropSpec(x=10, y=10, w=20, h=20)
    padded = c.pad(0.5, img_w=100, img_h=100)
    assert padded.x >= 0 and padded.y >= 0
    assert padded.x + padded.w <= 100
    assert padded.y + padded.h <= 100
