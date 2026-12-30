"""Python 参考命令插件：读取宿主下发的 RGBA8 整图，输出统计摘要。

本地探针：
    python analyze.py --rupix-local-stdio
正式宿主：需把本脚本随解释器/启动器打包为 manifest.entry 指向的 .exe。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from rupix_sdk import failure, serve, success, table_block, text_block  # noqa: E402
from rupix_sdk.shm import read_rgba  # noqa: E402


def handle(request: dict) -> dict:
    action = request.get("action", "run")
    if action != "run":
        return failure(request, f"不支持的 action：{action}")

    image = request.get("image")
    if not isinstance(image, dict) or not image.get("name"):
        return failure(
            request,
            "请求里没有整图像素（image 字段缺席）。只有声明 image.read 且当前图未超过宿主像素闸时才会下发；"
            "请改用较小的图，不要报『未检出』。",
        )

    raster = read_rgba(str(image["name"]))
    red = green = blue = alpha = 0
    step = max(1, (raster.width * raster.height) // 200_000)
    count = 0
    for i in range(0, raster.width * raster.height, step):
        offset = i * 4
        red += raster.rgba[offset]
        green += raster.rgba[offset + 1]
        blue += raster.rgba[offset + 2]
        alpha += raster.rgba[offset + 3]
        count += 1
    means = (red // count, green // count, blue // count, alpha // count)

    source = request.get("source")
    sample_step = request.get("sample_step", 1)
    coverage = "全量"
    if isinstance(source, dict) and source.get("width") and source.get("height"):
        total = int(source["width"]) * int(source["height"])
        coverage = f"{raster.width * raster.height * 100.0 / total:.1f}%（步长 {sample_step}，原图 {total} 像素）"

    summary = (
        f"# RGBA 摘要\n\n- 送入尺寸：{raster.width}×{raster.height}\n"
        f"- 均值：R={means[0]} G={means[1]} B={means[2]} A={means[3]}\n"
        f"- 覆盖：{coverage}\n\n像素是宿主按屏上朝向给的；本插件不再旋转。"
    )
    rows = [["宽度", str(raster.width)], ["高度", str(raster.height)]]
    rows += [[name, str(value)] for name, value in zip(("R", "G", "B", "A"), means)]
    rows.append(["覆盖", coverage])
    outputs = [text_block(summary, "摘要"), table_block(rows, "统计")] if request.get("protocol", 1) >= 2 else None
    return success(request, text=summary, outputs=outputs)


if __name__ == "__main__":
    sys.exit(serve(handle))
