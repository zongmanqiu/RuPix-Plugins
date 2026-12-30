"""RuPix 开放插件协议的最小 Python SDK（仅标准库，无宿主依赖）。"""
from __future__ import annotations

from . import action, manifest, protocol, server, shm, transport
from .protocol import (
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
from .server import serve

__all__ = [
    "MAX_FRAME_BYTES",
    "ProtocolError",
    "action",
    "decode_json",
    "encode_json",
    "failure",
    "image_block",
    "manifest",
    "parse_launch_args",
    "protocol",
    "read_frame",
    "serve",
    "server",
    "shm",
    "success",
    "table_block",
    "text_block",
    "transport",
    "validate_outputs",
    "validate_png_bytes",
    "validate_request",
    "write_frame",
]
