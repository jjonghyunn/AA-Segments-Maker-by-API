# seg_edit.py
# 2026-12-30  Jonghyun Park w/ Claude
"""Segment Lookup 화면의 '고치기 / 되돌리기': 조회한 세그를 1개나 여러 개 고쳐 AA 에 반영하고, 기록으로 되돌린다.

- 고치기 전에 항상 AA 에서 지금 정의를 새로 읽는다 (lookup 파일은 예전 값일 수 있음)
- 계산은 core/segedit.py, 저장은 actions/edit_segments.py (미리보기 → 확인 → 반영은 다른 도구와 같은 run_panel)
"""
from __future__ import annotations

import copy
import json
import re

import pandas as pd
import streamlit as st

from core import aaread, complete, segdsl, segedit, settings
from core.paths import JOBS_DIR, RESTORE_DIR, WEBAPP_DIR
from core.runpanel import run_panel
from core.tools import Tool
from core.ui import jm, page_header, track

SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")
ACTION = WEBAPP_DIR / "actions" / "edit_segments.py"
PLAN_DIR = JOBS_DIR / "edits"
TOOL = Tool("seg_edit", "Segments", "Segment Edit", "", "", "write", apply_flag="--apply")
MAX_SEGS = 100                   # 한 번에 고칠 수 있는 세그 수
MAX_TEXTS = 20                   # 글로 고치기를 쓸 수 있는 세그 수 (넘으면 한꺼번에 바꾸기만)
OPEN_TEXTS = 1                   # 여러 개일 때 처음부터 펼쳐 둘 글 칸 수
OPEN_DIFFS = 5                   # 전 / 후 비교를 처음부터 펼쳐 둘 세그 수
TASKS = ["고치기", "되돌리기"]
SIDE_MAX = 3                     # DSL 비교 화면에서 고칠 때 한 줄에 놓는 세그 수
WAYS = ["글로 고치기", "한꺼번에 바꾸기"]
EDITOR_MAX_PX = 720              # 정의 글 칸의 최대 높이
HELP = """
| 하고 싶은 것 | 적는 법 |
|---|---|
| 값 하나 | `evar26 contains "banner"`, `evar40 = "home"`, `evar40 starts-with "de:"` |
| 값 여러 개 중 하나 | `evar26 contains-any-of ["a", "b"]`, `page in ("a", "b")` |
| 아닌 것 | `NOT evar26 contains "a"`, `evar26 not contains "a"`, `NOT ( ... )` |
| 값이 있는지, 이벤트가 있었는지 | `evar26 exists`, `event26 exists` |
| 묶기 | `( A OR B ) AND C` (AND 와 OR 를 같이 쓸 때는 괄호가 꼭 있어야 합니다) |
| 이름 붙은 컨테이너 | `'KV'!hit( ... )`, 범위는 hit / visit / visitor |
| 순서 | `visit( A THEN B )`, 사이 간격은 `visit( A THEN WITHIN 1 page THEN B )` |

대소문자는 AND, OR 같은 말과 변수 이름에서는 상관없고, 따옴표 안의 값은 적은 그대로 들어갑니다.

글자를 치면 후보가 뜨고 **Tab** 으로 넣습니다 (`st` → `starts-with`). 빈 자리에서 Tab 을 눌러도 그 자리에 쓸 수 있는 말이 나옵니다.
위아래 화살표로 고르고, Esc 로 닫습니다. 되돌릴 때는 Ctrl+Z.
"""
WHERE = {"value": "조건 값", "name": "이름", "description": "설명", "box": "컨테이너 이름"}
STATUS = {"applied": "반영됨", "applied_diff": "반영됨 (확인 필요)", "failed": "실패", "unknown": "확인 못 함", "pending": "실행 안 됨"}


def _lines(text: str) -> list[str]:
    return list(dict.fromkeys(x.strip() for x in text.splitlines() if x.strip()))


def _run(root, kind: str, items: list[dict], key: str, source: str = "") -> None:
    plan = segedit.write_plan(PLAN_DIR, kind, items, source)
    sets = {"TOOL_ROOT": repr(str(root)), "PLAN_FILE": repr(str(plan)), "RECORD_DIR": repr(str(RESTORE_DIR))}
    jid = run_panel(TOOL, ACTION, sets, [], key, input_paths=[plan], watch_dirs=[PLAN_DIR],
                    label=f"세그 {'되돌리기' if kind == 'restore' else '고치기'} {len(items)}개")
    m = jm().get(jid) if jid else None
    if m and m.get("mode") == "apply" and m.get("status") == "done":
        st.success("반영하고 다시 읽어 확인했습니다. 원래대로 돌리려면 맨 위 종류의 '고치기 / 되돌리기' 에서 '되돌리기' 를 고르세요. "
                   "더 고치려면 '지금 정의 읽기' 를 다시 누르세요.", icon=":material/check:")


def _clear_after_apply() -> None:
    """반영이 끝났으면 조회 캐시를 한 번 비운다 (조회 화면이 5분 동안 옛 값을 보여 주지 않게)"""
    done = st.session_state.setdefault("se_cleared", [])
    for k in [k for k in st.session_state if str(k).startswith("job_se")]:
        jid = st.session_state[k]
        m = jm().get(jid) if jid and jid not in done else None
        if m and m.get("mode") == "apply" and m.get("status") in ("done", "failed"):
            aaread.clear_segments()
            done.append(jid)


def _show_diffs(root, items: list[dict]) -> None:
    for i, it in enumerate(items):
        with st.expander(it["before"]["name"] or it["id"], expanded=i < OPEN_DIFFS):
            st.code("\n".join(segedit.diff(it["before"], it["after"])), language="diff")


# ─── 고치기 ───

def _tidy(key: str, definition: dict) -> None:
    """글을 줄 맞춰 다시 적는다 (뜻은 그대로)"""
    try:
        st.session_state[key] = segdsl.render(segdsl.build(st.session_state[key], definition))
    except segdsl.DslError:
        pass                                          # 틀린 곳은 화면에 이미 나와 있다


def _direct(seg: dict) -> dict:
    """세그 1개: 이름, 설명, 정의를 글로"""
    k = f"{seg['id']}_{st.session_state['se_load']}"
    out = copy.deepcopy(seg)
    out["name"] = st.text_input("이름", seg["name"], key=f"se_n_{k}").strip()
    out["description"] = st.text_area("설명", seg["description"], key=f"se_d_{k}", height=80)
    if not out["name"]:
        raise segedit.EditError("이름이 비어 있습니다")
    try:
        text = segdsl.render(seg["definition"])
    except segdsl.DslError as e:
        st.info(str(e))
        text = ""
    if not text or st.toggle("정의 JSON 으로 고치기  :gray[글로 안 되는 것만]", key=f"se_j_{k}"):
        txt = st.text_area("정의 JSON", json.dumps(seg["definition"], ensure_ascii=False, indent=1), key=f"se_jt_{k}", height=420)
        try:
            out["definition"] = json.loads(txt)
        except ValueError as e:
            raise segedit.EditError(f"JSON 형식이 틀렸습니다: {e}") from e
        if not isinstance(out["definition"], dict) or not out["definition"].get("container"):
            raise segedit.EditError("정의 JSON 에 container 가 없습니다")
        return out
    key = f"se_q_{k}"
    st.session_state.setdefault(key, text)
    txt = st.text_area("정의  :gray[띄어쓰기, 줄바꿈은 몇 개든 같습니다. Tab 은 자동완성, 다 고치면 Ctrl+Enter]", key=key,
                       height=min(max(19 * text.count("\n") + 60, 160), EDITOR_MAX_PX))
    if "{{" in text:
        st.caption("{{1 ...}} 은 글로 풀 수 없는 조건(날짜 범위 등)입니다. 그대로 두면 원본대로 들어갑니다.")
    st.button("줄 맞추기", key=f"se_tidy_{k}", icon=":material/format_align_left:", on_click=_tidy, args=(key, seg["definition"]))
    out["definition"] = segdsl.build(txt, seg["definition"])
    return out


def _bulk_form(segs: list[dict]):
    """입력 칸을 그리고, 세그 1개를 고치는 함수를 돌려준다"""
    with st.container(border=True):
        st.markdown("**찾아 바꾸기**  :gray[대소문자 구분]")
        a, b, c = st.columns([2, 2, 2])
        find = a.text_input("찾을 글자", key="se_find")
        new = b.text_input("바꿀 글자", key="se_new")
        where = c.multiselect("바꿀 곳", list(WHERE), default=["value"], format_func=WHERE.get, key="se_where")
    with st.container(border=True):
        st.markdown("**조건 값 추가 / 삭제**")
        found: dict[tuple[str, str], list[int]] = {}
        boxes: dict[tuple[str, str], list[str]] = {}
        for s in segs:
            seen = set()
            for x in segedit.leaves(s["definition"]):
                if x.key not in ("str", "list"):
                    continue
                k = (x.var, x.func)
                n = found.setdefault(k, [0, 0])
                n[1] += 1
                n[0] += k not in seen
                seen.add(k)
                if x.box not in boxes.setdefault(k, []):
                    boxes[k].append(x.box)
        a, b = st.columns(2)
        cond = a.selectbox("조건", sorted(found), index=None, key="se_cond", placeholder="변수와 조건 고르기",
                           format_func=lambda k: f"{k[0]}  {k[1]}  (세그 {found[k][0]}개, {found[k][1]}곳)")
        pick = b.multiselect("컨테이너  :gray[안 고르면 모두]", boxes.get(cond, []), key="se_box", disabled=not cond,
                             format_func=lambda x: x or "(이름 없음)",
                             help="같은 조건이 여러 컨테이너에 있으면 모든 곳에 들어갑니다. 한 곳만 고치려면 여기서 고르세요.")
        a, b = st.columns(2)
        add = _lines(a.text_area("추가할 값  :gray[한 줄에 하나]", key="se_add", height=100, disabled=not cond))
        rem = _lines(b.text_area("삭제할 값  :gray[한 줄에 하나, 글자가 모두 같은 것]", key="se_rem", height=100, disabled=not cond))
    note = st.text_input("설명에 한 줄 추가", key="se_note", placeholder="예: 261229 신규 배너 조건 추가")

    def apply(s: dict) -> tuple[dict, list[str]]:
        out, msgs = segedit.replace_text(s, find, new, set(where))[0], []
        if cond and (add or rem):
            out, _, msgs = segedit.edit_values(out, *cond, set(pick), add, rem)
        only_note = not find and not (cond and (add or rem))
        if note.strip() and (only_note or not segedit.same(out, s)):      # 다른 것도 바꿀 때는 실제로 바뀐 세그에만 적는다
            out["description"] = (out["description"].rstrip() + "\n" + note.strip()).strip()
        return out, msgs
    return apply


def _edit(root, s: dict) -> None:
    txt = st.text_area("고칠 세그 id  :gray[조회 결과에서 '고른 세그 고치기' 를 누르면 채워집니다]", key="se_ids", height=90,
                       placeholder="s000000000_(세그 id)")
    ids = list(dict.fromkeys(SEG_ID_RE.findall(txt)))
    if len(ids) > MAX_SEGS:
        st.error(f"한 번에 {MAX_SEGS}개까지 고칠 수 있습니다. 지금 {len(ids)}개입니다.")
        return
    _edit_ids(root, s, ids)


def edit_here(ids: list[str]) -> None:
    """DSL 비교 화면 안에서 고른 세그를 나란히 놓고 고친다"""
    _clear_after_apply()
    st.caption("파일이 아니라 AA 의 지금 정의를 읽어 고칩니다. 반영해도 이 DSL 파일은 그대로입니다 (새로 조회하면 새 파일이 생깁니다).")
    _edit_ids(settings.current_root(), settings.load(), ids, side=True)


def _used_vars(segs: list[dict]) -> list[str]:
    """세그들이 쓰는 변수, 많이 쓰는 것부터"""
    n: dict[str, int] = {}

    def walk(x):
        if isinstance(x, dict):
            if x.get("func") in ("attr", "event") and isinstance(x.get("name"), str):
                v = segdsl.short(x["name"])
                n[v] = n.get(v, 0) + 1
            x = list(x.values())
        if isinstance(x, list):
            for y in x:
                walk(y)
    walk([s["definition"] for s in segs])
    return sorted(n, key=lambda v: -n[v])


def _spots(segs: list[dict], side: bool) -> list:
    """글 칸을 놓을 자리: 1개면 그대로, 비교 화면이면 좌우로, 아니면 접는 칸"""
    if len(segs) == 1:
        return [st.container()]
    if not side:
        return [st.expander(r["name"] or r["id"], expanded=i < OPEN_TEXTS) for i, r in enumerate(segs)]
    wide = min(len(segs), SIDE_MAX)
    return [c for a in range(0, len(segs), SIDE_MAX) for c in st.columns(wide)][:len(segs)]


def _edit_ids(root, s: dict, ids: list[str], side: bool = False) -> None:
    auto = st.session_state.pop("se_auto", False)
    if (st.button("지금 정의 읽기 (AA 조회)", key="se_read", icon=":material/refresh:", disabled=not ids) or auto) and ids:
        with st.spinner(f"AA 에서 {len(ids)}개 읽는 중..."):
            try:
                st.session_state["se_state"] = {"ids": ids, "rows": aaread.fetch_segments(root, ids)}
            except Exception as e:  # noqa: BLE001
                st.error(f"조회 실패: {e}")
                return
        st.session_state["se_load"] = st.session_state.get("se_load", 0) + 1
    stt = st.session_state.get("se_state")
    if not ids or not stt or stt["ids"] != ids:
        st.caption("세그 id 를 넣고 지금 정의를 읽으면 고칠 수 있습니다.")
        return
    for sid, r in stt["rows"].items():
        if isinstance(r, str):
            st.error(f"{sid}: {r}")
    segs = [r for r in stt["rows"].values() if isinstance(r, dict)]
    if not segs:
        return
    me, team = str(s["me"]), s["team"]
    df = pd.DataFrame([{"고치기": r["owner"] == me, "이름": r["name"], "owner": settings.team_label(int(r["owner"] or 0), team),
                        "수정": r["modified"], "id": r["id"]} for r in segs])
    ed = st.data_editor(df, key=f"se_pick_{st.session_state['se_load']}", hide_index=True, width="stretch",
                        disabled=["이름", "owner", "수정", "id"])
    chosen = [r for r, on in zip(segs, ed["고치기"]) if on]
    others = [r for r in chosen if r["owner"] != me]
    st.caption(f"{len(chosen)}개를 고칩니다. 내 세그만 처음부터 체크돼 있습니다. 세그를 고치면 그 세그를 쓰는 모든 프로젝트의 숫자가 바뀝니다.")
    if others:
        st.warning(f"다른 사람 세그 {len(others)}개가 들어 있습니다. owner 에게 먼저 확인하세요: "
                   + ", ".join(sorted({settings.team_label(int(r['owner'] or 0), team) for r in others})), icon=":material/person_alert:")
    if not chosen:
        st.info("다른 사람 세그는 처음에 체크가 꺼져 있습니다. 고치려면 위 표의 '고치기' 칸을 체크하세요.", icon=":material/check_box:")
        return
    st.subheader("바꿀 내용", divider="gray")
    way = WAYS[1]
    if len(chosen) <= MAX_TEXTS:
        way = st.segmented_control("방법", WAYS, default=WAYS[0], key="se_way") or WAYS[0]
    if way == WAYS[0]:
        st.html('<style>[class*="st-key-se_q_"] textarea{font-family:Consolas,"D2Coding",monospace !important;line-height:1.55}</style>')
        with st.expander("적는 법", icon=":material/help:"):
            st.markdown(HELP)
        complete.attach(_used_vars(chosen))
    items, errors, notes, same_ = [], [], [], []
    fn = _bulk_form(chosen) if way == WAYS[1] else None
    spots = [] if fn else _spots(chosen, side)
    for i, r in enumerate(chosen):
        try:
            if fn:
                new, msgs = fn(r)
            else:
                with spots[i]:
                    try:
                        new, msgs = _direct(r), []
                    except (segedit.EditError, segdsl.DslError) as e:
                        st.error(str(e), icon=":material/block:")       # 틀린 곳은 글 칸 바로 아래에도
                        raise
        except (segedit.EditError, segdsl.DslError) as e:
            errors.append(f"{r['name']}: {e}")
            continue
        notes += [f"{r['name']}: {m}" for m in msgs]
        if segedit.same(r, new):
            same_.append(r["name"])
        else:
            items.append({"id": r["id"], "before": segedit.content(r), "after": segedit.content(new)})
    st.subheader("전 / 후", divider="gray")
    for e in errors:
        st.error(e, icon=":material/block:")
    for n in notes:
        st.info(n)
    if not items:
        st.caption("아직 바뀌는 것이 없습니다.")
        return
    st.caption(f"바뀌는 세그 {len(items)}개" + (f", 그대로인 세그 {len(same_)}개: {', '.join(same_[:10])}" if same_ else "")
               + ". 빨간 줄(-)이 지금, 초록 줄(+)이 고친 뒤입니다.")
    _show_diffs(root, items)
    if errors:
        st.caption("위 오류를 고치거나 그 세그의 체크를 풀어야 반영할 수 있습니다.")
        return
    st.subheader("반영", divider="gray")
    _run(root, "edit", items, "se")


# ─── 되돌리기 ───

def _restore(root) -> None:
    recs = segedit.read_records(RESTORE_DIR)
    if not recs:
        st.caption("아직 기록이 없습니다. 이 화면에서 반영할 때마다 반영 직전 정의가 여기에 남습니다.")
        return
    by = {p.name: (p, r) for p, r in recs}

    def label(n: str) -> str:
        r = by[n][1]
        names = [x["before"]["name"] for x in r["segments"]]
        return (f"{r['ts']} | {'되돌리기' if r['kind'] == 'restore' else '고치기'} {len(names)}개 | {names[0]}"
                + (" 외" if len(names) > 1 else "") + (" | 되돌림" if all(x.get("restored") for x in r["segments"]) else ""))

    path, rec = by[st.selectbox("반영 기록", list(by), format_func=label, key="se_rec")]
    df = pd.DataFrame([{"되돌리기": x["status"].startswith("applied") and not x.get("restored"), "이름": x["before"]["name"],
                        "결과": STATUS.get(x["status"], x["status"]), "되돌린 시각": x.get("restored", ""),
                        "메모": x.get("note", ""), "id": x["id"]} for x in rec["segments"]])
    ed = st.data_editor(df, key=f"se_rp_{path.stem}_{hash(str(df.values.tolist()))}", hide_index=True, width="stretch",
                        disabled=[c for c in df if c != "되돌리기"])
    chosen = [x for x, on in zip(rec["segments"], ed["되돌리기"]) if on]
    ids = [x["id"] for x in chosen]
    if st.button("지금 상태 확인 (AA 조회)", key="se_rread", icon=":material/refresh:", disabled=not ids):
        with st.spinner("AA 에서 읽는 중..."):
            try:
                st.session_state["se_rstate"] = {"rec": path.name, "ids": ids, "rows": aaread.fetch_segments(root, ids)}
            except Exception as e:  # noqa: BLE001
                st.error(f"조회 실패: {e}")
                return
    stt = st.session_state.get("se_rstate")
    if not ids or not stt or stt["rec"] != path.name or stt["ids"] != ids:
        track(st.session_state.get(f"job_ser_{path.stem}"), key=f"ser_{path.stem}")      # 방금 되돌린 결과
        st.caption("되돌릴 세그를 고르고 지금 상태를 확인하면, 그 사이 다른 수정이 있었는지 봅니다.")
        return
    items = []
    for x in chosen:
        now, name = stt["rows"][x["id"]], x["before"]["name"]
        if isinstance(now, str):
            st.error(f"{name}: {now}")
        elif segedit.same(now, x["before"]):
            st.info(f"{name}: 이미 이전 상태와 같습니다.")
        elif not segedit.same(now, x["after"]):
            st.warning(f"{name}: 반영한 뒤에 다른 수정이 있었습니다 (수정 {now['modified']}). 덮어쓰지 않도록 뺐습니다. "
                       "필요하면 '고치기' 에서 직접 고치세요.", icon=":material/warning:")
        else:
            items.append({"id": x["id"], "before": segedit.content(now), "after": segedit.content(x["before"])})
    if items:
        st.caption(f"되돌릴 세그 {len(items)}개. 빨간 줄(-)이 지금, 초록 줄(+)이 되돌린 뒤입니다.")
        _show_diffs(root, items)
        _run(root, "restore", items, f"ser_{path.stem}", str(path))


def render():
    s = settings.load()
    root = settings.current_root()
    page_header(f"Segments | {root.name}", "Segment Lookup | 고치기 / 되돌리기",
                "조회한 세그를 1개나 여러 개 고쳐 AA 에 반영합니다. 반영 직전 정의를 남겨 두어 되돌릴 수 있습니다.")
    if not (root / "segment_maker" / "aa_segment_lookup.py").exists():
        st.warning("이 작업 폴더에 segment_maker/aa_segment_lookup.py 가 없습니다.")
        return
    _clear_after_apply()
    st.session_state.setdefault("se_task", TASKS[0])         # 다른 화면이 미리 골라 둘 수 있어 default= 를 쓰지 않는다
    task = st.segmented_control("하는 일", TASKS, key="se_task") or TASKS[0]
    if task == TASKS[0]:
        _edit(root, s)
    else:
        _restore(root)
