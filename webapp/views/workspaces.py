# workspaces.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Workspaces: 추출을 프로젝트, 차수, 용도별 폴더로 나눠 관리.

- 목록: data_extract_ws/* (중앙 스크립트로 실행) + data_extract*, data_extract/<하위> (그 폴더 스크립트로 실행)
- 폴더 스크립트가 중앙과 같은 도구의 예전 버전일 때만 "스크립트 예전 버전" 표시
- 새로 만들기 / 이전 차수에서 복제 (sites_input, currency 복사 + 바뀐 site 표시)
- site 별 '이번엔 뽑기' / '보류(이전 결과 복사)' 선택, 권역 단위 선택
- 추출 → (선택) 정제 를 한 묶음으로 실행 (앞 단계 실패 시 뒤 단계 취소)
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

from core import pcinfo, projname, registry, safety, scriptmeta, settings, sites, workspace
from core.fileedit import csv_editor
from core.jobs import tool_cmd
from core.tools import BY_ID
from core.ui import cmd_box, folder_button, jm, page_header, show_cmd, track

EXTRACT = BY_ID["extract"]


def _ws_label(w: workspace.Workspace, root: Path) -> str:
    """손볼 게 있을 때만 표시를 붙인다 (중앙 스크립트로 도는 폴더, 전용 스크립트 폴더는 이름만)."""
    lag = _version_lag(w, root)
    return f"{w.name}" + (f" | {projname.label(w.project_id)}" if w.project_id else "") + (" | 스크립트 예전 버전" if lag else "")


def _family(name: str) -> str:
    """버전 숫자를 뺀 스크립트 이름. 같은 도구끼리만 버전을 비교한다 (contents 같은 전용 변형은 따로)."""
    return re.sub(r"_v\d+(?:\.\d+)*", "_v", name)


def _version_lag(w: workspace.Workspace, root: Path) -> str:
    if w.kind != "legacy" or not w.extract:
        return ""
    cen, _ = workspace.central(root)
    if not cen or _family(w.extract.name) != _family(cen.name):
        return ""
    a, b = scriptmeta.version_of(w.extract.name), scriptmeta.version_of(cen.name)
    return f"이 폴더 스크립트 {w.extract.name} < 중앙 {cen.name}" if a and b and a < b else ""


def _supports(script: Path, flag: str) -> bool:
    try:
        return f'"{flag}"' in script.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def new_form(root: Path, wss: list[workspace.Workspace]):
    with st.form("ws_new"):
        st.markdown("**새 Workspace**")
        c1, c2 = st.columns(2)
        name = c1.text_input("이름", placeholder="예: performance 2nd cutoff 0105")
        pid = c2.text_input("AA 프로젝트 id", placeholder="AA 워크스페이스 주소의 /edit/ 뒤 24자리")
        note = st.text_input("메모", placeholder="예: 2차 cutoff, 매주 월요일 확인용")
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
            try:
                projname.fetch(root, w.project_id)
            except (Exception, SystemExit):  # noqa: BLE001  이름은 나중에 조회해도 된다
                pass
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
    if _supports(w.extract, "--estimate"):
        if c1.toggle("미리 세기만 (estimate)", key=f"wsest_{w.name}", help="얼마나 걸릴지만 재고 끝냅니다. 파일은 안 만듭니다."):
            args.append("--estimate")
    else:
        c1.caption("이 폴더 스크립트는 미리 세기(--estimate)를 지원하지 않습니다.")
    meta = scriptmeta.read(w.extract)
    c = meta.consts.get("SITE_WORKERS") if meta else None
    default = c.value if c is not None and isinstance(c.value, int) else 4

    def _measure():
        rec, why = pcinfo.recommend(default, jm())
        st.session_state[f"wswk_{w.name}"] = rec
        st.session_state[f"wswhy_{w.name}"] = (rec, why)

    st.session_state.setdefault(f"wswk_{w.name}", 0)
    workers = c2.number_input(f"동시 site 수  :gray[0 = 스크립트 기본 {default}]", 0, pcinfo.MAX_WORKERS,
                              key=f"wswk_{w.name}",
                              help="한 번에 같이 뽑는 site 수. 크면 빨라지지만 AA 가 요청 과다로 거절할 수 있습니다.")
    c2.button("이 PC 기준 권장값 넣기", key=f"wsmeasure_{w.name}", on_click=_measure,
              help="남은 메모리, CPU 수, 최근 추출 기록의 AA 거절(요청 과다)을 보고 권장값을 넣습니다. 1초 안쪽, AA 는 안 부릅니다.")
    if f"wswhy_{w.name}" in st.session_state:
        rec, why = st.session_state[f"wswhy_{w.name}"]
        c2.caption(f"권장 {rec}: " + " | ".join(why))
    workers = workers or 0
    if workers and workers != default:
        if _supports(w.extract, pcinfo.SITE_FLAG):
            args += [pcinfo.SITE_FLAG, str(workers)]
        else:
            c2.caption("이 폴더 스크립트는 동시 site 수 조절(--site-workers)을 지원하지 않아 무시합니다.")
    do_reshape = st.toggle("추출 뒤 정제(RESHAPE)까지", value=bool(w.reshape), disabled=not w.reshape,
                             key=f"wsrs_{w.name}")
    cmd = tool_cmd(w.extract, sets, args)
    rs_cmd = None
    if do_reshape and w.reshape:
        rs_cmd = tool_cmd(w.reshape, workspace.reshape_sets(w, scriptmeta.read(w.reshape)), [])
    if not run_sites and not hold:
        st.info("뽑을 site 가 없습니다.")
        return
    # 버튼 하나가 하는 일을 순서대로 먼저 보여 준다
    steps = []
    if hold:
        steps.append(f"이전 차수 결과 복사 ({len(hold)} site, AA 안 부름): " + ", ".join(hold))
    if run_sites:
        steps.append(f"추출 ({len(run_sites)} site{', 미리 세기만' if '--estimate' in args else ''}): "
                     + ", ".join(run_sites) + f"  → {w.extract.name}")
    if rs_cmd:
        steps.append(f"정제 (추출이 성공하면 이어서 자동 시작)  → {w.reshape.name}")
    st.markdown("**'실행' 을 누르면 이 순서로 진행됩니다**\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(steps, 1)))
    with st.expander(f"실행 명령 {1 + bool(rs_cmd)}개 (터미널에서 그대로 실행 가능)", expanded=False):
        st.caption("1. 추출")
        st.code(f'cd "{w.extract.parent}"\n' + show_cmd(cmd), language="bash")
        if rs_cmd:
            st.caption("2. 정제 (추출 뒤에)")
            st.code(f'cd "{w.reshape.parent}"\n' + show_cmd(rs_cmd), language="bash")
    label = "추출 + 정제 실행" if rs_cmd and run_sites else ("정제 실행" if rs_cmd else "추출 실행")
    if st.button(label, type="primary", key=f"wsrun_{w.name}", icon=":material/download:"):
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


def registry_tab(w: workspace.Workspace, wss: list[workspace.Workspace]):
    """site code 와 AA R/S 대응표 (추출 스크립트 옆 site_registry.py) 보기, 고치기."""
    p = registry.path_for(w.extract)
    if p is None:
        st.info("이 폴더의 추출 스크립트 옆에 site_registry.py 가 없습니다.")
        return
    try:
        rows = registry.read(p)
    except ValueError as e:
        st.error(str(e))
        return
    users = [x.name for x in wss if registry.path_for(x.extract) == p]
    st.caption(f"고치는 파일: {p}")
    if len(users) > 1:
        st.warning(f"이 파일은 Workspace {len(users)}개가 같이 씁니다: {', '.join(users)}. 고치면 모두 바뀝니다.",
                   icon=":material/group_work:")
    in_ws = []
    if w.sites and w.sites.exists():
        in_ws = list(dict.fromkeys(r.get("site_code", "").lower() for r in safety.read_sites(w.sites) if r.get("site_code")))
    known = {r["site_code"] for r in rows}
    miss = [sc for sc in in_ws if sc not in known and sc.replace("_", "") not in known]
    if miss:
        st.warning("표에 없어 AA R/S 를 이름으로 짐작하는 site: " + ", ".join(miss)
                   + ". 맞는지 확인하고 아래 표에 추가해 주세요.")
    df = pd.DataFrame(rows, columns=registry.COLS)
    df.insert(0, "이 폴더", df["site_code"].isin(in_ws))
    only = st.toggle("이 폴더 sites_input 의 site 만 보기", value=bool(in_ws), key=f"rg_only_{w.name}")
    if only and in_ws:
        st.caption("줄 추가, 삭제는 '이 폴더 site 만 보기' 를 끄고 하세요.")
    shown = df[df["이 폴더"]] if only and in_ws else df
    ed = st.data_editor(shown, hide_index=True, width="stretch", key=f"rg_ed_{w.name}_{only}",
                        num_rows="fixed" if only and in_ws else "dynamic",
                        disabled=["이 폴더"],
                        column_config={"이 폴더": st.column_config.CheckboxColumn("이 폴더", help="이 Workspace sites_input 에 있는 site"),
                                       "site_code": st.column_config.TextColumn("site code"),
                                       "subsidiary": st.column_config.TextColumn("법인"),
                                       "country": st.column_config.TextColumn("나라"),
                                       "rsid": st.column_config.TextColumn("AA R/S", required=True),
                                       "memo": st.column_config.TextColumn("메모", help="줄 끝 주석. 예: ~ 2026-05-18")})
    new = ed.drop(columns=["이 폴더"]).fillna("").to_dict("records")
    if only and in_ws:                                 # 숨긴 줄은 그대로 붙여서 저장
        new = df[~df["이 폴더"]].drop(columns=["이 폴더"]).to_dict("records") + new
    changes = registry.diff(rows, new)
    errs = registry.validate(new)
    for e in errs:
        st.error(e)
    if not changes:
        st.caption("바뀐 내용 없음")
        return
    st.markdown("**저장할 변경**\n\n" + "\n".join(f"- {c}" for c in changes))
    ok = st.checkbox("확인했습니다. 이 파일로 추출하는 모든 Workspace 에 적용됩니다.", key=f"rg_ok_{w.name}")
    if st.button("site_registry.py 저장", type="primary", disabled=bool(errs) or not ok, key=f"rg_save_{w.name}"):
        try:
            b = registry.write(p, new)
        except Exception as e:  # noqa: BLE001
            st.error(f"저장하지 않았습니다: {e}")
            return
        sites._registry.cache_clear()
        st.success(f"저장했습니다. 이전 판: {b}")
        st.rerun()


def render():
    root = settings.current_root()
    page_header(f"Extract | {root.name}", "Workspaces",
                "추출을 프로젝트, 차수, 용도(prop 체크 등)별 폴더로 나눠 둡니다. data_extract_ws 폴더는 스크립트 사본 없이 "
                "중앙 data_extract 스크립트를 이 폴더 설정으로 실행합니다.")
    wss = workspace.list_workspaces(root)
    with st.expander("새 Workspace 만들기 / 이전 차수에서 복제", expanded=not wss):
        new_form(root, wss)
    if not wss:
        return
    names = [w.name for w in wss]
    cur = st.session_state.get("ws_pick")
    idx = names.index(cur) if cur in names else 0
    c_ws, c_open = st.columns([5, 1], vertical_alignment="bottom")
    pick = c_ws.selectbox("Workspace", names, index=idx, format_func=lambda n: _ws_label(wss[names.index(n)], root),
                        help="data_extract_ws 아래 폴더는 data_extract 의 최신 추출, 정제 스크립트로 실행합니다. "
                             "예전에 만든 data_extract* 폴더는 그 폴더에 들어 있는 스크립트로 실행합니다. "
                             "그 스크립트가 중앙보다 예전 버전이면 '스크립트 예전 버전' 이 붙습니다.")
    st.session_state["ws_pick"] = pick
    w = wss[names.index(pick)]
    folder_button(c_open, w.path, f"wsopen_{w.name}")
    lag = _version_lag(w, root)
    if lag:
        st.warning(lag + ". 이 폴더는 그 폴더 스크립트로 실행해서, 중앙에서 고친 내용이 빠집니다. "
                   "새 기능, 고친 내용이 필요하면 새 Workspace 를 만들어 sites_input 을 가져가세요.",
                   icon=":material/history:")
    st.caption(f"{w.path}" + (f" | {w.project_id}" if w.project_id else "") + (f" | {w.note}" if w.note else ""))
    projname.name_line(root, w.project_id, f"ws_{w.name}")
    t1, t2, t4, t3 = st.tabs(["site 와 실행", "sites_input 편집", "AA R/S (site_registry)", "결과 파일"])
    with t1:
        if w.kind == "legacy" and w.sites and not w.sites.exists():
            st.info("이 폴더에는 sites_input.csv 가 없습니다 (다른 방식으로 날짜를 만드는 폴더). "
                    "Extract > Extract 화면이나 터미널에서 실행하세요.")
        else:
            for lvl, msg in safety.check_sites(safety.read_sites(w.sites)) if w.sites and w.sites.exists() else []:
                (st.error if lvl == "err" else st.warning)(msg)
            run_sites, hold = site_table(w, root, wss)
            run_box(w, root, run_sites, hold, wss)
    with t2:
        if w.sites and w.sites.exists():
            if csv_editor(w.sites, f"ws_{w.name}"):
                st.rerun()
    with t4:
        registry_tab(w, wss)
    with t3:
        out = w.output if w.output.exists() else w.path
        folder_button(st.columns([1, 5])[0], out, f"wsout_{w.name}")
        files = sorted(out.rglob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]
        st.dataframe(pd.DataFrame([{"파일": str(p.relative_to(w.path)), "크기 KB": round(p.stat().st_size / 1024, 1),
                                    "수정": pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC").tz_convert("Asia/Seoul")
                                    .strftime("%Y-%m-%d %H:%M")} for p in files]),
                     hide_index=True, width="stretch")
