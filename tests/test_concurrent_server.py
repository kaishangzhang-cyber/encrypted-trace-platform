"""Prove concurrent progress and verify each connection's independent trace."""
import csv
import sys
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def request(stream, site, page, work):
    payload = f"GET {site} {page}".encode("ascii")
    stream.write(struct.pack("!I", len(payload)) + payload)
    stream.flush()
    length, = struct.unpack("!I", stream.read(4))
    expected = b"\0" + (work / "site_repo" / site / f"page_{page:03}.html").read_bytes()
    assert length == len(expected)
    assert stream.read(length) == expected
    return [len(payload), length]

def main():
    executable = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "trace_server.exe")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        shutil.copytree(ROOT / "site_repo", work / "site_repo")
        with (work / "server.log").open("w") as log:
            server = subprocess.Popen([executable], cwd=work, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 5
                while "READY" not in (work / "server.log").read_text():
                    assert server.poll() is None and time.monotonic() < deadline
                    time.sleep(0.02)
                address = ("127.0.0.1", 19090)
                with socket.create_connection(address, timeout=3) as a, a.makefile("rwb") as ar:
                    sizes_a = request(ar, "site_01", 0, work)
                    # B must receive a response while A remains open and idle.
                    with socket.create_connection(address, timeout=3) as b, b.makefile("rwb") as br:
                        sizes_b = request(br, "site_05", 2, work)
                        sizes_a += request(ar, "site_01", 1, work)
                        sizes_b += request(br, "site_05", 0, work)
                        b.shutdown(socket.SHUT_WR)
                        assert br.read(1) == b""
                    a.shutdown(socket.SHUT_WR)
                    assert ar.read(1) == b""
                for index, site, sizes in [(1, "site_01", sizes_a), (2, "site_05", sizes_b)]:
                    with (work / f"server_trace_{index}.csv").open(newline="") as f:
                        rows = list(csv.DictReader(f))
                    assert [(r["conn_id"],r["site_id"],r["direction"],int(r["size"]),int(r["seq"]))
                            for r in rows] == [(str(index), site, d, size, seq)
                            for seq, (d, size) in enumerate(zip("UDUD",sizes),1)]
                print("PASS: overlapping connections; four exact page responses and two independent traces")
            finally:
                server.terminate()
                server.wait(timeout=5)

if __name__ == "__main__":
    main()
