# tool_page.py
# 2026-12-15  Jonghyun Park w/ Claude
"""도구 화면 (등록표의 도구마다 같은 틀).

1. 어떤 파일을 실행하는지 (작업 폴더 / 최신 버전, 다른 버전 목록)
2. 주요 설정 상수 → 값을 바꾸면 그 값만 run_with --set 으로 넘김 (스크립트 파일은 그대로)
3. 입력 파일 편집 (CSV)
4. 인자 (체크박스 / 입력칸)
5. 실행 (write 는 미리보기 → 반영)
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from core import scriptmeta, settings
from core.fileedit import csv_editor, text_editor
from core.runpanel import next_steps, run_panel
from core.tools import BY_ID, Tool
from core.ui import chips, kind_chip, page_header


def resolve(tool: Tool, root: Path | None = None) -> tuple[Path | None, list[Path]]:
    root = root or settings.current_root()
    return scriptmeta.latest(root / tool.folder, tool.pattern)


def const_inputs(meta: scriptmeta.Meta, names: list[str], key: str) -> dict[str, str]:
    """상수 입력칸. 원래 글자와 달라진 것만 돌려준다 {이름: 새 값 글자}."""
    sets = {}
    for n in names:
        c = meta.consts.get(n)
        if not c:
            continue
        help_ = (c.comment or "") + (f"\n\n원래 값: {c.src[:300]}" if len(c.src) > 60 else "")
        label = n + ("  ⚠ 예시 값" if c.placeholder else "")
        multi = "\n" in c.src or len(c.src) > 90
        if c.literal and isinstance(c.value, bool):
            v = st.checkbox(label, value=c.value, key=f"c_{key}_{n}", help=help_ or None)
            if v != c.value:
                sets[n] = repr(v)
            continue
        if c.literal and isinstance(c.value, str) and not multi:
            v = st.text_input(label, value=c.value, key=f"c_{key}_{n}", help=help_ or None)
            if v != c.value:
                sets[n] = repr(v)
            continue
        if multi:
            v = st.text_area(label, value=c.src, key=f"c_{key}_{n}", help=help_ or None,
                             height=min(220, 40 + 22 * c.src.count("\n")))
        else:
            v = st.text_input(label, value=c.src, key=f"c_{key}_{n}", help=help_ or None)
        if v.strip() != c.src.strip():
            sets[n] = v.strip()
    return sets


def arg_inputs(meta: scriptmeta.Meta, tool: Tool, key: str) -> list[str]:
    out = []
    hide = {tool.apply_flag, "-h", "--help", *tool.hidden_args}
    args = [a for a in meta.args if a.name not in hide]
    if not args:
        return out
    flags = [a for a in args if a.action in ("store_true", "store_false")]
    vals = [a for a in args if a not in flags]
    if flags:
        cols = st.columns(min(4, len(flags)))
        for i, a in enumerate(flags):
            if cols[i % len(cols)].checkbox(a.name, key=f"a_{key}_{a.name}", help=a.help or None):
                out.append(a.name)
    for a in vals:
        h = (a.help or "") + (f"  (기본: {a.default})" if a.default not in (None, "") else "")
        if a.choices:
            v = st.selectbox(a.name, ["", *[str(x) for x in a.choices]], key=f"a_{key}_{a.name}", help=h or None)
        else:
            v = st.text_input(a.name + (" (여러 개는 공백으로)" if a.action == "append" or a.nargs in ("+", "*") else ""),
                              key=f"a_{key}_{a.name}", help=h or None)
        v = v.strip()
        if not v:
            continue
        if a.positional:
            out.append(v)
        elif a.action == "append":
            for x in v.split():
                out += [a.name, x]
        elif a.nargs in ("+", "*"):
            out += [a.name, *v.split()]
        else:
            out += [a.name, v]
    return out


def input_files(meta: scriptmeta.Meta, tool: Tool, sets: dict[str, str], script: Path, key: str) -> list[Path]:
    paths = []
    for n in tool.inputs:
        c = meta.consts.get(n)
        if not c:
            continue
        raw = sets.get(n)
        val = None
        if raw is not None:
            try:
                import ast
                val = ast.literal_eval(raw)
            except Exception:  # noqa: BLE001
                val = raw
        elif c.literal:
            val = c.value
        if not isinstance(val, str) or not val:
            continue
        p = Path(val)
        p = p if p.is_absolute() else script.parent / p
        paths.append(p)
        with st.expander(f"입력 파일 | {n} = {p.name}", expanded=False):
            if p.suffix.lower() == ".csv":
                if csv_editor(p, f"{key}_{n}"):
                    st.rerun()
                if "sites" in p.name.lower() and p.exists():
                    from core import safety
                    for lvl, msg in safety.check_sites(safety.read_sites(p)):
                        (st.error if lvl == "err" else st.warning)(msg)
            elif p.exists():
                text_editor(p, f"{key}_{n}")
            else:
                st.warning(f"파일이 없습니다: {p}")
    return paths


def render(tool_id: str):
    tool = BY_ID[tool_id]
    root = settings.current_root()
    page_header(f"{tool.menu} | {root.name}", tool.title, tool.note)
    script, versions = resolve(tool, root)
    if not script:
        st.warning(f"이 작업 폴더에 `{tool.folder}/{tool.pattern}` 가 없습니다. 사이드바에서 작업 폴더를 바꿔 보세요.")
        return
    meta = scriptmeta.read(script)
    if meta.error:
        st.error(f"스크립트를 읽지 못했습니다: {meta.error}")
        return
    chips_ = [(script.name, "info")]
    if len(versions) > 1:
        chips_.append((f"다른 버전 {len(versions) - 1}개", "mute"))
    st.markdown(kind_chip(tool.kind) + " ", unsafe_allow_html=True)
    chips(*chips_)
    if len(versions) > 1:
        names = [p.name for p in versions]
        pick = st.selectbox("실행할 버전", names, index=0, key=f"ver_{tool_id}")
        script = versions[names.index(pick)]
        meta = scriptmeta.read(script)
    if meta.doc:
        with st.expander("도구 설명 (스크립트 docstring)", expanded=False):
            st.markdown(meta.doc)
    ph = meta.placeholders()
    if ph:
        st.warning(f"스크립트에 아직 예시 값(YOUR_ 등)인 상수가 있습니다: {', '.join(ph)}. "
                   "아래에서 값을 넣어야 실행할 수 있습니다.", icon=":material/edit_note:")

    key = tool_id
    st.subheader("설정", divider="gray")
    main = [n for n in tool.fields if n in meta.consts]
    for n in ph:
        if n not in main:
            main.append(n)
    sets = const_inputs(meta, main, key)
    rest = [c.name for c in meta.user_consts() if c.name not in main]
    if rest:
        with st.expander(f"기타 설정 {len(rest)}개", expanded=False):
            sets.update(const_inputs(meta, rest, key))
    if sets:
        st.caption("바꾼 설정: " + ", ".join(sets) + "  (스크립트 파일은 그대로, 이번 실행에만 적용)")
    unresolved = [n for n in ph if n not in sets]
    in_paths = input_files(meta, tool, sets, script, key)

    args = []
    if [a for a in meta.args if a.name not in (tool.apply_flag, "-h", "--help")]:
        st.subheader("인자", divider="gray")
        args = arg_inputs(meta, tool, key)
        extra = st.text_input("추가 인자 (그대로 붙임)", key=f"x_{key}")
        if extra.strip():
            import shlex
            args += shlex.split(extra, posix=False)

    st.subheader("실행", divider="gray")
    if unresolved:
        st.error(f"예시 값이 남은 설정: {', '.join(unresolved)}", icon=":material/block:")
        return
    check = [str(meta.consts[n].src) for n in tool.project_consts if n in meta.consts and n not in sets]
    jid = run_panel(tool, script, sets, args, key, check_values=check, input_paths=in_paths)
    next_steps(jid)


def page_fn(tool_id: str):
    def _f():
        render(tool_id)
    _f.__name__ = f"tool_{tool_id}"
    return _f
