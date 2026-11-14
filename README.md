# RuPix 插件仓库

> RuPix 看图器的**独立进程插件**源码与发布清单。
>
> 宿主仓库: [Gitee](https://gitee.com/qiuzongman/RuPix) | [GitHub](https://github.com/zongmanqiu/RuPix)
>
> 解码器仓库: [Gitee](https://gitee.com/qiuzongman/RuPix-Decoders) | [GitHub](https://github.com/zongmanqiu/RuPix-Decoders)
>
> 插件仓库（本仓）: [Gitee](https://gitee.com/qiuzongman/RuPix-Plugins) | [GitHub](https://github.com/zongmanqiu/RuPix-Plugins)
>
> 普通用户不用碰这个仓库：宿主「设置 → 插件 → 可下载」点「下载」即可。

## 发布插件

| 插件 | 版本 | 形态 | ZIP 大小 | 发行日期 | Gitee | GitHub |
|---|---:|---:|---:|---:|---|---|
| `checkup`（图片体检） | 0.1.0 | 命令型 | 0.13 MB | 2026-10-31 | [下载](https://gitee.com/qiuzongman/RuPix-Plugins/releases/download/checkup_0.1.0/checkup_0.1.0.zip) | [下载](https://github.com/zongmanqiu/RuPix-Plugins/releases/download/checkup_0.1.0/checkup_0.1.0.zip) |
| `scan`（条码识别） | 0.1.0 | 命令型 | 0.76 MB | 2026-10-31 | [下载](https://gitee.com/qiuzongman/RuPix-Plugins/releases/download/scan_0.1.0/scan_0.1.0.zip) | [下载](https://github.com/zongmanqiu/RuPix-Plugins/releases/download/scan_0.1.0/scan_0.1.0.zip) |
| `levels`（色阶分析） | 0.2.0 | 命令型 | 0.13 MB | 2026-11-14 | [下载](https://gitee.com/qiuzongman/RuPix-Plugins/releases/download/levels_0.2.0/levels_0.2.0.zip) | [下载](https://github.com/zongmanqiu/RuPix-Plugins/releases/download/levels_0.2.0/levels_0.2.0.zip) |
| `channels`（通道调色） | 0.1.2 | 编辑型 | 0.10 MB | 2026-11-07 | [下载](https://gitee.com/qiuzongman/RuPix-Plugins/releases/download/channels_0.1.2/channels_0.1.2.zip) | [下载](https://github.com/zongmanqiu/RuPix-Plugins/releases/download/channels_0.1.2/channels_0.1.2.zip) |
| `ocr`（OCR 文字识别） | 0.1.0 | 命令型 | 20.09 MB | 2026-11-11 | [下载](https://gitee.com/qiuzongman/RuPix-Plugins/releases/download/ocr_0.1.0/ocr_0.1.0.zip) | [下载](https://github.com/zongmanqiu/RuPix-Plugins/releases/download/ocr_0.1.0/ocr_0.1.0.zip) |

表中数字与地址以 [`plugins.json`](plugins.json) 为真源（大小按 1 MB = 1024² B 换算），
由 `python tools/check_docs.py` 对账。发布与上架步骤见 [`docs/releasing.md`](docs/releasing.md)。

## 整合与精简（规划）

同一类功能只保留一个入口，不允许「合并了但旧插件还在发版」的重复：

- 计划把 `checkup`（体检）、`levels`（色阶）、`channels`（调色）合并为 **`analyze`** 一个插件包、三个命令。
- 合并完成后，旧三枚插件从根构建的插件列表与 `plugins.json` **移除**（目录可删除，或保留源码但不再编译），
  并在本表与对应 `plugins/<id>/HISTORY.md` 顶部写明「已被 `analyze` 取代，不再编译 / 发布」。
- 已经发出的旧 ZIP 与 release 链接保持原样（不删历史资产）；新用户只看到 `analyze`。
- 功能删减同样走这条：不用的插件从构建列表拿掉，并在这里留一行说明。
- 判据：**发布表里不允许长期并存两个做同一件事的入口**。

## 仓库结构

```text
RuPix-Plugin/
├─ plugins/          每枚插件一个目录（一览见 plugins/README.md）
├─ protocol/         manifest / 请求响应 / 共享内存契约
├─ docs/             贡献者长期文档（入口 docs/README.md）
├─ tools/            四道门禁 + 清单生成器
├─ build.ps1         根构建入口
├─ plugins.json      可下载清单
└─ AGENTS.md         本仓库硬规则
```

## 文档

| 想知道 | 去哪 |
|---|---|
| 写一个插件（manifest / 协议 / 能力） | [`插件开发规范.md`](插件开发规范.md) |
| 契约逐字正本 | [`protocol/protocol-v1.md`](protocol/protocol-v1.md)（基础）与 [`protocol/protocol-v2.md`](protocol/protocol-v2.md)（`outputs` 增量） |
| 新增、构建、验收、发布的顺序 | [`开发指南.md`](开发指南.md) |
| 架构 / 构建 / 测试 / 发布 / 许可 / 踩坑 | [`docs/README.md`](docs/README.md) |
| 插件一览 | [`plugins/README.md`](plugins/README.md) |
| 全部文档的登记簿 | [`DOCS_MANIFEST.md`](DOCS_MANIFEST.md) |

## 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1
```

细节见 [`docs/building.md`](docs/building.md)。

## 许可证

本仓库 **AGPL-3.0**（[`LICENSE`](LICENSE)），插件目录各自 **MIT**；
授权口径与第三方归属见 [`docs/licensing.md`](docs/licensing.md)。
