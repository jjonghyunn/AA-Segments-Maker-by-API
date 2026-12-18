# schedule.py
# 2026-12-15  Jonghyun Park w/ Claude
# updated: 2026-12-18 14:16 — 맥/리눅스에서는 예약 화면을 안내만 하고 중단(sched.supported 가드)
"""Scheduled Extract: 자리를 비울 때 site / 권역별로 추출을 예약.

- site 별 '그 나라 종료일 다음 날 01:00' 을 한국 시간으로 보여 준다
  (00:00 은 데이터가 덜 쌓였을 수 있어 1시간 여유)
- 권역으로 묶으면 그 권역에서 가장 늦은 site 시각에 한 번 실행
- Windows 작업 스케줄러에 한 번 실행으로 등록. PC 가 켜져 있고 로그인 상태여야 함
- 놓친 시각은 PC 가 켜지는 즉시 실행. 결과는 로그 + (설정 시) 메일
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from core import projname, safety, sched, settings, sites, workspace
from core.jobs import tool_cmd
from core.paths import SCHED_DIR
from core.ui import page_header

MIN_LEAD = timedelta(minutes=5)


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Extract | {root.name}", "Scheduled Extract",
                "site 나 권역별로 추출을 예약합니다. 시각은 그 나라 종료일 다음 날 새벽 1시(한국 시간 환산)를 권장합니다.")
    if not sched.supported():
        st.info("예약(스케줄) 기능은 Windows 작업 스케줄러 전용이라 이 OS(맥/리눅스)에서는 쓸 수 없습니다. "
                "맥에서는 Workspaces 화면에서 추출을 직접 실행하세요.", icon=":material/info:")
        return
    st.info("PC 가 켜져 있고 Windows 에 로그인돼 있어야 실행됩니다. 놓친 시각은 PC 가 켜지는 즉시 실행합니다.",
            icon=":material/schedule:")
    t1, t2 = st.tabs(["새 예약", "등록된 예약"])
    with t1:
        new_schedule(root, s)
    with t2:
        registered(root)


def new_schedule(root: Path, s: dict):
    wss = [w for w in workspace.list_workspaces(root) if w.sites and w.sites.exists() and w.extract]
    if not wss:
        st.warning("sites_input.csv 가 있는 Workspace 가 없습니다. Workspaces 화면에서 먼저 만드세요.")
        return
    names = [w.name for w in wss]
    w = wss[names.index(st.selectbox(
        "Workspace", names, key="sc_ws",
        format_func=lambda n: n + (f" | {projname.label(p)}" if (p := wss[names.index(n)].project_id) else "")))]
    plan = sites.site_plan(safety.read_sites(w.sites), root)
    if not plan:
        st.info("sites_input 에 site 가 없습니다.")
        return
    df = pd.DataFrame([{"site": p["site"], "권역": p["region"], "시간대": p["tz"], "종료일": p["end"],
                        "안전 추출(한국)": p["kst"]} for p in plan])
    unk = df[df["안전 추출(한국)"].isna()]["site"].tolist()
    if unk:
        st.warning(f"시간대나 종료일을 모르는 site: {', '.join(unk)} (예약 시각 계산에서 빠짐)")
    unit = st.radio("묶는 단위", ["권역", "site", "전체 한 번"], horizontal=True, key="sc_unit")
    groups: dict[str, list[str]] = {}
    for p in plan:
        k = {"권역": p["region"], "site": p["site"], "전체 한 번": "all"}[unit]
        groups.setdefault(k, []).append(p["site"])
    rows = []
    for k, ss in groups.items():
        times = [p["kst"] for p in plan if p["site"] in ss and p["kst"]]
        at = max(times) if times else None
        rows.append({"예약": False, "묶음": k, "site": ", ".join(ss), "권장 시각(한국)":
                     at.strftime("%Y-%m-%d %H:%M") if at else "", "_n": len(ss)})
    ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", key=f"sc_ed_{unit}",
                        column_config={"_n": None,
                                       "권장 시각(한국)": st.column_config.TextColumn(help="바꿔도 됨 (YYYY-MM-DD HH:MM)")},
                        disabled=["묶음", "site"])
    do_reshape = st.toggle("추출 뒤 정제(RESHAPE)까지", value=bool(w.reshape), disabled=not w.reshape, key="sc_rs")
    mail = st.text_input("끝나면 결과 메일 받을 주소  :gray[비우면 메일 안 보냄]", value=s.get("mail_to", ""), key="sc_mail",
                         placeholder="예: name@example.com")
    picked = ed[ed["예약"]]
    if picked.empty:
        st.caption("예약할 묶음에 체크하세요.")
        return
    if st.button(f"{len(picked)}건 예약 등록", type="primary", icon=":material/alarm_add:"):
        now = datetime.now()
        for _, r in picked.iterrows():
            try:
                at = datetime.strptime(r["권장 시각(한국)"].strip(), "%Y-%m-%d %H:%M")
            except ValueError:
                st.error(f"{r['묶음']}: 시각 형식이 틀렸습니다.")
                continue
            if at < now + MIN_LEAD:
                st.error(f"{r['묶음']}: 이미 지났거나 너무 가까운 시각입니다 ({at:%m/%d %H:%M}). 지금 실행하려면 Workspaces 에서 바로 실행하세요.")
                continue
            ss = [x.strip() for x in r["site"].split(",")]
            args = []
            for x in ss:
                args += ["--site", x]
            steps = [(tool_cmd(w.extract, workspace.extract_sets(w), args), w.extract.parent)]
            if do_reshape and w.reshape:
                from core import scriptmeta
                steps.append((tool_cmd(w.reshape, workspace.reshape_sets(w, scriptmeta.read(w.reshape)), []),
                              w.reshape.parent))
            name = sched.safe_task_name(f"{w.name}_{r['묶음']}_{at:%m%d_%H%M}")
            cmdf = sched.write_cmd(name, steps, mail.strip())
            ok, msg = sched.register(root, name, at, cmdf)
            (st.success if ok else st.error)(f"{r['묶음']} → {at:%m/%d %H:%M} " + ("등록" if ok else f"실패: {msg}"))


def registered(root: Path):
    allp = st.toggle("모든 작업 폴더의 예약 보기", key="sc_all")
    key = ("all" if allp else str(root))
    if st.session_state.get("sc_tasks_key") not in (None, key):
        st.session_state.pop("sc_tasks", None)
    if st.button("예약 목록 불러오기 (10초 정도 걸림)", icon=":material/refresh:", key="sc_load"):
        with st.spinner("작업 스케줄러 조회 중..."):
            st.session_state["sc_tasks"] = sched.list_tasks(None if allp else root)
            st.session_state["sc_tasks_key"] = key
    if "sc_tasks" not in st.session_state:
        return
    tasks = st.session_state["sc_tasks"]
    if not tasks:
        st.caption("등록된 예약이 없습니다.")
        return
    for t in tasks:
        with st.expander(f"{t['name']} | 다음 실행 {t['next'] or '-'} | {t['state']}"):
            st.caption(f"{t['path']} | 마지막 결과 코드 {t['last_result']}")
            cmdp, logp = Path(t["cmd"]), Path(t["log"])
            if cmdp.exists():
                st.code(cmdp.read_text(encoding="utf-8", errors="replace"), language="bat")
            if logp.exists():
                st.code("\n".join(logp.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]),
                        language="text", height=240)
            if st.button("예약 삭제", key=f"del_{t['path']}{t['name']}", icon=":material/delete:"):
                ok, msg = sched.delete(t["path"], t["name"])
                st.toast("삭제했습니다." if ok else f"삭제 실패: {msg}")
                st.session_state.pop("sc_tasks_key", None)
                st.rerun()
    st.caption(f"실행 파일과 로그: {SCHED_DIR}")
