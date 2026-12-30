# Python 命令模板

用纯标准库 SDK 写的命令分析插件：从共享内存读 RGBA8，算均值与覆盖率，
协议 v2 同时回 text/table 输出块。

本地直接跑：

```powershell
cd sdk/python
python -m rupix_sdk.cli probe-stdio ../templates/python-command/analyze.py
```

脚本从同级 `sdk/python/` 导入 SDK；复制出去时要把 `rupix_sdk/` 一起带上，或把 SDK 路径
写进自己的启动器。宿主只启动 `.exe`，所以正式分发还需要把 Python 脚本与解释器打包为
`manifest.json` 声明的入口；本模板不绑定任何打包器，也不把运行时塞进宿主发行包。

`README.md` / `HISTORY.md` / `LICENSE` 三件随包文件与正式插件要求一致，见仓库规则。
