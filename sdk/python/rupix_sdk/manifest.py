"""manifest.json 的插件侧独立校验（不依赖 tools/check_manifests.py）。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .action import validate_actions

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
VER_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)*$")
CAPS = {
    "image.read", "image.sampled", "image.write", "selection.read", "clipboard.write",
    "file.read", "file.write", "network", "ui.window", "ui.panel",
    "settings.read", "settings.write", "process.spawn", "open.url", "open.file",
}
KINDS = {"command", "editor", "panel"}
SETTING_TYPES = {"bool", "choice", "int", "text", "hotkey"}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _relative_entry(entry: Any) -> bool:
    if not isinstance(entry, str) or not entry:
        return False
    if re.match(r"^[A-Za-z]:", entry) or entry.startswith(("/", "\\")):
        return False
    return ".." not in entry.replace("\\", "/").split("/")


def _check_settings(settings: Any, at: str, errors: list[str]) -> None:
    if not isinstance(settings, list):
        errors.append(f"{at} 必须是数组")
        return
    for i, item in enumerate(settings):
        where = f"{at}[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{where} 必须是对象")
            continue
        if not isinstance(item.get("key"), str) or not re.fullmatch(r"[A-Za-z0-9._-]+", item["key"]):
            errors.append(f"{where}.key 不合法")
        if not isinstance(item.get("label"), str) or not item["label"]:
            errors.append(f"{where}.label 必须是非空字符串")
        if item.get("type") not in SETTING_TYPES:
            errors.append(f"{where}.type 不受支持")
        lo, hi = item.get("min"), item.get("max")
        if (lo is None) != (hi is None):
            errors.append(f"{where}: min/max 必须成对出现")
        elif lo is not None and (not (_is_int(lo) and _is_int(hi)) or lo >= hi):
            errors.append(f"{where}: min/max 必须是整数且 min < max")
        if item.get("type") == "choice":
            choices = item.get("choices")
            if not isinstance(choices, list) or len(choices) < 2:
                errors.append(f"{where}.choices 至少两个值")
            labels = item.get("labels")
            if labels is not None and (not isinstance(labels, list) or len(labels) != len(choices or [])):
                errors.append(f"{where}.labels 长度必须与 choices 相等")


def _check_capabilities(caps: Any, at: str, errors: list[str]) -> set[str]:
    if not isinstance(caps, list) or any(not isinstance(c, str) for c in caps):
        errors.append(f"{at} 必须是字符串数组")
        return set()
    unknown = sorted(set(caps) - CAPS)
    if unknown:
        errors.append(f"{at} 未知能力：{', '.join(unknown)}")
    return set(caps)


def _check_common(data: dict[str, Any], at: str, errors: list[str]) -> None:
    for key in ("id", "name", "kind", "entry"):
        if not isinstance(data.get(key), str) or not data[key]:
            errors.append(f"{at}.{key} 必须是非空字符串")
    if isinstance(data.get("id"), str) and not ID_RE.fullmatch(data["id"]):
        errors.append(f"{at}.id 不合法（3–64，字母/数字开头，允许 . _ -）")
    if isinstance(data.get("kind"), str) and data["kind"] not in KINDS:
        errors.append(f"{at}.kind 不受支持")
    entry = data.get("entry")
    if not _relative_entry(entry):
        errors.append(f"{at}.entry 必须是插件目录内相对路径，且不含 ..")
    elif data.get("kind") in ("command", "editor") and not str(entry).lower().endswith(".exe"):
        errors.append(f"{at}.entry 对 command/editor 必须是 .exe")
    caps = _check_capabilities(data.get("capabilities", []), f"{at}.capabilities", errors)
    if data.get("settings_ui") is True and "settings.write" not in caps:
        errors.append(f"{at}.settings_ui=true 需要 settings.write")
    if "run_ui" in data:
        if not isinstance(data["run_ui"], bool):
            errors.append(f"{at}.run_ui 必须是布尔值")
        elif data["run_ui"] and not data.get("settings"):
            errors.append(f"{at}.run_ui=true 需要非空 settings")
    if "settings" in data:
        _check_settings(data["settings"], f"{at}.settings", errors)
    timeout = data.get("timeout_ms")
    if timeout is not None and (not _is_int(timeout) or not 1 <= timeout <= 1_800_000):
        errors.append(f"{at}.timeout_ms 必须落在 1..=1800000")
    args = data.get("args", [])
    if not isinstance(args, list) or any(not isinstance(item, str) for item in args):
        errors.append(f"{at}.args 必须是字符串数组")


def validate_manifest(data: Any, dir_name: str | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest 顶层必须是对象"]
    if data.get("schema") not in (1, 2):
        errors.append("schema 必须是 1 或 2")
    protocol = data.get("protocol")
    if not _is_int(protocol) or not 1 <= protocol <= 2:
        errors.append("protocol 必须落在 1..=2")
    for key in ("version", "min_host"):
        value = data.get(key)
        if not isinstance(value, str) or not VER_RE.fullmatch(value):
            errors.append(f"{key} 必须是数字点分版本")
    platforms = data.get("platforms")
    if not isinstance(platforms, list) or "windows-x64" not in platforms:
        errors.append("platforms 必须包含 windows-x64")
    if isinstance(data.get("id"), str) and dir_name is not None and data["id"] != dir_name:
        errors.append(f"id {data['id']!r} 与目录名 {dir_name!r} 不同")

    command_ids: list[str] | None = None
    if data.get("schema") == 2:
        commands = data.get("commands")
        if not isinstance(commands, list) or not commands:
            errors.append("schema=2 需要非空 commands 数组")
        else:
            command_ids = []
            for i, command in enumerate(commands):
                at = f"commands[{i}]"
                if not isinstance(command, dict):
                    errors.append(f"{at} 必须是对象")
                    continue
                _check_common(command, at, errors)
                cid = command.get("id")
                if isinstance(cid, str):
                    command_ids.append(cid)
            if len(set(command_ids)) != len(command_ids):
                errors.append("commands[].id 出现重复")
    elif data.get("schema") == 1:
        _check_common(data, "manifest", errors)
    errors.extend(validate_actions(data, str(data.get("id", "")), command_ids))
    return errors


def load_manifest(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [f"manifest 读取失败：{exc}"]
    return data, validate_manifest(data, path.parent.name)
