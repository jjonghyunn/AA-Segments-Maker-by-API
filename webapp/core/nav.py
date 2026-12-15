# nav.py
# 2026-12-15  Jonghyun Park w/ Claude
"""화면 이동. app.py 가 만든 st.Page 객체를 id 로 찾아 이동한다."""
from __future__ import annotations

import streamlit as st

PAGES: dict = {}


def go(page_id: str):
    p = PAGES.get(page_id)
    if p is not None:
        st.switch_page(p)
