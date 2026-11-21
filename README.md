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
gcc -std=c11 -Wall -Wextra -Werror src/trace_io.c src/trace_logger.c src/trace_server.c -o trace_server.exe -lws2_32
gcc -std=c11 -Wall -Wextra -Werror src/trace_io.c src/trace_logger.c src/test_client.c -o test_client.exe -lws2_32
```

Run in terminal 1:

```powershell
./trace_server.exe
```

Run in terminal 2:

```powershell
./test_client.exe
```

The server listens on 127.0.0.1:19090 and serves manifest-backed page files.
The minimal client requests site_01 page 0 and verifies its 2048-byte body.
Use --once to exit after one connection. Normal mode handles each connection in its own worker thread.
TraceLogger records each complete frame; a single request/response produces
two rows per endpoint. Demo CSVs are overwritten on each run/connection.

## D2 site repository

Five deterministic synthetic sites (23 HTML pages) are in `site_repo/`.
`site_repo/manifest.csv` lists page paths, exact body sizes and browsing delay ranges.
See `site_repo/README.md` for field definitions and integration rules.
Validate with `python scripts/generate_sites.py --check`.
The server now loads the manifest and serves all 23 page files.

## D2 multi-page traffic generator

Build with `./build.ps1`, start `./trace_server.exe`, then run:

```powershell
./traffic_gen.exe site_04 42 traffic_trace.csv
```

Arguments: site ID, optional unsigned 32-bit seed (default 1), optional CSV output
(default traffic_trace.csv; overwritten each run). Run from the project root.
One connection browses every page of the selected site in ascending page-ID order.
Each received page is compared byte-for-byte with the local fixture. Between pages,
the client waits a seeded pseudorandom number of milliseconds within the manifest
range. PAGE and WAIT output provides the replay plan. A specified 32-bit LCG makes
the requested waits reproducible, including seed 0. Actual timestamps and network
arrival intervals vary with OS scheduling and are not byte-identical across runs.
There is no extra wait before the first request or after the last response.
Only complete successful I/O is logged; N pages produce 2N client trace rows.
Normal mode writes server_trace_<conn_id>.csv per connection. IDs restart with
each server run, which may overwrite same-numbered logs. Use distinct client
output filenames for simultaneous generators. The --once mode still writes
server_trace.csv for the existing audit script.
Test with `python tests/test_traffic_gen.py` (starts its own server on port 19090).

## D2 full browsing / CSV audit

Run `python tests/test_browse_csv.py` after building. It starts a fresh --once
server for each site, browses all pages with seed 42 and saves per-site client
and server CSVs plus logs under captures/d2_validation/. Existing root server
sample files are restored afterwards. Port 19090 must be available.

Verified: 5 sites, 23 pages; 46 rows per endpoint, 92 total. Every response is
compared byte-for-byte with its page file. Both CSVs are checked against the
manifest for site label, direction, payload size (response = body + 1), unique
connection ID within each fresh server run, consecutive sequence and nonnegative,
nondecreasing timestamps. Timestamps are local to each endpoint and are not
required to match. summary.json records the result for each site.
This is a D2 integration check, not the D4 repeated-operation testing campaign.

Run `python tests/test_concurrent_server.py` after building to verify that a
second client can retrieve pages while the first remains connected and that
both server traces contain only their respective connection data.

## D4 formal dataset & feature analysis (member B)

Install analysis dependencies with `python -m pip install -r requirements.txt`.
The archived dataset lives in `dataset/`. `run_all.ps1` writes a separate
dataset, charts and tables under `captures/run-<timestamp>/` so it preserves
the archived data and published analysis.

Collect the labeled trace dataset (5 sites × 20 browsing connections) and run
the feature statistics / comparison charts:

```powershell
# one-shot: build -> collect dataset -> analyze (charts + summary tables)
powershell -ExecutionPolicy Bypass -File run_all.ps1

# or step by step
python analyze.py dataset            # analyze the archived formal dataset
```

`analyze.py` accepts a single CSV or a dataset directory. Per PROTOCOL.md §5 it
analyzes one recording side only; server-side archived copies (`server_trace_*`)
are excluded to avoid double counting. Outputs:

- `charts/01_direction_sequence.png` — direction / size sequence over frames
- `charts/02_size_distribution.png` — payload-size histogram by direction
- `charts/03_iat_distribution.png` — inter-arrival time distribution
- `charts/04_per_connection.png` — average uplink/downlink bytes per connection by site
- `feature_summary.csv` — per-site aggregate; `connection_summary.csv` — per-connection aggregate

## D4 test campaign (member B: TC5–TC7)

```powershell
python tests/d4_tc5_tc7.py
```

TC5 timing sanity (first frame U, alternating, monotonic timestamps, no IAT
spike), TC6 abnormal input (unknown site, missing page, mid-connection drop,
oversize frame; server stays up and drops are logged to `.diag.log`), TC7 clean
directory reproduction. Evidence is written to `captures/d4_b_campaign/summary.json`;
the written-up ledger is `docs/test_ledger_b.md`; the contributed run summary is
`docs/d4_b_summary.json`. Member A's TC1–TC4 ledger is
`docs/test_ledger.md`.
## 实验结果查看器

双击打开 `viewer/index.html`，可离线比较两个站点的平均响应载荷和帧间隔，并展开任一连接的客户端原始记录。当前页面内嵌了已归档的正式样本，无需安装依赖或启动服务器。重新采集后，在项目根目录运行 `python scripts/build_results_viewer.py` 更新页面；脚本优先读取 `dataset/site_*/conn_*.csv`，也兼容当前仓库根目录的样本布局。
