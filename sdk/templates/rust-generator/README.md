# Rust generator 骨架

协议 v2 的候选图生成起点：`params.width/height/scheme` 决定一张棋盘 PNG，
编码只用标准库（stored DEFLATE + CRC32 + base64），不引图像库、不写文件。

```powershell
cargo test --target-dir <临时目标目录>
cargo build --release --target-dir <临时目标目录>
```

响应只有 `outputs` 的 image + text 块。它**不是**完整 generator：没有资源 id/版本/租约，
没有 `image.write` 回写，也没有显式保存动作；宿主当前只把图片显示在信息面板。
C-01/C-03/C-04 落地前不要把它宣传成“生成后已保存”。

本地探针可用 `--rupix-local-stdio`，请求体示例：

```json
{"protocol":2,"action":"run","params":{"width":32,"height":32,"scheme":"ocean"}}
```
