# RuPix 插件 SDK（开发者下载区）

> 这块目录**只给插件开发者用**，不进 RuPix 发行包，不编进 `rupix.exe`。
> 宿主只消费 `<插件目录>/manifest.json` + 入口 exe；SDK 不是宿主依赖，也不是准入门槛。

## 目录

```text
sdk/
├─ python/rupix_sdk/          纯标准库 Python 协议库 + 诊断 CLI
└─ templates/
   ├─ rust-command/           命令分析模板（可 cargo test / cargo build）
   ├─ rust-generator/         generator 骨架（纯 std PNG 编码，可 cargo test / cargo build）
   ├─ rust-editor/            编辑回写模板（反转 RGB + RPXIMG01 共享内存）
   ├─ rust-panel/             常驻面板作者骨架（宿主面板运行时尚未接通）
   └─ python-command/         Python 命令模板（本地 stdio 可直接跑）
```

## 三分钟自检

先 `cd sdk/python`，再运行：

```powershell
python -m rupix_sdk.selftest
```

预期 `selftest: 25/25 ok`（含帧、manifest、动作描述符、PNG 输出、共享内存头等负向用例）。
`selftest.py` / `cli.py` 也支持直接脚本执行（`python rupix_sdk/selftest.py`、
`python rupix_sdk/cli.py selftest`）。以下命令同样在 `cd sdk/python` 后执行：

- `python -m rupix_sdk.cli validate-manifest <manifest.json>`：校验任意清单文件（含
  `cd sdk/python && python -m rupix_sdk.cli validate-manifest ../../protocol/action-descriptor.example.json`），不要求随包文件；
- `python -m rupix_sdk.cli diagnose <插件目录>`：manifest / actions / 入口 / 随包文件诊断；
- `python -m rupix_sdk.cli probe-stdio <脚本> [--request request.json]`：不启动宿主，
  用标准输入/输出跑一条真实长度前缀帧。

## 与宿主能力对齐

| 层级 | 当前可用 | SDK 做法 |
|---|---|---|
| 线格式 | 协议 v1/v2，`u32 LE` 长度帧，16 MiB 上限 | `protocol.py` / Rust `protocol.rs` |
| 请求 | `action=run|settings`、可选路径/像素/选区/设置/args | `validate_request` 只校验形状，业务自行判断 |
| 响应 | `ok/text/error/settings`；v2 `outputs` 的 text/table/png | `success` / `failure` / `*_block` |
| 共享内存 | `RPXIMG01` 32 字节头 + RGBA8，宿主只读映射交插件 | Python `shm.py`、Rust `shm.rs` |
| 动作声明 | 可选 `actions`，宿主已能解析；`once` 才执行 | `action.py` 与宿主 `core/action.rs` 同约束 |
| 预留 | `session`、`region/json/blob`、资源 id/租约、显式保存 | 只校验声明，不宣称宿主已执行 |

同一契约的真源仍是 [`../protocol/protocol-v1.md`](../protocol/protocol-v1.md)、
[`../protocol/protocol-v2.md`](../protocol/protocol-v2.md) 与
[`../protocol/manifest.schema.json`](../protocol/manifest.schema.json)；SDK 只做可独立测试的副本，
不新增协议字段。

长期说明见 [`../docs/sdk-and-templates.md`](../docs/sdk-and-templates.md)，
本地开发见 [`../docs/local-development.md`](../docs/local-development.md)。
