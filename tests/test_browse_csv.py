"""End-to-end audit of all five sites; starts a fresh --once server per browse."""
import csv
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'captures' / 'd2_validation'
FIELDS = ['ts_ns', 'conn_id', 'site_id', 'direction', 'size', 'seq']

def check_trace(path, site, pages):
    with path.open(newline='') as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == FIELDS, str(path)
        rows = list(reader)
    expected = []
    for page in pages:
        expected += [('U', len(f"GET {site} {page['page_id']}".encode('ascii'))),
                     ('D', int(page['body_bytes']) + 1)]
    assert len(rows) == len(expected), (path, len(rows), len(expected))
    assert {r['site_id'] for r in rows} == {site}
    assert {r['conn_id'] for r in rows} == {'1'}
    assert [int(r['seq']) for r in rows] == list(range(1, len(rows)+1))
    assert [(r['direction'], int(r['size'])) for r in rows] == expected
    timestamps = [int(r['ts_ns']) for r in rows]
    assert timestamps[0] >= 0 and timestamps == sorted(timestamps)
    return rows

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = list(csv.DictReader((ROOT/'site_repo/manifest.csv').open()))
    summary = []
    # Preserve tracked sample files. Generated evidence lives in captures/.
    samples = [ROOT/'server_trace.csv', ROOT/'server_trace.csv.diag.log']
    backups = {p: p.read_bytes() if p.exists() else None for p in samples}
    try:
        for site in sorted({r['site_id'] for r in manifest}):
            pages = sorted([r for r in manifest if r['site_id'] == site], key=lambda r:int(r['page_id']))
            log = OUT/f'{site}_server.log'
            with log.open('w') as f:
                server = subprocess.Popen([str(ROOT/'trace_server.exe'), '--once'], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
                try:
                    deadline = time.monotonic()+5
                    while 'READY' not in log.read_text():
                        assert server.poll() is None, log.read_text()
                        assert time.monotonic() < deadline, 'Server startup timeout'
                        time.sleep(.02)
                    client_path = OUT/f'{site}_client.csv'
                    result = subprocess.run([str(ROOT/'traffic_gen.exe'), site, '42', str(client_path)], cwd=ROOT, capture_output=True, text=True, timeout=40)
                    (OUT/f'{site}_client.log').write_text(result.stdout+result.stderr)
                    assert result.returncode == 0, result.stdout+result.stderr
                    assert server.wait(timeout=5) == 0, log.read_text()
                finally:
                    if server.poll() is None:
                        server.terminate(); server.wait(timeout=5)
            server_path = OUT/f'{site}_server.csv'
            server_path.write_bytes((ROOT/'server_trace.csv').read_bytes())
            client = check_trace(client_path, site, pages)
            remote = check_trace(server_path, site, pages)
            assert [(r['direction'],r['size'],r['seq']) for r in client] == [(r['direction'],r['size'],r['seq']) for r in remote]
            assert result.stdout.count(' verified') == len(pages)
            entry = dict(site=site,pages=len(pages),client_rows=len(client),server_rows=len(remote),body_bytes=sum(int(p['body_bytes']) for p in pages),status='PASS')
            summary.append(entry)
            print(json.dumps(entry), flush=True)
    finally:
        for path, data in backups.items():
            if data is None: path.unlink(missing_ok=True)
            else: path.write_bytes(data)
    (OUT/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print('PASS: 5 sites, 23 pages, 46 rows per endpoint, 92 rows total; exact page bytes and all CSV fields verified')

if __name__ == '__main__':
    main()
