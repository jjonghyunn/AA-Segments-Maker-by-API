# workspaces.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Workspaces: 추출을 프로젝트, 차수, 용도별 폴더로 나눠 관리.

- 목록: 새 방식(data_extract_ws/*) + 예전 방식(data_extract*, data_extract/<하위>)
- 새로 만들기 / 이전 차수에서 복제 (sites_input, currency 복사 + 바뀐 site 표시)
- site 별 '이번엔 뽑기' / '보류(이전 결과 복사)' 선택, 권역 단위 선택
- 추출 → (선택) 정제 를 한 묶음으로 실행 (앞 단계 실패 시 뒤 단계 취소)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from core import safety, scriptmeta, settings, sites, workspace
from core.fileedit import csv_editor
from core.jobs import tool_cmd
from core.tools import BY_ID
from core.ui import cmd_box, jm, page_header, track

EXTRACT = BY_ID["extract"]


def _ws_label(w: workspace.Workspace) -> str:
    tag = "새 방식" if w.kind == "new" else "예전 방식"
    return f"{w.name} | {tag}" + (f" | {w.project_id}" if w.project_id else "")


def _version_lag(w: workspace.Workspace, root: Path) -> str:
    if w.kind != "legacy" or not w.extract:
        return ""
    cen, _ = workspace.central(root)
    if not cen:
        return ""
    a, b = scriptmeta.version_of(w.extract.name), scriptmeta.version_of(cen.name)
    return f"이 폴더 스크립트 {w.extract.name} < 중앙 {cen.name}" if a and b and a < b else ""


def new_form(root: Path, wss: list[workspace.Workspace]):
    with st.form("ws_new"):
        st.markdown("**새 Workspace**")
        c1, c2 = st.columns(2)
        name = c1.text_input("이름 (예: performance 2nd cutoff 0105, prop check)")
        pid = c2.text_input("AA 프로젝트 id")
        note = st.text_input("메모")
        src = st.selectbox("sites_input, currency 를 가져올 곳", ["(data_extract 기본)"] + [w.name for w in wss])
        if st.form_submit_button("만들기", type="primary"):
            if not name.strip() or len(pid.strip()) != 24:
                st.error("이름과 24자리 프로젝트 id 를 넣어 주세요.")
                return
            if pid.strip() in settings.load()["block_projects"]:
                st.error("차단 목록 프로젝트입니다.")
                return
            cf = next((w for w in wss if w.name == src), None)
            try:
                w = workspace.create(root, name, pid.strip(), note, cf)
            except FileExistsError as e:
                st.error(str(e))
                return
            st.session_state["ws_pick"] = w.name
            st.toast(f"만들었습니다: {w.path}")
            st.rerun()


def site_table(w: workspace.Workspace, root: Path, wss: list[workspace.Workspace]) -> tuple[list[str], dict]:
    """site 별 이번에 뽑을지 / 보류할지. → (뽑을 site, {보류 site: 가져올 workspace})"""
    rows = safety.read_sites(w.sites) if w.sites and w.sites.exists() else []
    plan = sites.site_plan(rows, root)
    if not plan:
        return [], {}
    prev_names = [x.name for x in wss if x.path != w.path]
    prev_name = st.selectbox("비교, 보류 복사에 쓸 이전 Workspace", ["(없음)"] + prev_names, key=f"wsprev_{w.name}")
    prev = next((x for x in wss if x.name == prev_name), None)
    diff = {}
    if prev and prev.sites and prev.sites.exists():
        for d in workspace.sites_diff(safety.read_sites(prev.sites), rows):
            diff[d["site"]] = d["상태"]
    files = workspace.output_files(w)
    df = pd.DataFrame([{"뽑기": True, "보류": False, "site": p["site"], "권역": p["region"], "시간대": p["tz"],
                        "종료일": p["end"], "안전 추출(한국)": p["kst"].strftime("%m/%d %H:%M") if p["kst"] else "",
                        "이전 대비": diff.get(p["site"], ""),
                        "이번 결과": len(workspace.site_outputs(w, p["site"], files))} for p in plan])
    regions = sorted(df["권역"].unique())
    pick_r = st.multiselect("권역으로 고르기 (비우면 전체)", regions, key=f"wsreg_{w.name}")
    if pick_r:
        df["뽑기"] = df["권역"].isin(pick_r)
    if prev and st.toggle("이전 대비 바뀐 site 만 뽑기", key=f"wschg_{w.name}"):
        df["뽑기"] = df["이전 대비"].isin(["추가", "기간 변경"])
    ed = st.data_editor(df, hide_index=True, width="stretch", key=f"wsed_{w.name}",
                        disabled=[c for c in df.columns if c not in ("뽑기", "보류")])
    run_sites = ed[(ed["뽑기"]) & (~ed["보류"])]["site"].tolist()
    hold = {s: prev.name for s in ed[ed["보류"]]["site"].tolist()} if prev else {}
    if ed["보류"].any() and not prev:
        st.warning("보류하려면 이전 Workspace 를 골라야 합니다 (그 결과를 복사).")
    st.caption(f"이번에 뽑을 site {len(run_sites)}개 | 보류 {len(hold)}개")
    return run_sites, hold


def run_box(w: workspace.Workspace, root: Path, run_sites: list[str], hold: dict, wss):
    if not w.extract:
        st.error("실행할 extract_data 스크립트가 없습니다.")
        return
    if w.project_id in settings.load()["block_projects"]:
        st.error("차단 목록 프로젝트입니다.")
        return
    sets = workspace.extract_sets(w)
    args = []
    total = len(safety.read_sites(w.sites)) if w.sites and w.sites.exists() else 0
    if run_sites and len(run_sites) < total:
        for s in run_sites:
            args += ["--site", s]
    c1, c2 = st.columns(2)
    if c1.checkbox("미리 세기만 (--estimate, AA 데이터 안 받음)", key=f"wsest_{w.name}"):
        args.append("--estimate")
    workers = c2.number_input("동시 site 수 (--workers, 0 = 스크립트 기본)", 0, 8, 0, key=f"wswk_{w.name}")
    if workers:
        args += ["--workers", str(workers)]
    do_reshape = st.checkbox("추출 뒤 정제(RESHAPE)까지", value=bool(w.reshape), disabled=not w.reshape,
                             key=f"wsrs_{w.name}")
    cmd = tool_cmd(w.extract, sets, args)
    cmd_box(cmd, str(w.extract.parent))
    rs_cmd = None
    if do_reshape and w.reshape:
        rs_cmd = tool_cmd(w.reshape, workspace.reshape_sets(w, scriptmeta.read(w.reshape)), [])
        cmd_box(rs_cmd, str(w.reshape.parent))
    if not run_sites and not hold:
        st.info("뽑을 site 가 없습니다.")
        return
    if st.button("추출 실행", type="primary", key=f"wsrun_{w.name}", icon=":material/download:"):
        for s, src_name in hold.items():
            src = next((x for x in wss if x.name == src_name), None)
            if src:
                n = workspace.copy_hold(w, s, src)
                st.toast(f"{s}: 이전 결과 {len(n)}개 복사")
        if w.kind == "new":
            workspace.save_meta(w, hold=hold)
        chain = f"ws_{w.name}_{len(jm().list_jobs(limit=5))}"
        jid = None
        if run_sites:
            jid = jm().submit(f"추출 {w.name} ({len(run_sites)} site)", cmd, w.extract.parent, lane="read",
                              tool="extract", mode="run", chain=chain, watch_dirs=[w.output if w.kind == 'new' else w.path])
        if rs_cmd:
            rj = jm().submit(f"정제 {w.name}", rs_cmd, w.reshape.parent, lane="read", tool="reshape", mode="run",
                             chain=chain, after=jid, watch_dirs=[w.output if w.kind == "new" else w.path])
            jid = jid or rj
        st.session_state[f"wsjob_{w.name}"] = jid
    track(st.session_state.get(f"wsjob_{w.name}"), key=f"ws_{w.name}")


def render():
    root = settings.current_root()
    page_header(f"Extract | {root.name}", "Workspaces",
                "추출을 프로젝트, 차수, 용도(prop 체크 등)별 폴더로 나눠 둡니다. 새 방식 폴더는 스크립트 사본 없이 "
                "중앙 data_extract 스크립트를 이 폴더 설정으로 실행합니다.")
    wss = workspace.list_workspaces(root)
    with st.expander("새 Workspace 만들기 / 이전 차수에서 복제", expanded=not wss):
        new_form(root, wss)
    if not wss:
        return
    names = [w.name for w in wss]
    cur = st.session_state.get("ws_pick")
    idx = names.index(cur) if cur in names else 0
    pick = st.selectbox("Workspace", names, index=idx, format_func=lambda n: _ws_label(wss[names.index(n)]))
    st.session_state["ws_pick"] = pick
    w = wss[names.index(pick)]
    lag = _version_lag(w, root)
    if lag:
        st.warning(lag + ". 예전 방식 폴더는 그 폴더 스크립트를 그대로 실행합니다.", icon=":material/history:")
    st.caption(f"{w.path}" + (f" | {w.note}" if w.note else ""))
    t1, t2, t3 = st.tabs(["site 와 실행", "sites_input 편집", "결과 파일"])
    with t1:
        if w.kind == "legacy" and w.sites and not w.sites.exists():
            st.info("이 폴더에는 sites_input.csv 가 없습니다 (다른 방식으로 날짜를 만드는 폴더). "
                    "Extract > Extract Data 화면이나 터미널에서 실행하세요.")
        else:
            for lvl, msg in safety.check_sites(safety.read_sites(w.sites)) if w.sites and w.sites.exists() else []:
                (st.error if lvl == "err" else st.warning)(msg)
            run_sites, hold = site_table(w, root, wss)
            run_box(w, root, run_sites, hold, wss)
    with t2:
        if w.sites and w.sites.exists():
            if csv_editor(w.sites, f"ws_{w.name}"):
                st.rerun()
    with t3:
        out = w.output if w.output.exists() else w.path
        files = sorted(out.rglob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]
        st.dataframe(pd.DataFrame([{"파일": str(p.relative_to(w.path)), "크기 KB": round(p.stat().st_size / 1024, 1),
                                    "수정": pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC").tz_convert("Asia/Seoul")
                                    .strftime("%Y-%m-%d %H:%M")} for p in files]),
                     hide_index=True, width="stretch")
