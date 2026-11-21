# 正式 trace 数据集（成员 B）

带站点标签的合成流量元数据数据集，由 `scripts/collect_dataset.py` 采集，
`analyze.py` 离线出图与汇总。字段口径见计划书表 3 与 `PROTOCOL.md` §5。

## 目录结构

```
dataset/
├── manifest.json            # 采集元信息：连接数、行数、逐站点统计、耗时
├── site_01/                 # 每站点一个目录
│   ├── conn_01.csv          # 客户端单连接 trace（分析使用单端）
│   ├── ...
│   ├── conn_20.csv
│   ├── server_trace_1.csv   # 服务器端归档副本（备查，分析时排除）
│   └── server_trace_*.csv.diag.log
├── site_02/ ... site_05/
```

## 字段定义（CSV 表头）

| 字段 | 类型 | 含义与口径 |
| --- | --- | --- |
| ts_ns | int64 | 相对本端连接建立时刻的纳秒单调时间戳 |
| conn_id | int | 连接编号，本端本次运行内唯一 |
| site_id | string | 站点标签，site_01–site_05 |
| direction | char | U = 客户端到服务器；D = 服务器到客户端（客户端视角） |
| size | int | 分帧后应用层载荷字节数（不含 4 字节长度前缀；响应含 1 字节状态码） |
| seq | int | 连接内完整帧事件序号，从 1 开始，请求/响应共用递增序列 |

## 规模

5 站点 × 20 连接 = 100 连接、920 行；每连接行数 = 2 × 该站点页数。
请求 size 恒为 13；成功响应 size = manifest 正文字节 + 1。

## 复现与分析

```powershell
python scripts/collect_dataset.py 20   # 新数据写入 captures/collection-<timestamp>/
python analyze.py dataset             # 出图 + feature_summary.csv / connection_summary.csv
```

分析只取客户端单端数据；服务器端归档副本（`server_trace_*`）不参与统计，避免重复计数。

## 边界说明

- 数据为受控合成流量，不对应真实网站，不含 HTTP/TLS 实现；
- `size` 是应用层分帧后的载荷字节，不解释为真实 TLS 记录或网络层报文大小；
- 客户端与服务器 `ts_ns` 是两条独立时间轴，不做跨端相减。
