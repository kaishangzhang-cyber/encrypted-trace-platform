# Demo 视频脚本（约 1 分钟）与录屏素材清单

对应计划书 6.1 节。原则：**录视频不现场跑代码**，现场仅答疑、不重复运行；视频按固定脚本录制，素材取自已归档的数据集与图表。

## 一、分镜脚本（总时长约 60 秒）

| 序号 | 时长 | 画面操作 | 屏幕字幕 / 旁白 | 素材来源 |
| --- | --- | --- | --- | --- |
| 1 | 0–5 s | 启动 `trace_server.exe`，终端列出 5 个站点清单（SITE 行） | 字幕：5 个差异化模拟站点已加载 | 终端启动日志（site_repo/manifest.csv） |
| 2 | 5–20 s | 客户端先后浏览两个差异最大的站点：site_04（短内容信息流，小页面、短间隔）与 site_03（图片画廊，大页面） | 旁白：发生器按站点配置发起多页浏览，页间随机间隔 | `traffic_gen.exe` 浏览输出（PAGE / WAIT 行） |
| 3 | 20–35 s | 打开两份 trace CSV，滚动展示方向、大小、时间戳原始行 | 字幕：逐包记录 dir / size / ts，字段口径与协议一致 | `dataset/<site>/conn_*.csv` 原始行 |
| 4 | 35–50 s | 运行 `analyze.py dataset`，展示方向序列对比图与包大小分布图 | 旁白：离线统计输出方向序列、包大小、IAT 与每连接对比共 4 张图 | `charts/01..04 *.png` |
| 5 | 50–60 s | 结尾字幕卡 | 字幕：已完成 F1–F6 核心链路；100 连接 / 920 行 trace 数据集已归档 | `dataset/manifest.json` 统计 |

## 二、录制前检查清单

- [ ] 已执行 `run_all.ps1`（或 `build.ps1` + `collect_dataset.py 20` + `analyze.py dataset`），二进制与数据集为最新。
- [ ] 端口 19090 未被占用；`site_repo/manifest.csv` 校验通过（`python scripts/generate_sites.py --check`）。
- [ ] 录屏分辨率 1920×1080，浏览器/终端字号调大，CSV 与图表文字清晰可读。
- [ ] 图表 4 张均已生成：`01_direction_sequence.png`、`02_size_distribution.png`、`03_iat_distribution.png`、`04_per_connection.png`。
- [ ] 结尾字幕口径：F1–F6 完成；F8 防御开关本轮未实施；数据集为合成流量。

## 三、可复现命令（录制时对照）

```powershell
# 1. 编译
powershell -ExecutionPolicy Bypass -File build.ps1

# 2. 启动服务器（终端 1）
./trace_server.exe

# 3. 客户端浏览两个差异站点（终端 2，换种子即可复现）
./traffic_gen.exe site_04 42 demo_site04.csv
./traffic_gen.exe site_03 42 demo_site03.csv

# 4. 离线分析出图
python analyze.py dataset
```

## 四、讲解衔接（两人切换句式）

- A → B：“链路两端的记录器把逐包元数据落盘，下面由 B 展示数据集与特征分析结果。”
- B → A：“数据集反映了站点间的包大小与时序差异，并发与分帧的实现细节由 A 补充。”

## 五、术语自测（上台前全员过关）

粘包 / 半包、长度前缀分帧、Nagle 算法与 TCP_NODELAY、单调时钟、互斥锁与临界区、多线程与 select 多路复用的取舍、包间隔（IAT）、burst、网站指纹识别的 closed-world 设定。
