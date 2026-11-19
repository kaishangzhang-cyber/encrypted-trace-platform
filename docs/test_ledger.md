# 测试台账 — 成员 A（D4：2026-11-19）

依据计划书表 9 执行 TC1–TC4。执行环境：Windows 10.0.26200（64 位）、MinGW-w64 gcc 8.1.0、
Python 3.13.14；被测二进制由提交 `976c320`（并发版 trace_server）源码重新编译
（`build.ps1`，含 `-Wall -Wextra -Werror`，零警告）。

一键执行脚本：`tests/d4_tc1_tc4.py`（产物与逐次证据在 `captures/d4_campaign/`，
`summary.json` 记录每次执行的明细）。

## 结果总览

| 用例 | 内容 | 执行次数 | 通过 | 关键证据 |
| --- | --- | --- | --- | --- |
| TC1 | 分帧正确性（单连接、页面大于接收缓冲区） | 10 | 10 | 最大页面 524288 B（512 KiB ≫ 64 KiB 套接字缓冲），逐字节还原一致 |
| TC2 | 粘包与半包（人为分片/合并发送） | 8 | 8 | 4 种分帧模式 × 2 轮，响应逐字节一致，服务器 trace 帧序与发送完全对应 |
| TC3 | 并发串扰（2/4 客户端同时下载不同站点） | 5 轮 / 16 个并发会话 | 5 | 每轮服务器 trace 文件数 = 客户端数，单文件内 conn_id/site_id 唯一，尺寸与 manifest 一致 |
| TC4 | trace 完整性（帧数与 CSV 行数核对） | 61 个 CSV | 1 次审计全过 | 490 行逐一核对：行数=2×帧数、seq 连续、U/D 交替、size 与协议口径一致、时间戳非递减 |

回归套件（随本轮复跑）：`test_trace_io.py`、`test_concurrent_server.py`、
`test_browse_csv.py` 全部 PASS。

成员 A 当日核心执行合计：10 + 8 + 16 + 1 次审计 = 35 次 ≥ 计划要求的 30 次。
（另有开发自测阶段 TC1 先行 10 次探索运行，同样全部通过，未计入上表。）

## TC1 分帧正确性（10 次）

操作：`--once` 服务器 + `traffic_gen` 单连接整站浏览，站点覆盖
site_02（最大 24576 B）、site_03（最大 262144 B）、site_05（最大 524288 B），
每种站点多次换种子执行；C 端对每页做逐字节比对。

| # | 站点 | 种子 | 页数 | 客户端/服务器行数 | 最大页面 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | site_02 | 11 | 5 | 10/10 | 24576 B | PASS |
| 2 | site_02 | 12 | 5 | 10/10 | 24576 B | PASS |
| 3 | site_03 | 21 | 4 | 8/8 | 262144 B | PASS |
| 4 | site_03 | 22 | 4 | 8/8 | 262144 B | PASS |
| 5 | site_03 | 23 | 4 | 8/8 | 262144 B | PASS |
| 6 | site_03 | 24 | 4 | 8/8 | 262144 B | PASS |
| 7 | site_03 | 25 | 4 | 8/8 | 262144 B | PASS |
| 8 | site_05 | 31 | 3 | 6/6 | 524288 B | PASS |
| 9 | site_05 | 32 | 3 | 6/6 | 524288 B | PASS |
| 10 | site_05 | 33 | 3 | 6/6 | 524288 B | PASS |

通过判据：页面还原完整（C 端逐字节一致）+ 客户端/服务器两侧 CSV 行数、
size（响应 = 正文 + 1 状态码）、seq、方向全部与 manifest/协议一致。

## TC2 粘包与半包（8 次）

操作：原生 socket 客户端对 `--once` 服务器构造 4 种发送模式，每轮换页序：
1. 请求帧头部拆成 2/4/余段发送（半包：前缀跨写）；
2. 前缀+载荷一次发出、载荷拆 9 字节+余段（半包：载荷中途停顿）;
3. 两个完整请求帧合并到一次 `send`（粘包：一写多帧）；
4. 第一帧完整 + 第二帧仅先发 2 字节前缀（粘包+半包叠加）。

| # | 轮次 | 模式 | 页序 | 服务器 trace 帧尺寸序列 | 结果 |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | 头部拆分 | 1→2 | [13, 3073] | PASS |
| 2 | 1 | 载荷拆分 | 2→0 | [13, 4097] | PASS |
| 3 | 1 | 一写两帧 | 0→1 | [13, 2049, 13, 3073] | PASS |
| 4 | 1 | 粘包+半包叠加 | 1→2 | [13, 3073, 13, 4097] | PASS |
| 5 | 2 | 头部拆分 | 2→0 | [13, 4097] | PASS |
| 6 | 2 | 载荷拆分 | 0→1 | [13, 2049] | PASS |
| 7 | 2 | 一写两帧 | 1→2 | [13, 3073, 13, 4097] | PASS |
| 8 | 2 | 粘包+半包叠加 | 2→0 | [13, 4097, 13, 2049] | PASS |

通过判据：每个响应逐字节等于 `0x00 + 页面文件`；帧边界正确、无错位解析；
服务器 trace 每请求恰好一行 U(13) + 一行 D(body+1)，残帧不产生额外行；
发送完毕 shutdown 后在帧边界收到 EOF。

## TC3 并发串扰（5 轮，16 个并发会话）

操作：单服务器常驻（多线程并发版），同时启动 2 或 4 个 `traffic_gen`
浏览不同站点，客户端 CSV 各自独立命名。

| # | 并发数 | 站点组合 | 服务器 trace 文件 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 2 | site_01, site_05 | 2 个，各自单 conn/site | PASS |
| 2 | 2 | site_03, site_04 | 2 个，各自单 conn/site | PASS |
| 3 | 4 | site_01, site_02, site_03, site_04 | 4 个，各自单 conn/site | PASS |
| 4 | 4 | site_02, site_03, site_04, site_05 | 4 个，各自单 conn/site | PASS |
| 5 | 4 | site_01, site_03, site_04, site_05 | 4 个，各自单 conn/site | PASS |

通过判据：trace 按 conn_id/site_id 无交叉污染（每个 per-connection 文件内
site_id 唯一、行数与该站点页数匹配、响应尺寸序列与 manifest 逐页一致）。

## TC4 trace 完整性（61 个 CSV，490 行）

对 TC1–TC3 产生的全部 CSV 做统一审计：
- 行数 = 2 ×（请求帧数 + 响应帧数）（整站会话即 2×页数）；
- `seq` 从 1 起连续，请求/响应共用递增序列（第 k 次请求 = 2k-1）；
- `direction` U/D 严格交替且首行为 U；
- `size`：请求恒 13，成功响应 = manifest 正文 + 1；
- `ts_ns` 本端单调非递减（两端时间轴独立，不做跨端比较）；
- 单文件内 `conn_id` 唯一（--once 模式恒为 1）。

结果：61 个文件、490 行，全部一致，无一行异常。

## Bug 与解决过程（经验素材）

本轮产品代码（trace_io / trace_logger / trace_server / traffic_gen）未发现功能缺陷；
以下两条为测试脚本自身缺陷，定位与修复过程记录如下。

1. **审计口径错配（脚本缺陷，首轮 TC2 即暴露）**
   - 现象：TC2 第 1 次执行即断言失败 `2 rows != 6`。
   - 定位：TC2 连接只发 1–2 个请求，而审计函数按"整站全部页面 = 2×页数行"校验，
     行数公式套用了错误的前提。
   - 修复：拆分两级审计——`audit_rows`（按显式帧尺寸序列校验，用于 TC2 部分会话）
     与 `audit_trace`（按 manifest 整站校验，用于 TC1/TC3）。
   - 教训：**"行数 = 2×帧数"公式的作用域是单个连接会话，不是站点**；写校验前先固定
     被测会话的预期帧清单。

2. **`subprocess.Popen` 误用 `capture_output`（脚本缺陷）**
   - 现象：TC3 启动并发客户端时 `TypeError: Popen.__init__() got an unexpected
     keyword argument 'capture_output'`。
   - 定位：`capture_output` 是 `subprocess.run` 的参数；`Popen` 需显式给
     `stdout/stderr`。
   - 修复：改为 `stdout=DEVNULL, stderr=DEVNULL`。
   - 教训：`run`（一次性、返回 CompletedProcess）与 `Popen`（并发进程句柄）的 API
     边界要记清，并发场景只能用 `Popen`。

3. **运维性观察（非缺陷，供 Pre 答疑备用）**
   - 服务器 `conn_id` 每次进程重启从 1 重新编号，且 `server_trace_<conn_id>.csv`
     可能被后续运行覆盖（README 已声明）→ TC3 多轮测试用文件 mtime 区分轮次产物；
     正式采数时建议每轮使用独立工作目录。
   - 常驻服务器跨轮次 conn_id 连续递增（1..N），与 `--once` 模式恒为 1 的行为不同，
     与协议"两端各自编号、无握手同步"的设计一致。
   - 客户端与服务器 `ts_ns` 是两条独立时间轴（协议 §5），审计只做本端非递减检查；
     严格 IAT 分析（TC5，成员 B 侧）也应以单端数据为准。

## 复现方式

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1   # 重新编译
python tests/d4_tc1_tc4.py                           # 一键执行 TC1–TC4 + 回归
python tests/test_trace_io.py                        # 单独回归（需先编 trace_io.dll）
python tests/test_concurrent_server.py
python tests/test_browse_csv.py
```
