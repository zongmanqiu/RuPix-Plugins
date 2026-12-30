# Rust 命令分析模板

真正可编译的 `kind=command` 起点：连接宿主命名管道，读一条 `u32 LE + JSON` 请求，
按 `RPXIMG01` 共享内存头读 RGBA8，回文本摘要；协议 v2 再多回一张统计表。

```powershell
cargo test --target-dir <临时目标目录>
cargo build --release --target-dir <临时目标目录>
```

把产物改名为 `manifest.json` 里的 `entry`，连同 `manifest.json` / `README.md` / `LICENSE`
放进 `<宿主>/plugins/<id>/` 即可由宿主发现。目标目录只放工作区 `.temp/`，不留在源码仓。

本地无宿主探针：`rupix-sdk-template-command.exe --rupix-local-stdio`，由 SDK CLI 的
`probe-stdio` 送一条帧进去。不写文件、不联网、不旋转图片；超像素/无 `image` 时明确报错，
不返回“未检出”这种谎报。
