# 多目录 / 自托管插件索引

> E-03 的设计与示例。**现有 Gitee / GitHub 镜像与地址配置保持不变**；
> 本方案只在它们之外加法合并用户自选的清单，不做中心审核、签名或官方收录门槛。

## 一、现状事实

- 宿主随包/本地读 `<宿主>/docs/plugins.json`，进页零网络；点「刷新」按 `download_source`
  读 ini 的 `plugin_index_gitee` / `plugin_index_github`，成功后再原子覆盖本地清单。
- 清单每项的 `gitee` / `github` 只是两个下载地址列，切来源只换列。
- 手动把 ZIP 解压到 `<宿主>/plugins/<id>/` 本来就不需要官方索引；第三方插件今天已可绕过官方源被安装和调用。
- 地址在 ini，高级用户可改；不进设置页 UI。这是现行约定，不为第三方新增资格门槛。

## 二、开放索引的加法契约（本轮设计）

1. 新增 ini 键 `plugin_index_custom`（默认空）。值是一行分号分隔的 `https://` / `http://` JSON URL；
   宿主只接受这两个前缀（非 http(s) 在刷新时直接拒绝或跳过），不得写死第三方域名，也不替用户选择来源。
2. 每个自定义 URL 返回**顶层数组**，字段沿用 `plugins.json`，另加三个可选字段：
   - `url`：直接 ZIP 地址。当所选镜像没有对应列时用它；没有 `url` 也没有选中列，按钮灰掉并说明原因。
     宿主 `parse_catalog` 同样只接受 `https://` / `http://` 开头的值，其余忽略。
   - `source`：给人看的来源名（`source_label`），只展示，不参与判定。
   - `homepage`：示例保留的作者站点占位字段；宿主 `AvailablePlugin` / `parse_catalog` 当前**不解析、不展示**，
     不参与任何判定。
3. 合并顺序：本地清单 → 当前内置镜像清单 → 每个 `plugin_index_custom` 清单。
   按 `(id, version)` 去重；同 id 只留版本更高的一枚。来源名随条目显示，便于用户判断去哪下载。
4. 单个自定义源失败（DNS / 超时 / 非数组 / JSON 坏）只跳过它并写日志，不影响本地清单、
   另外两个镜像或已经安装的插件。不新增全局“源健康检查”。
5. 下载仍走现有 ZIP 安装路径：解压 staging、校验 `manifest.json` 的 `id` 与目录名、
   整目录替换、失败回滚。**不校验 sha256 / 签名 / 官方白名单**；识别只认 id + 版本。
6. `plugin_index_custom` 可以是自建静态站、对象存储、Git 仓库 raw 地址或另一个社区目录；
   作者无需向 RuPix 仓库提交 PR。宿主不为 HTTP 设“仅限本机地址”白名单，
   索引与 `url` 一律按 `https://` / `http://` 前缀接受；远端是否强制 HTTPS 由来源与用户自行决定。

示例见 [`../protocol/self-hosted-plugins.example.json`](../protocol/self-hosted-plugins.example.json)。

## 三、状态与接线边界

| 部分 | 状态 |
|---|---|
| 示例索引、字段语义、合并/失败规则 | 已完成（文档与示例文件） |
| 第三方完全绕过官方索引手动安装/调用 | 宿主现行支持 |
| ini `plugin_index_custom` 解析、后台抓取、内存合并、UI 来源展示、`url` 下载回退 | **已接线** |
| 自定义清单写回本地 `docs/plugins.json` | 明确不做（失败不污染官方本地清单） |
| 签名、白名单、审批、中心审核 | 明确不做 |

root 接线时只需在现有 `extensions::remote` 的清单加载处多走一个可配置 URL 列表；
不要另起插件执行器、信任级别或第二套 manifest。
