"""Collect the formal trace dataset: 5 sites x 20 browsing connections.

Each connection browses every page of its site in ascending page order with a
seeded random inter-page delay (traffic_gen). Per-connection client CSVs are
archived under dataset/<site_id>/conn_<nn>.csv and audited against the manifest
(direction alternation, seq, sizes, monotonic timestamps). dataset/manifest.json
records counts and per-site statistics for the analysis stage.

Usage (project root):  python scripts/collect_dataset.py [runs_per_site]
Default runs_per_site = 20.
"""
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset"
FIELDS = ["ts_ns", "conn_id", "site_id", "direction", "size", "seq"]
REQUEST_SIZE = 13
PORT = 19090


def manifest_pages():
    pages = {}
    for row in csv.DictReader((ROOT / "site_repo" / "manifest.csv").open()):
        pages.setdefault(row["site_id"], []).append(
            (int(row["page_id"]), int(row["body_bytes"])))
    for site in pages:
        pages[site].sort()
    return pages


PAGES = manifest_pages()


def audit_connection(path, site):
    """Validate one per-connection CSV against the manifest; return row count."""
    pages = PAGES[site]
    expected = []
    for _, body in pages:
        expected += [("U", REQUEST_SIZE), ("D", body + 1)]
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == FIELDS, f"{path}: bad header"
        rows = list(reader)
    assert len(rows) == len(expected), f"{path}: {len(rows)} rows != {len(expected)}"
    assert {r["site_id"] for r in rows} == {site}
    assert [int(r["seq"]) for r in rows] == list(range(1, len(rows) + 1))
    assert [(r["direction"], int(r["size"])) for r in rows] == expected
    ts = [int(r["ts_ns"]) for r in rows]
    assert ts[0] >= 0 and ts == sorted(ts), f"{path}: timestamps not monotonic"
    return len(rows)


def wait_ready(proc, log_path, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited early: {log_path.read_text(errors='replace')}")
        if "READY" in log_path.read_text(errors="replace"):
            return
        time.sleep(0.02)
    raise RuntimeError("server did not become ready")


def main():
    runs_per_site = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    if DATASET.exists():
        shutil.rmtree(DATASET)
    DATASET.mkdir(parents=True)

    summary = {"runs_per_site": runs_per_site, "collected_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "sites": {}, "total_connections": 0, "total_rows": 0}
    started = time.monotonic()

    for site in sorted(PAGES):
        site_dir = DATASET / site
        site_dir.mkdir()
        pages = PAGES[site]
        rows_total = 0
        # persistent server for the whole site; distinct client CSV names per conn
        log = (DATASET / f"{site}_server.log").open("w")
        proc = subprocess.Popen([str(ROOT / "trace_server.exe")],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        wait_ready(proc, DATASET / f"{site}_server.log")
        try:
            for run in range(1, runs_per_site + 1):
                out = site_dir / f"conn_{run:02d}.csv"
                seed = 10_000 + run
                r = subprocess.run(
                    [str(ROOT / "traffic_gen.exe"), site, str(seed), str(out)],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                assert r.returncode == 0, f"{site} conn {run}: {r.stderr.strip()}"
                n = audit_connection(out, site)
                rows_total += n
            # archive server-side traces produced during this site's campaign
            for srv in sorted(ROOT.glob("server_trace_*.csv")):
                shutil.copy2(srv, site_dir / srv.name)
                diag = Path(str(srv) + ".diag.log")
                if diag.exists():
                    shutil.copy2(diag, site_dir / diag.name)
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            log.close()

        summary["sites"][site] = {
            "connections": runs_per_site,
            "pages_per_conn": len(pages),
            "rows": rows_total,
            "body_bytes_total": sum(b for _, b in pages),
        }
        summary["total_connections"] += runs_per_site
        summary["total_rows"] += rows_total
        print(f"{site}: {runs_per_site} connections, {rows_total} rows")

    summary["elapsed_s"] = round(time.monotonic() - started, 1)
    (DATASET / "manifest.json").write_text(json.dumps(summary, indent=1))
    print(f"\ndataset -> {DATASET}")
    print(f"total: {summary['total_connections']} connections, {summary['total_rows']} rows, "
          f"{summary['elapsed_s']}s")


if __name__ == "__main__":
    main()
