#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent reverse check: every main/docs/**.md is registered or explicitly exempt.

This is a standalone experiment for F-09. It is NOT wired into build.ps1,
check_docs.py, the main build bats, or any shipped gate. Registering a document
in main/DOCS_MANIFEST.md is the normal fix; an exemption must be a narrow,
reviewable pattern below, never a blanket "docs/*" skip.

Usage:
    python tools/check_main_docs_registry.py
    python tools/check_main_docs_registry.py --selftest
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MAIN = ROOT / "main"
DOCS = MAIN / "docs"
MANIFEST = MAIN / "DOCS_MANIFEST.md"

ROW_MD = re.compile(r"`([^`]+\.md)`")

# 踩坑分册的登记簿用「-2 … -7」省略号只写了首尾两册；逐册补行会制造无意义的重复。
# 只豁免这一族，不豁免一般 docs/**。
EXEMPT = (
    re.compile(r"^docs/踩坑记录/踩坑记录(?:-[2-7])?\.md$"),
)


def rel_doc(path: Path, docs_root: Path) -> str:
    return path.relative_to(docs_root).as_posix()


def tracked_docs(docs_root: Path) -> list[Path]:
    if not docs_root.is_dir():
        return []
    return sorted(p for p in docs_root.rglob("*.md") if p.is_file())


def registered_docs(manifest: Path) -> set[str]:
    if not manifest.is_file():
        return set()
    text = manifest.read_text(encoding="utf-8", errors="replace")
    out: set[str] = set()
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cell = line.strip().strip("|").split("|", 1)[0].strip()
        m = ROW_MD.search(cell)
        if not m:
            continue
        rel = m.group(1).replace("\\", "/").lstrip("./")
        if rel.endswith(".md"):
            out.add(rel)
    return out


def is_exempt(rel: str) -> bool:
    return any(p.match(rel) for p in EXEMPT)


def check(docs_root: Path, manifest: Path) -> list[str]:
    if not manifest.is_file():
        return ["DOCS_MANIFEST.md 不存在（本查失明）"]
    docs = tracked_docs(docs_root)
    if not docs:
        return ["main/docs 下一份 .md 都没找到（本查失明）"]
    registered = registered_docs(manifest)
    if not registered:
        return ["DOCS_MANIFEST.md 没解析到 .md 登记项（本查失明）"]
    violations = []
    for doc in docs:
        rel = f"docs/{rel_doc(doc, docs_root)}"
        if rel not in registered and not is_exempt(rel):
            violations.append(f"{rel}: 未在 DOCS_MANIFEST.md 登记，且不在 EXEMPT 清单内")
    return violations


def selftest() -> int:
    cases: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        docs = root / "docs"
        docs.mkdir()
        manifest = root / "DOCS_MANIFEST.md"
        (docs / "a.md").write_text("a", encoding="utf-8")
        manifest.write_text("| 文件 | 何时更新 |\n| `docs/a.md` | 自检 |\n", encoding="utf-8")

        cases.append(("已登记文档不报", check(docs, manifest) == []))

        (docs / "b.md").write_text("b", encoding="utf-8")
        bad = check(docs, manifest)
        cases.append(("未登记文档要报", any("docs/b.md" in v for v in bad)))
        (docs / "b.md").unlink()

        manifest.write_text(
            "| 文件 | 何时更新 |\n| `docs/other.md` | 自检 |\n", encoding="utf-8"
        )
        cases.append(("登记簿漏项要报", any("docs/a.md" in v for v in check(docs, manifest))))
        manifest.write_text("| 文件 | 何时更新 |\n| `docs/a.md` | 自检 |\n", encoding="utf-8")

        pitfall = docs / "踩坑记录"
        pitfall.mkdir()
        (pitfall / "踩坑记录-3.md").write_text("x", encoding="utf-8")
        cases.append(("踩坑分册明确豁免不报", check(docs, manifest) == []))

        empty_registry = root / "empty_registry.md"
        empty_registry.write_text("| 文件 | 何时更新 |\n|---|\n", encoding="utf-8")
        cases.append(("空登记簿判失明", len(check(docs, empty_registry)) == 1))

        (pitfall / "踩坑记录-7.md").write_text("x", encoding="utf-8")
        cases.append(("踩坑分册上限内豁免不报", check(docs, manifest) == []))
        (pitfall / "踩坑记录-8.md").write_text("x", encoding="utf-8")
        cases.append((
            "踩坑分册越界要报",
            any("docs/踩坑记录/踩坑记录-8.md" in v for v in check(docs, manifest)),
        ))
        (pitfall / "踩坑记录-7.md").unlink()
        (pitfall / "踩坑记录-8.md").unlink()

        cases.append(("登记簿缺失判失明", len(check(docs, root / "missing.md")) == 1))
        empty = root / "empty"
        empty.mkdir()
        cases.append(("空 docs 判失明", len(check(empty, manifest)) == 1))

    failed = [name for name, ok in cases if not ok]
    for name, ok in cases:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    print(f"docs reverse selftest: {'ok' if not failed else 'FAILED ' + str(failed)}")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in argv:
        return selftest()
    violations = check(DOCS, MANIFEST)
    for v in violations:
        print(f" [x] {v}")
    registered = registered_docs(MANIFEST) if MANIFEST.is_file() else set()
    docs = tracked_docs(DOCS)
    print(
        f"docs reverse: {len(docs)} files, {len(registered)} registered entries, "
        f"violations: {len(violations)}"
    )
    if violations:
        print("hint: add a DOCS_MANIFEST.md row, or add a narrow EXEMPT pattern")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
