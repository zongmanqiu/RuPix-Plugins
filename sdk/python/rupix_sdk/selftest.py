"""SDK 自检：不依赖 pytest，不联网，不写仓库外文件。"""
from __future__ import annotations

import io
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from rupix_sdk.action import executable_reasons, tool_input_schema, validate_action, validate_actions
from rupix_sdk.manifest import validate_manifest
from rupix_sdk.protocol import (
    MAX_FRAME_BYTES,
    ProtocolError,
    decode_json,
    encode_json,
    failure,
    image_block,
    parse_launch_args,
    read_frame,
    success,
    table_block,
    text_block,
    validate_outputs,
    validate_png_bytes,
    validate_request,
    write_frame,
)
from rupix_sdk.shm import flatten, parse_header


def _tiny_png(width: int = 1, height: int = 1) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    scanlines = b"".join(b"\x00" + b"\xff\x00\x00\xff" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b"")


def _good_manifest() -> dict[str, Any]:
    return {
        "schema": 2,
        "id": "sdk.demo",
        "name": "SDK 演示",
        "version": "0.1.0",
        "protocol": 2,
        "min_host": "0.6.2",
        "kind": "command",
        "entry": "demo.exe",
        "platforms": ["windows-x64"],
        "capabilities": ["image.read", "ui.panel"],
        "commands": [
            {
                "id": "analyze",
                "name": "分析",
                "kind": "command",
                "entry": "analyze.exe",
                "capabilities": ["image.read"],
            }
        ],
        "actions": [
            {
                "id": "sdk.demo.analyze",
                "version": 1,
                "title": "分析",
                "mode": "once",
                "params": [
                    {"key": "level", "label": "级别", "type": "int", "min": 0, "max": 10, "default": 5},
                    {"key": "mode", "label": "模式", "type": "choice", "choices": ["fast", "full"], "required": True},
                ],
                "inputs": [{"name": "image", "type": "image.rgba8", "required": True, "max_pixels": 8000000}],
                "outputs": [{"type": "text", "required": True}, {"type": "table"}],
            }
        ],
    }


def run_selftest() -> list[tuple[str, bool]]:
    cases: list[tuple[str, bool]] = []

    buf = io.BytesIO()
    write_frame(buf, "帧".encode())
    raw = buf.getvalue()
    cases.append(("帧长度前缀可回读", read_frame(io.BytesIO(raw)) == "帧".encode()))
    cases.append(("帧长度写入为 u32 LE", struct.unpack("<I", raw[:4])[0] == len(raw) - 4))
    bad = struct.pack("<I", MAX_FRAME_BYTES + 1)
    try:
        read_frame(io.BytesIO(bad))
        cases.append(("超限帧被拒绝", False))
    except ProtocolError:
        cases.append(("超限帧被拒绝", True))

    request = {"protocol": 2, "action": "run", "id": "sdk.demo", "args": []}
    cases.append(("合法请求通过校验", validate_request(request) is request))
    for bad_request in ({"protocol": 3}, {"protocol": 1, "args": [1]}, {"protocol": 1, "sample_step": 0}):
        try:
            validate_request(bad_request)
            cases.append((f"坏请求被拒绝 {bad_request}", False))
        except ProtocolError:
            cases.append((f"坏请求被拒绝 {bad_request}", True))

    good = _good_manifest()
    cases.append(("真实形状 manifest 通过", validate_manifest(good, "sdk.demo") == []))
    bad_manifest = _good_manifest()
    bad_manifest["id"] = "bad"
    cases.append(("目录名不符被拒绝", bool(validate_manifest(bad_manifest, "sdk.demo"))))
    bad_manifest = _good_manifest()
    bad_manifest["actions"][0]["params"][0]["default"] = 99
    cases.append(("default 越界被拒绝", bool(validate_manifest(bad_manifest, "sdk.demo"))))
    bad_manifest = _good_manifest()
    bad_manifest["actions"][0]["mode"] = "stream"
    cases.append(("未知 mode 被拒绝", bool(validate_manifest(bad_manifest, "sdk.demo"))))

    action = good["actions"][0]
    cases.append(("动作描述符无错", validate_action(action, "sdk.demo") == []))
    cases.append(("工具入参同源投影", tool_input_schema(action)["required"] == ["mode"]))
    cases.append(("once 动作无执行阻碍", executable_reasons(action) == []))

    png = _tiny_png()
    cases.append(("合法 PNG 通过尺寸校验", validate_png_bytes(png) == (1, 1)))
    cases.append(("图片输出块可构造", image_block(png, "样本")["format"] == "png"))
    cases.append(("文本/表格输出块可构造", bool(text_block("x") and table_block([["k", "v"]]))))
    try:
        validate_outputs([{"type": "image", "format": "png", "base64": "bm90LWEtcG5n"}])
        cases.append(("坏 PNG 输出被拒绝", False))
    except ProtocolError:
        cases.append(("坏 PNG 输出被拒绝", True))

    ok = success(request, text="完成", outputs=[text_block("ok")])
    cases.append(("v2 成功响应带 outputs", ok["ok"] and "outputs" in ok))
    v1 = {"protocol": 1}
    cases.append(("v1 成功响应不带 outputs", "outputs" not in success(v1, text="完成")))
    cases.append(("失败响应带非空 error", bool(failure(request, "失败")["error"])))
    cases.append(("JSON 往返不丢中文", decode_json(encode_json({"text": "中文"}))["text"] == "中文"))

    header = struct.pack("<8sIIII", b"RPXIMG01", 2, 2, 10, 20)
    parsed = parse_header(header + b"\x00" * 8)
    cases.append(("共享内存头可解析", parsed == (2, 2, 10, 20)))
    payload = bytearray(header + b"\x00" * 8 + b"\x00" * 20)
    payload[32:36] = b"\x01\x02\x03\xff"
    payload[42:46] = b"\x04\x05\x06\xff"
    raster = flatten(bytes(payload[:52]), parsed)
    cases.append(("共享内存去掉 stride padding", raster.pixel(0, 0) == (1, 2, 3, 255) and raster.pixel(0, 1) == (4, 5, 6, 255)))
    try:
        parse_header(struct.pack("<8sIIII", b"BAD_____", 1, 1, 4, 4))
        cases.append(("坏 magic 被拒绝", False))
    except ProtocolError:
        cases.append(("坏 magic 被拒绝", True))
    # F-11：悬空启动参数必须报"缺值"，min == max 两处判据统一拒绝。
    for flag in ("--rupix-pipe", "--rupix-protocol"):
        try:
            parse_launch_args(["prog", flag])
            cases.append((f"悬空 {flag} 被拒绝", False))
        except ProtocolError:
            cases.append((f"悬空 {flag} 被拒绝", True))
    equal_minmax = _good_manifest()
    equal_minmax["actions"][0]["params"][0]["min"] = 5
    equal_minmax["actions"][0]["params"][0]["max"] = 5
    equal_minmax["actions"][0]["params"][0]["default"] = 5
    cases.append(("int 参数 min==max 与设置项同口径拒绝", bool(validate_manifest(equal_minmax, "sdk.demo"))))
    return cases


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    results = run_selftest()
    failed = [name for name, ok in results if not ok]
    for name, ok in results:
        print(f" [{'ok' if ok else 'x'}] {name}")
    print(f"selftest: {len(results) - len(failed)}/{len(results)} ok")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
