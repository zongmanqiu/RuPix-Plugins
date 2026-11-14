# 插件协议 v2

> v2 是 **v1 的加法式扩展**：管道帧、启动参数、请求字段、共享内存布局、`text` /
> `image` / `open_*` / `settings` 响应全部照旧；新增的只有响应里的 `outputs`。
> 基础契约见 [`protocol-v1.md`](protocol-v1.md)；manifest 字段见
> [`manifest.schema.json`](manifest.schema.json)。

## 1. 版本区间

- 宿主支持区间：`1..=2`（下界永不抬，旧插件继续按 v1 跑）。
- 握手参数 `--rupix-protocol` 仍是**插件自己声明的版本**：插件写 `"protocol": 2`，
  宿主才按 v2 发请求、收 `outputs`。
- `outputs` 缺席或为空 = 按 v1 处理；v1 插件不需要改代码。

## 2. 响应：`outputs`

```json
{
  "protocol": 2,
  "ok": true,
  "outputs": [
    {"type": "image", "title": "色阶分布", "format": "png", "base64": "iVBORw0KGgo..."},
    {"type": "table", "title": "摘要", "rows": [["均值", "140"], ["中位箱", "173"]]},
    {"type": "text",  "title": "报告", "text": "## 色阶分析\n..."}
  ]
}
```

| 字段 | 必填 | 规则 |
|---|---|---|
| `type` | 是 | `text` / `table` / `image`；未知类型整条响应拒收 |
| `title` | 否 | 显示在该块上方；不参与语义 |
| `text` | text 时必填 | 字符串，可含换行 |
| `rows` | table 时必填 | `[[标签, 值], …]`，每行恰两个字符串 |
| `format` | image 时必填 | **只接受 `png`** |
| `base64` | image 时必填 | PNG 原始字节的 base64 |

### 2.1 图片限制

宿主在解析阶段就会验证，任一条不满足 = 整条响应坏（toast 报因，回退文本结果窗）：

- `base64` 必须能解开；
- 原始 PNG 字节 ≤ **4 MB**；
- PNG 必须是 **8 bit**（16 bit 先由插件降位）；
- 解码后 ≤ **16 MP**。

更大的图请走共享内存（另行扩展），不要塞满 16 MiB 帧。

### 2.2 显示

- 一次运行 = 宿主信息面板里的一张卡；卡内按 `outputs` 顺序堆叠，宿主不重排。
- 卡是会话级的：换图清空，不写配置；同 id 重跑替换原卡并置顶。
- 面板关着会自动打开；无边框 / 窗口太窄时回退文本结果窗（图片只留
  「［图片输出：标题］」占位，表格与文本照旧）。
- `image` 的宽高未知给宿主时：宿主按解码后的真实尺寸等比缩放，不会拉扭。

## 3. 兼容与失败

- v2 插件对 v1 宿主：宿主发 `protocol=1`，插件应回 v1 形态（`text` + `open_image`）。
  官方 `levels` 就是这么做的——同一个可执行文件服务两代宿主。
- `outputs` 格式错误属于“插件按协议回了坏数据”：宿主只提示并回退文本，
  **不记三振**（三振只看进程失败）。
- `ok=false` 仍必须带 `error`；`outputs` 不参与失败响应。
