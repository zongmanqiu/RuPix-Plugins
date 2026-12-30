"""manifest.actions 的独立校验与同一份声明的工具入参投影。"""
from __future__ import annotations

import re
from typing import Any

MAX_ACTIONS = 64
MAX_ID_LEN = 128
MAX_KEY_LEN = 64
MAX_LABEL_LEN = 120
MAX_CHOICES = 64

PARAM_TYPES = {"bool", "int", "choice", "text"}
INPUT_TYPES = {"image.rgba8", "selection.region", "text.utf8", "table.rows"}
OUTPUT_TYPES = {"text", "table", "image", "region", "json", "blob"}
EXECUTABLE_OUTPUTS = {"text", "table", "image"}
TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

_ACTION_KEYS = {"id", "version", "title", "description", "mode", "params", "inputs", "outputs"}
_PARAM_KEYS = {"key", "label", "type", "required", "default", "min", "max", "choices"}
_INPUT_KEYS = {"name", "type", "required", "max_pixels", "max_bytes"}
_OUTPUT_KEYS = {"type", "required", "multiple", "max_pixels", "max_bytes", "media_type"}


def _bad(errors: list[str], at: str, message: str) -> None:
    errors.append(f"{at}: {message}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _token(value: Any, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit and TOKEN_RE.fullmatch(value) is not None


def _action_id_ok(value: Any) -> bool:
    if not isinstance(value, str) or not value or len(value) > MAX_ID_LEN or "." not in value:
        return False
    prefix, suffix = value.rsplit(".", 1)
    return bool(prefix) and bool(suffix) and TOKEN_RE.fullmatch(value) is not None


def _reject_unknown(obj: Any, allowed: set[str], at: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        _bad(errors, at, "必须是对象")
        return
    unknown = sorted(set(obj) - allowed)
    if unknown:
        _bad(errors, at, f"出现未知字段 {', '.join(unknown)}")


def _optional_bool(obj: dict[str, Any], key: str, at: str, errors: list[str]) -> bool:
    value = obj.get(key, False)
    if value is None:
        return False
    if not isinstance(value, bool):
        _bad(errors, f"{at}.{key}", "必须是布尔值")
        return False
    return value


def _positive_int(obj: dict[str, Any], key: str, at: str, errors: list[str]) -> int | None:
    if key not in obj or obj[key] is None:
        return None
    value = obj[key]
    if not _is_int(value) or value <= 0:
        _bad(errors, f"{at}.{key}", "必须是正整数")
        return None
    return value


def _text(obj: dict[str, Any], key: str, at: str, errors: list[str], *, required: bool = True) -> str:
    value = obj.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        _bad(errors, f"{at}.{key}", "必须是字符串")
        return ""
    return value


def _check_param(param: Any, at: str, errors: list[str]) -> dict[str, Any]:
    _reject_unknown(param, _PARAM_KEYS, at, errors)
    if not isinstance(param, dict):
        return {}
    key = _text(param, "key", at, errors)
    if not _token(key, MAX_KEY_LEN):
        _bad(errors, f"{at}.key", f"只允许 ASCII 字母/数字/点/下划线/短横线（≤{MAX_KEY_LEN}）")
    label = _text(param, "label", at, errors)
    if not label or len(label) > MAX_LABEL_LEN:
        _bad(errors, f"{at}.label", f"长度必须 1..={MAX_LABEL_LEN} 字符")
    ty = _text(param, "type", at, errors)
    if ty not in PARAM_TYPES:
        _bad(errors, f"{at}.type", f"{ty!r} 不受支持（只认 {'/'.join(sorted(PARAM_TYPES))}）")
    _optional_bool(param, "required", at, errors)

    min_value = param.get("min")
    max_value = param.get("max")
    if min_value is not None or max_value is not None:
        if ty != "int":
            _bad(errors, at, "min/max 只能用于 int")
        elif (min_value is None) != (max_value is None):
            _bad(errors, at, "min/max 必须成对出现")
        elif not (_is_int(min_value) and _is_int(max_value)):
            _bad(errors, at, "min/max 必须是整数")
        elif min_value >= max_value:
            _bad(errors, at, "min/max 必须是整数且 min < max（与设置项判据一致）")

    choices = param.get("choices")
    if choices is not None:
        if ty != "choice":
            _bad(errors, f"{at}.choices", "只能用于 choice")
        elif not isinstance(choices, list) or not choices or len(choices) > MAX_CHOICES:
            _bad(errors, f"{at}.choices", f"长度必须 1..={MAX_CHOICES}")
        elif any(not isinstance(item, str) for item in choices):
            _bad(errors, f"{at}.choices", "只能放字符串")
        elif len(set(choices)) != len(choices):
            _bad(errors, f"{at}.choices", "出现重复值")
    if ty == "choice" and choices is None:
        _bad(errors, at, "choice 必须给非空 choices")

    if "default" in param and param["default"] is not None:
        default = param["default"]
        if ty == "bool" and not isinstance(default, bool):
            _bad(errors, f"{at}.default", "必须是布尔值")
        elif ty == "int" and not _is_int(default):
            _bad(errors, f"{at}.default", "必须是整数")
        elif ty == "int" and _is_int(default) and _is_int(min_value) and _is_int(max_value):
            if not min_value <= default <= max_value:
                _bad(errors, f"{at}.default", "不在 min/max 范围内")
        elif ty == "choice" and not (isinstance(default, str) and isinstance(choices, list) and default in choices):
            _bad(errors, f"{at}.default", "必须是 choices 中的一个")
        elif ty == "text" and not isinstance(default, str):
            _bad(errors, f"{at}.default", "必须是字符串")
    return param


def _check_input(item: Any, at: str, errors: list[str]) -> dict[str, Any]:
    _reject_unknown(item, _INPUT_KEYS, at, errors)
    if not isinstance(item, dict):
        return {}
    name = _text(item, "name", at, errors)
    if not _token(name, MAX_KEY_LEN):
        _bad(errors, f"{at}.name", "不是合法资源名")
    ty = _text(item, "type", at, errors)
    if ty not in INPUT_TYPES:
        _bad(errors, f"{at}.type", f"{ty!r} 不受支持")
    _optional_bool(item, "required", at, errors)
    _positive_int(item, "max_pixels", at, errors)
    _positive_int(item, "max_bytes", at, errors)
    return item


def _check_output(item: Any, at: str, errors: list[str]) -> dict[str, Any]:
    _reject_unknown(item, _OUTPUT_KEYS, at, errors)
    if not isinstance(item, dict):
        return {}
    ty = _text(item, "type", at, errors)
    if ty not in OUTPUT_TYPES:
        _bad(errors, f"{at}.type", f"{ty!r} 不受支持")
    _optional_bool(item, "required", at, errors)
    _optional_bool(item, "multiple", at, errors)
    _positive_int(item, "max_pixels", at, errors)
    _positive_int(item, "max_bytes", at, errors)
    media = item.get("media_type")
    if media is not None and (not isinstance(media, str) or len(media) > MAX_LABEL_LEN):
        _bad(errors, f"{at}.media_type", f"必须是 ≤{MAX_LABEL_LEN} 字符的字符串")
    return item


def validate_action(action: Any, package_id: str, at: str = "actions[0]") -> list[str]:
    errors: list[str] = []
    _reject_unknown(action, _ACTION_KEYS, at, errors)
    if not isinstance(action, dict):
        return errors
    action_id = _text(action, "id", at, errors)
    if not _action_id_ok(action_id):
        _bad(errors, f"{at}.id", "不符合命名空间 id 格式")
    elif not action_id.startswith(f"{package_id}.") or action_id == f"{package_id}.":
        _bad(errors, f"{at}.id", f"不在包 `{package_id}` 的命名空间内")
    version = action.get("version")
    if not _is_int(version) or version < 1:
        _bad(errors, f"{at}.version", "必须是 ≥1 的整数")
    title = _text(action, "title", at, errors, required=False)
    if title and len(title) > MAX_LABEL_LEN:
        _bad(errors, f"{at}.title", f"超过 {MAX_LABEL_LEN} 字符")
    description = _text(action, "description", at, errors, required=False)
    if len(description) > 2000:
        _bad(errors, f"{at}.description", "超过 2000 字符")
    mode = _text(action, "mode", at, errors)
    if mode not in ("once", "session"):
        _bad(errors, f"{at}.mode", f"{mode!r} 不受支持")

    for key, limit, checker in (
        ("params", 64, _check_param),
        ("inputs", 32, _check_input),
        ("outputs", 32, _check_output),
    ):
        value = action.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            _bad(errors, f"{at}.{key}", "必须是数组")
            continue
        if len(value) > limit:
            _bad(errors, f"{at}.{key}", f"最多 {limit} 条")
        seen: set[str] = set()
        for i, item in enumerate(value):
            result = checker(item, f"{at}.{key}[{i}]", errors)
            identity = result.get("key") or result.get("name") if key != "outputs" else None
            if identity is not None:
                if identity in seen:
                    _bad(errors, f"{at}.{key}", f"重复 {identity!r}")
                seen.add(identity)
    return errors


def validate_actions(root: Any, package_id: str, command_ids: list[str] | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(root, dict):
        return ["manifest 顶层必须是对象"]
    actions = root.get("actions")
    if actions is None:
        return []
    if not isinstance(actions, list):
        return ["actions 必须是数组"]
    if len(actions) > MAX_ACTIONS:
        errors.append(f"actions 最多 {MAX_ACTIONS} 条")
    seen: set[str] = set()
    for i, action in enumerate(actions):
        errors.extend(validate_action(action, package_id, f"actions[{i}]"))
        if isinstance(action, dict) and isinstance(action.get("id"), str):
            action_id = action["id"]
            if action_id in seen:
                errors.append(f"actions 出现重复 id `{action_id}`")
            seen.add(action_id)
            if command_ids is not None:
                suffix = action_id[len(package_id) + 1:] if action_id.startswith(f"{package_id}.") else ""
                owned = any(suffix == cid or suffix.startswith(f"{cid}.") for cid in command_ids)
                if not owned:
                    errors.append(f"actions[{i}] 的 id `{action_id}` 不落在任何已声明命令上")
    return errors


def tool_input_schema(action: dict[str, Any]) -> dict[str, Any]:
    """与宿主 core/action.rs::input_schema_json 同形状（type 用宿主原值，不擅自标准化）。"""
    properties: dict[str, Any] = {}
    required: list[str] = []
    for param in action.get("params", []) or []:
        ty = param.get("type")
        value: dict[str, Any] = {"type": ty, "title": param.get("label", "")}
        if ty == "int":
            if param.get("min") is not None:
                value["minimum"] = param["min"]
            if param.get("max") is not None:
                value["maximum"] = param["max"]
        elif ty == "choice":
            value["enum"] = list(param.get("choices", []))
        properties[param.get("key", "")] = value
        if param.get("required", False):
            required.append(param.get("key", ""))
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def executable_reasons(action: dict[str, Any]) -> list[str]:
    """只报告宿主当前已知的执行边界，不把规划中的能力说成可用。"""
    reasons: list[str] = []
    if action.get("mode") == "session":
        reasons.append("session 模式尚未实现，当前只执行 once 动作")
    for item in action.get("inputs", []) or []:
        if item.get("type") != "image.rgba8":
            message = "必填输入资源类型尚未通过命令行提供" if item.get("required") else "声明了尚未通过命令行提供的输入资源类型"
            reasons.append(message)
    for item in action.get("outputs", []) or []:
        if item.get("type") not in EXECUTABLE_OUTPUTS:
            reasons.append("声明了尚未实现的输出资源类型（仅支持 text/table/image）")
    return reasons
