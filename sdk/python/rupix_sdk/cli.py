"""SDK 命令行：插件目录诊断、自检、本地 stdio 探针。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from rupix_sdk.manifest import load_manifest, validate_manifest
from rupix_sdk.protocol import ProtocolError, encode_json, read_frame, write_frame
from rupix_sdk.selftest import main as selftest_main


def diagnose(directory: Path) -> list[str]:
    problems: list[str] = []
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        return [f"缺 {manifest_path.name}"]
    data, errors = load_manifest(manifest_path)
    problems.extend(errors)
    if isinstance(data, dict):
        for name in ("README.md", "HISTORY.md", "LICENSE"):
            if not (directory / name).is_file():
                problems.append(f"缺随包文件 {name}")
        entry = data.get("entry") if data.get("schema") == 1 else None
        if isinstance(data.get("commands"), list):
            entries = [cmd.get("entry") for cmd in data["commands"] if isinstance(cmd, dict)]
        else:
            entries = [entry]
        for item in entries:
            if isinstance(item, str) and not (directory / item).is_file():
                problems.append(f"入口文件不存在：{item}")
    return problems


def validate_manifest_file(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"清单读不出：{exc}"]
    return validate_manifest(data)


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="rupix-sdk")
    sub = parser.add_subparsers(dest="command", required=True)
    diag = sub.add_parser("diagnose", help="诊断一个未打包插件目录")
    diag.add_argument("directory", type=Path)
    check = sub.add_parser("validate-manifest", help="校验任意 manifest JSON 文件（含示例清单）")
    check.add_argument("file", type=Path)
    sub.add_parser("selftest", help="运行 SDK 自检")
    probe = sub.add_parser("probe-stdio", help="用 stdio 帧驱动一个 Python 插件脚本")
    probe.add_argument("script", type=Path)
    probe.add_argument("--request", type=Path, help="请求 JSON 文件；缺省用最小 run 请求")
    probe.add_argument("--timeout", type=float, default=30.0, help="探针子进程超时秒数（默认 30，与宿主默认 timeout_ms 对齐）")
    args = parser.parse_args(argv)

    if args.command == "selftest":
        return selftest_main()

    if args.command == "validate-manifest":
        problems = validate_manifest_file(args.file)
        if problems:
            for item in problems:
                print(f" [x] {item}")
            print(f"validate-manifest: {len(problems)} problem(s)")
            return 1
        print(f"validate-manifest: {args.file.as_posix()} ok")
        return 0

    if args.command == "diagnose":
        problems = diagnose(args.directory)
        if problems:
            for item in problems:
                print(f" [x] {item}")
            print(f"diagnose: {len(problems)} problem(s)")
            return 1
        print(f"diagnose: {args.directory.as_posix()} ok")
        return 0

    request: dict[str, Any] = {"protocol": 2, "id": "probe", "action": "run", "args": []}
    if args.request is not None:
        try:
            request = json.loads(args.request.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f" [x] 请求文件读不出：{exc}")
            return 1
    from io import BytesIO

    request_frame = BytesIO()
    write_frame(request_frame, encode_json(request))
    try:
        proc = subprocess.run(
            [sys.executable, str(args.script), "--rupix-local-stdio"],
            input=request_frame.getvalue(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=args.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        print(f" [x] 探针超时（{args.timeout:g}s）：{args.script}")
        if exc.stderr:
            print(exc.stderr.decode("utf-8", "replace")[:1000])
        return 1
    try:
        response = json.loads(read_frame(BytesIO(proc.stdout)).decode("utf-8"))
    except (ProtocolError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f" [x] 探针没收到合法帧：{exc}")
        err = proc.stderr.decode("utf-8", "replace")
        if err:
            print(err[:1000])
        return 1
    print(encode_json(response).decode("utf-8"))
    return 0 if isinstance(response, dict) and response.get("ok") else 3


if __name__ == "__main__":
    sys.exit(main())
