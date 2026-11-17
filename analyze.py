#!/usr/bin/env python3
"""analyze.py — Trace metadata feature statistics & comparison charts (member B, D2).

Reads one side's trace CSV (default client_trace.csv; analyze one side only to
avoid double counting, per PROTOCOL.md §5) and produces:
  charts/01_direction_sequence.png  direction / size sequence over frames
  charts/02_size_distribution.png   payload-size histogram by direction (U vs D)
  charts/03_iat_distribution.png    inter-arrival time between consecutive frames
  charts/04_per_connection.png      per-connection frames & bytes by site
  feature_summary.csv               per-connection aggregate table

Usage:  python analyze.py [client_trace.csv]
"""
import sys, os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CSV = sys.argv[1] if len(sys.argv) > 1 else "client_trace.csv"
OUT = "charts"
os.makedirs(OUT, exist_ok=True)

df = pd.read_csv(CSV)
# ts_ns is relative to each connection start; IAT must be computed within a conn.
df = df.sort_values(["conn_id", "seq"]).reset_index(drop=True)
df["iat_ms"] = df.groupby("conn_id")["ts_ns"].diff() / 1e6   # ns -> ms

print(f"== loaded {CSV}: {len(df)} frames, {df['conn_id'].nunique()} connections, "
      f"{df['site_id'].nunique()} sites ==")

# ---- feature 1: direction / size sequence over the whole capture ----
fig, ax = plt.subplots(figsize=(11, 4.5))
up = df[df.direction == "U"]
dn = df[df.direction == "D"]
ax.scatter(up.index, up["size"], c="#1f77b4", marker="^", s=55, label="U request")
ax.scatter(dn.index, dn["size"], c="#d62728", marker="v", s=55, label="D response")
# separate connections
for c in range(1, df["conn_id"].nunique()):
    x = df[df.conn_id == c].index.max() + 0.5
    ax.axvline(x, color="gray", ls="--", lw=0.7, alpha=0.6)
ax.set_yscale("log")
ax.set_xlabel("frame index (ordered by connection, seq)")
ax.set_ylabel("payload size, bytes (log)")
ax.set_title("Frame direction & size sequence (dashed = connection boundary)")
ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/01_direction_sequence.png", dpi=130); plt.close(fig)

# ---- feature 2: payload size distribution by direction ----
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.hist(up["size"], bins=15, alpha=0.6, color="#1f77b4", label="U request")
ax.hist(dn["size"], bins=15, alpha=0.6, color="#d62728", label="D response")
ax.set_xlabel("payload size, bytes"); ax.set_ylabel("frame count")
ax.set_title("Payload size distribution by direction"); ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/02_size_distribution.png", dpi=130); plt.close(fig)

# ---- feature 3: inter-arrival time (IAT) distribution ----
iat = df["iat_ms"].dropna()
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.hist(iat, bins=20, color="#2ca02c", alpha=0.75)
ax.set_xscale("log")
ax.set_xlabel("IAT between consecutive frames, ms (log)")
ax.set_ylabel("count")
ax.set_title(f"Inter-arrival time distribution (median={iat.median():.2f} ms)")
fig.tight_layout(); fig.savefig(f"{OUT}/03_iat_distribution.png", dpi=130); plt.close(fig)

# ---- feature 4: per-connection frames & bytes by site ----
g = df.groupby(["conn_id", "site_id"]).agg(
    frames=("size", "size"),
    up_bytes=("size", lambda s: s[df.loc[s.index, "direction"] == "U"].sum()),
    down_bytes=("size", lambda s: s[df.loc[s.index, "direction"] == "D"].sum()),
).reset_index()
fig, ax = plt.subplots(figsize=(9, 4.5))
x = range(len(g))
ax.bar([i - 0.2 for i in x], g["up_bytes"], width=0.4, label="U bytes", color="#1f77b4")
ax.bar([i + 0.2 for i in x], g["down_bytes"], width=0.4, label="D bytes", color="#d62728")
ax.set_xticks(list(x)); ax.set_xticklabels([f"c{c}\n{s}" for c, s in zip(g.conn_id, g.site_id)], fontsize=8)
ax.set_ylabel("bytes"); ax.set_title("Per-connection uplink/downlink bytes by site")
ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/04_per_connection.png", dpi=130); plt.close(fig)

# ---- summary table ----
summ = df.groupby("site_id").agg(
    connections=("conn_id", "nunique"),
    frames=("size", "size"),
    req_size=("size", lambda s: s[df.loc[s.index, "direction"] == "U"].iloc[0]),
    resp_mean=("size", lambda s: s[df.loc[s.index, "direction"] == "D"].mean()),
    iat_median_ms=("iat_ms", "median"),
).reset_index()
summ.to_csv("feature_summary.csv", index=False)
print("\n== per-site summary ==")
print(summ.to_string(index=False))
print(f"\ncharts written to {OUT}/ ; table -> feature_summary.csv")
