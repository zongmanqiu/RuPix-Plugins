"""插件侧传输：本地 stdio 帧与 Windows 命名管道客户端（均只用标准库）。"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Protocol

from .protocol import ProtocolError, read_exact

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_MAP_READ = 0x0004
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class FrameStream(Protocol):
    def read(self, size: int) -> bytes: ...

    def write(self, data: bytes) -> int: ...

    def flush(self) -> None: ...

    def close(self) -> None: ...


class StdioTransport:
    """给本地开发/CI 用：stdin/stdout 上跑同一套 u32 LE 长度帧。"""

    def __init__(self) -> None:
        self.reader = sys.stdin.buffer
        self.writer = sys.stdout.buffer

    def read(self, size: int) -> bytes:
        return read_exact(self.reader, size)

    def write(self, data: bytes) -> int:
        self.writer.write(data)
        return len(data)

    def flush(self) -> None:
        self.writer.flush()

    def close(self) -> None:
        return None


class WinPipeTransport:
    """宿主创建的命名管道：插件以客户端身份打开一条双向句柄。"""

    def __init__(self, name: str) -> None:
        if sys.platform != "win32":
            raise ProtocolError("Windows 命名管道只能在 Windows 上使用；本地测试用 --rupix-local-stdio")
        self.name = name
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel32.ReadFile.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
        ]
        kernel32.WriteFile.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
        ]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32 = kernel32
        self._handle = kernel32.CreateFileW(
            name,
            GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if self._handle == INVALID_HANDLE_VALUE:
            code = ctypes.get_last_error()
            raise ProtocolError(f"打开命名管道失败：Windows 错误 {code}")

    def read(self, size: int) -> bytes:
        out = bytearray()
        while len(out) < size:
            chunk_size = min(size - len(out), 64 * 1024)
            buffer = ctypes.create_string_buffer(chunk_size)
            got = wintypes.DWORD(0)
            if not self._kernel32.ReadFile(self._handle, buffer, chunk_size, ctypes.byref(got), None):
                raise ProtocolError(f"读取命名管道失败：Windows 错误 {ctypes.get_last_error()}")
            if got.value == 0:
                raise ProtocolError(f"命名管道提前关闭：需要 {size} 字节，实得 {len(out)}")
            out.extend(buffer.raw[:got.value])
        return bytes(out)

    def write(self, data: bytes) -> int:
        sent = wintypes.DWORD(0)
        if not self._kernel32.WriteFile(self._handle, data, len(data), ctypes.byref(sent), None):
            raise ProtocolError(f"写命名管道失败：Windows 错误 {ctypes.get_last_error()}")
        return sent.value

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self._kernel32.CloseHandle(self._handle)
        self._handle = INVALID_HANDLE_VALUE
