# nav.py
# 2026-12-15  Jonghyun Park w/ Claude
"""화면 이동. app.py 가 만든 st.Page 객체를 id 로 찾아 이동한다."""
from __future__ import annotations

import streamlit as st

PAGES: dict = {}


def go(page_id: str):
    from views.tool_page import MODE_CHILD, SEG_CHILD, SEG_PAGE, VARIANT_PARENT   # 묶음 안의 도구면 묶음 화면으로 가서 그 종류를 고른다
    if page_id in SEG_CHILD:                                   # Segment Maker 안의 단계면 그 모드, 단계로
        st.session_state["seg_mode"], st.session_state["seg_step"] = SEG_CHILD[page_id]
        if page_id in VARIANT_PARENT:
            group, label = VARIANT_PARENT[page_id]
            st.session_state[f"vg_{group}"] = label
        page_id = SEG_PAGE
    if page_id in MODE_CHILD:                                  # 모드 도구면 그 화면으로 가서 모드를 고른다
        page_id, st.session_state["extract_mode"] = MODE_CHILD[page_id]
    if page_id in VARIANT_PARENT:
        group, label = VARIANT_PARENT[page_id]
        st.session_state[f"vg_{group}"] = label
        page_id = group
    p = PAGES.get(page_id)
    if p is not None:
        st.switch_page(p)
