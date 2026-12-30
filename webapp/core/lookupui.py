# lookupui.py
# 2026-12-30  Jonghyun Park w/ Claude
"""세그 lookup 작업 폴더 고르기 + 새로 만들기 + 탐색기로 열기 (Segment Lookup 화면의 네 종류 공통)."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from . import aaread, nav, settings, workspace
from .dslview import show_dsl
from .mdview import md_file
from .ui import folder_button

LOOKUP_EXTS = (".csv", ".dsl", ".txt", ".md")
PREVIEW_ROWS = 500
PREVIEW_CHARS = 30000


def _create(root: Path, pick_key: str, key: str) -> None:
    ss = st.session_state
    try:
        d = workspace.create_lookup_dir(root, ss.get(f"lkn_{key}", ""), ss.get(f"lkm_{key}", ""))
    except (OSError, ValueError) as e:
        ss[f"lkmsg_{key}"] = (False, str(e))
        return
    ss[pick_key] = workspace.lookup_label(root, d)      # 만든 폴더를 바로 고른 상태로
    ss[f"lkn_{key}"] = ss[f"lkm_{key}"] = ""
    ss[f"lkmsg_{key}"] = (True, f"만들었습니다: {d.name}")


def folder_row(root: Path, labels: list[str], pick_key: str, key: str, title: str, fmt=str) -> str:
    """한 줄: 폴더 고르기 | 새 폴더 | 폴더 열기. 고른 이름(segment_maker 기준)을 돌려준다"""
    a, b, c = st.columns([4, 1.1, 1.1], vertical_alignment="bottom")
    pick = a.selectbox(title, labels, key=pick_key, format_func=fmt)
    with b.popover("새 폴더", icon=":material/create_new_folder:", width="stretch"):
        name = st.text_input("폴더 이름", key=f"lkn_{key}", placeholder="예: contents_check")
        st.text_input("메모 (선택)", key=f"lkm_{key}", placeholder="예: contents 세그 검수용",
                      help="적으면 새 폴더에 README.md 로 남습니다.")
        real = workspace.lookup_folder_name(name)
        st.caption(f"만들 위치: {workspace.LOOKUP_PARENT}/{real}" if real else "lookup_ 은 자동으로 붙습니다.")
        st.button("만들기", key=f"lkgo_{key}", type="primary", on_click=_create, args=(root, pick_key, key))
    folder_button(c, root / workspace.LOOKUP_PARENT / pick if pick else None, f"lkopen_{key}")
    msg = st.session_state.pop(f"lkmsg_{key}", None)
    if msg:
        (st.success if msg[0] else st.error)(msg[1])
    return pick


def result_files(d: Path) -> list[Path]:
    """폴더 안에서 화면으로 볼 수 있는 파일. 최근 것부터"""
    if not d.exists():
        return []
    return sorted([p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in LOOKUP_EXTS],
                  key=lambda p: p.stat().st_mtime, reverse=True)


def edit_button(ids: list[str], key: str) -> None:
    st.button(f"고른 세그 고치기 ({len(ids)}개)", key=key, icon=":material/edit:", disabled=not ids,
              on_click=nav.to_edit, args=(ids,),
              help="표 왼쪽 칸에서 세그를 고르세요. AA 의 지금 정의를 다시 읽어 고치고, 확인 뒤에 반영합니다.")


def _csv_ids(p: Path) -> list[tuple[str, str]]:
    """lookup CSV 의 (세그 이름, id)"""
    csv.field_size_limit(10 ** 9)                       # structure 열이 아주 긴 세그가 있다
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            r = csv.DictReader(f)
            if not {"segment_id", "name"} <= set(r.fieldnames or []):
                return []
            return [((x["name"] or "").strip(), x["segment_id"]) for x in r if x["segment_id"]]
    except (OSError, ValueError, csv.Error):
        return []


def find_id(dsl: Path, name: str, nth: int, search) -> tuple[str, str]:
    """DSL 파일에는 id 가 없어 찾는다: (id, 못 찾은 까닭). 짝이 되는 CSV → 같은 폴더의 다른 CSV → AA 에서 같은 이름.
    같은 이름이 여러 개라 하나로 정할 수 없으면 고르지 않는다"""
    csvs = [p for p in dsl.parent.glob("*.csv")]
    near = sorted([p for p in csvs if dsl.stem.startswith(p.stem)], key=lambda p: -len(p.stem))      # x_보기용.dsl 은 x.csv 와 짝
    for p in near:
        rows = _csv_ids(p)
        ids = {i for n, i in rows if n == name}
        if len(ids) == 1:
            return ids.pop(), ""
        if ids and p.stem == dsl.stem and nth < len(rows) and rows[nth][0] == name:
            return rows[nth][1], ""
        if ids:
            return "", f"{p.name} 에 같은 이름이 {len(ids)}개 있습니다"
    ids = {i for p in csvs if p not in near for n, i in _csv_ids(p) if n == name}
    if not ids:
        ids = {r["segment_id"] for r in search(name) if (r.get("name") or "").strip() == name}
    if len(ids) == 1:
        return ids.pop(), ""
    return "", f"같은 이름의 세그가 {len(ids)}개라 어느 것인지 알 수 없습니다" if ids else "이 이름의 세그를 찾지 못했습니다"


class DslEditor:
    """DSL 보기 화면의 '수정하기': 고른 세그의 id 를 찾아 그 자리에 고치기 화면을 그린다"""

    def __init__(self, files: dict[str, Path]):
        self.files = files                              # 화면의 파일 이름 → 파일

    def find(self, picked: list[tuple[str, str, int]]) -> dict:
        root = str(settings.current_root())
        ids, miss = [], []
        for f, name, nth in picked:
            try:
                sid, why = find_id(self.files[f], name, nth, lambda n: aaread.search_segments(root, (n,)))
            except Exception as e:  # noqa: BLE001
                sid, why = "", f"AA 조회 실패: {e}"
            if sid and sid not in ids:
                ids.append(sid)
            elif not sid:
                miss.append(f"{name}: {why}")
        st.session_state.pop("job_se", None)            # 앞에서 고친 세그의 결과가 남아 보이지 않게
        st.session_state["se_auto"] = True
        return {"ids": ids, "miss": miss}

    def render(self, state: dict) -> None:
        from views import seg_edit
        for m in state["miss"]:
            st.error(m, icon=":material/search_off:")
        if state["miss"]:
            st.caption("못 찾은 세그는 맨 위 종류의 '고치기 / 되돌리기' 에서 세그 id 를 직접 넣어 고칠 수 있습니다.")
        if state["ids"]:
            seg_edit.edit_here(state["ids"])


def show_files(d: Path, files: list[Path], key: str) -> None:
    """파일 표. 고른 파일(안 고르면 가장 최근 결과 CSV)의 내용을 아래에 보여 준다"""
    if not files:
        st.caption("이 폴더에는 볼 수 있는 파일(csv, dsl, txt, md)이 없습니다.")
        return
    df = pd.DataFrame([{"파일": str(p.relative_to(d)), "크기 KB": round(p.stat().st_size / 1024, 1),
                        "수정": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")} for p in files])
    sel = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun",
                       selection_mode="multi-row",
                       key=f"files_{key}_{len(files)}_{int(files[0].stat().st_mtime)}")   # 새 파일이 생기면 그것부터 보이게
    rows = [r for r in sel.selection.rows if r < len(files)]
    picked = [files[r] for r in rows]
    if len(picked) > 1:
        if all(x.suffix.lower() == ".dsl" for x in picked):
            st.markdown(f"**DSL 파일 {len(picked)}개**  :gray[세그를 골라 나란히 비교할 수 있습니다]")
            show_dsl([(str(x.relative_to(d)), x.read_text(encoding="utf-8", errors="replace")) for x in picked], f"lk_{key}",
                     DslEditor({str(x.relative_to(d)): x for x in picked}))
            return
        st.caption("여러 개를 함께 보는 것은 DSL 파일끼리만 됩니다. 처음 고른 파일만 보여 줍니다.")
    p = picked[0] if picked else next((x for x in files if x.suffix.lower() == ".csv"), None)
    if p is None:
        st.caption("파일을 고르면 내용을 보여 줍니다.")
        return
    a, b = st.columns([5, 1], vertical_alignment="center")
    a.markdown(f"**{p.name}**" + ("" if rows else "  :gray[가장 최근 결과. 다른 파일은 위 표에서 고르세요. DSL 은 여러 개 함께 고를 수 있습니다]"))
    b.download_button("받기", p.read_bytes(), p.name, icon=":material/download:", key=f"dl_{key}", width="stretch")
    ext = p.suffix.lower()
    if ext == ".csv":
        try:
            t = pd.read_csv(p, dtype=str, nrows=PREVIEW_ROWS, encoding="utf-8-sig")
        except Exception as e:  # noqa: BLE001
            st.error(f"미리보기 실패: {e}")
            return
        if t.empty:
            st.info("결과가 0건입니다 (열 이름만 있는 파일). 조건에 맞는 세그가 없었습니다.", icon=":material/search_off:")
        else:
            st.caption(f"{len(t)}건" + (" (앞부분만)" if len(t) == PREVIEW_ROWS else ""))
            if "segment_id" not in t:
                st.dataframe(t, hide_index=True, width="stretch")
                return
            sel = st.dataframe(t, hide_index=True, width="stretch", on_select="rerun", selection_mode="multi-row",
                               key=f"csv_{key}_{p.name}_{int(p.stat().st_mtime)}")
            ids = [str(t["segment_id"].iloc[r]) for r in sel.selection.rows if r < len(t)]
            edit_button(ids, f"csvedit_{key}")
    elif ext == ".md":
        md_file(p, f"lk_{key}")
    elif ext == ".dsl":
        show_dsl(p.read_text(encoding="utf-8", errors="replace"), f"lk_{key}", DslEditor({"": p}))
    else:
        st.code(p.read_text(encoding="utf-8", errors="replace")[:PREVIEW_CHARS], language="text")
