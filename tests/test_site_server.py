import csv,socket,struct,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=subprocess.Popen([str(root/'trace_server.exe')],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
def exact(s,n):
    b=b''
    while len(b)<n:
        part=s.recv(n-len(b)); assert part; b+=part
    return b
def request(s,q):
    s.sendall(struct.pack('!I',len(q))+q)
    return exact(s,struct.unpack('!I',exact(s,4))[0])
try:
    while 'READY' not in p.stdout.readline():
        assert p.poll() is None
    rows=list(csv.DictReader(open(root/'site_repo/manifest.csv')))
    for site in sorted({r['site_id'] for r in rows}):
        with socket.create_connection(('127.0.0.1',19090),timeout=3) as s:
            for row in [r for r in rows if r['site_id']==site]:
                out=request(s,f"GET {site} {row['page_id']}".encode())
                assert out==b'\0'+(root/'site_repo'/row['file']).read_bytes()
    with socket.create_connection(('127.0.0.1',19090),timeout=3) as s:
        for q,code in [(b'GET site_01 00',1),(b'GET site_99 0',2),(b'GET site_01 65535',3),(b'GET site_02 0',4),(b'GET site_01 0',0)]:
            assert request(s,q)[0]==code
    print('PASS: all 23 files match exactly; malformed request, unknown site/page, site binding and recovery verified')
finally:
    p.terminate();p.communicate(timeout=5)
