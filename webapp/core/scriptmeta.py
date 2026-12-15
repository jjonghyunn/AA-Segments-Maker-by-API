# scriptmeta.py
# 2026-12-15  Jonghyun Park w/ Claude
"""스크립트를 실행하지 않고(AST) 읽어 화면에 필요한 정보를 뽑는다.

- 설명: 모듈 docstring 첫 단락
- 설정 상수: 맨 위 대문자 상수 (이름, 원래 값 글자, 값, 줄 끝 주석, 사용자 구역 여부)
  '내부 사용' 표시 줄 이후는 내부 상수로 본다
- 인자: argparse add_argument 정의 (이름, help, action, default, choices)
- placeholder: YOUR_*, your_aa_*, C:\\path\\to\\... 같은 값이 남았는지
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"YOUR_[A-Z_]+|your_aa_\w+|\\path\\to\\|/path/to/", re.I)
INTERNAL_MARK_RE = re.compile(r"내부\s*사용|internal", re.I)
SKIP_CONSTS = {"AUTH_JSON_PATH", "COMPANY_ID", "API_BASE", "SCRIPT_DIR"}


@dataclass
class Const:
    name: str
    src: str              # 원래 값 글자 그대로
    value: object         # 리터럴이면 값, 아니면 None
    literal: bool
    comment: str
    lineno: int
    user: bool            # 사용자 설정 구역
    is_path: bool

    @property
    def placeholder(self) -> bool:
        return bool(PLACEHOLDER_RE.search(self.src))


@dataclass
class Arg:
    flags: list[str]
    dest: str
    help: str = ""
    action: str = ""
    default: object = None
    choices: list | None = None
    nargs: str | None = None
    positional: bool = False
    metavar: str = ""

    @property
    def name(self) -> str:
        return self.flags[0]


@dataclass
class Meta:
    path: Path
    doc: str
    consts: dict[str, Const] = field(default_factory=dict)
    args: list[Arg] = field(default_factory=list)
    error: str = ""

    def user_consts(self) -> list[Const]:
        return [c for c in self.consts.values() if c.user and c.name not in SKIP_CONSTS and not c.name.startswith("_")]

    def placeholders(self, names: list[str] | None = None) -> list[str]:
        cs = self.consts.values() if names is None else [self.consts[n] for n in names if n in self.consts]
        return [c.name for c in cs if c.placeholder]

    def arg(self, flag: str) -> Arg | None:
        return next((a for a in self.args if flag in a.flags), None)


def _lit(node):
    try:
        return ast.literal_eval(node), True
    except Exception:  # noqa: BLE001
        return None, False


def read(path: Path) -> Meta:
    try:
        src = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(src)
    except Exception as e:  # noqa: BLE001
        return Meta(path=path, doc="", error=f"{type(e).__name__}: {e}")
    lines = src.splitlines()
    doc = (ast.get_docstring(tree) or "").strip()
    meta = Meta(path=path, doc=doc.split("\n\n")[0].strip())
    internal_from = None
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("#") and INTERNAL_MARK_RE.search(ln) and ("═" in ln or "─" in ln or "=" in ln):
            internal_from = i
            break
    for node in tree.body:
        name = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, vnode = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            name, vnode = node.target.id, node.value
        if not name or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name) or name in meta.consts:
            continue
        seg = ast.get_source_segment(src, vnode) or ""
        val, ok = _lit(vnode)
        line = lines[node.lineno - 1] if node.lineno - 1 < len(lines) else ""
        end_line = lines[node.end_lineno - 1] if node.end_lineno and node.end_lineno - 1 < len(lines) else line
        cm = end_line.split("#", 1)[1].strip() if "#" in end_line and not end_line.strip().startswith("#") else ""
        if not cm and node.end_lineno == node.lineno and "#" in line:
            cm = line.split("#", 1)[1].strip()
        if not cm:                                   # 바로 위 주석 줄 (최대 3줄)
            above, j = [], node.lineno - 2
            while j >= 0 and lines[j].strip().startswith("#") and len(above) < 3:
                t = lines[j].strip().lstrip("#").strip()
                if t and not set(t) <= set("─═=-─ "):
                    above.insert(0, t)
                j -= 1
            cm = " ".join(above)
        is_path = "Path(" in seg or " / " in seg or "__file__" in seg
        meta.consts[name] = Const(name=name, src=seg, value=val, literal=ok, comment=cm[:200], lineno=node.lineno,
                                  user=(internal_from is None or node.lineno < internal_from), is_path=is_path)
    seen = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add_argument" and n.args:
            flags = [a.value for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if not flags or flags[0] in seen:
                continue
            seen.add(flags[0])
            kw = {k.arg: k.value for k in n.keywords if k.arg}
            a = Arg(flags=flags, dest=flags[-1].lstrip("-").replace("-", "_"))
            if "dest" in kw:
                a.dest = _lit(kw["dest"])[0] or a.dest
            if "help" in kw:
                h, ok = _lit(kw["help"])
                a.help = h if ok and isinstance(h, str) else _help_text(kw["help"], meta, src)
            if "action" in kw:
                v, ok = _lit(kw["action"])
                a.action = v if ok else (ast.get_source_segment(src, kw["action"]) or "")
            if "default" in kw:
                a.default = _lit(kw["default"])[0]
            if "choices" in kw:
                a.choices = _lit(kw["choices"])[0]
            if "nargs" in kw:
                a.nargs = str(_lit(kw["nargs"])[0])
            if "metavar" in kw:
                m, ok = _lit(kw["metavar"])
                a.metavar = m if ok and isinstance(m, str) else ""
            a.positional = not flags[0].startswith("-")
            meta.args.append(a)
    return meta


def _help_text(node, meta: Meta, src: str) -> str:
    """f-string / 문자열 덧셈 help 를 글자로. {상수} 는 스크립트 상수 값으로 채운다"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _help_text(node.left, meta, src) + _help_text(node.right, meta, src)
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            elif isinstance(v, ast.FormattedValue):
                name = v.value.id if isinstance(v.value, ast.Name) else ""
                c = meta.consts.get(name)
                out.append(str(c.value) if c is not None and c.literal else "{" + (ast.get_source_segment(src, v.value) or "") + "}")
        return "".join(out)
    return ast.get_source_segment(src, node) or ""


def version_of(name: str) -> tuple:
    m = re.search(r"_v(\d+(?:\.\d+)*)", name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def latest(folder: Path, pattern: str) -> tuple[Path | None, list[Path]]:
    """pattern 에 맞는 파일 중 버전이 가장 높은 것 + 전체 목록 (old 폴더 제외)."""
    if not folder.exists():
        return None, []
    fs = [p for p in folder.glob(pattern) if p.is_file() and "old" not in p.parts[-2:-1]]
    if not fs:
        return None, []
    fs.sort(key=lambda p: (version_of(p.name), p.stat().st_mtime), reverse=True)
    return fs[0], fs
