"""Windows integration tests: build trace_io.dll first; uses real loopback TCP."""
import ctypes as C
import socket
import struct
import threading
from pathlib import Path
lib = C.CDLL(str(Path(__file__).resolve().parents[1] / 'trace_io.dll'))
S = C.c_size_t
lib.trace_io_init.argtypes = [S]
lib.recv_frame.argtypes = [S, C.POINTER(C.c_void_p), C.POINTER(C.c_uint32), C.c_uint32]
lib.send_frame.argtypes = [S, C.c_void_p, C.c_uint32, C.c_uint32]
# Use the same C runtime as the MinGW build to release received buffers.
crt = C.CDLL('msvcrt.dll'); crt.free.argtypes = [C.c_void_p]
def pair():
    listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen()
    a = socket.create_connection(listener.getsockname()); b, _ = listener.accept(); listener.close()
    assert lib.trace_io_init(b.fileno()) == 0
    return a, b
def receive(b, expected, payload=None, timeout=500):
    p, n = C.c_void_p(), C.c_uint32()
    status = lib.recv_frame(b.fileno(), C.byref(p), C.byref(n), timeout)
    assert status == expected, (status, expected)
    if status == 0:
        try: assert C.string_at(p, n.value) == payload
        finally: crt.free(p)
    else: assert p.value is None and n.value == 0

a,b=pair()
try:
    def fragmented():
        for byte in struct.pack('!I', 13)+b'GET site_01 0': a.sendall(bytes([byte]))
    t=threading.Thread(target=fragmented); t.start(); receive(b,0,b'GET site_01 0'); t.join()
    a.sendall(struct.pack('!I',1)+b'a'+struct.pack('!I',2)+b'bc')
    receive(b,0,b'a'); receive(b,0,b'bc')
    receive(b,3,timeout=30)
    a.close(); receive(b,1)
finally: a.close(); b.close()
for wire, status in [(b'\x00\x00',2),(struct.pack('!I',3)+b'a',2),(struct.pack('!I',3),2),(struct.pack('!I',0),4),(struct.pack('!I',1048577),4)]:
    a,b=pair()
    try: a.sendall(wire); a.shutdown(socket.SHUT_WR); receive(b,status)
    finally: a.close(); b.close()
a,b=pair()
try:
    b.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,1024)
    payload=bytes(range(256))*4096
    result=[]
    def drain():
        wire=bytearray()
        while len(wire)<len(payload)+4:
            part=a.recv(997)
            if not part: break
            wire.extend(part)
        result.append(bytes(wire))
    t=threading.Thread(target=drain); t.start()
    assert lib.send_frame(b.fileno(),payload,len(payload),2000)==0
    t.join(5); assert not t.is_alive()
    assert result==[struct.pack('!I',len(payload))+payload]
    assert lib.send_frame(b.fileno(),payload,0,500)==4
    # No reader: bounded send must eventually time out under backpressure.
    for _ in range(32):
        status = lib.send_frame(b.fileno(),payload,len(payload),30)
        if status == 3: break
        assert status == 0
    else: raise AssertionError('send buffer did not reach backpressure')
finally: a.close(); b.close()
print('PASS: fragmented reads, coalesced frames, EOF, truncation, invalid lengths, receive timeout, 1 MiB binary send, send backpressure timeout')

