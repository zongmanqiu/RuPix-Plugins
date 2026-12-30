"""RuPix 插件协议 v1/v2 的最小线格式与响应构造（仅标准库）。"""
from __future__ import annotations

import base64
import json
import struct
import zlib
from dataclasses import dataclass
from typing import Any, BinaryIO

MAX_FRAME_BYTES = 16 * 1024 * 1024
MAX_OUTPUT_PNG_BYTES = 4 * 1024 * 1024
MAX_OUTPUT_PIXELS = 16_000_000
SUPPORTED_PROTOCOLS = (1, 2)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class ProtocolError(ValueError):
    """协议形状/长度/版本不合法。"""


@dataclass(frozen=True)
class LaunchOptions:
    pipe: str | None
    protocol: int
    local_stdio: bool


def read_exact(stream: BinaryIO, size: int) -> bytes:
    out = bytearray()
    while len(out) < size:
        chunk = stream.read(size - len(out))
        if not chunk:
            raise ProtocolError(f"读取提前结束：需要 {size} 字节，实得 {len(out)}")
        out.extend(chunk)
    return bytes(out)


def read_frame(stream: BinaryIO) -> bytes:
    raw_len = read_exact(stream, 4)
    (size,) = struct.unpack("<I", raw_len)
    if size > MAX_FRAME_BYTES:
        raise ProtocolError(f"帧长度 {size} 超过 {MAX_FRAME_BYTES} 字节上限")
    return read_exact(stream, size)


def write_frame(stream: BinaryIO, body: bytes) -> None:
    if not isinstance(body, bytes):
        raise TypeError("帧体必须是 bytes")
    if len(body) > MAX_FRAME_BYTES:
        raise ProtocolError(f"帧长度 {len(body)} 超过 {MAX_FRAME_BYTES} 字节上限")
    stream.write(struct.pack("<I", len(body)))
    stream.write(body)
    flush = getattr(stream, "flush", None)
    if flush is not None:
        flush()


def decode_json(body: bytes) -> dict[str, Any]:
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"请求不是合法 UTF-8 JSON：{exc}") from exc
    if not isinstance(value, dict):
        raise ProtocolError("请求 JSON 顶层必须是对象")
    return value


def encode_json(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def parse_launch_args(argv: list[str] | None = None) -> LaunchOptions:
    import sys

    args = list(sys.argv if argv is None else argv)
    pipe: str | None = None
    protocol = 1
    local_stdio = False
    i = 0
    while i < len(args):
        item = args[i]
        if item in ("--rupix-pipe", "--rupix-protocol"):
            if i + 1 >= len(args):
                raise ProtocolError(f"{item} 缺少参数值")
            value = args[i + 1]
            i += 2
        elif item.startswith("--rupix-pipe="):
            value = item.split("=", 1)[1]
            i += 1
        elif item.startswith("--rupix-protocol="):
            value = item.split("=", 1)[1]
            i += 1
        else:
            if item == "--rupix-local-stdio":
                local_stdio = True
            i += 1
            continue
        if item.endswith("--rupix-pipe") or item.startswith("--rupix-pipe="):
            pipe = value
        else:
            try:
                protocol = int(value)
            except ValueError as exc:
                raise ProtocolError(f"--rupix-protocol 必须是整数，实得 {value!r}") from exc
    if protocol not in SUPPORTED_PROTOCOLS:
        raise ProtocolError(f"协议版本 {protocol} 不在支持区间 {SUPPORTED_PROTOCOLS[0]}..={SUPPORTED_PROTOCOLS[1]}")
    if not local_stdio and not pipe:
        raise ProtocolError("缺少 --rupix-pipe；本地探针可加 --rupix-local-stdio")
    return LaunchOptions(pipe=pipe, protocol=protocol, local_stdio=local_stdio)


def validate_request(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise ProtocolError("请求必须是对象")
    protocol = request.get("protocol", 1)
    if not isinstance(protocol, int) or isinstance(protocol, bool) or protocol not in SUPPORTED_PROTOCOLS:
        raise ProtocolError(f"请求 protocol 必须是 {SUPPORTED_PROTOCOLS[0]} 或 {SUPPORTED_PROTOCOLS[1]}")
    if "action" in request and not isinstance(request["action"], str):
        raise ProtocolError("请求 action 必须是字符串")
    if "id" in request and not isinstance(request["id"], str):
        raise ProtocolError("请求 id 必须是字符串")
    if "image_path" in request and not isinstance(request["image_path"], str):
        raise ProtocolError("请求 image_path 必须是字符串")
    image = request.get("image")
    if image is not None:
        if not isinstance(image, dict) or not isinstance(image.get("name"), str):
            raise ProtocolError("请求 image 必须是带 name 的对象")
        for key in ("width", "height", "stride"):
            if key in image and (not isinstance(image[key], int) or isinstance(image[key], bool)):
                raise ProtocolError(f"请求 image.{key} 必须是整数")
    source = request.get("source")
    if source is not None:
        if not isinstance(source, dict):
            raise ProtocolError("请求 source 必须是对象")
        for key in ("width", "height"):
            if not isinstance(source.get(key), int) or isinstance(source.get(key), bool):
                raise ProtocolError(f"请求 source.{key} 必须是整数")
    if "sample_step" in request:
        step = request["sample_step"]
        if not isinstance(step, int) or isinstance(step, bool) or step < 1:
            raise ProtocolError("请求 sample_step 必须是正整数")
    selection = request.get("selection")
    if selection is not None:
        if not isinstance(selection, dict):
            raise ProtocolError("请求 selection 必须是对象")
        for key in ("x", "y", "w", "h"):
            if key in selection and (not isinstance(selection[key], int) or isinstance(selection[key], bool)):
                raise ProtocolError(f"请求 selection.{key} 必须是整数")
    settings = request.get("settings")
    if settings is not None:
        if not isinstance(settings, dict):
            raise ProtocolError("请求 settings 必须是对象")
        for key, value in settings.items():
            if not isinstance(key, str) or not isinstance(value, (str, int, float, bool)):
                raise ProtocolError("请求 settings 只能是字符串到标量的映射")
    args = request.get("args", [])
    if not isinstance(args, list) or any(not isinstance(item, str) for item in args):
        raise ProtocolError("请求 args 必须是字符串数组")
    return request


def validate_png_bytes(data: bytes) -> tuple[int, int]:
    if len(data) > MAX_OUTPUT_PNG_BYTES:
        raise ProtocolError(f"PNG {len(data)} 字节超过 {MAX_OUTPUT_PNG_BYTES} 字节上限")
    if not data.startswith(PNG_SIGNATURE):
        raise ProtocolError("PNG 签名不对")
    offset = len(PNG_SIGNATURE)
    width = height = 0
    saw_ihdr = saw_idat = saw_iend = False
    while offset + 12 <= len(data):
        (length,) = struct.unpack(">I", data[offset:offset + 4])
        kind = data[offset + 4:offset + 8]
        chunk_end = offset + 12 + length
        if chunk_end > len(data):
            raise ProtocolError("PNG 块长度越界")
        payload = data[offset + 8:offset + 8 + length]
        (want_crc,) = struct.unpack(">I", data[offset + 8 + length:chunk_end])
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != want_crc:
            raise ProtocolError(f"PNG 块 {kind.decode('ascii', 'replace')} 的 CRC 不对")
        if kind == b"IHDR":
            if saw_ihdr or len(payload) != 13:
                raise ProtocolError("PNG IHDR 重复或长度不对")
            width, height, depth, color, compression, filt, interlace = struct.unpack(">IIBBBBB", payload)
            if depth != 8:
                raise ProtocolError("PNG 必须是 8 bit")
            if color not in (0, 2, 3, 4, 6) or compression != 0 or filt != 0 or interlace != 0:
                raise ProtocolError("PNG IHDR 参数不受支持")
            saw_ihdr = True
        elif kind == b"IDAT":
            saw_idat = True
        elif kind == b"IEND":
            saw_iend = True
        offset = chunk_end
        if saw_iend:
            break
    if not (saw_ihdr and saw_idat and saw_iend):
        raise ProtocolError("PNG 缺 IHDR / IDAT / IEND")
    if width == 0 or height == 0 or width * height > MAX_OUTPUT_PIXELS:
        raise ProtocolError("PNG 尺寸为 0 或超过 16 MP")
    return width, height


def validate_outputs(outputs: Any) -> list[dict[str, Any]]:
    if not isinstance(outputs, list):
        raise ProtocolError("outputs 必须是数组")
    checked: list[dict[str, Any]] = []
    for i, block in enumerate(outputs):
        if not isinstance(block, dict):
            raise ProtocolError(f"outputs[{i}] 必须是对象")
        ty = block.get("type")
        if "title" in block and not isinstance(block["title"], str):
            raise ProtocolError(f"outputs[{i}].title 必须是字符串")
        if ty == "text":
            if not isinstance(block.get("text"), str):
                raise ProtocolError(f"outputs[{i}].text 必须是字符串")
        elif ty == "table":
            rows = block.get("rows")
            if not isinstance(rows, list):
                raise ProtocolError(f"outputs[{i}].rows 必须是数组")
            for row in rows:
                if not isinstance(row, list) or len(row) != 2 or any(not isinstance(v, str) for v in row):
                    raise ProtocolError(f"outputs[{i}] 的每行必须是 [标签, 值] 两个字符串")
        elif ty == "image":
            if block.get("format") != "png":
                raise ProtocolError(f"outputs[{i}].format 只接受 png")
            raw = block.get("base64")
            if not isinstance(raw, str):
                raise ProtocolError(f"outputs[{i}].base64 必须是字符串")
            try:
                data = base64.b64decode(raw, validate=True)
            except ValueError as exc:
                raise ProtocolError(f"outputs[{i}].base64 解码失败：{exc}") from exc
            validate_png_bytes(data)
        else:
            raise ProtocolError(f"outputs[{i}].type={ty!r} 不受支持")
        checked.append(block)
    return checked


def success(
    request: dict[str, Any],
    *,
    text: str | None = None,
    outputs: list[dict[str, Any]] | None = None,
    settings: dict[str, str | int | float | bool] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    protocol = request.get("protocol", 1)
    if not isinstance(protocol, int) or protocol not in SUPPORTED_PROTOCOLS:
        raise ProtocolError("构造响应前请求 protocol 不合法")
    response: dict[str, Any] = {"protocol": protocol, "ok": True}
    if text is not None:
        response["text"] = text
    if outputs:
        if protocol < 2:
            raise ProtocolError("协议 v1 请求不能回 v2 outputs；先降为 text")
        response["outputs"] = validate_outputs(outputs)
    if settings is not None:
        if not isinstance(settings, dict):
            raise ProtocolError("settings 必须是对象")
        response["settings"] = settings
    if extra:
        response.update(extra)
    return response


def failure(request: dict[str, Any], message: str) -> dict[str, Any]:
    protocol = request.get("protocol", 1)
    if not isinstance(message, str) or not message.strip():
        raise ProtocolError("错误文本不能为空")
    return {"protocol": protocol, "ok": False, "error": message}


def text_block(text: str, title: str | None = None) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "text", "text": text}
    if title is not None:
        block["title"] = title
    return block


def table_block(rows: list[list[str]], title: str | None = None) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "table", "rows": rows}
    if title is not None:
        block["title"] = title
    return block


def image_block(png_bytes: bytes, title: str | None = None) -> dict[str, Any]:
    validate_png_bytes(png_bytes)
    block: dict[str, Any] = {
        "type": "image",
        "format": "png",
        "base64": base64.b64encode(png_bytes).decode("ascii"),
    }
    if title is not None:
        block["title"] = title
    return block
