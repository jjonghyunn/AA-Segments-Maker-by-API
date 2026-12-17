# lookupui.py
# 2026-12-17  Jonghyun Park w/ Claude
"""세그 lookup 작업 폴더 고르기 + 새로 만들기 + 탐색기로 열기 (Quick Lookup, Lookup 화면 공통)."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from . import workspace
from .ui import folder_button


def _create(root: Path, pick_key: str, key: str) -> None:
    ss = st.session_state
    try:
        d = workspace.create_lookup_dir(root, ss.get(f"lkn_{key}", ""), ss.get(f"lkm_{key}", ""))
    except (OSError, ValueError) as e:
        ss[f"lkmsg_{key}"] = (False, str(e))
        return
    ss[pick_key] = workspace.lookup_label(root, d)      # 만든 폴더를 바로 고른 상태로
    ss[f"lkn_{key}"] = ss[f"lkm_{key}"] = ""
    ss[f"lkmsg_{key}"] = (True, f"만들었습니다: {d.name}")


def folder_row(root: Path, labels: list[str], pick_key: str, key: str, title: str, fmt=str) -> str:
    """한 줄: 폴더 고르기 | 새 폴더 | 폴더 열기. 고른 이름(segment_maker 기준)을 돌려준다"""
    a, b, c = st.columns([4, 1.1, 1.1], vertical_alignment="bottom")
    pick = a.selectbox(title, labels, key=pick_key, format_func=fmt)
    with b.popover("새 폴더", icon=":material/create_new_folder:", width="stretch"):
        name = st.text_input("폴더 이름", key=f"lkn_{key}", placeholder="예: contents_check")
        st.text_input("메모 (선택)", key=f"lkm_{key}", placeholder="예: contents 세그 검수용",
                      help="적으면 새 폴더에 README.md 로 남습니다.")
        real = workspace.lookup_folder_name(name)
        st.caption(f"만들 위치: {workspace.LOOKUP_PARENT}/{real}" if real else "lookup_ 은 자동으로 붙습니다.")
        st.button("만들기", key=f"lkgo_{key}", type="primary", on_click=_create, args=(root, pick_key, key))
    folder_button(c, root / workspace.LOOKUP_PARENT / pick if pick else None, f"lkopen_{key}")
    msg = st.session_state.pop(f"lkmsg_{key}", None)
    if msg:
        (st.success if msg[0] else st.error)(msg[1])
    return pick
