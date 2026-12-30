"""宿主下发的 RPXIMG01 共享内存只读读取（Windows 标准库 ctypes）。"""
from __future__ import annotations

import ctypes
import struct
import sys
from ctypes import wintypes
from dataclasses import dataclass

from .protocol import ProtocolError

HEADER_BYTES = 32
MAGIC = b"RPXIMG01"
MAX_PIXEL_BYTES = 1 << 30
FILE_MAP_READ = 0x0004
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value  # CreateFileW 的失败哨兵；OpenFileMappingW 失败为 NULL


@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    stride: int
    rgba: bytes

    def row_bytes(self) -> int:
        return self.width * 4

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        offset = y * self.row_bytes() + x * 4
        if x < 0 or y < 0 or x >= self.width or y >= self.height:
            return (0, 0, 0, 0)
        return tuple(self.rgba[offset:offset + 4])  # type: ignore[return-value]


def parse_header(raw: bytes) -> tuple[int, int, int, int]:
    if len(raw) < HEADER_BYTES or raw[:8] != MAGIC:
        raise ProtocolError("共享内存头不是 RPXIMG01 / 不足 32 字节")
    width, height, stride, length = struct.unpack("<IIII", raw[8:24])
    if width == 0 or height == 0:
        raise ProtocolError("共享内存尺寸是 0")
    if stride < width * 4:
        raise ProtocolError("共享内存 stride 小于 width*4")
    if length != stride * height:
        raise ProtocolError("共享内存 len 不等于 stride*height")
    if length > MAX_PIXEL_BYTES:
        raise ProtocolError("共享内存像素长度超过 1 GiB")
    return width, height, stride, length


def flatten(raw: bytes, header: tuple[int, int, int, int]) -> Raster:
    width, height, stride, length = header
    if len(raw) < HEADER_BYTES + length:
        raise ProtocolError("共享内存像素被截断")
    row = width * 4
    rgba = bytearray(row * height)
    for y in range(height):
        start = HEADER_BYTES + y * stride
        rgba[y * row:(y + 1) * row] = raw[start:start + row]
    return Raster(width, height, row, bytes(rgba))


def read_rgba(name: str) -> Raster:
    if not isinstance(name, str) or not name.startswith("Local\\rupix-ext-"):
        raise ProtocolError("共享内存名字必须以 Local\\rupix-ext- 开头")
    if sys.platform != "win32":
        raise ProtocolError("真实共享内存只能在 Windows 读取；本地探针用 in-memory fixture")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenFileMappingW.restype = wintypes.HANDLE
    kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.MapViewOfFile.restype = ctypes.c_void_p
    kernel32.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
    kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    handle = kernel32.OpenFileMappingW(FILE_MAP_READ, False, name)
    # OpenFileMappingW 失败返回 NULL（ctypes HANDLE -> None），不是 INVALID_HANDLE_VALUE；
    # 必须在调用任何其它 Win32 函数之前取 LastError，否则真实错误码会被覆盖。
    if not handle:
        code = ctypes.get_last_error()
        raise ProtocolError(f"打开共享内存失败：Windows 错误 {code}")
    try:
        head_view = kernel32.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, HEADER_BYTES)
        if not head_view:
            raise ProtocolError(f"映射共享内存头失败：Windows 错误 {ctypes.get_last_error()}")
        try:
            header = parse_header(ctypes.string_at(head_view, HEADER_BYTES))
        finally:
            kernel32.UnmapViewOfFile(ctypes.c_void_p(head_view))

        total = HEADER_BYTES + header[3]
        view = kernel32.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, total)
        if not view:
            raise ProtocolError(f"映射共享内存像素失败：Windows 错误 {ctypes.get_last_error()}")
        try:
            return flatten(ctypes.string_at(view, total), header)
        finally:
            kernel32.UnmapViewOfFile(ctypes.c_void_p(view))
    finally:
        kernel32.CloseHandle(handle)
