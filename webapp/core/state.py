# state.py
# 2026-12-15  Jonghyun Park w/ Claude
"""앱 전체에서 하나만 쓰는 객체 (작업 실행기)."""
from __future__ import annotations

import streamlit as st

from .jobs import JobManager


@st.cache_resource
def job_manager() -> JobManager:
    return JobManager()
