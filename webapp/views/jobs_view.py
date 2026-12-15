# jobs_view.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Jobs: 실행 중 / 대기 / 지난 작업과 로그, AA 반영 기록."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from core.jobs import STATUS_LABEL, elapsed
from core.paths import AUDIT_LOG
from core.ui import jm, page_header, track


def render():
    page_header("Jobs", "작업 기록", "화면을 닫아도 작업은 계속 돕니다. 여기서 로그를 이어서 봅니다.")
    t1, t2 = st.tabs(["작업", "AA 반영 기록"])
    with t1:
        jobs = jm().list_jobs(limit=200)
        if not jobs:
            st.caption("아직 작업이 없습니다.")
            return
        f = st.multiselect("상태", list(STATUS_LABEL), format_func=STATUS_LABEL.get, key="jb_f")
        rows = [j for j in jobs if not f or j["status"] in f]
        df = pd.DataFrame([{"id": j["id"], "상태": STATUS_LABEL.get(j["status"], j["status"]), "작업": j["label"],
                            "구분": j.get("mode", ""), "시작": j.get("started") or j["created"], "걸린 시간": elapsed(j),
                            "새 파일": len(j.get("outputs") or [])} for j in rows])
        sel = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun",
                           selection_mode="single-row", key="jb_tbl")
        pick = sel.selection.rows[0] if sel and sel.selection.rows else 0
        if rows:
            track(rows[pick]["id"], height=420, key="jobs")
    with t2:
        if not AUDIT_LOG.exists():
            st.caption("아직 AA 반영 기록이 없습니다.")
            return
        recs = [json.loads(x) for x in AUDIT_LOG.read_text(encoding="utf-8").splitlines() if x.strip()][::-1][:300]
        st.dataframe(pd.DataFrame([{"시각": r.get("ended"), "도구": r.get("tool"), "작업": r.get("label"),
                                    "결과": STATUS_LABEL.get(r.get("status"), r.get("status")),
                                    "세그 id": len(r.get("seg_ids") or []), "명령": r.get("cmd")} for r in recs]),
                     hide_index=True, width="stretch")
