#!/usr/bin/env python3
"""analyze.py — Trace metadata feature statistics & comparison charts (member B).

Reads one side's trace CSV(s) and produces feature tables plus comparison charts.
Per PROTOCOL.md §5, analyze one recording side only to avoid double counting.

Inputs (auto-detected):
  * a single CSV file, e.g.  python analyze.py client_trace.csv
  * a dataset directory containing per-connection CSV files (header
    ts_ns,conn_id,site_id,direction,size,seq), e.g.
    python analyze.py dataset/

Outputs (charts/ and feature_summary.csv by default):
  charts/01_direction_sequence.png  direction / size sequence over frames
  charts/02_size_distribution.png     payload-size histogram by direction (U vs D)
  charts/03_iat_distribution.png     inter-arrival time between consecutive frames
  charts/04_per_connection.png       per-connection frames & bytes by site
  feature_summary.csv                per-site aggregate table
  connection_summary.csv             per-connection aggregate table
"""
import sys
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---- locate input -----------------------------------------------------------
arg = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("client_trace.csv")
if not arg.exists():
    sys.exit(f"input not found: {arg}")
if arg.is_dir():
    # Per-connection CSVs may sit directly in the dir or one level down
    # (dataset/<site>/conn_xx.csv). Server-side archived copies are excluded
    # to avoid double counting (PROTOCOL.md §5).
    csv_files = sorted(p for p in arg.rglob("conn_*.csv") if p.is_file())
    if not csv_files:
        sys.exit(f"no CSV files under {arg}")
    frames = []
    for idx, path in enumerate(csv_files, start=1):
        part = pd.read_csv(path)
        part["conn_id"] = idx
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
elif arg.suffix.lower() == ".csv":
    df = pd.read_csv(arg)
else:
    sys.exit(f"unsupported input '{arg}': expected a dataset directory or a .csv trace")

OUT = Path("charts")
OUT.mkdir(exist_ok=True)

# ts_ns is relative to each connection start; IAT must be computed within a conn.
df = df.sort_values(["conn_id", "seq"]).reset_index(drop=True)
df["iat_ms"] = df.groupby("conn_id")["ts_ns"].diff() / 1e6  # ns -> ms

up = df[df.direction == "U"]
dn = df[df.direction == "D"]

print(f"== loaded {arg}: {len(df)} frames, {df['conn_id'].nunique()} connections, "
      f"{df['site_id'].nunique()} sites ==")

# ---- feature 1: direction / size sequence over the whole capture -----------
fig, ax = plt.subplots(figsize=(11, 4.5))
ax.scatter(up.index, up["size"], c="#1f77b4", marker="^", s=55, label="U request")
ax.scatter(dn.index, dn["size"], c="#d62728", marker="v", s=55, label="D response")
# separate connections
conn_bounds = df.groupby("conn_id").apply(lambda s: s.index.max(), include_groups=False)
for x in conn_bounds.iloc[:-1] + 0.5:
    ax.axvline(x, color="gray", ls="--", lw=0.7, alpha=0.6)
ax.set_yscale("log")
ax.set_xlabel("frame index (ordered by connection, seq)")
ax.set_ylabel("payload size, bytes (log)")
ax.set_title("Frame direction & size sequence (dashed = connection boundary)")
ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/01_direction_sequence.png", dpi=130); plt.close(fig)

# ---- feature 2: payload size distribution by direction ---------------------
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.hist(up["size"], bins=15, alpha=0.6, color="#1f77b4", label="U request")
ax.hist(dn["size"], bins=15, alpha=0.6, color="#d62728", label="D response")
ax.set_xlabel("payload size, bytes"); ax.set_ylabel("frame count")
ax.set_title("Payload size distribution by direction"); ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/02_size_distribution.png", dpi=130); plt.close(fig)

# ---- feature 3: inter-arrival time (IAT) distribution -----------------------
iat = df["iat_ms"].dropna()
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.hist(iat, bins=20, color="#2ca02c", alpha=0.75)
ax.set_xscale("log")
ax.set_xlabel("IAT between consecutive frames, ms (log)")
ax.set_ylabel("count")
ax.set_title(f"Inter-arrival time distribution (median={iat.median():.2f} ms)")
fig.tight_layout(); fig.savefig(f"{OUT}/03_iat_distribution.png", dpi=130); plt.close(fig)

# ---- feature 4: per-connection frames & bytes, aggregated by site ----------
g = df.groupby(["conn_id", "site_id"]).agg(
    frames=("size", "size"),
    up_bytes=("size", lambda s: s[df.loc[s.index, "direction"] == "U"].sum()),
    down_bytes=("size", lambda s: s[df.loc[s.index, "direction"] == "D"].sum()),
).reset_index()

# Per-connection table (kept for the audit / FYP pipeline).
conn_summary = g.copy()
conn_summary["iat_median_ms"] = df.groupby("conn_id")["iat_ms"].median().values
conn_summary.to_csv("connection_summary.csv", index=False)

# Chart: average uplink/downlink bytes per connection, grouped by site.
site_g = g.groupby("site_id").agg(
    up_mean=("up_bytes", "mean"),
    down_mean=("down_bytes", "mean"),
    up_std=("up_bytes", "std"),
    down_std=("down_bytes", "std"),
).reset_index()
fig, ax = plt.subplots(figsize=(9, 4.5))
x = range(len(site_g))
ax.bar([i - 0.2 for i in x], site_g["up_mean"], width=0.4, yerr=site_g["up_std"],
       capsize=4, label="U bytes / conn", color="#1f77b4")
ax.bar([i + 0.2 for i in x], site_g["down_mean"], width=0.4, yerr=site_g["down_std"],
       capsize=4, label="D bytes / conn", color="#d62728")
ax.set_xticks(list(x))
ax.set_xticklabels(site_g.site_id, fontsize=9)
ax.set_ylabel("bytes per connection")
ax.set_title("Average uplink/downlink bytes per connection by site (error bar = std)")
ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/04_per_connection.png", dpi=130); plt.close(fig)

# ---- per-site summary table ------------------------------------------------
def site_agg(sub):
    up_sizes = sub.loc[sub.direction == "U", "size"]
    dn_sizes = sub.loc[sub.direction == "D", "size"]
    return pd.Series({
        "connections": sub["conn_id"].nunique(),
        "frames": len(sub),
        "req_size": up_sizes.iloc[0] if len(up_sizes) else 0,
        "resp_mean": dn_sizes.mean() if len(dn_sizes) else 0.0,
        "resp_median": dn_sizes.median() if len(dn_sizes) else 0.0,
        "iat_median_ms": sub["iat_ms"].median(),
    })

summ = df.groupby("site_id").apply(site_agg, include_groups=False).reset_index()
summ.to_csv("feature_summary.csv", index=False)

print("\n== per-site summary ==")
print(summ.to_string(index=False))
print(f"\ncharts written to {OUT}/ ; tables -> feature_summary.csv, connection_summary.csv")
