# 本地开发诊断指南（插件侧）

> 这是 `protocol/` 下的新增**指南**，不改协议版本、不改 `manifest.schema.json`。
> 长期流程见 [`../docs/local-development.md`](../docs/local-development.md)。

## 1. stdio 开发帧

宿主正式模式只会追加 `--rupix-pipe <名字>` 与 `--rupix-protocol <1|2>`。
SDK 另外支持插件侧开关 `--rupix-local-stdio`：有它时从 `stdin` 读一帧、
向 `stdout` 写一帧；没有它时打开宿主给的命名管道。两者使用完全相同的
`u32 LE length + UTF-8 JSON` 帧，不新增协议字段，也不会被宿主发送。

最小请求：

```json
{"protocol":2,"id":"probe","action":"run","args":[]}
```

generator 模板可直接带 `params`：

```json
{"protocol":2,"action":"run","params":{"width":32,"height":32,"scheme":"ocean"}}
```

## 2. 命令

先 `cd sdk/python`，再运行：

```text
python -m rupix_sdk.selftest
python -m rupix_sdk.cli diagnose <插件目录>
python -m rupix_sdk.cli validate-manifest <manifest.json 路径>
python -m rupix_sdk.cli probe-stdio <脚本路径> [--request request.json]
```

以下命令同样在 `cd sdk/python` 后执行。`diagnose` 只读未打包插件目录（要求
`manifest.json` 与随包文件齐备），不启动宿主；`validate-manifest` 校验任意 manifest
JSON 文件，例如 `cd sdk/python && python -m rupix_sdk.cli validate-manifest ../../protocol/action-descriptor.example.json`；
`probe-stdio` 会起一个真实插件脚本进程，但用管道喂一帧，因此不写剪贴板、设置、文件或用户目录。

## 3. 不建议的做法

- 不要把 `--rupix-local-stdio` 写进 manifest 的 `args`：正式宿主会原样附加它，
  反而让插件在开发模式下运行。
- 不要用 `stdout` 打印日志：它和协议帧共用字节流；诊断信息走 `stderr`。
- 不要在诊断工具里给未知能力自动“猜一个默认值”；未知就报，负载由插件自己承担。

宿主侧未打包目录加载已接线：`plugin_dev_dirs` 默认空，发现合并与来源标注见 `docs/local-development.md` 与宿主 `docs/扩展体系.md` §六。
