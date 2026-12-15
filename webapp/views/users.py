# users.py
# 2026-12-15  Jonghyun Park w/ Claude
"""AA Users: 회사 AA 사용자 목록(loginId, 이름, 이메일)을 검색한다.

- 목록은 utils/find_user_id.py 가 저장한 CSV 를 읽는다 (AA 를 매번 부르지 않음)
- '목록 새로 받기' 는 find_user_id.py 를 이메일 도메인 조건으로 돌려 utils/ 에 새 CSV 를 만든다
- 도메인 기본값은 local_settings.yaml 의 user_domain (비우면 전체 사용자)
- 결과 CSV 는 실명, loginId 가 들어 있어 repo 에 올리지 않는다 (타임스탬프 출력물)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from core import settings
from core.jobs import tool_cmd
from core.ui import jm, page_header, track

# ════ 화면 설정 ════
USER_CSV_GLOBS = ["utils/aa_users_*.csv", "utils/*_aa_id_*.csv", "*_aa_id_*.csv"]   # 새 이름이 먼저
NEW_CSV_NAME = "aa_users.csv"            # find_user_id 가 뒤에 _YYMMDD_HHMM 을 붙인다
SHOW_COLS = ["loginId", "fullName", "email", "login", "disabled", "팀원"]


def _csvs(root: Path) -> list[Path]:
    out = {p for g in USER_CSV_GLOBS for p in root.glob(g) if "/old/" not in p.as_posix()}
    return sorted(out, key=lambda p: p.stat().st_mtime, reverse=True)


@st.cache_data(show_spinner=False)
def _load(path: str, mtime: float) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    df["disabled"] = df["disabled"].str.lower().eq("true")
    return df


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Utils | {root.name}", "AA Users",
                "회사 AA 사용자의 loginId, 이름, 이메일을 찾습니다. owner, 공유 대상 id 를 확인할 때 씁니다.")
    files = _csvs(root)
    script = root / "utils" / "find_user_id.py"

    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    domain = c2.text_input("이메일 도메인", value=str(s.get("user_domain") or ""), key="us_domain", placeholder="예: example.com",
                           help="이 도메인 사용자만 받습니다. 비우면 회사 AA 전체 사용자. 기본값은 local_settings.yaml 의 user_domain")
    with c1:
        if files:
            pick = st.selectbox("목록 파일", files, format_func=lambda p: f"{p.name}  "
                                f"({datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d %H:%M})", key="us_file")
        else:
            pick = None
            st.info("저장된 사용자 목록이 없습니다. 아래 '목록 새로 받기' 를 눌러 주세요.")

    with st.expander("목록 새로 받기 (AA 에서 읽기만, 1분 정도)", expanded=not files):
        if not script.exists():
            st.warning("이 작업 폴더에 utils/find_user_id.py 가 없습니다.")
        else:
            args = (["--email", domain.strip()] if domain.strip() else ["--all"]) + ["--csv", NEW_CSV_NAME]
            st.caption(f"utils/{NEW_CSV_NAME[:-4]}_YYMMDD_HHMM.csv 로 저장됩니다. 실명, loginId 가 들어 있어 repo 에는 올리지 않습니다.")
            if st.button("목록 새로 받기", key="us_run"):
                st.session_state["us_job"] = jm().submit(
                    f"AA 사용자 목록 ({domain.strip() or '전체'})", tool_cmd(script, args=args), script.parent,
                    lane="read", tool="find_user", mode="run", watch_dirs=[script.parent])
            if st.session_state.get("us_job"):
                track(st.session_state["us_job"], height=180, key="us_track")

    if pick is None:
        return
    df = _load(str(pick), pick.stat().st_mtime)
    team = s["team"]
    df["팀원"] = df["loginId"].map(lambda x: "O" if x.isdigit() and int(x) in team else "")

    f1, f2, f3 = st.columns([3, 1, 1], vertical_alignment="bottom")
    q = f1.text_input("검색  :gray[이름, 이메일, loginId 일부]", key="us_q", placeholder="예: kim  또는  @example.com")
    show_off = f2.toggle("비활성 계정 포함", key="us_off")
    team_only = f3.toggle("팀원만", key="us_team")
    view = df
    if domain.strip():
        view = view[view["email"].str.lower().str.endswith("@" + domain.strip().lower().lstrip("@"))]
    if not show_off:
        view = view[~view["disabled"]]
    if team_only:
        view = view[view["팀원"] == "O"]
    if q.strip():
        k = q.strip().lower()
        hay = view[["loginId", "fullName", "email", "login"]].apply(lambda r: " ".join(r).lower(), axis=1)
        view = view[hay.str.contains(k, regex=False)]
    view = view.sort_values(["disabled", "email"], key=lambda c: c.str.lower() if c.dtype == object else c)
    st.caption(f"{len(view)}명 표시 | 파일 전체 {len(df)}명 (비활성 {int(df['disabled'].sum())}명)")
    st.dataframe(view[[c for c in SHOW_COLS if c in view.columns]], hide_index=True, width="stretch",
                 height=min(38 + 35 * max(len(view), 1), 560),
                 column_config={"loginId": st.column_config.TextColumn("loginId", help="owner.id, 공유 대상에 넣는 숫자"),
                                "disabled": st.column_config.CheckboxColumn("비활성")})
    st.download_button("표시된 목록 CSV 받기", view.drop(columns=["팀원"]).to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"aa_users_filtered_{datetime.now():%y%m%d_%H%M}.csv", mime="text/csv", key="us_dl")
