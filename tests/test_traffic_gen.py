import csv,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=subprocess.Popen([str(root/'trace_server.exe')],cwd=root,stdout=subprocess.PIPE,text=True)
try:
    while 'READY' not in p.stdout.readline(): assert p.poll() is None
    def run(seed):
        r=subprocess.run([str(root/'traffic_gen.exe'),'site_04',str(seed),'captures/gen_test.csv'],cwd=root,capture_output=True,text=True,check=True)
        rows=list(csv.DictReader(open(root/'captures/gen_test.csv')))
        assert len(rows)==16
        assert [r['direction'] for r in rows]==['U','D']*8
        assert [int(r['seq']) for r in rows]==list(range(1,17))
        assert all(r['site_id']=='site_04' for r in rows)
        return [s for s in r.stdout.splitlines() if s.startswith('WAIT')]
    a=run(42); b=run(42); c=run(43)
    assert len(a)==7 and a==b and a!=c
    assert all(50<=int(s.split()[1])<=180 for s in a+c)
    print('PASS: 8 pages verified; 16 trace rows; same seed reproduces 7 waits; different seed changes waits within bounds')
finally:
    p.terminate();p.communicate(timeout=5)
