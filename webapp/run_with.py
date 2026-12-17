# run_with.py
# 2026-12-15  Jonghyun Park w/ Claude
"""
공통 실행기: 스크립트 상단 설정 상수를 바꾼 채로 스크립트를 그대로 실행한다.

    python webapp/run_with.py <스크립트.py> [--set 이름=값 ...] [-- 스크립트 인자 ...]

예)
    python webapp/run_with.py panel_collapse/collapse_panel_tables.py --set PROJECT_ID=6a0b... -- --apply
    python webapp/run_with.py data_extract/extract_data_v5.1.py --set "OUTPUT_DIR=data_extract 1st/output" -- --site de

- 스크립트 파일은 고치지 않는다. 메모리에서만 상수 줄 바로 뒤에 새 값을 넣어 실행한다.
  그래서 그 상수로 만드는 다음 줄 값(예: RAW 문자열 → 목록)도 새 값으로 다시 계산된다.
- 값은 파이썬 리터럴로 읽는다 ("[1, 2]", "None", "True", "'문자'"). 리터럴이 아니면 문자열로 쓴다.
- 원래 값이 Path(...) 였던 상수는 새 값도 Path 로 감싼다. 상대 경로는 스크립트 폴더 기준.
- 다른 스크립트에서 import 한 상수도 바꿀 수 있다 (이름이 _DIR 등으로 끝나면 Path 로).
- 스크립트에 없는 상수 이름을 주면 실행하지 않고 멈춘다 (오타 방지).
- 작업 폴더는 스크립트 폴더로 바꾼다 (평소 그 폴더에서 실행하던 것과 같게).
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path


PATH_NAME_ENDS = ("_DIR", "_ROOT", "_FOLDER")


def _parse_value(raw: str):
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return raw


def _is_path_expr(src: str) -> bool:
    return "Path(" in src or " / " in src or "SCRIPT_DIR" in src or "__file__" in src


def build(script: Path, sets: list[tuple[str, str]]) -> ast.Module:
    src = script.read_text(encoding="utf-8-sig")
    tree = ast.parse(src, filename=str(script))
    where: dict[str, int] = {}
    imported: set[str] = set()
    for i, node in enumerate(tree.body):
        name = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            name = node.target.id
        if name and name not in where:        # 첫 정의 바로 뒤에 넣는다
            where[name] = i
        if isinstance(node, ast.ImportFrom):  # 다른 스크립트에서 가져온 상수 (예: LOOKUP_DIR)
            for al in node.names:
                nm = al.asname or al.name
                if nm.isupper() and nm not in where:
                    where[nm] = i
                    imported.add(nm)
    missing = [n for n, _ in sets if n not in where]
    if missing:
        raise SystemExit(f"[run_with] 스크립트에 없는 상수: {', '.join(missing)}  ({script.name})")
    inserts: dict[int, list[ast.stmt]] = {}
    for name, raw in sets:
        i = where[name]
        val = _parse_value(raw)
        if name in imported:                  # 원래 값의 글자를 볼 수 없어 이름으로 경로인지 정한다
            as_path = name.endswith(PATH_NAME_ENDS)
        else:
            as_path = _is_path_expr(ast.get_source_segment(src, tree.body[i].value) or "")
        if as_path and isinstance(val, str):
            p = Path(val)
            if not p.is_absolute():
                p = (script.parent / p).resolve()
            expr = f"__import__('pathlib').Path({str(p)!r})"
        else:
            expr = repr(val)
        stmt = ast.parse(f"{name} = {expr}  # run_with").body[0]
        inserts.setdefault(i, []).append(stmt)
    body = []
    for i, node in enumerate(tree.body):
        body.append(node)
        body.extend(inserts.get(i, []))
    tree.body = body
    ast.fix_missing_locations(tree)
    return tree


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    script = Path(argv[0]).resolve()
    rest = argv[1:]
    sets: list[tuple[str, str]] = []
    script_args: list[str] = []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            script_args = rest[i + 1:]
            break
        if a == "--set" and i + 1 < len(rest):
            name, _, raw = rest[i + 1].partition("=")
            sets.append((name.strip(), raw))
            i += 2
            continue
        script_args = rest[i:]          # '--' 없이 스크립트 인자가 바로 오는 경우
        break
    if not script.exists():
        raise SystemExit(f"[run_with] 스크립트 없음: {script}")
    tree = build(script, sets)
    for n, raw in sets:
        print(f"[run_with] {n} = {raw}")
    os.chdir(script.parent)
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *script_args]
    code = compile(tree, str(script), "exec")
    g = {"__name__": "__main__", "__file__": str(script), "__builtins__": __builtins__}
    exec(code, g)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
