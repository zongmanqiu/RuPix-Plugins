# 本地开发模式与诊断

> E-02 的实现口径：插件侧工具与宿主侧“显式配置未打包目录直接加载”均已接线；
> 两者都不改正式目录的信任模型，也不新增准入或签名。

## 一、现在就能用的循环

1. `cd sdk/python` 后跑 `python -m rupix_sdk.cli diagnose <插件目录>`：查 `manifest.json`、
   `actions`、入口文件、三件随包人读文件；`python -m rupix_sdk.cli selftest` 跑 SDK 自检。
2. `cd sdk/python` 后，用本地 stdio 跑一条真帧：
   `python -m rupix_sdk.cli probe-stdio <脚本路径> --request <request.json>`（例如
   `python -m rupix_sdk.cli probe-stdio ../templates/python-command/analyze.py`）。
   SDK 的 `--rupix-local-stdio` 是插件侧开发开关，只把传输换成 stdin/stdout，
   帧格式与响应形状完全不变；宿主永不发这个开关。
3. 需要真宿主时，把目录整份拷进 `<宿主>/plugins/<id>/`（手动安装本来就不要求打包），
   启动宿主、右键触发；改完代码重复 1–3。目录名必须等于 manifest 的 `id`。

这条路不需要新增宿主代码，也没有放宽正式目录的规则：仍然只认 `manifest.json` + 入口。

## 二、诊断能看到什么

- schema/protocol/平台/id/版本/入口相对路径；
- capabilities 是否在固定枚举内，`settings_ui` / `run_ui` 的必备搭配；
- `actions` 的命名空间、版本、参数类型/范围/default、输入/输出类型；
- 同一份 `actions` 投影出的工具入参 schema；`session` 与未接通资源类型只报“不可执行”，
  不把规划项写成产品能力；
- `README.md` / `HISTORY.md` / `LICENSE` 与入口文件是否齐备。

诊断 CLI 的 `--selftest` 会同时跑正向与负向夹具，避免“扫描器坏了也全绿”。

## 三、宿主接线（已落地）

宿主 ini 键 `plugin_dev_dirs`（默认空）就是显式开关：分号分隔，相对路径按 exe 同级解析；
`extensions::discover_configured` 会把目录里的插件子目录并入已安装列表，并与正式目录
共用同一份 manifest 校验、启停/隔离、版本去重、进程/管道/Job Object/超时与账本。
设置页行名与信息窗标注「本地开发（配置串）」，`extensions::dev::diagnostics` 只读报告
目录缺失、坏 manifest、目录名/id 不符与入口缺件。

没有新增“开发态执行器”，没有放宽信任，也没有把开发目录写进远程清单或配置写回。
详见 [`../protocol/local-development-guide.md`](../protocol/local-development-guide.md)。
