"""一次请求、一次响应的插件主循环外壳。"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .protocol import (
    ProtocolError,
    decode_json,
    encode_json,
    failure,
    parse_launch_args,
    read_frame,
    validate_request,
    write_frame,
)
from .transport import StdioTransport, WinPipeTransport


Handler = Callable[[dict[str, Any]], dict[str, Any]]


def serve(handler: Handler, argv: list[str] | None = None) -> int:
    options = parse_launch_args(argv)
    transport = StdioTransport() if options.local_stdio else WinPipeTransport(str(options.pipe))
    request: dict[str, Any] = {}
    try:
        request = validate_request(decode_json(read_frame(transport)))
        response = handler(request)
        if not isinstance(response, dict):
            raise ProtocolError("handler 必须返回对象")
        write_frame(transport, encode_json(response))
        return 0
    except Exception as exc:
        try:
            write_frame(transport, encode_json(failure(request or {}, f"插件内部错误：{exc}")))
        except Exception:
            pass
        return 1
    finally:
        transport.close()
