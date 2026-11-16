# encrypted-trace-platform

## Reliable TCP frame I/O (D1)

Implementation: `src/trace_io.h`, `src/trace_io.c`.
After connect/accept call `trace_io_init(socket)` once; this enables nonblocking I/O.
On Windows call WSAStartup before socket creation and WSACleanup at process exit.
Use `send_frame(socket, data, length, TRACE_TIMEOUT_MS)` and
`recv_frame(socket, &data, &length, TRACE_TIMEOUT_MS)` for application messages.
Received data is binary, not NUL-terminated; free(data) after use.
Only IO_OK represents a complete frame suitable for TraceLogger.
IO_EOF at a frame boundary is a normal peer disconnect. Close the socket on
all other frame failures; do not resume a partially consumed frame.
The caller owns socket closure and diagnostic logging. Do not mix direct socket
I/O or simultaneous writers with these functions on the same connection.
The 30-second default is an inactivity timeout, reset by byte progress.

Windows / MinGW validation (Python must match compiler architecture):

```powershell
gcc -std=c11 -Wall -Wextra -Werror -shared src/trace_io.c -o trace_io.dll -lws2_32
python tests/test_trace_io.py
```

Tests cover fragmented input, coalesced frames, boundary EOF, truncated frames,
invalid lengths, receive timeout, 1 MiB binary output and send backpressure timeout.
The source also includes a POSIX implementation; this has not been run on Linux.
Protocol details are in PROTOCOL.md.

## D1 fixed-content demo

Build on Windows with MinGW:

```powershell
gcc -std=c11 -Wall -Wextra -Werror src/trace_io.c src/trace_server.c -o trace_server.exe -lws2_32
gcc -std=c11 -Wall -Wextra -Werror src/trace_io.c src/test_client.c -o test_client.exe -lws2_32
```

Run in terminal 1:

```powershell
./trace_server.exe
```

Run in terminal 2:

```powershell
./test_client.exe
```

The server listens only on 127.0.0.1:19090. The client sends `GET site_01 0`,
checks status 0 and compares all 27 body bytes against the fixed test content
`Hello from site_01 page_0!\n`. Expected output begins with `PASS`.
Use `./trace_server.exe --once` to exit after one connection; otherwise stop
with Ctrl+C. Connections are served sequentially in this D1 demo.
This fixture recognizes only the exact fixed request; other requests receive
BAD_REQUEST. Full site/page routing, file-backed pages and the formal browser
are D2 work. TraceLogger is not yet connected.
