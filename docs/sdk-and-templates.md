# SDK 与参考模板

> E-01 / E-04 的长期说明。**SDK 是仓外开发者材料，不进 RuPix 发行包，不进宿主依赖图。**
> 代码在 [`../sdk/README.md`](../sdk/README.md)；协议正本仍是
> [`../protocol/protocol-v1.md`](../protocol/protocol-v1.md) 与
> [`../protocol/protocol-v2.md`](../protocol/protocol-v2.md)。

## 一、为什么是“薄 SDK”

RuPix 宿主不嵌入 Python / JS / 任何解释器。插件是独立进程，任何语言只要能开命名管道、
读写 `u32 LE` 长度帧和 JSON，就能接入。因此 SDK 只做三件容易做错的事：

1. 帧长度、16 MiB 上限、UTF-8 JSON、一次请求一次响应；
2. manifest / `actions` 的加法式校验与同源工具入参投影；
3. `RPXIMG01` 共享内存头和 RGBA8 stride padding 的只读解析。

它不提供签名、白名单、审批、付费或市场准入；也不替宿主发明新协议字段。
插件作者可以直接不用 SDK，照 `protocol/` 下的契约文档自己实现。

## 二、已落地的材料

| 目录 | 内容 | 实测状态 |
|---|---|---|
| `sdk/python/rupix_sdk/` | 纯标准库协议库、动作/manifest 校验、Windows 管道 + 本地 stdio、`ctypes` 共享内存读取、CLI | `cd sdk/python` 后 `python -m rupix_sdk.selftest` 25/25 |
| `sdk/templates/rust-command/` | 命令分析：共享内存 → RGBA 均值/尺寸/覆盖 → text/table | `cargo test` 5/5（修复后） |
| `sdk/templates/rust-generator/` | generator 骨架：纯 std PNG 编码 + `outputs.image` | `cargo test` 8/8（修复后） |
| `sdk/templates/rust-editor/` | 编辑回写：反转 RGB + 新建 RPXIMG01 共享内存 | `cargo test` 5/5；真宿主 GUI 冒烟未跑 |
| `sdk/templates/rust-panel/` | 常驻面板作者骨架：声明订阅 + text/table 视图模型 | `cargo test` 4/4；宿主面板运行时尚未接通 |
| `sdk/templates/python-command/` | 同契约的 Python 命令骨架 | 本地 stdio 可直接跑；正式宿主入口仍需自行打包 `.exe` |

真实校验数字以当时命令输出为准；本表记的是本轮实现证据，不是发布承诺。

## 三、十分钟第一枚结果

1. 复制 `sdk/templates/rust-command/` 到自己的插件目录，改 `manifest.json` 的 `id`、
   `name`、`entry`，目录名与 `id` 保持一致。
2. `cargo test` 与 `cargo build --release`，目标目录落工作区 `.temp/`，不落源码仓。
3. 产物改名成 `entry`，与 `manifest.json` / `README.md` / `HISTORY.md` / `LICENSE`
   一起放进 `<宿主>/plugins/<id>/`。
4. 启动宿主，在插件菜单里跑一次；无 `image` 时应得到明确错误，不是空报告。

不装 SDK 也能做同样的事：SDK 是便利层，不是运行时。

## 四、`actions` 的边界

`manifest.actions` 是现有 `schema 1/2` 上的可选加法字段。宿主当前能解析并投影工具入参，
但**只执行 `once`**：参数类型只有 `bool/int/choice/text`；当前命令行通道只提供
`image.rgba8` 输入；可执行的输出只有 `text/table/image`。`session` 以及
`selection.region/text.utf8/table.rows` 输入、`region/json/blob` 输出可解析或声明，
不代表宿主已经接通。完整矩阵见 [`../protocol/action-descriptor.example.json`](../protocol/action-descriptor.example.json)
和 [`本地开发诊断`](../protocol/local-development-guide.md)。

旧插件没有 `actions` 时仍是 legacy 动作，`run_key` 不变；不要把新声明写成旧插件的硬要求。

## 五、generator 骨架的诚实边界

`rust-generator` 确实返回一张合法 8-bit PNG 输出块，但它没有资源身份、候选提交、
显式保存或回写编辑态。它展示“任何语言都能产候选图”的最小闭环，不等于总待办
C-01/C-03/C-04 已完成。不要在插件 README 里写“已保存”或“可托管模型”——宿主仍不嵌模型。

## 六、门禁与漂移

SDK 的报文/动作/manifest 规则若改，必须同步 `protocol/` 与宿主文档；
插件仓现有 `check_manifests.py` 只扫 `plugins/*`，不会替 SDK 模板判等，
所以 SDK 自带 `selftest` 与模板 `cargo test` 是这层材料的专门门禁。
新的长期文档按 [`DOCS_MANIFEST.md`](../DOCS_MANIFEST.md) 登记并过 `check_docs.py`。
