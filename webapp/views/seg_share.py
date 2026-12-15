# seg_share.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Segment Share: 세그 id 를 붙여 넣고 팀원에게 공유. 받는 사람은 팀원 목록에서만 고른다."""
from __future__ import annotations

import re

import streamlit as st

from core import settings
from core.paths import WEBAPP_DIR
from core.runpanel import run_panel
from core.tools import Tool
from core.ui import page_header

SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")
ACTION = WEBAPP_DIR / "actions" / "share_segments_by_id.py"
TOOL = Tool("seg_share", "Sharing", "Segment Share", "", "", "write", apply_flag="--apply")


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Sharing | {root.name}", "Segment Share",
                "세그 id 를 붙여 넣으면 아직 공유 안 된 팀원에게만 공유합니다. 다른 사람 owner 세그도 공유는 됩니다.")
    if not (root / "segment_share" / "add_segment_shares.py").exists():
        st.warning("이 작업 폴더에 segment_share/add_segment_shares.py 가 없습니다 (인증, 공유 함수를 거기서 씁니다).")
        return
    team = s["team"]
    if not team:
        st.error("팀원 목록이 비어 있습니다. webapp/local_settings.yaml 의 team 을 채워 주세요.")
        return
    if "share_ids" in st.session_state and "ss_ids" not in st.session_state:
        st.session_state["ss_ids"] = st.session_state.pop("share_ids")
    txt = st.text_area("세그 id  :gray[아무 형식으로 붙여 넣어도 id 만 골라냄]", key="ss_ids", height=160,
                       placeholder="예:\ns000000000_(세그 id)\nlookup CSV 내용, AA 주소를 통째로 붙여도 됩니다")
    ids = list(dict.fromkeys(SEG_ID_RE.findall(txt)))
    users = st.multiselect("공유할 팀원", list(team), default=list(team), key="ss_users",
                           format_func=lambda u: settings.team_label(u, team))
    st.caption(f"세그 {len(ids)}개 | 팀원 {len(users)}명")
    if not ids or not users:
        return
    sets = {"TOOL_ROOT": repr(str(root)), "SEGMENT_IDS_RAW": repr("\n".join(ids)),
            "SHARE_USER_IDS": repr([int(u) for u in users])}
    run_panel(TOOL, ACTION, sets, [], "ss", label=f"segment share {len(ids)}개", watch_dirs=[])
