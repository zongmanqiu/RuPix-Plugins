# Rust 命令模板历史

> 只记这份参考模板对外可见的变化；协议与字段正本在 `protocol/`。
> 标题版本 = `manifest.json` 的 `version`，日期 = `manifest.json` 的 `released`。
> 这里不写发布进度（真源是 `plugins.json` 与仓库发布流程）。

## 0.1.0 — 2026-12-22 — protocol 2

- **新增**：命令分析起点。从宿主共享内存 `RPXIMG01` 读 RGBA8，按 stride 去掉 padding，
  输出均值、尺寸与覆盖率摘要（text + table 输出块）。
- **声明**：`schema=1`、`kind=command`、`protocol=2`，能力 `image.read` / `image.sampled` /
  `ui.panel`；`actions` 声明一条 `once` 动作 `sdk-template-analyze.summary`，必填输入
  `image.rgba8`，无 `image` 时明确报错，不返回空报告。
- **验证**：模板 `cargo test` 覆盖协议帧、共享内存头与摘要计算；目标目录按规则落工作区 `.temp/`，
  不落源码仓。
