# analyze（图片分析）

一个插件包、两个命令——RuPix 0.4.0 起，原来的 `levels` / `channels` 合并到这里，
不再单独发布（`checkup` 也已停编：源码保留，但不再随包发布）。

| 命令 | 形态 | 做什么 |
|---|---|---|
| `levels`（色阶分析） | 命令型 | R/G/B/亮度直方图；协议 v2 下把分布曲线图与数值统计表一起送进右侧信息面板 |
| `channels`（通道调色） | 编辑型 | 六条滑块调 R/G/B 增益与偏置 + 暗部补偿；拖动实时预览，另存 PNG 或还原 |

## 怎么用

- 右键「插件 ▸」里两个入口分别叫「色阶分析 / 通道调色」，不带包名前缀；
- 每个命令可以在插件设置里各绑一把热键；设置按命令分开存（同一个
  `plugins/analyze/settings.json`，键带 `levels.` / `channels.` 前缀）；
- 两个命令共用 `manifest.json` 的 `id` / 版本 / 协议 / `min_host`，停用或三振隔离按整包生效。

## manifest

schema 2：顶层是包信息，`commands` 数组里每个命令带自己的
`kind / entry / args / capabilities / settings / hotkey / run_ui / preview / presets`。
完整契约见仓库 `protocol/manifest.schema.json` 与 `插件开发规范.md`。

## 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1
```

脚本会调用 `plugins/levels`、`plugins/channels` 两个源码目录的构建，把两个 exe
收进 `.temp/plugin-dist/analyze/`。旧插件不再作为独立插件打包。

## 许可

MIT（见 `LICENSE`）。
