"""Aggregate benchmark result JSONs into CSV, Markdown, and dashboard JS.

Reads every `*.json` under `benchmarks/results/` (produced by
`benchmarks/harness.py` or the on-DUT smoke scripts) and emits:

    benchmarks/report/latest.csv
    benchmarks/report/latest.md
    benchmarks/report/bench.js      — `window.__BENCH = [...]` for dashboard

The on-DUT smoke scripts (`deployment/{jetson,imx95}/smoke.py`) produce a
slightly different schema than the host harness; this script normalizes
both into a single row shape:

    dut, backend, precision, p50, p90, p95, p99, mean, stdev, min, max,
    ips, n_warmup, n_measured, started_at, source_file, notes

Columns absent from a given source are left blank. Never fabricates
numbers.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger("bench.report")

COLS = ["dut", "backend", "precision",
        "p50", "p90", "p95", "p99", "mean", "stdev", "min", "max",
        "ips", "n_warmup", "n_measured", "started_at",
        "source_file", "notes"]


def _row_from_harness(path: Path, doc: dict) -> dict:
    lat = doc.get("latency_ms", {}) or {}
    return {
        "dut": doc.get("dut", ""),
        "backend": doc.get("backend", ""),
        "precision": doc.get("precision", ""),
        "p50": lat.get("p50"), "p90": lat.get("p90"),
        "p95": lat.get("p95"), "p99": lat.get("p99"),
        "mean": lat.get("mean"), "stdev": lat.get("stdev"),
        "min": lat.get("min"), "max": lat.get("max"),
        "ips": doc.get("throughput_ips"),
        "n_warmup": doc.get("warmup_iterations"),
        "n_measured": doc.get("measured_iterations"),
        "started_at": doc.get("started_at", ""),
        "source_file": path.name,
        "notes": doc.get("notes", ""),
    }


def _row_from_smoke(path: Path, doc: dict) -> dict:
    """Jetson / Verdin standalone smoke scripts omit 'dut' — infer from
    file path when possible, otherwise leave for the operator to fill."""
    lat = doc.get("latency_ms", {}) or {}
    dut = ""
    if "jetson" in path.as_posix().lower():
        dut = "jetson-nano"
    elif "imx95" in path.as_posix().lower() or "verdin" in path.as_posix().lower():
        dut = "verdin-imx95"
    return {
        "dut": dut,
        "backend": doc.get("backend", ""),
        "precision": "fp32" if doc.get("backend") == "tensorrt" else "int8",
        "p50": lat.get("p50"), "p90": lat.get("p90"),
        "p95": lat.get("p95"), "p99": lat.get("p99"),
        "mean": lat.get("mean"), "stdev": lat.get("stdev"),
        "min": lat.get("min"), "max": lat.get("max"),
        "ips": doc.get("throughput_ips"),
        "n_warmup": doc.get("warmup_inferences"),
        "n_measured": doc.get("measured_inferences"),
        "started_at": "",
        "source_file": path.name,
        "notes": doc.get("notes", ""),
    }


def _load(path: Path) -> dict | None:
    try:
        doc = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("skipping %s: %s", path, e)
        return None
    # Discriminate on schema markers
    if "dut" in doc and "latency_ms" in doc:
        return _row_from_harness(path, doc)
    if "backend" in doc and "latency_ms" in doc:
        return _row_from_smoke(path, doc)
    logger.warning("skipping %s: unrecognized schema", path)
    return None


def _write_csv(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLS})


def _fmt(v, d=2):
    if v in (None, ""):
        return "—"
    try:
        return f"{float(v):.{d}f}"
    except (TypeError, ValueError):
        return str(v)


def _write_markdown(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Benchmark report", "",
        "| DUT | Backend | Precision | p50 ms | p95 ms | p99 ms | ips | n | notes |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r.get('dut','')} | {r.get('backend','')} | {r.get('precision','')} "
            f"| {_fmt(r.get('p50'))} | {_fmt(r.get('p95'))} | {_fmt(r.get('p99'))} "
            f"| {_fmt(r.get('ips'), 0)} | {r.get('n_measured', '')} "
            f"| {r.get('notes','')} |"
        )
    if not rows:
        lines.append("| — | — | — | — | — | — | — | — | no results loaded |")
    lines.extend([
        "",
        "## Measurement contract",
        "",
        "- Warmup inferences discarded (see n_warmup in CSV).",
        "- Timing via `time.monotonic_ns`, host-side only; on-DUT smoke",
        "  scripts measure full set_tensor + invoke + get_tensor on int8",
        "  TFLite and full h2d + execute + d2h on TensorRT.",
        "- `ips` = `n_measured / sum(latencies)` — lower bound on steady-state throughput.",
        "",
        "## Not an apples-to-apples claim",
        "",
        "- Jetson TensorRT runs in FP32/FP16 vs Verdin TFLite INT8 — precision affects accuracy and timing.",
        "- Jetson uses PyCUDA explicit h2d/d2h transfer; Verdin TFLite is zero-copy.",
        "- Compare backends within one DUT for runtime comparisons; compare DUTs with matched precision only.",
    ])
    out.write_text("\n".join(lines) + "\n")


def _write_bench_js(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    def _row(r):
        return {
            "dut": r.get("dut", ""),
            "backend": r.get("backend", ""),
            "precision": r.get("precision", ""),
            "p50": r.get("p50"),
            "p95": r.get("p95"),
            "p99": r.get("p99"),
            "mean": r.get("mean"),
            "ips": r.get("ips"),
            "n": r.get("n_measured"),
            "started_at": r.get("started_at"),
        }
    js = "window.__BENCH = " + json.dumps([_row(r) for r in rows], indent=2) + ";\n"
    out.write_text(js)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results-dir", type=Path, default=Path("benchmarks/results"))
    p.add_argument("--out-dir", type=Path, default=Path("benchmarks/report"))
    p.add_argument("--dashboard-assets", type=Path,
                   default=Path("dashboard/assets"),
                   help="also write bench.js here so the kiosk renders it; "
                        "pass /dev/null-style path to disable")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    rows: list[dict] = []
    if args.results_dir.exists():
        for jf in sorted(args.results_dir.glob("*.json")):
            r = _load(jf)
            if r:
                rows.append(r)
    # Stable sort: DUT then backend
    rows.sort(key=lambda r: (r.get("dut", ""), r.get("backend", "")))

    _write_csv(rows, args.out_dir / "latest.csv")
    _write_markdown(rows, args.out_dir / "latest.md")
    _write_bench_js(rows, args.out_dir / "bench.js")
    if args.dashboard_assets and args.dashboard_assets.parent.exists():
        _write_bench_js(rows, args.dashboard_assets / "bench.js")
    logger.info("wrote %d rows to %s", len(rows), args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
