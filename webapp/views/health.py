# health.py
# 2026-12-23  Jonghyun Park w/ Claude
"""Health: 이 작업 폴더에서 도구를 돌릴 준비가 됐는지 점검.

- 도구 파일이 있는지, 버전 파일이 여러 개인지 (최신 1개만 두는 규칙)
- 예시 값(YOUR_ 등)이 남은 설정
- 인증 파일: 내 PC 에서 찾아 고르기, 도구 스크립트에 적용, 연결 확인. 필요한 파이썬 패키지
- local_settings.yaml (팀원 목록, 내 loginId)
- 중앙 스크립트보다 오래된 사본 (예전 방식 Workspace, lookup 사본)
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import streamlit as st

from core import aaread, authfile, fileedit, scriptmeta, settings, workspace
from core.paths import LOCAL_SETTINGS, TOOL_DIRS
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
    for t in BY_ID.values():
        if not t.folder:
            continue
        top, allv = scriptmeta.latest(root / t.folder, t.pattern)
        if not top:
            rows.append({"도구": t.title, "파일": "(없음)", "버전 파일 수": 0, "예시 값": "", "상태": "없음"})
            continue
        m = scriptmeta.read(top)
        ph = m.placeholders()
        stt = "오류" if m.error else ("예시 값" if ph else ("버전 여러 개" if len(allv) > 1 else "OK"))
        rows.append({"도구": t.title, "파일": f"{t.folder}/{top.name}", "버전 파일 수": len(allv),
                     "예시 값": ", ".join(ph), "상태": stt})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    auth_section(root)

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


def auth_section(root: Path):
    """AA 인증 json: 사람마다 경로가 달라 내 PC 에서 찾아 고른다 (2026-12-23)."""
    st.subheader("인증 파일", divider="gray")
    st.caption("AA API 인증 파일(json) 경로는 사람마다 다릅니다. 여기서 고르면 화면의 세그, 프로젝트 조회가 그 파일로 로그인하고, "
               "웹에서 실행하는 도구도 그 파일을 씁니다 (AA_AUTH_JSON 을 읽는 스크립트). 웹 밖에서 직접 실행할 때도 쓰려면 "
               "'도구 스크립트에도 적용' 으로 각 스크립트의 AUTH_JSON_PATH 줄을 바꾸세요. 고른 경로는 이 PC 의 내 Windows 계정에만 저장됩니다.")
    cur, src = authfile.chosen()
    files = authfile.scripts(root, TOOL_DIRS)
    vals = sorted({v for _, v in files})
    if cur:
        (st.success if Path(cur).is_file() else st.error)(f"고른 파일: {cur}  ({src})" + ("" if Path(cur).is_file() else "  - 파일이 없습니다"))
    elif vals and all(Path(v).is_file() for v in vals):
        st.success(f"도구 스크립트의 AUTH_JSON_PATH 를 씁니다: {', '.join(vals)}")
    else:
        st.warning("쓸 수 있는 인증 파일을 아직 고르지 않았습니다. 아래 '내 PC 에서 찾기' 로 고르세요.")
    if vals:
        st.dataframe(pd.DataFrame([{"도구 스크립트 값": v, "파일": "있음" if Path(v).is_file() else "없음",
                                    "스크립트 수": sum(1 for _, x in files if x == v)} for v in vals]),
                     hide_index=True, width="stretch")

    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    if c1.button("내 PC 에서 찾기", icon=":material/search:", key="auth_find"):
        with st.spinner("홈, 다운로드, 문서, 바탕화면, OneDrive 아래에서 찾는 중... (최대 30초)"):
            st.session_state["auth_cands"] = [str(p) for p in authfile.find_candidates()]
    c2.caption("이름에 auth 가 들어간 json 중 client_id, secret 이 있는 파일만 보여 줍니다 (내용은 표시하지 않음).")
    cands = st.session_state.get("auth_cands")
    if cands is not None and not cands:
        st.warning("찾지 못했습니다. 아래에 경로를 직접 붙여 넣으세요.")
    opts = list(dict.fromkeys(([cur] if cur else []) + (cands or [])))
    pick = st.selectbox("찾은 파일 (최근 수정 순)", opts, key="auth_pick") if opts else ""
    typed = st.text_input("또는 경로 직접 입력", key="auth_typed", placeholder=r"C:\Users\<내 계정>\...\aanalyticsact_auth.json")
    path = (typed or pick or "").strip().strip('"')
    to_fix = [p for p, v in files if v != path]
    b1, b2, b3, b4 = st.columns(4)
    if b1.button("이 파일로 저장", type="primary", disabled=not path, key="auth_save"):
        if not authfile.is_auth_json(Path(path)):
            st.error("AA 인증 파일이 아닙니다 (없는 파일이거나 client_id, secret 이 없음).")
        else:
            authfile.save(path)
            aaread.seg_auth.clear()
            aaread.proj_auth.clear()
            st.rerun()
    if b2.button(f"도구 스크립트에도 적용 ({len(to_fix)}개)", disabled=not (path and to_fix), key="auth_apply",
                 help="각 도구 스크립트 상단 AUTH_JSON_PATH 줄만 바꿉니다. 바꾸기 전 파일은 webapp/_backup 에 남습니다."):
        if not authfile.is_auth_json(Path(path)):
            st.error("AA 인증 파일이 아닙니다.")
        else:
            try:
                n = authfile.apply(to_fix, path, backup=fileedit.backup)
                st.success(f"스크립트 {n}개의 AUTH_JSON_PATH 를 바꿨습니다.")
            except (ValueError, OSError, RuntimeError) as e:
                st.error(str(e))
    if b3.button("연결 확인", key="auth_test"):
        try:
            aaread.seg_auth.clear()
            with st.spinner("AA 로그인 중..."):
                _, g = aaread.seg_auth(str(root))
            st.success(f"연결됐습니다 (global company id {g}).")
        except Exception as e:  # noqa: BLE001
            st.error(f"연결 실패: {e}")
    if cur and not cur.startswith("환경변수") and src != f"환경변수 {authfile.AUTH_ENV_VAR}" and \
            b4.button("고른 경로 지우기", key="auth_clear"):
        authfile.save("")
        aaread.seg_auth.clear()
        aaread.proj_auth.clear()
        st.rerun()
