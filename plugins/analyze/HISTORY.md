# analyze 历史

> 只记这枚插件**对外可见**的变化：命令、manifest 的能力与设置项、随包文件。
> 标题版本 = `manifest.json` 的 `version`，日期 = `plugins.json` 的 `released`。

## 0.1.1 — 2026-12-16 — protocol 2

- **首发上架**：`levels.exe` / `channels.exe` 重新链接，随包由 max Deflate 改 **LZMA**
  （标准 ZIP、方法号 14）。manifest 的 0.1.1 定稿于 2026-11-15，但资产此前从未上传，
  实际首发日 = 2026-12-16（`released` 按此修正）；版本号不变（首次上架，无旧内容可换）。

## 0.1.1 — 2026-11-15 — protocol 2

- **levels**：面板输出不再有「摘要 + 报告」两张表和说明性行（读法 / 纵轴 / 图形 /
  「统计范围」长句），合并成一张「统计」表，只有行头 + 数值：尺寸、原图、总像素、
  统计点、透明跳过、抽样步长、覆盖率、亮度均值 / 中位 / 峰值 / 峰值占比、
  暗部溢出、高光溢出、R / G / B 均值、通道差。
- v1 文本报告同步只留这些数字；请求 `protocol=1` 的旧宿主行为不变。
- 宿主内置直方图卡退役，分布分析统一由本命令提供。

## 0.1.0 — 2026-11-14 — protocol 2

- **新增**：`levels`（色阶分析）、`channels`（通道调色）合并为一个插件包、
  两个命令（manifest schema 2）。两个命令各自保留原来的 kind / entry /
  capabilities / settings / 预览声明；设置按命令加前缀存进同一个
  `plugins/analyze/settings.json`，发给插件时拆回原名。
- **精简**：`checkup`（图片体检）不随本包发布，源码保留但停编；旧三枚的 ZIP 与
  release 链接保留历史，新用户只看到 `analyze`。
- **协议**：包级 `protocol: 2`；`levels` 在 v2 下把图、摘要表与报告表输出到信息面板。
- **随包文件**：`manifest.json`、`levels.exe`、`channels.exe`、`README.md`、`LICENSE`。
