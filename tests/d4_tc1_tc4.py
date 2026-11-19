"""D4 member-A test campaign: execute TC1-TC4 repeatedly and record per-run evidence.

TC1 framing correctness : single connection delivering pages larger than the OS
                          receive buffer; traffic_gen compares every page
                          byte-for-byte and the traces must match the manifest.
TC2 coalesced/fragmented: raw-socket clients split one request across several
                          writes or coalesce two requests into one write.
TC3 concurrent crosstalk : 2 and 4 traffic_gen clients browse different sites at
                          the same time; every server trace file must hold
                          exactly one conn_id/site_id with manifest sizes.
TC4 trace integrity      : audit every CSV produced above (row count, seq,
                          direction alternation, sizes, timestamps).

Run from the project root after building:  python tests/d4_tc1_tc4.py
Artifacts are written to captures/d4_campaign/ (ignored by git); the printed
summary is meant to be transcribed into docs/test_ledger.md.
"""
import csv
import json
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "captures" / "d4_campaign"
FIELDS = ["ts_ns", "conn_id", "site_id", "direction", "size", "seq"]
REQUEST_SIZE = 13  # "GET site_XX N"


def manifest_pages():
    pages = {}
    for row in csv.DictReader((ROOT / "site_repo" / "manifest.csv").open()):
        pages.setdefault(row["site_id"], []).append(
            (int(row["page_id"]), int(row["body_bytes"])))
    for site in pages:
        pages[site].sort()
    return pages


PAGES = manifest_pages()


class Recorder:
    def __init__(self):
        self.runs = []

    def record(self, tc, index, detail, ok, evidence=""):
        self.runs.append({"tc": tc, "run": index, "ok": ok,
                          "detail": detail, "evidence": evidence})
        print(("PASS" if ok else "FAIL") + f" {tc} #{index} {detail} {evidence}")

    def total(self, tc):
        runs = [r for r in self.runs if r["tc"] == tc]
        passed = sum(r["ok"] for r in runs)
        return f"{tc}: {passed}/{len(runs)} PASS"


def wait_ready(proc, log_path, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited early: {log_path.read_text(errors='replace')}")
        if "READY" in log_path.read_text(errors="replace"):
            return
        time.sleep(0.02)
    raise RuntimeError("server did not become ready")


def start_server(work, log_name="server.log", once=True):
    log = (work / log_name).open("w")
    argv = [str(ROOT / "trace_server.exe")]
    if once:
        argv.append("--once")
    proc = subprocess.Popen(argv, cwd=work, stdout=log, stderr=subprocess.STDOUT)
    wait_ready(proc, work / log_name)
    return proc, log


def stop_server(proc, log):
    proc.terminate()
    proc.wait(timeout=5)
    log.close()


def audit_rows(path, site, sizes, expected_conn=None):
    """Protocol checks against an explicit expected per-row size list."""
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == FIELDS, f"{path}: bad header {reader.fieldnames}"
        rows = list(reader)
    assert len(rows) == len(sizes), f"{path}: {len(rows)} rows != {len(sizes)}"
    conns = {r["conn_id"] for r in rows}
    assert len(conns) == 1, f"{path}: mixed conn_id {conns}"
    if expected_conn is not None:
        assert conns == {str(expected_conn)}, f"{path}: conn_id {conns} != {expected_conn}"
    last_ts = 0
    for i, row in enumerate(rows):
        seq = i + 1
        up = i % 2 == 0
        assert row["direction"] == ("U" if up else "D"), f"{path} row {seq}: direction"
        assert int(row["size"]) == sizes[i], f"{path} row {seq}: size {row['size']}"
        assert int(row["seq"]) == seq, f"{path} row {seq}: seq {row['seq']}"
        assert row["site_id"] == site, f"{path} row {seq}: site {row['site_id']}"
        ts = int(row["ts_ns"])
        assert ts >= last_ts, f"{path} row {seq}: ts went backwards"
        last_ts = ts
    return len(rows)


def audit_trace(path, site, expected_conn=None):
    """Full-site session: N pages must yield 2N rows with manifest sizes."""
    pages = PAGES[site]
    sizes = [REQUEST_SIZE if i % 2 == 0 else pages[i // 2][1] + 1
             for i in range(2 * len(pages))]
    return audit_rows(path, site, sizes, expected_conn)


def run_traffic_gen(work, site, seed, out_name):
    r = subprocess.run([str(ROOT / "traffic_gen.exe"), site, str(seed), out_name],
                       cwd=work, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"traffic_gen {site} seed {seed} failed: {r.stderr.strip()}"
    return work / out_name


def tc1(recorder):
    """10 single-connection browses; largest pages exceed the socket buffer."""
    plan = [("site_02", [11, 12]), ("site_03", [21, 22, 23, 24, 25]), ("site_05", [31, 32, 33])]
    work = OUT / "tc1"
    shutil.copytree(ROOT / "site_repo", work / "site_repo", dirs_exist_ok=True)
    index = 0
    for site, seeds in plan:
        for seed in seeds:
            index += 1
            proc, log = start_server(work, f"server_run{index}.log", once=True)
            try:
                client_csv = run_traffic_gen(work, site, seed, f"client_run{index}.csv")
                shutil.copy2(work / "server_trace.csv", work / f"server_run{index}.csv")
                shutil.copy2(work / "server_trace.csv.diag.log",
                             work / f"server_run{index}.csv.diag.log")
            finally:
                stop_server(proc, log)
            c = audit_trace(client_csv, site)
            s = audit_trace(work / f"server_run{index}.csv", site)
            biggest = max(b for _, b in PAGES[site])
            recorder.record("TC1", index, f"{site} seed={seed} 1 conn, {len(PAGES[site])} pages",
                            True, f"client {c} rows, server {s} rows, largest page {biggest} B")


def read_frame(sock):
    buf = b""
    while len(buf) < 4:
        chunk = sock.recv(4 - len(buf))
        assert chunk, "EOF inside frame header"
        buf += chunk
    length, = struct.unpack("!I", buf)
    body = b""
    while len(body) < length:
        chunk = sock.recv(length - len(body))
        assert chunk, "EOF inside frame body"
        body += chunk
    return body


def tc2(recorder):
    """8 raw-socket iterations: fragmented and coalesced request writes."""
    work = OUT / "tc2"
    shutil.copytree(ROOT / "site_repo", work / "site_repo", dirs_exist_ok=True)

    def frame(site, page):
        payload = f"GET {site} {page}".encode("ascii")
        return struct.pack("!I", len(payload)) + payload

    patterns = [
        ("header split 2/4/rest", lambda s, f: (s.sendall(f[:2]), time.sleep(0.05),
                                                s.sendall(f[2:6]), time.sleep(0.05),
                                                s.sendall(f[6:]))),
        ("payload split 9/rest", lambda s, f: (s.sendall(f[:9]), time.sleep(0.05),
                                               s.sendall(f[9:]))),
        ("two frames one write", None),  # handled specially
        ("coalesced + split 2nd header", None),  # handled specially
    ]
    index = 0
    for round_no in (1, 2):
        for p_no, (label, send_one) in enumerate(patterns):
            index += 1
            site = "site_01"
            first, second = (round_no + p_no) % 3, (round_no + p_no + 1) % 3
            f1, f2 = frame(site, first), frame(site, second)
            exp1 = b"\x00" + (work / "site_repo" / site / f"page_{first:03}.html").read_bytes()
            exp2 = b"\x00" + (work / "site_repo" / site / f"page_{second:03}.html").read_bytes()
            proc, log = start_server(work, f"server_run{index}.log", once=True)
            expected_rows = None
            try:
                with socket.create_connection(("127.0.0.1", 19090), timeout=5) as s:
                    if label.startswith("two frames"):
                        s.sendall(f1 + f2)
                        expected_rows = [13, len(exp1), 13, len(exp2)]
                    elif label.startswith("coalesced"):
                        s.sendall(f1 + f2[:2])
                        time.sleep(0.05)
                        s.sendall(f2[2:])
                        expected_rows = [13, len(exp1), 13, len(exp2)]
                    else:
                        send_one(s, f1)
                        expected_rows = [13, len(exp1)]
                    got1 = read_frame(s)
                    assert got1 == exp1, f"response 1 mismatch ({len(got1)} vs {len(exp1)} B)"
                    sizes = [13, len(got1)]
                    if len(expected_rows) == 4:
                        got2 = read_frame(s)
                        assert got2 == exp2, "response 2 mismatch"
                        sizes += [13, len(got2)]
                    s.shutdown(socket.SHUT_WR)
                    assert s.recv(1) == b"", "connection not closed at frame boundary"
            finally:
                stop_server(proc, log)
            shutil.copy2(work / "server_trace.csv", work / f"server_run{index}.csv")
            (work / f"expected_run{index}.json").write_text(
                json.dumps({"site": site, "sizes": expected_rows}))
            audit_rows(work / f"server_run{index}.csv", site, expected_rows, expected_conn=1)
            recorder.record("TC2", index, f"round {round_no} {label} pages {first}->{second}",
                            True, f"responses byte-exact, server trace rows {expected_rows}")


def tc3(recorder):
    """5 concurrent rounds: twice with 2 clients, three times with 4 clients."""
    work = OUT / "tc3"
    shutil.copytree(ROOT / "site_repo", work / "site_repo", dirs_exist_ok=True)
    rounds = [("site_01", "site_05"), ("site_03", "site_04"),
              ("site_01", "site_02", "site_03", "site_04"),
              ("site_02", "site_03", "site_04", "site_05"),
              ("site_01", "site_03", "site_04", "site_05")]
    proc, log = start_server(work, "server.log", once=False)
    try:
        for index, sites in enumerate(rounds, 1):
            round_start = time.time()
            procs = []
            for c_no, site in enumerate(sites, 1):
                procs.append(subprocess.Popen(
                    [str(ROOT / "traffic_gen.exe"), site, str(100 * index + c_no),
                     f"client_r{index}_c{c_no}_{site}.csv"],
                    cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            results = [(p.wait(timeout=90), p) for p in procs]
            assert all(rc == 0 for rc, _ in results), f"round {index}: a client failed"
            trace_files = sorted(p for p in work.glob("server_trace_*.csv")
                                 if p.stat().st_mtime >= round_start)
            assert len(trace_files) == len(sites), \
                f"round {index}: {len(trace_files)} server traces for {len(sites)} clients"
            for c_no, site in enumerate(sites, 1):
                audit_trace(work / f"client_r{index}_c{c_no}_{site}.csv", site)
            for path in trace_files:
                site = list(csv.DictReader(path.open(newline="")))[0]["site_id"]
                audit_trace(path, site)  # raises if rows mix sites or sizes are wrong
            recorder.record("TC3", index, f"{len(sites)} parallel clients {','.join(sites)}",
                            True, f"{len(trace_files)} isolated server traces, all sizes match manifest")
    finally:
        stop_server(proc, log)


def tc4(recorder):
    """Audit every CSV collected during TC1-TC3."""
    total_files = total_rows = 0
    for path in sorted((OUT / "tc1").glob("*.csv")) + sorted((OUT / "tc3").glob("*.csv")):
        rows = list(csv.DictReader(path.open(newline="")))
        site = rows[0]["site_id"]
        total_rows += audit_trace(path, site)
        total_files += 1
    for path in sorted((OUT / "tc2").glob("server_run*.csv")):
        index = path.stem.removeprefix("server_run")
        expected = json.loads((OUT / "tc2" / f"expected_run{index}.json").read_text())
        total_rows += audit_rows(path, expected["site"], expected["sizes"])
        total_files += 1
    recorder.record("TC4", 1, f"audit of all campaign CSVs ({total_files} files)",
                    True, f"{total_rows} trace rows checked against manifest/protocol")


def regression():
    """Existing suites re-run as supporting evidence."""
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-shared",
                    "src/trace_io.c", "-o", "trace_io.dll", "-lws2_32"],
                   cwd=ROOT, check=True, capture_output=True)
    out = {}
    for name in ("test_trace_io.py", "test_concurrent_server.py", "test_browse_csv.py"):
        r = subprocess.run([sys.executable, str(ROOT / "tests" / name)],
                           cwd=ROOT, capture_output=True, text=True, timeout=300)
        out[name] = (r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1]
                     if (r.stdout + r.stderr).strip() else "")
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    recorder = Recorder()
    started = time.monotonic()
    for step in (tc1, tc2, tc3, tc4):
        step(recorder)
    reg = regression()
    elapsed = time.monotonic() - started
    print()
    for tc in ("TC1", "TC2", "TC3", "TC4"):
        print(recorder.total(tc))
    print(f"total wall time: {elapsed:.1f}s")
    for name, (ok, last) in reg.items():
        print(f"regression {name}: {'PASS' if ok else 'FAIL'} ({last})")
    summary = {"runs": recorder.runs,
               "regression": {k: v[0] for k, v in reg.items()},
               "elapsed_s": round(elapsed, 1)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"evidence: {OUT / 'summary.json'}")
    sys.exit(0 if all(r["ok"] for r in recorder.runs) and all(v[0] for v in reg.values()) else 1)


if __name__ == "__main__":
    main()
