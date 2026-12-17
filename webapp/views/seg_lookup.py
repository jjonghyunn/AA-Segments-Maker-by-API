# seg_lookup.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Segment Quick Lookup: 세그 id 나 이름 키워드로 바로 조회 (화면 안에서, 파일 안 만듦).

- id 를 넣으면 이름, owner, 정의(DSL)
- 키워드를 넣으면 이름 검색 (모든 키워드 AND)
- 아래쪽에서 lookup 작업 폴더를 만들고, 열고, 안의 파일을 본다
- 결과를 CSV, DSL 파일로 남기려면 Lookup (CSV, DSL) 화면에서 저장할 폴더를 골라 실행
"""
from __future__ import annotations

import re
from datetime import datetime

import pandas as pd
import streamlit as st

from core import aaread, settings, workspace
from core.lookupui import folder_row
from core.mdview import md_file
from core.ui import page_header

SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")


LOOKUP_EXTS = (".csv", ".dsl", ".txt", ".md")
LOOKUP_PREVIEW_ROWS = 500


def browse_lookup(root):
    """segment_maker/lookup* 결과 폴더를 골라 안의 파일을 보고 받는다."""
    dirs = workspace.lookup_dirs(root)
    st.subheader("lookup 작업 폴더", divider="gray")
    files_of = {d: sorted([p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in LOOKUP_EXTS],
                          key=lambda p: p.stat().st_mtime, reverse=True) for d in dirs}
    by = {workspace.lookup_label(root, d): d for d in dirs}
    if st.session_state.get("sl_dir") not in by:        # 작업 폴더를 바꿨거나 지워진 폴더
        st.session_state.pop("sl_dir", None)
    pick = folder_row(root, list(by), "sl_dir", "sl", "작업 폴더",
                      fmt=lambda n: f"{n}  ({len(files_of[by[n]])}개)")
    st.caption("용도별로 폴더를 나눠 둘 수 있습니다. 여기로 결과를 저장하려면 Segments > Lookup (CSV, DSL) 화면의 "
               "'저장할 폴더' 에서 고르세요.")
    if not pick:
        return
    d = by[pick]
    files = files_of[d]
    if not files:
        st.caption("이 폴더에는 볼 수 있는 파일(csv, dsl, txt, md)이 없습니다.")
        return
    df = pd.DataFrame([{"파일": str(p.relative_to(d)), "크기 KB": round(p.stat().st_size / 1024, 1),
                        "수정": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")} for p in files])
    sel = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun",
                       selection_mode="single-row", key=f"sl_files_{pick}")
    if not sel.selection.rows:
        st.caption("파일을 고르면 내용을 보여 줍니다.")
        return
    p = files[sel.selection.rows[0]]
    st.download_button("받기", p.read_bytes(), p.name, icon=":material/download:", key="sl_dl_file")
    if p.suffix.lower() == ".csv":
        try:
            st.dataframe(pd.read_csv(p, dtype=str, nrows=LOOKUP_PREVIEW_ROWS, encoding="utf-8-sig"), width="stretch")
        except Exception as e:  # noqa: BLE001
            st.error(f"미리보기 실패: {e}")
    elif p.suffix.lower() == ".md":
        md_file(p, "seglookup")
    else:
        st.code(p.read_text(encoding="utf-8", errors="replace")[:30000], language="text")


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Segments | {root.name}", "Segment Quick Lookup",
                "세그 id 나 이름 키워드로 바로 봅니다. AA 를 읽기만 합니다.")
    if not (root / "segment_maker" / "aa_segment_lookup.py").exists():
        st.warning("이 작업 폴더에 segment_maker/aa_segment_lookup.py 가 없습니다.")
        return
    q = st.text_input("세그 id 또는 이름 키워드  :gray[키워드는 쉼표로 여러 개, 모두 포함된 것만]", key="sl_q",
                      placeholder="예: [US], Visit   또는   s000000000_(세그 id)")
    lim = st.number_input("검색 최대 건수  :gray[이름 키워드로 찾을 때만]", 10, 2000, 200, 10, key="sl_lim")
    if not q.strip():
        browse_lookup(root)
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
