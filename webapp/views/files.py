# files.py
# 2026-12-15  Jonghyun Park w/ Claude
# updated: 2026-12-18 14:16 — '폴더 열기'를 open_in_file_manager 로(맥 겸용)
"""Files: 작업 폴더의 최근 결과 파일 보기, 받기, 탐색기로 열기."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from core import settings
from core.dslview import show_dsl
from core.mdview import md_file
from core.paths import open_in_file_manager
from core.ui import page_header

SUFFIXES = (".csv", ".xlsx", ".dsl", ".json", ".md", ".txt", ".log")
SKIP_PARTS = {"old", "__pycache__", "_jobs", "_backup", ".git"}
MAX_FILES = 300
PREVIEW_ROWS = 200


def scan(root: Path, days: int) -> list[Path]:
    cut = datetime.now().timestamp() - days * 86400
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_PARTS and not d.startswith(".") and "backup" not in d.lower()]
        for f in fns:
            if f.lower().endswith(SUFFIXES):
                p = Path(dp) / f
                try:
                    if p.stat().st_mtime >= cut:
                        out.append(p)
                except OSError:
                    continue
    out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return out[:MAX_FILES]


def render():
    root = settings.current_root()
    page_header(f"Files | {root.name}", "결과 파일", "최근에 생기거나 바뀐 파일입니다.")
    c1, c2 = st.columns([1, 3])
    days = c1.number_input("최근 며칠", 1, 90, 3, key="fl_days")
    q = c2.text_input("이름에 포함 (선택)", key="fl_q", placeholder="예: stack_data_extract")
    files = [p for p in scan(root, int(days)) if q.lower() in p.name.lower()]
    if not files:
        st.caption("해당 파일이 없습니다.")
        return
    df = pd.DataFrame([{"파일": str(p.relative_to(root)), "크기 KB": round(p.stat().st_size / 1024, 1),
                        "수정": datetime.fromtimestamp(p.stat().st_mtime).strftime("%m/%d %H:%M")} for p in files])
    sel = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun",
                       selection_mode="single-row", key="fl_tbl")
    if not sel.selection.rows:
        return
    p = files[sel.selection.rows[0]]
    c1, c2 = st.columns(2)
    c1.download_button("받기", p.read_bytes(), p.name, icon=":material/download:")
    if c2.button("폴더 열기 (탐색기)", icon=":material/folder_open:"):
        open_in_file_manager(p.parent)
    if p.suffix.lower() == ".csv":
        try:
            st.dataframe(pd.read_csv(p, dtype=str, nrows=PREVIEW_ROWS, encoding="utf-8-sig"), width="stretch")
        except Exception as e:  # noqa: BLE001
            st.error(f"미리보기 실패: {e}")
    elif p.suffix.lower() == ".md":
        md_file(p, "files")
    elif p.suffix.lower() == ".dsl":
        show_dsl(p.read_text(encoding="utf-8", errors="replace"), "files")
    elif p.suffix.lower() in (".txt", ".log", ".json"):
        st.code(p.read_text(encoding="utf-8", errors="replace")[:20000], language="text")
