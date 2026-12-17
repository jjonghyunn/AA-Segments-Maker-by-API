# seg_lookup.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Segment Lookup 화면의 '바로 보기': 세그 id 나 이름 키워드로 바로 조회하고, 필요하면 폴더에 저장.

- id 를 넣으면 이름, owner, 정의(DSL). 키워드를 넣으면 이름 검색 (모든 키워드 AND)
- '파일로 저장' 은 같은 조건으로 aa_segment_lookup.py 를 돌려 고른 폴더에 CSV, DSL 을 남긴다
- 아래쪽에서 lookup 작업 폴더를 만들고, 열고, 안의 파일을 본다
"""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from core import aaread, formmem, settings, workspace
from core.dslview import show_dsl
from core.lookupui import folder_row, result_files, show_files
from core.runpanel import run_panel
from core.tools import BY_ID
from core.ui import page_header

SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")


def lookup_folder(root, script, args: list[str] | None = None):
    """작업 폴더 고르기 + (조회했으면) 파일로 저장 + 폴더 안 파일"""
    by = {workspace.lookup_label(root, d): d for d in workspace.lookup_dirs(root)}
    by.setdefault(workspace.LOOKUP_DEFAULT, root / workspace.LOOKUP_PARENT / workspace.LOOKUP_DEFAULT)
    st.subheader("lookup 작업 폴더" + (" | 파일로 저장" if args else ""), divider="gray")
    mem = formmem.begin(script.parent, "seg_lookup_view")
    formmem.slot("sl_dir", workspace.LOOKUP_DEFAULT, "작업 폴더")
    if st.session_state.get("sl_dir") not in by:        # 작업 폴더를 바꿨거나 지워진 폴더
        st.session_state["sl_dir"] = workspace.LOOKUP_DEFAULT
    files_of = {n: result_files(d) for n, d in by.items()}
    pick = folder_row(root, sorted(by, key=lambda n: (n != workspace.LOOKUP_DEFAULT, n.lower())), "sl_dir", "sl",
                      "작업 폴더  :gray[용도별로 나눠 둘 수 있습니다]", fmt=lambda n: f"{n}  ({len(files_of[n])}개)")
    mem.finish()
    if args:
        st.caption("위와 같은 조건으로 다시 조회해 이 폴더에 CSV, DSL 파일로 남깁니다. 날짜, AA R/S 조건이 필요하면 "
                   "맨 위 종류에서 '조건으로 찾아 저장' 을 고르세요.")
        sets = {} if pick == workspace.LOOKUP_DEFAULT else {"LOOKUP_DIR": repr(str(by[pick]))}
        run_panel(BY_ID["seg_lookup_cli"], script, sets, args, "sl_save", run_label="이 폴더에 저장")
        files_of[pick] = result_files(by[pick])
    show_files(by[pick], files_of[pick], f"sl_{pick}")


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Segments | {root.name}", "Segment Lookup",
                "세그를 찾아 화면에서 바로 보고, 필요하면 폴더에 CSV, DSL 로 저장합니다. AA 를 읽기만 합니다.")
    script = root / "segment_maker" / "aa_segment_lookup.py"
    if not script.exists():
        st.warning("이 작업 폴더에 segment_maker/aa_segment_lookup.py 가 없습니다.")
        return
    q = st.text_input("세그 id 또는 이름 키워드  :gray[키워드는 쉼표로 여러 개, 모두 포함된 것만]", key="sl_q",
                      placeholder="예: [US], Visit   또는   s000000000_(세그 id)")
    lim = st.number_input("검색 최대 건수  :gray[이름 키워드로 찾을 때만]", 10, 2000, 200, 10, key="sl_lim")
    if not q.strip():
        lookup_folder(root, script)
        return
    ids = SEG_ID_RE.findall(q)
    try:
        with st.spinner("AA 조회 중..."):
            if ids:
                ids = list(dict.fromkeys(ids))
                rows, args = [aaread.segment(str(root), i) for i in ids], ids
            else:
                kws = tuple(k.strip() for k in q.split(",") if k.strip())
                rows = aaread.search_segments(str(root), kws, int(lim))
                args = ["--search", *kws, "--limit", str(int(lim))]
    except Exception as e:  # noqa: BLE001
        st.error(f"조회 실패: {e}")
        return
    if not rows:
        st.info("0건입니다. 조건에 맞는 세그가 없습니다.", icon=":material/search_off:")
        lookup_folder(root, script)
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
                show_dsl(_dsl(root, r), f"q_{r.get('segment_id', '')}")
    if st.button("이 세그들을 팀원에게 공유하기", icon=":material/share:", key="sl_share") and team:
        st.session_state["share_ids"] = "\n".join(v["id"] for v in view if v["id"])
        from core.nav import go
        go("seg_share")
    lookup_folder(root, script, args)


def _dsl(root, r: dict) -> str:
    if not r.get("definition"):
        return r.get("error") or "(정의 없음)"
    try:
        m = aaread.seg_module(root)
        return m.decompile_definition(r["definition"])
    except Exception as e:  # noqa: BLE001
        return f"(DSL 변환 실패: {e})"
