# Rust 常驻面板骨架

这是给面板作者看的**契约样例**，不是可安装的成品面板。宿主当前只有
`core::session` / `extensions::session` 的纯契约与只读投影，没有真实面板窗口、
会话租约线格式或常驻进程运行期；`mode=session` 会被宿主明确拒绝执行。

可实测的部分：

```powershell
cargo test --target-dir <临时目标目录>
cargo run -- --emit-declaration
cargo run -- --rupix-local-stdio --rupix-protocol 2
```

`--emit-declaration` 打印与宿主 `PanelDeclaration` 同形的 JSON（订阅三类、
内容类型）。stdio 帧只回初始 text/table 视图模型，供作者练习“插件交数据、
宿主原生渲染”的边界；不要写 WebView、不要自建面板窗口、不要把它宣传成 D-03 已完成。
