"""Build a standalone HTML viewer from the project's client trace CSVs."""
import csv
import json
from pathlib import Path
from statistics import mean, median

from blind_site_test import run_blind_test

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "viewer"


def collect():
    source = ROOT / "dataset"
    if not source.is_dir():
        source = ROOT
    sites = {}
    for folder in sorted(source.glob("site_[0-9][0-9]")):
        captures = {}
        sizes = []
        gaps = []
        for path in sorted(folder.glob("conn_*.csv")):
            with path.open(encoding="utf-8-sig", newline="") as handle:
                rows = [
                    [int(r["seq"]), r["direction"], int(r["size"]), int(r["ts_ns"])]
                    for r in csv.DictReader(handle)
                    if r["site_id"] == folder.name
                ]
            if not rows:
                raise ValueError(f"No matching frames in {path}")
            captures[path.name] = rows
            sizes.extend(row[2] for row in rows if row[1] == "D")
            gaps.extend((b[3] - a[3]) / 1e6 for a, b in zip(rows, rows[1:]))
        if captures:
            sites[folder.name] = {
                "frames": sum(map(len, captures.values())),
                "size": mean(sizes) / 1024,
                "gap": median(gaps),
                "captures": captures,
            }
    if len(sites) < 2:
        raise ValueError("At least two sites with client captures are needed.")
    return sites


if __name__ == "__main__":
    template = (VIEWER / "template.html").read_text(encoding="utf-8")
    sites = collect()
    try:
        training, _, modes = run_blind_test()
        predictions = modes[0][1]
        blind = {
            "training": training,
            "total": len(predictions),
            "correct": sum(predicted == actual for _, predicted, actual, _ in predictions),
            "examples": [
                example
                for match in (True, False)
                if (example := next((row for row in predictions if (row[1] == row[2]) == match), None))
            ],
        }
    except ValueError as exc:
        print(f"Blind test unavailable: {exc}")
        blind = None
    payload = json.dumps({"sites": sites, "blind": blind}, separators=(",", ":")).replace("<", "\\u003c")
    output = VIEWER / "index.html"
    output.write_text(template.replace("__TRACE_DATA__", payload, 1), encoding="utf-8")
    print(output)
