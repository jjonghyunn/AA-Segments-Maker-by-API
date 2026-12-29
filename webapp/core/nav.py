# nav.py
# 2026-12-29  Jonghyun Park w/ Claude
"""화면 이동. app.py 가 만든 st.Page 객체를 id 로 찾아 이동한다."""
from __future__ import annotations

import streamlit as st

PAGES: dict = {}


def to_edit(ids: list[str]) -> None:
    """고른 세그를 '고치기 / 되돌리기' 로 넘긴다. 버튼의 on_click 으로만 부른다 (이미 그린 '종류' 선택을 바꾸므로)"""
    from views.tool_page import VARIANT_PARENT
    group, label = VARIANT_PARENT["seg_edit"]
    st.session_state[f"vg_{group}"] = label
    st.session_state["se_task"] = "고치기"
    st.session_state["se_ids"] = "\n".join(ids)
    st.session_state["se_auto"] = True            # 넘어가자마자 지금 정의를 읽는다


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
