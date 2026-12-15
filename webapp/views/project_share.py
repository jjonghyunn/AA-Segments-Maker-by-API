# project_share.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Project Share / Owner (project_share_owner.py 를 화면에서).

규칙
- 받는 사람은 팀원 목록(local_settings.yaml 의 team)에서만 고른다. 직접 입력 없음
- owner 이관은 '내 프로젝트(owner == me)' 만. 남의 프로젝트가 하나라도 섞이면 반영 잠김
- 차단 목록(block_projects) project 는 아무것도 못 함
- 반영 직전에 owner + share 를 읽어 되돌리기 기록(_jobs/restore/*.json)을 남긴다
  되돌리기 = 같은 도구를 MODE=owner, NEW_OWNER_ID=<이전 owner> 로 다시 실행 (미리보기 → 반영)
  추가된 share 는 도구가 지우는 기능이 없어 기록만 보여 준다 (AA 화면에서 직접 해제)
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from core import aaread, projname, settings
from core.paths import RESTORE_DIR
from core.runpanel import run_panel
from core.tools import SPECIAL
from core.ui import jm, page_header
from views.tool_page import resolve

HEX24 = re.compile(r"\b[0-9a-f]{24}\b")


def parse_ids(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        for x in HEX24.findall(ln):
            if x not in out:
                out.append(x)
    return out


def write_restore(root: Path, ids: list[str], mode: str, new_owner: int | None, share_to: list[int]) -> dict:
    """반영 직전 상태 기록. 읽기 실패하면 예외 → 반영 안 함."""
    RESTORE_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for pid in ids:
        p = aaread.project(root, pid)
        rows.append({"id": pid, "name": p.get("name", ""), "owner_before": aaread.owner_id(p),
                     "shares_before": sorted(aaread.share_ids(root, p))})
    rec = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "root": str(root), "mode": mode,
           "new_owner": new_owner, "share_to": share_to, "projects": rows, "restored": False}
    f = RESTORE_DIR / f"{datetime.now():%y%m%d_%H%M%S}_project.json"
    f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"restore": str(f)}


def restore_list() -> list[tuple[Path, dict]]:
    if not RESTORE_DIR.exists():
        return []
    out = []
    for f in sorted(RESTORE_DIR.glob("*_project.json"), reverse=True)[:40]:
        try:
            out.append((f, json.loads(f.read_text(encoding="utf-8"))))
        except Exception:  # noqa: BLE001
            continue
    return out


def render():
    s = settings.load()
    root = settings.current_root()
    tool = SPECIAL["project_share"]
    page_header(f"Sharing | {root.name}", "Project Share / Owner",
                "AA 프로젝트(Workspace)를 팀원에게 공유하거나 owner 를 넘깁니다. 받는 사람은 팀원 목록에서만 고릅니다.")
    script, _ = resolve(tool, root)
    if not script:
        st.warning("이 작업 폴더에 project_share_owner/project_share_owner.py 가 없습니다.")
        return
    team = s["team"]
    if not team:
        st.error("팀원 목록이 비어 있습니다. webapp/local_settings.yaml 의 team 에 loginId 와 이름을 넣어 주세요.")
        return
    me = s["me"]
    tab_run, tab_restore = st.tabs(["공유 / 이관", "되돌리기 기록"])
    with tab_run:
        mode = st.radio("하는 일", ["share", "owner", "both"], horizontal=True, key="ps_mode",
                        format_func={"share": "공유만", "owner": "owner 이관만", "both": "owner 이관 + 공유"}.get)
        txt = st.text_area("프로젝트 id  :gray[한 줄에 하나, AA 주소를 통째로 붙여도 id 만 골라냄]", key="ps_ids", height=120,
                           placeholder="예:\nhttps://experience.adobe.com/...#/.../workspace/edit/(프로젝트 id 24자리)\n(프로젝트 id 24자리)")
        ids = parse_ids(txt)
        opts = list(team)
        new_owner = None
        share_to: list[int] = []
        c1, c2 = st.columns(2)
        if mode in ("owner", "both"):
            others = [u for u in opts if u != me] or opts
            new_owner = c1.selectbox("새 owner (팀원)", others, format_func=lambda u: settings.team_label(u, team),
                                     key="ps_owner")
        if mode in ("share", "both"):
            share_to = c2.multiselect("공유할 팀원", opts, default=opts, key="ps_share",
                                      format_func=lambda u: settings.team_label(u, team))
        if not ids:
            st.info("프로젝트 id 를 넣으면 지금 owner 와 공유 상태를 읽어 옵니다.")
            return
        blocked = [i for i in ids if i in s["block_projects"]]
        if blocked:
            st.error(f"차단 목록 프로젝트라 바꿀 수 없습니다: {', '.join(blocked)}", icon=":material/block:")
            return
        if st.button("지금 상태 읽기 (AA 조회)", key="ps_read", icon=":material/refresh:"):
            rows = []
            with st.spinner("AA 에서 읽는 중..."):
                for pid in ids:
                    try:
                        p = aaread.project(root, pid)
                        projname.remember(pid, p.get("name") or "(이름 없음)")
                        ow = aaread.owner_id(p)
                        sh = aaread.share_ids(root, p)
                        rows.append({"id": pid, "이름": p.get("name", ""), "owner": settings.team_label(ow, team),
                                     "내 프로젝트": ow == me, "_owner": ow,
                                     "공유 중 팀원": ", ".join(team.get(u, str(u)) for u in sorted(sh) if u in team),
                                     "추가될 공유": ", ".join(team[u] for u in share_to if u not in sh)})
                    except Exception as e:  # noqa: BLE001
                        rows.append({"id": pid, "이름": f"(읽기 실패) {e}"[:120], "owner": "", "내 프로젝트": False,
                                     "_owner": 0})
            st.session_state["ps_state"] = {"ids": ids, "rows": rows}
        stt = st.session_state.get("ps_state")
        if not stt or stt["ids"] != ids:
            st.caption("반영하려면 먼저 지금 상태를 읽어야 합니다.")
            return
        df = pd.DataFrame(stt["rows"])
        st.dataframe(df.drop(columns=["_owner"], errors="ignore"), width="stretch", hide_index=True)
        not_mine = [r["id"] for r in stt["rows"] if not r["내 프로젝트"]]
        if mode in ("owner", "both") and not_mine:
            st.error(f"owner 이관은 내 프로젝트만 할 수 있습니다. 내 것이 아닌 프로젝트: {', '.join(not_mine)}",
                     icon=":material/lock:")
            return
        sets = {"MODE": repr(mode), "TARGET_PROJECT_IDS_RAW": repr("\n".join(ids)), "NAME_KEYWORDS": "[]"}
        if new_owner:
            sets["NEW_OWNER_ID"] = str(int(new_owner))
        if mode in ("share", "both"):
            if not share_to:
                st.warning("공유할 팀원을 한 명 이상 고르세요.")
                return
            sets["SHARE_USER_IDS"] = repr([int(u) for u in share_to])
        jid = run_panel(tool, script, sets, [], "ps", check_values=ids,
                        before_apply=lambda: write_restore(root, ids, mode, new_owner, share_to),
                        label=f"project {mode} {len(ids)}개")
        if jid:
            m = jm().get(jid)
            if m and m.get("mode") == "apply" and m.get("status") == "done" and mode in ("owner", "both"):
                if st.button("반영 결과 확인 (owner 다시 읽기)", key="ps_verify"):
                    for pid in ids:
                        p = aaread.project(root, pid)
                        ok = aaread.owner_id(p) == int(new_owner)
                        st.write(("✅" if ok else "❌") + f" {pid} owner = {settings.team_label(aaread.owner_id(p), team)}")
    with tab_restore:
        recs = restore_list()
        if not recs:
            st.caption("아직 기록이 없습니다. 반영할 때마다 반영 직전 상태가 여기에 남습니다.")
            return
        for f, rec in recs:
            with st.expander(f"{rec['ts']} | {rec['mode']} | {len(rec['projects'])}개"
                             + (" | 되돌림" if rec.get("restored") else ""), expanded=False):
                st.dataframe(pd.DataFrame([{"id": p["id"], "이름": p["name"],
                                            "이전 owner": settings.team_label(p["owner_before"], team),
                                            "이전 공유": ", ".join(team.get(u, str(u)) for u in p["shares_before"])}
                                           for p in rec["projects"]]), hide_index=True, width="stretch")
                if rec.get("share_to"):
                    st.caption("이때 추가한 공유는 도구로 지울 수 없습니다. 필요하면 AA 화면에서 직접 해제하세요.")
                owner_changed = rec["mode"] in ("owner", "both")
                if owner_changed and not rec.get("restored"):
                    groups: dict[int, list[str]] = {}
                    for p in rec["projects"]:
                        groups.setdefault(int(p["owner_before"]), []).append(p["id"])
                    for ow, pids in groups.items():
                        st.markdown(f"**이전 owner {settings.team_label(ow, team)} 로 되돌리기** ({len(pids)}개)")
                        sets = {"MODE": "'owner'", "TARGET_PROJECT_IDS_RAW": repr("\n".join(pids)),
                                "NAME_KEYWORDS": "[]", "NEW_OWNER_ID": str(ow)}
                        rid = run_panel(tool, script, sets, [], f"rs_{f.stem}_{ow}", check_values=pids,
                                        label=f"되돌리기 owner → {ow} ({len(pids)}개)")
                        m = jm().get(rid) if rid else None
                        if m and m.get("mode") == "apply" and m.get("status") == "done":
                            rec["restored"] = True
                            f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
