# seg_lookup.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Segment Quick Lookup: 세그 id 나 이름 키워드로 바로 조회 (화면 안에서, 파일 안 만듦).

- id 를 넣으면 이름, owner, 정의(DSL)
- 키워드를 넣으면 이름 검색 (모든 키워드 AND)
- 결과를 CSV, DSL 파일로 남기려면 '결과 폴더' 를 고르고 Lookup (CSV, DSL) 도구로 실행
"""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from core import aaread, settings, workspace
from core.ui import page_header

SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Segments | {root.name}", "Segment Quick Lookup",
                "세그 id 나 이름 키워드로 바로 봅니다. AA 를 읽기만 합니다.")
    if not (root / "segment_maker" / "aa_segment_lookup.py").exists():
        st.warning("이 작업 폴더에 segment_maker/aa_segment_lookup.py 가 없습니다.")
        return
    q = st.text_input("세그 id 또는 이름 키워드 (키워드는 쉼표로 여러 개, 모두 포함된 것만)", key="sl_q")
    lim = st.number_input("검색 최대 건수", 10, 2000, 200, 10, key="sl_lim")
    if not q.strip():
        dirs = workspace.lookup_dirs(root)
        if dirs:
            st.subheader("이 작업 폴더의 lookup 결과 폴더", divider="gray")
            st.dataframe(pd.DataFrame([{"폴더": d.name, "파일 수": sum(1 for _ in d.glob('*.csv'))} for d in dirs]),
                         hide_index=True, width="stretch")
            st.caption("새 결과 폴더로 저장하려면 Segments > Lookup (CSV, DSL) 화면의 LOOKUP_DIR 을 바꿔 실행하세요.")
        return
    ids = SEG_ID_RE.findall(q)
    try:
        with st.spinner("AA 조회 중..."):
            if ids:
                rows = [aaread.segment(str(root), i) for i in dict.fromkeys(ids)]
            else:
                kws = tuple(k.strip() for k in q.split(",") if k.strip())
                rows = aaread.search_segments(str(root), kws, int(lim))
    except Exception as e:  # noqa: BLE001
        st.error(f"조회 실패: {e}")
        return
    if not rows:
        st.info("결과가 없습니다.")
        return
    team = s["team"]
    me = s["me"]
    view = []
    for r in rows:
        oid = str(r.get("owner_id") or "")
        name = team.get(int(oid), r.get("owner_name", "")) if oid.isdigit() else r.get("owner_name", "")
        view.append({"id": r.get("segment_id", ""), "이름": r.get("name", ""), "owner": f"{name} ({oid})",
                     "내 세그": oid == str(me), "rsid": r.get("rsid", ""), "수정": r.get("modified", ""),
                     "오류": r.get("error", "")})
    df = pd.DataFrame(view)
    st.caption(f"{len(df)}건")
    st.dataframe(df, hide_index=True, width="stretch")
    st.download_button("CSV 받기", df.to_csv(index=False).encode("utf-8-sig"), "segment_quick_lookup.csv",
                       icon=":material/download:")
    if len(rows) <= 20:
        for r in rows:
            with st.expander(f"{r.get('name', '')} | {r.get('segment_id', '')}"):
                st.code(_dsl(root, r), language="text")
    if st.button("이 세그들을 팀원에게 공유하기", icon=":material/share:", key="sl_share") and team:
        st.session_state["share_ids"] = "\n".join(v["id"] for v in view if v["id"])
        from core.nav import go
        go("seg_share")


def _dsl(root, r: dict) -> str:
    if not r.get("definition"):
        return r.get("error") or "(정의 없음)"
    try:
        m = aaread.seg_module(root)
        return m.decompile_definition(r["definition"])
    except Exception as e:  # noqa: BLE001
        return f"(DSL 변환 실패: {e})"
