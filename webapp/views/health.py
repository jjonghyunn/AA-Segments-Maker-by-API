# health.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Health: 이 작업 폴더에서 도구를 돌릴 준비가 됐는지 점검.

- 도구 파일이 있는지, 버전 파일이 여러 개인지 (최신 1개만 두는 규칙)
- 예시 값(YOUR_ 등)이 남은 설정
- 인증 파일 경로가 있는지, 필요한 파이썬 패키지
- local_settings.yaml (팀원 목록, 내 loginId)
- 중앙 스크립트보다 오래된 사본 (예전 방식 Workspace, lookup 사본)
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import streamlit as st

from core import scriptmeta, settings, workspace
from core.paths import LOCAL_SETTINGS
from core.tools import BY_ID
from core.ui import page_header

PACKAGES = ["aanalytics2", "requests", "pandas", "yaml", "openpyxl", "streamlit"]


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Health | {root.name}", "점검", "도구를 돌리기 전에 빠진 것, 예시 값, 오래된 사본을 확인합니다.")
    c1, c2, c3 = st.columns(3)
    c1.metric("local_settings.yaml", "있음" if LOCAL_SETTINGS.exists() else "없음 (예시 사용 중)")
    c2.metric("팀원", f"{len(s['team'])}명")
    c3.metric("내 loginId", s["me"] or "미설정")
    if not LOCAL_SETTINGS.exists():
        st.warning("webapp/local_settings.example.yaml 을 local_settings.yaml 로 복사해 값을 채우세요.")

    st.subheader("파이썬 패키지", divider="gray")
    st.write(" ".join(("✅ " if importlib.util.find_spec(p) else "❌ ") + p for p in PACKAGES))

    st.subheader("도구", divider="gray")
    rows = []
    auth_paths = set()
    for t in BY_ID.values():
        if not t.folder:
            continue
        top, allv = scriptmeta.latest(root / t.folder, t.pattern)
        if not top:
            rows.append({"도구": t.title, "파일": "(없음)", "버전 파일 수": 0, "예시 값": "", "상태": "없음"})
            continue
        m = scriptmeta.read(top)
        a = m.consts.get("AUTH_JSON_PATH")
        if a and a.literal and isinstance(a.value, str):
            auth_paths.add(a.value)
        ph = m.placeholders()
        stt = "오류" if m.error else ("예시 값" if ph else ("버전 여러 개" if len(allv) > 1 else "OK"))
        rows.append({"도구": t.title, "파일": f"{t.folder}/{top.name}", "버전 파일 수": len(allv),
                     "예시 값": ", ".join(ph), "상태": stt})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    st.subheader("인증 파일", divider="gray")
    for p in sorted(auth_paths):
        st.write(("✅ " if Path(p).exists() else "❌ 없음  ") + p)

    st.subheader("오래된 사본", divider="gray")
    cen, _ = workspace.central(root)
    lag = []
    for w in workspace.list_workspaces(root):
        if w.kind == "legacy" and w.extract and cen and "contents" not in w.extract.name:
            a, b = scriptmeta.version_of(w.extract.name), scriptmeta.version_of(cen.name)
            if a and b and a < b:
                lag.append({"폴더": w.name, "사본": w.extract.name, "중앙": cen.name})
    if lag:
        st.dataframe(pd.DataFrame(lag), hide_index=True, width="stretch")
        st.caption("예전 방식 폴더는 자기 사본을 실행합니다. 새 기능이 필요하면 새 방식 Workspace 로 옮기세요.")
    else:
        st.caption("중앙보다 오래된 extract 사본이 없습니다.")
