# tool_page.py
# 2026-12-29  Jonghyun Park w/ Claude
"""도구 화면 (등록표의 도구마다 같은 틀).

1. 어떤 파일을 실행하는지 (작업 폴더 / 최신 버전, 다른 버전 목록)
2. 주요 설정 상수 → 값을 바꾸면 그 값만 run_with --set 으로 넘김 (스크립트 파일은 그대로)
3. 입력 파일 편집 (CSV)
4. 인자 (체크박스 / 입력칸)
5. 실행 (write 는 미리보기 → 반영)
"""
from __future__ import annotations

from dataclasses import replace
import re
from pathlib import Path

import streamlit as st

from core import argdocs, formmem, projname, scriptmeta, settings, sites, workspace
from core.safety import US_SPLIT_LAST_OLD
from core.fileedit import csv_editor, text_editor
from core.lookupui import folder_row, result_files, show_files
from core.mdview import guide_box
from core.runpanel import next_steps, restore_last, run_panel
from core.tools import BY_ID, Tool
from core.ui import chips, folder_button, kind_chip, page_header
from views import seg_edit, seg_lookup


def us_rs_note(meta, root: Path):
    """US 세그 만들기: 스크립트가 쓰는 AA R/S 이름을 site_registry 의 us_old / us 와 대조해 안내."""
    c = meta.consts.get("DEFAULT_RSID")
    rs = str(c.value) if c and c.literal else "(DEFAULT_RSID 를 읽지 못함)"
    old, new = sites.rsid_of("us_old", root), sites.rsid_of("us", root)
    if rs == old:
        kind = f"**구 US AA R/S** (site_registry 의 `us_old`, {US_SPLIT_LAST_OLD} 까지 데이터)"
    elif rs == new:
        kind = "**신 US AA R/S** (site_registry 의 `us`)"
    else:
        kind = "site_registry 의 us_old / us 와 다른 AA R/S"
    st.info(f"이 도구가 만드는 세그의 AA R/S: `{rs}` = {kind}.\n\n"
            f"US 는 AA R/S 가 2개입니다: 구 `{old or '-'}` (us_old, ~ {US_SPLIT_LAST_OLD}), 신 `{new or '-'}` (us). "
            "다른 AA R/S 로 만들려면 아래 기타 설정의 `DEFAULT_RSID` 를 바꾸세요.", icon=":material/info:")


def resolve(tool: Tool, root: Path | None = None) -> tuple[Path | None, list[Path]]:
    root = root or settings.current_root()
    return scriptmeta.latest(root / tool.folder, tool.pattern)


# 설정 칸 짧은 설명 + 칸 안 예시 글씨 (클릭하면 사라짐). 빈 목록 [] 상수도 여기 있으면 한 줄에 하나씩 칸으로 그린다
CONST_DOCS: dict[str, tuple[str, str]] = {
    "SITES_FILTER": ("이 site_code 만, 한 줄에 하나씩. 비우면 전부", "예:\nuk\nfr"),
    "REQUIRED_PANEL_KEYWORDS": ("이름에 이 글자가 든 패널만, 한 줄에 하나씩 (하나라도 맞으면). 비우면 전부",
                                "예:\n[Global]\n[US]"),
    "REQUIRED_TABLE_KEYWORDS": ("이름에 이 글자가 든 표만, 한 줄에 하나씩 (하나라도 맞으면). 비우면 전부",
                                "예:\nVisit\nOrder"),
    "EXCLUDE_OUTPUT_COLUMNS": ("결과 CSV 에서 뺄 열 이름, 한 줄에 하나씩 (대소문자 무시). 비우면 전부 남김",
                               "예:\nPanel name\nvalue_n\nreportlet"),
    "DIM_EXCLUDE_VALUES": ("이 값인 디멘션 행은 뺌, 한 줄에 하나씩. 비우면 전부 남김",
                           "예:\nUnspecified\nnull"),
    "BREAKDOWN_DIMENSIONS": ("쪼갤 차원 id 순서, 한 줄에 하나씩. 비우면 표에 걸린 차원을 알아서 찾음",
                             "예:\nvariables/product\nvariables/evar5"),
}


# 드라이브 경로, ./ ../ 상대 경로, \\서버 경로, 또는 파일 확장자로 끝나는 글자 (정규식 상수 \b... 는 제외)
_PATH_LIKE = re.compile(r"^(?:[A-Za-z]:[\\/]|\.{1,2}[\\/]|\\\\)|\.(?:csv|xlsx|json|txt|dsl)$", re.I)


def _looks_like_path(v: str) -> bool:
    return bool(v) and bool(_PATH_LIKE.search(v.strip()))


def resolve_path_src(src: str, script: Path, consts: dict | None = None, _depth: int = 0) -> Path | None:
    """상수 원래 글자(코드)를 실제 경로로. Path(__file__).resolve().parent(.parent...) / "a",
    다른 상수를 거친 SCRIPT_DIR / "output", 글자 경로를 읽는다"""
    src = (src or "").strip()
    m = re.match(r"^([A-Z][A-Z0-9_]*)\s*(/.*)?$", src)
    if m and consts and m.group(1) in consts and _depth < 5:
        base = resolve_path_src(consts[m.group(1)].src, script, consts, _depth + 1)
        if base is None:
            return None
        for part in re.findall(r"""["']([^"']+)["']""", m.group(2) or ""):
            if "%" in part or "{" in part:     # 실행 때 정해지는 날짜 폴더 등은 그 위까지만
                break
            base = base / part
        return base
    import ast
    try:
        v = ast.literal_eval(src)
        if isinstance(v, str) and v:
            q = Path(v)
            return q if q.is_absolute() else script.parent / q
    except Exception:  # noqa: BLE001
        pass
    if "__file__" not in src:
        return None
    base = script.resolve()
    tail = src.split("__file__", 1)[1]
    head, _, rest = tail.partition("/")
    for _ in range(head.count(".parent")):
        base = base.parent
    for part in re.findall(r"""["']([^"']+)["']""", rest):
        if "%" in part or "{" in part:
            break
        base = base / part
    return base


# 몇 개 중 하나를 고르는 글자 상수 → 버튼. (값, 화면 이름) 순서, 짧은 설명
CONST_CHOICES: dict[str, tuple[list[tuple[str, str]], str]] = {
    "BREAKDOWN_ROWS_MODE": ([("include", "총계 + 쪼갠 행"), ("exclude", "총계만"), ("only", "쪼갠 행만")],
                            "추출 결과의 총계 행과 breakdown 행 중 무엇을 남길지. 둘 다 남기면 합산할 때 이중집계 주의"),
}


def const_inputs(meta: scriptmeta.Meta, names: list[str], key: str) -> dict[str, str]:
    """상수 입력칸. 원래 글자와 달라진 것만 돌려준다. 프로젝트 id 칸 아래에는 이름과 조회 시각을 붙인다."""
    sets = {}
    for n in names:
        sets.update(_const_inputs(meta, [n], key))
        if "PROJECT_ID" in n and n in meta.consts:
            projname.name_line(settings.current_root(), sets.get(n, meta.consts[n].src), f"{key}_{n}")
    return sets


def _const_inputs(meta: scriptmeta.Meta, names: list[str], key: str) -> dict[str, str]:
    """상수 입력칸. 원래 글자와 달라진 것만 돌려준다 {이름: 새 값 글자}."""
    sets = {}
    for n in names:
        c = meta.consts.get(n)
        if not c:
            continue
        help_ = (c.comment or "") + (f"\n\n원래 값: {c.src[:300]}" if len(c.src) > 60 else "")
        label = n + ("  ⚠ 예시 값" if c.placeholder else "")
        multi = "\n" in c.src or len(c.src) > 90
        if c.literal and isinstance(c.value, bool):
            formmem.slot(f"c_{key}_{n}", c.value, n)
            v = st.checkbox(label, key=f"c_{key}_{n}", help=help_ or None)
            if v != c.value:
                sets[n] = repr(v)
            continue
        ch = CONST_CHOICES.get(n)
        if ch and c.literal and isinstance(c.value, str) and c.value in {v for v, _ in ch[0]}:
            names_ = dict(ch[0])
            formmem.slot(f"c_{key}_{n}", c.value, n)
            v = st.segmented_control(f"{label}  :gray[{ch[1]}]", list(names_), format_func=names_.get,
                                     key=f"c_{key}_{n}", selection_mode="single",
                                     help=help_ or None)
            v = c.value if v is None else v
            if v != c.value:
                sets[n] = repr(v)
            continue
        cd = CONST_DOCS.get(n)
        if c.literal and isinstance(c.value, list) and all(isinstance(x, str) for x in c.value) \
                and (c.value or cd):
            # 글자 목록은 한 줄에 하나씩 (따옴표, 대괄호 없이)
            lab = label + (f"  :gray[{cd[0]}]" if cd else "  :gray[한 줄에 하나씩]")
            formmem.slot(f"c_{key}_{n}", "\n".join(c.value), n)
            v = st.text_area(lab, key=f"c_{key}_{n}", help=help_ or None,
                             height=76, placeholder=(cd[1] if cd else None))
            new_list = [x.strip() for x in v.splitlines() if x.strip()]
            if new_list != c.value:
                sets[n] = repr(new_list)
            continue
        formmem.slot(f"c_{key}_{n}", c.value if c.literal and isinstance(c.value, str) and not multi else c.src, n)
        if c.literal and isinstance(c.value, str) and not multi:
            if _looks_like_path(c.value):
                ca, cb = st.columns([5, 1], vertical_alignment="bottom")
                v = ca.text_input(label, key=f"c_{key}_{n}", help=help_ or None)
                folder_button(cb, resolve_path_src(repr(v), meta.path, meta.consts), f"open_{key}_{n}")
            else:
                v = st.text_input(label, key=f"c_{key}_{n}", help=help_ or None)
            if v != c.value:
                sets[n] = repr(v)
            continue
        if multi:
            v = st.text_area(label, key=f"c_{key}_{n}", help=help_ or None,
                             height=min(220, 40 + 22 * c.src.count("\n")))
        elif c.is_path:
            ca, cb = st.columns([5, 1], vertical_alignment="bottom")
            v = ca.text_input(label, key=f"c_{key}_{n}", help=help_ or None)
            folder_button(cb, resolve_path_src(v, meta.path, meta.consts), f"open_{key}_{n}")
        else:
            v = st.text_input(label, key=f"c_{key}_{n}", help=help_ or None)
        if v.strip() != c.src.strip():
            sets[n] = v.strip()
    return sets


# Reshape 환율 기준 날짜 (RESHAPE_standard v1.11 CURRENCY_DATE_MODE). 앞 셋만 늘 보이고 나머지는 '더 많은 옵션 보기'
FX_MODE_CONST = "CURRENCY_DATE_MODE"
FX_FIXED_CONST, FX_CUTOFFS_CONST, FX_YOY_CONST = "CURRENCY_FIXED_DATE", "CURRENCY_CUTOFF_DATES", "CURRENCY_CONSTANT_YOY"
FX_OWNED = [FX_MODE_CONST, FX_FIXED_CONST, FX_CUTOFFS_CONST, FX_YOY_CONST]
FX_BASIC = [("cutoff", "cutoff 날짜로 통일"), ("site_end", "site 별 종료일"), ("site_start", "site 별 시작일")]
FX_MORE = [("site_cutoff", "site 가 끝난 차수의 cutoff"), ("fixed", "날짜 직접 지정"),
           ("period_avg", "기간 평균"), ("month_avg", "월 평균")]
FX_NOTES = {
    "cutoff": "모든 site 를 sites_input 의 가장 늦은 end_date 환율로 바꿉니다. 작년 값은 그 1년 전 환율.",
    "site_end": "각 site 의 end_date 환율. 작년 값은 작년 end_date 환율.",
    "site_start": "각 site 의 start_date 환율. 작년 값은 작년 start_date 환율.",
    "site_cutoff": "일찍 끝난 site 는 끝난 차수의 cutoff 환율로 둡니다. end_date 당일이나 그 뒤 첫 cutoff 날짜를 씁니다.",
    "fixed": "모든 site 를 이 날짜 환율로 바꿉니다. 작년 값은 그 1년 전 환율.",
    "period_avg": "start_date 부터 end_date 까지 매일 환율의 평균.",
    "month_avg": "end_date 가 속한 달의 매일 환율 평균. 월별로 쪼개 뽑은 결과에 맞습니다.",
}
FX_SLOW = {"period_avg", "month_avg"}
_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _bad_day(text: str) -> bool:
    from datetime import date
    try:
        return not _DAY_RE.match(text) or not date.fromisoformat(text)
    except ValueError:
        return True


def fx_inputs(meta: scriptmeta.Meta, key: str) -> tuple[dict[str, str], list[str]]:
    """환율 기준 날짜. ({상수: 새 값 글자}, [실행을 막을 이유])"""
    sets, stop = {}, []
    cur = _const(meta, FX_MODE_CONST, "cutoff")
    yoy0 = bool(_const(meta, FX_YOY_CONST, False))
    with st.container(border=True):
        st.markdown("**환율 기준 날짜**  :gray[revenue 를 어느 날 환율로 USD 로 바꿀지]")
        slot = st.container()
        formmem.slot(f"fxmore_{key}", yoy0 or cur in dict(FX_MORE), "환율 더 많은 옵션")
        more = st.toggle("더 많은 옵션 보기", key=f"fxmore_{key}")
        names = dict(FX_BASIC + (FX_MORE if more else []))
        k = f"fxmode_{key}"
        formmem.slot(k, cur, "환율 기준 날짜")
        if st.session_state.get(k) not in names:      # 옵션을 접으면 숨은 방식은 기본으로 돌아간다
            st.session_state[k] = cur if cur in names else "cutoff"
        mode = slot.segmented_control("환율 기준 날짜", list(names), format_func=names.get, key=k,
                                      selection_mode="single", label_visibility="collapsed") or \
            (cur if cur in names else "cutoff")
        with slot:
            _small(FX_NOTES[mode], BD_NOTE_COLOR)
            if mode in FX_SLOW:
                _small("날짜 수만큼 xe.com 에서 받습니다. 하루에 2초쯤이라 한 달이면 1분, 작년까지 있으면 2분쯤 걸립니다. "
                       "한 번 받은 날짜는 다시 받지 않습니다.", BD_WARN_COLOR)
            if mode == "fixed":
                d0 = _const(meta, FX_FIXED_CONST, "")
                formmem.slot(f"fxday_{key}", d0, "환율 기준일")
                d = st.text_input("기준일", key=f"fxday_{key}", placeholder="예: 2026-11-30").strip()
                if _bad_day(d):
                    stop.append("환율 기준일을 2026-11-30 처럼 넣어 주세요.")
                if d != d0:
                    sets[FX_FIXED_CONST] = repr(d)
            if mode == "site_cutoff":
                c0 = _const(meta, FX_CUTOFFS_CONST, [])
                formmem.slot(f"fxcut_{key}", "\n".join(c0), "차수별 cutoff 날짜")
                t = st.text_area("차수별 cutoff 날짜  :gray[한 줄에 하나씩]", height=100,
                                 key=f"fxcut_{key}", placeholder="예:\n2026-11-09\n2026-11-16\n2026-11-23")
                days = [x.strip() for x in t.splitlines() if x.strip()]
                if not days or any(_bad_day(x) for x in days):
                    stop.append("차수별 cutoff 날짜를 한 줄에 하나씩 2026-11-09 처럼 넣어 주세요.")
                if days != c0:
                    sets[FX_CUTOFFS_CONST] = repr(days)
        if more:
            formmem.slot(f"fxyoy_{key}", yoy0, "작년 값도 올해 환율로")
        yoy = st.toggle("작년 값도 올해 환율로  :gray[YoY 에서 환율 영향을 뺌. 위 방식과 같이 쓸 수 있음]",
                        key=f"fxyoy_{key}") if more else False
    if mode != cur:
        sets[FX_MODE_CONST] = repr(mode)
    if yoy != yoy0:
        sets[FX_YOY_CONST] = repr(yoy)
    return sets, stop


# 세그 lookup 저장 폴더. 프로젝트용 스크립트는 LOOKUP_DIR 을 import 해서 쓰므로 상수 목록에는 안 보인다
LOOKUP_CONST, LOOKUP_CACHE_CONST = "LOOKUP_DIR", "PROJECT_INDEX_CACHE"
LOOKUP_TOOLS = {"seg_lookup_cli", "seg_lookup_owner", "seg_lookup_pjt"}


def lookup_dir_input(meta: scriptmeta.Meta, root: Path, key: str) -> dict[str, str]:
    """저장할 폴더. 기본(lookup)이 아니면 {LOOKUP_DIR: 경로}"""
    base = workspace.LOOKUP_DEFAULT
    labels = [base] + [x for x in (workspace.lookup_label(root, d) for d in workspace.lookup_dirs(root)) if x != base]
    k = f"lkdir_{key}"
    formmem.slot(k, base, "저장할 폴더")
    if st.session_state.get(k) not in labels:           # 기억한 폴더가 지워진 경우
        st.session_state[k] = base
    pick = folder_row(root, labels, k, key, "저장할 폴더  :gray[결과 CSV, DSL 이 생기는 곳 (segment_maker 안)]",
                      fmt=lambda n: f"{n}  (기본)" if n == base else n)
    if pick == base:
        return {}
    sm = root / workspace.LOOKUP_PARENT
    sets = {LOOKUP_CONST: repr(str(sm / pick))}
    c = meta.consts.get(LOOKUP_CACHE_CONST)
    if c:                                               # 오래 걸려 만든 프로젝트 목록 cache 는 기본 폴더 것을 같이 쓴다
        sets[LOOKUP_CACHE_CONST] = repr(str(resolve_path_src(c.src, meta.path, meta.consts)))
    return sets


def currency_args(root: Path, key: str) -> list[str]:
    """currency_csv_from_xecom.py 는 argparse 없이 '<추출 폴더> [--force]' 를 받는다 (없으면 입력을 기다림)."""
    from core import workspace
    st.subheader("입력", divider="gray")
    cands = [root / "data_extract"] + [w.path for w in workspace.list_workspaces(root) if w.path != root / "data_extract"]
    cands = [p for p in cands if (p / "sites_input.csv").exists()]
    if not cands:
        st.warning("sites_input.csv 가 있는 추출 폴더가 없습니다.")
        st.stop()
    folder = st.selectbox("추출 폴더  :gray[이 폴더의 sites_input.csv 기준, 결과도 이 폴더에]", cands, key=f"cur_{key}",
                          format_func=lambda p: str(p.relative_to(root)) if p.is_relative_to(root) else str(p),
                          help="sites_input.csv 의 가장 늦은 end_date 가 기준일입니다. 그날과 1년 전 환율을 받아 "
                               "이 폴더에 currency.csv 로 저장합니다.")
    force = st.checkbox("이미 있어도 다시 받기  :gray[같은 날짜로 받아 둔 게 있어도]", key=f"curf_{key}")
    return [str(folder)] + (["--force"] if force else [])


_EX_QUOTED = re.compile(r"예\s*[:)]\s*'([^']+)'")
_DEFAULT_IN_HELP = re.compile(r"default\s+([^\s,)]+)")
_EX_PLAIN = re.compile(r"예\s*:\s*([^\s(]+)")


def _example_of(a) -> str:
    """입력 칸 안내 글씨 (클릭하면 사라짐). 스크립트 help 의 '예: ...' > metavar > 기본값 순"""
    m = _EX_QUOTED.search(a.help or "") or _EX_PLAIN.search(a.help or "")
    if m:
        return "예: " + m.group(1).rstrip(".,")
    m = _DEFAULT_IN_HELP.search(a.help or "")
    if m:
        return f"비우면 {m.group(1)}"
    if a.metavar:
        return a.metavar
    if a.default not in (None, "", [], False):
        return f"비우면 {a.default}"
    return ""


def _arg_widget(a, d: argdocs.ArgDoc, key: str) -> list[str]:
    """인자 1개를 그리고 명령줄 조각을 돌려준다. 제목 옆 회색 = 짧은 설명, ? = 긴 설명."""
    label = d.title + (f"  :gray[{d.short}]" if d.short else "")
    extra = a.help if a.help and d is argdocs.ARG_DOCS.get(a.dest) and a.help not in d.long else ""
    h = "\n\n".join(x for x in [d.long, (f"스크립트 설명: {extra}" if extra else ""),
                                 (f"비우면: {a.default}" if a.default not in (None, "", [], False) else "")] if x)
    k = f"a_{key}_{a.name}"
    ph = d.placeholder or _example_of(a)
    flag = a.action in ("store_true", "store_false")
    formmem.slot(k, False if flag else "", d.title)
    if flag:
        return [a.name] if st.toggle(label, key=k, help=h or None) else []
    multi = a.action == "append" or a.nargs in ("+", "*")
    if a.choices:
        v = st.selectbox(label, ["", *[str(x) for x in a.choices]], key=k, help=h or None)
    elif multi and d.split == "line":
        v = st.text_area(label, key=k, help=h or None, height=76, placeholder=ph or None)
    else:
        v = st.text_input(label, key=k, help=h or None, placeholder=ph or None)
    v = v.strip()
    if "project" in a.dest:
        projname.name_line(settings.current_root(), v, k)
    if not v:
        return []
    vals = argdocs.split_values(v, d.split) if multi else [v]
    if a.positional:
        return vals
    if a.action == "append":
        return [x for val in vals for x in (a.name, val)]
    return [a.name, *vals]


# breakdown 단계 스위치 (extract_data 계열). 단계 n 은 n-1 이 켜져 있어야 켤 수 있다
BD_DEPTH_ARG = "--breakdown-max-depth"
BD_LEVELS = [("--limit-bd", "LIMIT_BD", "bd1"), ("--limit-bd2", "LIMIT_BD2", "bd2"),
             ("--limit-bd3", "LIMIT_BD3", "bd3"), ("--limit-bd4", "LIMIT_BD4", "bd4 이상")]
BD_PARENT_ARG = "--no-parent-rows"
BD_SLOW_FROM = 3                 # 이 단계부터 켜면 느려질 수 있다고 경고
SMALL_TEXT_SIZE = "0.7rem"       # 안내, 주의 문구 글씨 크기 (본문 1rem 기준 7할)
BD_NOTE_COLOR = "#808495"        # 회색 안내
BD_WARN_COLOR = "#b26a00"        # 주황 주의


def _small(text: str, color: str):
    import html
    st.markdown(f'<div style="font-size:{SMALL_TEXT_SIZE};color:{color};line-height:1.4;margin:-4px 0 6px">'
                f"{html.escape(text)}</div>", unsafe_allow_html=True)
BD_EXTRA_ARGS = ["--breakdown-top-n", "--breakdown-dims"]


def _const(meta: scriptmeta.Meta, name: str, default):
    c = meta.consts.get(name)
    return c.value if c is not None and c.literal else default


def breakdown_inputs(meta: scriptmeta.Meta, key: str) -> list[str]:
    """bd1 ~ bd4 켜기/끄기 + 단계별 최대 행 수. 스크립트 기본과 달라진 것만 명령줄로 돌려준다."""
    names = {a.name: a for a in meta.args}
    enabled = bool(_const(meta, "BREAKDOWN_ENABLED", True))
    depth = int(_const(meta, "BREAKDOWN_MAX_DEPTH", -1))
    base = 0 if not enabled else (len(BD_LEVELS) if depth < 0 else min(depth, len(BD_LEVELS)))
    out = []
    st.markdown("**Breakdown 단계**  :gray[행 차원을 몇 단계까지 쪼갤지. 아래 단계는 위 단계가 켜져야 켤 수 있습니다]")
    _small("켠 단계는 '최대' 입니다. 워크스페이스 표가 실제로 그만큼 쪼개져 있어야 뽑힙니다. "
           "예: bd4 까지 켜도 표가 차원 1개 + breakdown 1개뿐이면 bd1 까지만 나옵니다.", BD_NOTE_COLOR)
    if not enabled:
        st.caption("스크립트의 BREAKDOWN_ENABLED 가 꺼져 있습니다. 쪼개려면 위 '기타 설정' 에서 먼저 켜세요.")
    on_prev, deepest = enabled, 0
    for i, (arg, cname, label) in enumerate(BD_LEVELS, start=1):
        if arg not in names:
            continue
        k = f"bd_{key}_{i}"
        formmem.slot(k, i <= base, label)
        if not on_prev:
            st.session_state[k] = False          # 윗 단계가 꺼지면 아래 단계도 같이 꺼진다
        c1, c2 = st.columns([1, 2])
        with c1:
            on = st.toggle(label, key=k, disabled=not on_prev,
                           help=None if on_prev or i == 1 else f"bd{i - 1} 을 먼저 켜세요")
        cap_default = int(_const(meta, cname, 0) or 0)
        with c2:
            if on:
                formmem.slot(f"bdcap_{key}_{i}", cap_default, f"{label} 최대 행 수")
                cap = st.number_input(f"{label} 최대 행 수  :gray[부모 1개당, 0 = 무제한]", min_value=0,
                                      step=5, key=f"bdcap_{key}_{i}")
                if cap != cap_default:
                    out += [arg, str(int(cap))]
        if on:
            deepest = i
        on_prev = on
    if deepest >= BD_SLOW_FROM:
        _small(f"⚠ bd{BD_SLOW_FROM} 이상은 단계마다 호출 수가 곱으로 늘어 엄청나게 느려질 수 있습니다. "
               "꼭 필요할 때만 켜고, 먼저 미리 세기(estimate)로 시간을 확인하세요.", BD_WARN_COLOR)
    want = -1 if deepest == len(BD_LEVELS) else deepest
    have = depth if depth < 0 or depth > len(BD_LEVELS) else base
    if have > len(BD_LEVELS) and deepest == len(BD_LEVELS):
        want = have                             # 스크립트가 bd5 이상까지면 bd4 이상 켬 = 그대로
    if enabled and BD_DEPTH_ARG in names and want != have:
        out += [BD_DEPTH_ARG, str(want)]
    parent_default = bool(_const(meta, "INCLUDE_PARENT_ROWS", True))
    if deepest and BD_PARENT_ARG in names and parent_default:      # 기본이 꺼짐이면 '기타 설정' 에서 바꾼다
        formmem.slot(f"bdpar_{key}", True, "총계 행도 같이")
        keep = st.toggle("총계 행도 같이  :gray[끄면 쪼갠 행만 남깁니다. 속도는 같음]",
                         key=f"bdpar_{key}")
        if not keep:
            out.append(BD_PARENT_ARG)
    return out


# 연도 스위치 (--year-offsets). 0 = 올해, -1 = 작년 ...
YEAR_ARG, YEAR_CONST = "--year-offsets", "YEAR_OFFSETS"
YEAR_CHOICES = [(0, "올해"), (-1, "작년"), (-2, "2년 전")]   # 그보다 옛날은 AA R/S 보존 기간 밖일 수 있어 뺌
# 직전 구간 스위치 (--prior-offsets). 0 = 본기간, -1 = 바로 앞 같은 길이 구간 ...
PRIOR_ARG, PRIOR_CONST = "--prior-offsets", "PRIOR_OFFSETS"
PRIOR_CHOICES = [(0, "본기간"), (-1, "직전 구간"), (-2, "그 앞 구간 (2번째 앞)")]
# 스위치마다 다른 ? 설명
YEAR_HELP = {
    0: "sites_input 에 적은 날짜 그대로.",
    -1: "1년 전 같은 날짜 (월, 일은 그대로 연도만 -1). sites_input 에 last_year_start, last_year_end 를 적은 site 는 그 기간으로 뽑습니다. "
        "파일 이름에 _y(연도) 가 붙습니다.",
    -2: "2년 전 같은 날짜 (연도만 -2). sites_input 의 last_year 칸은 쓰지 않습니다. 파일 이름에 _y(연도) 가 붙습니다. "
        "site 마다 AA R/S 보존 기간이 달라 빈 결과가 나올 수 있습니다.",
}
PRIOR_HELP = {
    0: "sites_input 에 적은 시작일 ~ 종료일.",
    -1: "본기간 바로 앞, 같은 일수. 예: 본기간 5/14 ~ 5/17 (4일) → 5/10 ~ 5/13. sites_input 에 prior_start, prior_end 를 적은 "
        "site 는 그 기간으로 뽑습니다. 파일 이름에 _prior, period_type 열에 prior 로 구분됩니다.",
    -2: "직전 구간보다 한 번 더 앞, 같은 일수. 예: 본기간 5/14 ~ 5/17 (4일) → 5/6 ~ 5/9. 직전 구간의 변화가 일시적인지 "
        "한 번 더 견줘 볼 때 씁니다. 파일 이름에 _prior2, period_type 열에 prior2 로 구분됩니다.",
}
# 동시 site 수 (--site-workers) + 이 PC 기준 권장값 버튼
SITEW_ARG, SITEW_CONST = "--site-workers", "SITE_WORKERS"
# 위 스위치가 맡는 상수는 '설정' 칸에서 뺀다 (같은 값을 두 군데서 고치지 않게)
# 기간 쪼개기 (--period-split) 셋 중 하나 + 일별일 때 시간대 방식 (--daily-time-mode)
PSPLIT_ARG, PSPLIT_CONST = "--period-split", "PERIOD_SPLIT"
PSPLIT_CHOICES = [("", "전체 기간"), ("monthly", "월별"), ("daily", "일별")]
DTM_ARG, DTM_CONST = "--daily-time-mode", "DAILY_TIME_MODE"
DTM_CHOICES = [("continuous", "연속 한 구간"), ("repeat", "매일 같은 시간대")]
PSPLIT_ALIASES = ["--monthly", "--no-monthly"]      # 구 별칭. 위 버튼과 같은 일이라 화면에서 뺀다
ARG_OWNED_CONSTS = {YEAR_ARG: YEAR_CONST, PRIOR_ARG: PRIOR_CONST, SITEW_ARG: SITEW_CONST, PSPLIT_ARG: PSPLIT_CONST, DTM_ARG: DTM_CONST}
# 아래 '입력' 칸이 이미 맡는 상수 → '기타 설정' 에서 뺀다. 인자 → (상수 후보, 뺄 수 있는 조건)
#   조건이 필요한 이유: 켜기만 되는 인자(--no-parent-rows 등)는 스크립트 기본이 이미 켜짐이면 화면에서 되돌릴 수 없다.
#   그때는 상수를 남기고 인자 칸을 뺀다 (arg_inputs 의 stuck)
ARG_DUP_CONSTS = {
    "--workers": (("MAX_WORKERS",), None),
    "--limit": (("LIMIT_LV1", "LIMIT"), None),
    "--limit-bd": (("LIMIT_BD",), None), "--limit-bd2": (("LIMIT_BD2",), None),
    "--limit-bd3": (("LIMIT_BD3",), None), "--limit-bd4": (("LIMIT_BD4",), None),
    "--breakdown-max-depth": (("BREAKDOWN_MAX_DEPTH",), None),
    "--breakdown-top-n": (("BREAKDOWN_TOP_N",), None),
    "--breakdown-dims": (("BREAKDOWN_DIMENSIONS",), lambda v: not v),
    "--no-parent-rows": (("INCLUDE_PARENT_ROWS",), lambda v: v is True),
    "--include-global-for-us": (("INCLUDE_GLOBAL_FOR_US",), lambda v: v is False),
    "--estimate": (("ESTIMATE_ONLY",), lambda v: v is False),
}
BD_ENABLED_CONST = "BREAKDOWN_ENABLED"       # 켜져 있으면 bd1 끄기와 같은 일이라 뺀다


def dup_consts(meta: scriptmeta.Meta) -> tuple[set[str], set[str]]:
    """('기타 설정' 에서 뺄 상수, 대신 빼야 하는 인자)"""
    names = {a.name for a in meta.args}
    drop, stuck = set(), set()
    for arg, (consts, ok) in ARG_DUP_CONSTS.items():
        c = next((meta.consts[n] for n in consts if n in meta.consts), None)
        if arg not in names or c is None:
            continue
        if ok is None or (c.literal and ok(c.value)):
            drop.add(c.name)
        else:
            stuck.add(arg)
    if BD_DEPTH_ARG in names and _const(meta, BD_ENABLED_CONST, False) is True:
        drop.add(BD_ENABLED_CONST)
    return drop, stuck


# US 구 R/S 행의 공용([Global]) 패널 스위치. 날짜가 아니라 US_SITE_CODE 행(보통 us_old)에만 듣는다
GLOBAL_US_ARG = "--include-global-for-us"


def _input_sites(paths: list[Path], key: str) -> set[str] | None:
    """지금 뽑을 site 코드 (sites_input 에서 # 줄 제외, 'site' 칸이 있으면 그것만). 못 읽으면 None"""
    from core import safety
    p = next((x for x in paths if "sites" in x.name.lower() and x.exists()), None)
    if p is None:
        return None
    try:
        rows = safety.read_sites(p)
    except Exception:  # noqa: BLE001
        return None
    codes = {(r.get("site_code") or "").lower() for r in rows}
    codes = {c for c in codes if c and not c.startswith("#")}
    only = {x.lower() for x in argdocs.split_values(st.session_state.get(f"a_{key}_--site", "") or "", "line")}
    return codes & only if only else codes


def global_us_input(meta: scriptmeta.Meta, key: str, sets: dict[str, str], paths: list[Path]) -> list[str]:
    import ast

    def val(name, default):
        try:
            return ast.literal_eval(sets[name]) if name in sets else _const(meta, name, default)
        except Exception:  # noqa: BLE001
            return default

    us = str(val("US_SITE_CODE", "us_old") or "us_old").lower()
    own = [str(x).lower() for x in (val("SITE_PANEL_SITES", []) or [])]      # 전용 패널을 등록한 site
    targets = own or [us]
    who = ", ".join(targets)
    common = "공용 패널" if own else "[Global] 패널"
    formmem.slot(f"a_{key}_{GLOBAL_US_ARG}", False, f"{who} 도 {common}까지 뽑기")
    on = st.toggle(f"{who} 도 {common}까지 뽑기  :gray[보통 꺼 둡니다]", key=f"a_{key}_{GLOBAL_US_ARG}",
                   help=f"끄면 {who} 행은 자기 패널만, 켜면 {common}도 같이 뽑습니다. 다른 site 행은 이 버튼과 상관없습니다.\n\n"
                        f"날짜로 정하는 버튼이 아닙니다. 프로젝트에 {who} 전용 패널이 없고 {common}만 있을 때 켭니다.")
    codes = _input_sites(paths, key)
    if codes is not None:
        hit = [t for t in targets if t in codes]
        new = us[:-4] if not own and us.endswith("_old") else ""
        if not hit:
            _small(f"지금 입력에는 {who} 행이 없어 켜도 꺼도 결과가 같습니다.", BD_NOTE_COLOR)
        elif new and new in codes:
            if on:
                _small(f"⚠ {us} 와 {new} 행이 둘 다 있습니다. {us} 전용 패널이 따로 있는 프로젝트면 "
                       "미국 값이 중복될 수 있습니다.", BD_WARN_COLOR)
            else:
                _small(f"{us} 는 [US] 패널, {new} 는 [Global] 패널을 뽑습니다. "
                       "[Global] 패널만 있는 프로젝트면 켜세요.", BD_NOTE_COLOR)
        elif not on:
            _small(f"{', '.join(hit)} 행이 있습니다. 프로젝트에 {common}만 있으면 켜세요 (꺼 두면 그 행은 빈 결과).", BD_NOTE_COLOR)
    return [GLOBAL_US_ARG] if on else []


def period_inputs(meta: scriptmeta.Meta, key: str, has_dtm: bool) -> list[str]:
    cur = str(_const(meta, PSPLIT_CONST, "") or "").lower()
    vals = [v for v, _ in PSPLIT_CHOICES]
    labels = dict(PSPLIT_CHOICES)
    formmem.slot(f"ps_{key}", cur if cur in vals else "", "기간 쪼개기")
    pick = st.segmented_control(
        "기간 쪼개기  :gray[총기간을 조각으로 나눠 조각마다 뽑습니다]", vals, format_func=lambda v: labels[v],
        key=f"ps_{key}", selection_mode="single",
        help="전체 기간 = 시작일부터 종료일까지 한 번에. 월별 = 달력 월마다. 일별 = 하루마다 (날짜 수만큼 호출이 늘어 오래 걸립니다. "
             "미리 세기(estimate)로 먼저 확인하세요)")
    pick = cur if pick is None else pick
    out = [PSPLIT_ARG, pick or "none"] if pick != cur else []
    if pick == "daily" and has_dtm:
        cur_m = str(_const(meta, DTM_CONST, "continuous") or "continuous")
        mlabels = dict(DTM_CHOICES)
        formmem.slot(f"dtm_{key}", cur_m if cur_m in mlabels else "continuous", "시각 구간 해석")
        m = st.segmented_control(
            "시각 구간 해석  :gray[sites_input 에 시작, 종료 시각이 있을 때만 의미 있음]", [v for v, _ in DTM_CHOICES],
            format_func=lambda v: mlabels[v],
            key=f"dtm_{key}", selection_mode="single",
            help="연속 한 구간 = 시작일 시작시각 ~ 종료일 종료시각을 하루씩 자름. 매일 같은 시간대 = 날마다 그 시간대만")
        m = cur_m if m is None else m
        if m != cur_m:
            out += [DTM_ARG, m]
    return out


def offset_inputs(meta: scriptmeta.Meta, key: str, arg: str, const: str, choices, title: str,
                  helps: dict[int, str]) -> list[str]:
    """정수 목록 인자(0,-1 ...)를 켜고 끄는 스위치로. 스크립트 기본과 다를 때만 명령줄로"""
    cur = _const(meta, const, [0])
    cur = [int(x) for x in cur] if isinstance(cur, (list, tuple)) else [0]
    st.markdown(title)
    cols = st.columns(len(choices))
    picked = []
    for (off, label), c in zip(choices, cols):
        with c:
            formmem.slot(f"off_{key}_{arg}_{off}", off in cur, label)
            if st.toggle(label, key=f"off_{key}_{arg}_{off}",
                         help=helps.get(off)):
                picked.append(off)
    extra = [x for x in cur if x not in {o for o, _ in choices}]
    if extra:
        st.caption(f"스크립트에 위 스위치 밖의 값도 있습니다: {extra} (그대로 같이 넘깁니다)")
        picked += extra
    if not picked:
        st.warning("하나 이상 켜세요. 지금은 스크립트 기본값으로 뽑습니다.")
        return []
    if sorted(picked) == sorted(cur):
        return []
    return [arg, ",".join(str(x) for x in sorted(picked, reverse=True))]


def site_workers_input(meta: scriptmeta.Meta, key: str) -> list[str]:
    from core import pcinfo
    from core.ui import jm
    default = int(_const(meta, SITEW_CONST, 4) or 4)
    k, kw = f"sw_{key}", f"swwhy_{key}"
    formmem.slot(k, 0, "동시 site 수")

    def _measure():
        rec, why = pcinfo.recommend(default, jm())
        st.session_state[k] = rec
        st.session_state[kw] = (rec, why)

    c1, c2 = st.columns([2, 1])
    with c1:
        n = st.number_input(f"동시 site 수  :gray[0 = 스크립트 기본 {default}]", 0, pcinfo.MAX_WORKERS, key=k,
                            help="한 번에 같이 뽑는 site 수. 크면 빨라지지만 AA 가 요청 과다로 거절할 수 있습니다.")
    with c2:
        st.button("이 PC 기준 권장값 넣기", key=f"swbtn_{key}", on_click=_measure,
                  help="남은 메모리, CPU 수, 최근 추출 기록의 AA 거절(요청 과다)을 보고 권장값을 넣습니다. "
                       "1초 안쪽, AA 는 안 부릅니다.")
    if kw in st.session_state:
        rec, why = st.session_state[kw]
        st.caption(f"권장 {rec}: " + " | ".join(why))
    return [SITEW_ARG, str(int(n))] if n and n != default else []


def arg_inputs(meta: scriptmeta.Meta, tool: Tool, key: str, sets: dict[str, str] | None = None,
               in_paths: list[Path] | None = None) -> list[str]:
    out = []
    hide = {tool.apply_flag, "-h", "--help", *tool.hidden_args, *dup_consts(meta)[1]}
    names = {a.name for a in meta.args}
    bd_mode = BD_DEPTH_ARG in names and BD_LEVELS[0][0] in names
    if bd_mode:
        hide |= {BD_DEPTH_ARG, BD_PARENT_ARG, *(x[0] for x in BD_LEVELS)}
    if PSPLIT_ARG in names:
        hide |= {PSPLIT_ARG, DTM_ARG, *PSPLIT_ALIASES}
        with st.container(border=True):
            out += period_inputs(meta, key, DTM_ARG in names)
    if YEAR_ARG in names:
        hide.add(YEAR_ARG)
        with st.container(border=True):
            out += offset_inputs(meta, key, YEAR_ARG, YEAR_CONST, YEAR_CHOICES,
                                 "**뽑을 연도**  :gray[sites_input 날짜를 연도만 옮겨 같은 기간을 뽑습니다. 여러 개 켜면 연도별로 따로]",
                                 YEAR_HELP)
    if PRIOR_ARG in names:
        hide.add(PRIOR_ARG)
        with st.container(border=True):
            out += offset_inputs(meta, key, PRIOR_ARG, PRIOR_CONST, PRIOR_CHOICES,
                                 "**뽑을 구간**  :gray[모두 같은 일수. 예: 본기간 5/14 ~ 5/17 → 직전 5/10 ~ 5/13 → 그 앞 5/6 ~ 5/9]",
                                 PRIOR_HELP)
    if SITEW_ARG in names:
        hide.add(SITEW_ARG)
        with st.container(border=True):
            out += site_workers_input(meta, key)
    args = [a for a in meta.args if a.name not in hide]
    if bd_mode:
        with st.container(border=True):
            out += breakdown_inputs(meta, key)
            for a in [a for a in args if a.name in BD_EXTRA_ARGS]:
                out += _arg_widget(a, argdocs.doc_for(a.dest, a.name, a.help, tool.id), key)
        args = [a for a in args if a.name not in BD_EXTRA_ARGS]
    docs = {a.name: argdocs.doc_for(a.dest, a.name, a.help, tool.id) for a in args}
    groups: dict[str, list] = {}
    for a in args:
        groups.setdefault(docs[a.name].group, []).append(a)
    for g, items in groups.items():
        box = st.container() if not g else st.expander(f"{g} (선택)", expanded=False)
        with box:
            for a in items:
                if a.name == GLOBAL_US_ARG:
                    out += global_us_input(meta, key, sets or {}, in_paths or [])
                else:
                    out += _arg_widget(a, docs[a.name], key)
    return out


def input_files(meta: scriptmeta.Meta, tool: Tool, sets: dict[str, str], script: Path, key: str) -> list[Path]:
    paths = []
    for n in tool.inputs:
        c = meta.consts.get(n)
        if not c:
            continue
        # Path(__file__).resolve().parent / "x.csv" 처럼 적힌 상수도 읽는다
        p = resolve_path_src(sets.get(n, c.src), script, meta.consts)
        if p is None:
            continue
        paths.append(p)
        with st.expander(f"입력 파일 | {n} = {p.name}", expanded=False):
            if p.suffix.lower() == ".csv":
                if csv_editor(p, f"{key}_{n}"):
                    st.rerun()
                if "sites" in p.name.lower() and "daterange" not in p.name.lower() and p.exists():
                    from core import safety
                    for lvl, msg in safety.check_sites(safety.read_sites(p)):
                        (st.error if lvl == "err" else st.warning)(msg)
            elif p.exists():
                text_editor(p, f"{key}_{n}")
            else:
                st.caption(f"아직 없는 파일입니다: {p.name} (설정 값을 바꾸거나 파일을 만든 뒤 다시 열면 편집할 수 있습니다)")
    return paths


def render(tool_id, header: bool = True):
    tool = tool_id if isinstance(tool_id, Tool) else BY_ID[tool_id]
    root = settings.current_root()
    if header:
        page_header(f"{tool.menu} | {root.name}", tool.title, tool.note)
    script, versions = resolve(tool, root)
    if not script:
        st.warning(f"이 작업 폴더에 `{tool.folder}/{tool.pattern}` 가 없습니다. 사이드바에서 작업 폴더를 바꿔 보세요.")
        return
    meta = scriptmeta.read(script)
    if meta.error:
        st.error(f"스크립트를 읽지 못했습니다: {meta.error}")
        return
    chips_ = [(script.name, "info")]
    if len(versions) > 1:
        chips_.append((f"다른 버전 {len(versions) - 1}개", "mute"))
    st.markdown(kind_chip(tool.kind) + " ", unsafe_allow_html=True)
    chips(*chips_)
    if len(versions) > 1:
        names = [p.name for p in versions]
        pick = st.selectbox("실행할 버전", names, index=0, key=f"ver_{tool_id}")
        script = versions[names.index(pick)]
        meta = scriptmeta.read(script)
    if tool_id == "seg_input_us":
        us_rs_note(meta, root)
    if meta.doc:
        with st.expander("도구 설명 (스크립트 docstring)", expanded=False):
            st.markdown(meta.doc)
    guide_box(script, tool.id)
    ph = meta.placeholders()
    if ph:
        st.warning(f"스크립트에 아직 예시 값(YOUR_ 등)인 상수가 있습니다: {', '.join(ph)}. "
                   "아래에서 값을 넣어야 실행할 수 있습니다.", icon=":material/edit_note:")

    key = tool_id
    st.subheader("설정", divider="gray")
    mem = formmem.begin(script.parent, key)      # 폴더마다 따로 (Campaign Main 은 cutoff 폴더마다)
    mem_box = st.container()
    arg_names = {a.name for a in meta.args}
    owned = {c for a, c in ARG_OWNED_CONSTS.items() if a in arg_names}   # 아래 '입력' 스위치가 맡는 상수
    owned |= dup_consts(meta)[0]
    is_lookup = tool.id in LOOKUP_TOOLS
    if is_lookup:
        owned.add(LOOKUP_CONST)
    has_fx = FX_MODE_CONST in meta.consts
    if has_fx:
        owned |= set(FX_OWNED)
    main = [n for n in tool.fields if n in meta.consts and n not in owned]
    for n in ph:
        if n not in main:
            main.append(n)
    sets = lookup_dir_input(meta, root, key) if is_lookup else {}
    sets.update(const_inputs(meta, main, key))
    fx_stop = []
    if has_fx and sets.get("APPLY_CURRENCY", str(_const(meta, "APPLY_CURRENCY", True))) == "True":
        fx_sets, fx_stop = fx_inputs(meta, key)
        sets.update(fx_sets)
    rest = [c.name for c in meta.user_consts() if c.name not in main and c.name not in owned]
    if rest:
        with st.expander(f"기타 설정 {len(rest)}개", expanded=False):
            sets.update(const_inputs(meta, rest, key))
    if sets:
        st.caption("바꾼 설정: " + ", ".join(sets) + "  (스크립트 파일은 그대로, 이번 실행에만 적용)")
    unresolved = [n for n in ph if n not in sets]
    in_paths = input_files(meta, tool, sets, script, key)

    args = []
    if tool.id == "currency":
        args = currency_args(root, key)
    elif [a for a in meta.args if a.name not in (tool.apply_flag, "-h", "--help")]:
        st.subheader("입력", divider="gray")
        ex = argdocs.EXAMPLES.get(tool.id)
        if ex:
            with st.expander("쓰는 예", expanded=True, icon=":material/lightbulb:"):
                st.markdown("\n".join(f"- {x}" for x in ex))
        args = arg_inputs(meta, tool, key, sets, in_paths)
        with st.expander("직접 입력 (고급)", expanded=False):
            formmem.slot(f"x_{key}", "", "직접 입력")
            extra = st.text_input("명령줄에 그대로 붙일 인자", key=f"x_{key}",
                                  help="위 칸에 없는 인자를 스크립트 명령줄 형식 그대로 넣습니다. 보통은 비워 둡니다.")
        if extra.strip():
            import shlex
            args += shlex.split(extra, posix=False)

    mem_now = mem.finish()
    mem.bar(mem_box, mem_now)

    st.subheader("실행", divider="gray")
    if fx_stop:
        st.info(" ".join(fx_stop), icon=":material/currency_exchange:")
        return
    if unresolved:
        st.info(f"아직 실행할 수 없습니다. 예시 값으로 남은 설정: {', '.join(unresolved)}\n\n"
                "공개 repo 에서 가져온 사본이라 실제 값이 비어 있는 상태입니다. 위 설정에 값을 넣거나, "
                "실제 값이 들어 있는 작업 폴더를 사이드바에서 고르세요.", icon=":material/lock:")
        return
    check = [str(meta.consts[n].src) for n in tool.project_consts if n in meta.consts and n not in sets]
    restore_last(tool, script.parent, key)
    jid0 = st.session_state.get(f"job_{key}")
    jid = run_panel(tool, script, sets, args, key, check_values=check, input_paths=in_paths)
    if jid and jid != jid0:
        mem.ran(mem_now)                        # 실행한 값은 '이전 값' 에 남긴다
    next_steps(jid)
    if is_lookup:
        pick = st.session_state.get(f"lkdir_{key}") or workspace.LOOKUP_DEFAULT
        d = root / workspace.LOOKUP_PARENT / pick
        st.subheader("조회 결과", divider="gray")
        st.caption(f"저장할 폴더 `{pick}` 에 있는 파일입니다. 새로고침해도 남아 있습니다.")
        show_files(d, result_files(d), f"{key}_{pick}")


# 한 화면에서 "종류" 로 골라 쓰는 도구 묶음. 첫 도구 id 가 메뉴에 남고 나머지는 그 화면 안에서 고른다
VARIANT_GROUPS: dict[str, list[tuple[str, str]]] = {
    "seg_input": [("seg_input", "기본 (Global)"), ("seg_input_us", "US (구 AA R/S)"),
                  ("seg_input_scn", "CC 하위 breakdown"), ("seg_input_batch", "Ref Batch (lookup CSV 로 묶음)")],
    "seg_lookup_cli": [("seg_lookup", "바로 보기"), ("seg_lookup_cli", "조건으로 찾아 저장"),
                       ("seg_lookup_owner", "owner 로 찾아 저장"), ("seg_lookup_pjt", "프로젝트에서 찾아 저장"),
                       ("seg_edit", "고치기 / 되돌리기")],
    "dr_list": [("dr_list", "목록 보기"), ("dr_upsert", "만들기 + 고치기 (Upsert)"), ("dr_create", "만들기만"),
                ("dr_update", "고치기만"), ("dr_single", "하나만 고치기")],
    "panel_contents": [("panel_contents", "복제 + 세그 교체 (CC)"), ("panel_recomm", "복제 + 세그 교체 (Recomm)"),
                       ("panel_date", "기간 바꾸기"), ("panel_collapse", "표 접기")],
}
VARIANT_PARENT = {i: (g, n) for g, vs in VARIANT_GROUPS.items() for i, n in vs}   # 도구 id → (메뉴 id, 이름)
GROUP_TITLES = {"seg_input": "Input CSV Maker", "seg_lookup_cli": "Segment Lookup", "dr_list": "Date Ranges",
                "panel_contents": "Panels"}


# 스크립트 화면이 아니라 따로 만든 화면인 종류
VIEW_VARIANTS = {"seg_lookup": seg_lookup.render, "seg_edit": seg_edit.render}


def group_render(group: str):
    root = settings.current_root()
    opts = [(i, n) for i, n in VARIANT_GROUPS[group] if i == group or i in VIEW_VARIANTS or resolve(BY_ID[i], root)[0]]
    labels = [n for _, n in opts]
    key = f"vg_{group}"
    if st.session_state.get(key) not in labels:
        st.session_state[key] = labels[0]
    pick = st.radio("종류", labels, horizontal=True, key=key, help="이 작업 폴더에 스크립트가 있는 것만 보입니다.")
    tid = opts[labels.index(pick)][0]
    (VIEW_VARIANTS.get(tid) or (lambda: render(tid)))()


# ── Extract, Reshape 모드 (테마 고르듯 화면 맨 위에서 고른다. 고른 모드는 두 화면이 같이 쓴다) ──
MODES = ["기본 (범용)", "Campaign Main", "Contents"]
MODE_NOTES = {
    "기본 (범용)": "어떤 AA 프로젝트든 패널, 테이블(자유형 표)을 site 별, 기간별로 뽑아 정리합니다.",
    "Campaign Main": "캠페인 성과 프로젝트에서 main raw 와 others raw(Next Pages, Multi Purchase, Best Selling)를 만듭니다. "
                     "추출은 기본과 같은 추출기를 쓰고, 정제는 캠페인 cutoff 폴더의 전용 스크립트를 씁니다.",
    "Contents": "콘텐츠 클릭 분석 프로젝트(Tier1, Tier2) 전용 추출, 정제입니다. 패널 구조가 달라 스크립트가 따로입니다.",
}
MODE_PAGES = {"extract": {"Contents": "extract_contents"}, "reshape": {"Contents": "reshape_contents"}}
MODE_CHILD = {"extract_contents": ("extract", "Contents"), "reshape_contents": ("reshape", "Contents")}
CAMPAIGN_RESHAPES = {"main raw": "RESHAPE_performance_main_raw_v*.py",
                     "others raw (Next Pages, Multi Purchase, Best Selling)": "RESHAPE_performance_others_raw_v*.py"}
CAMPAIGN_SCAN_DEPTH = 3          # 작업 폴더 아래 몇 단계까지 cutoff 폴더를 찾을지


def _mode_pick(page: str) -> str:
    st.session_state.setdefault("extract_mode", MODES[0])
    k = f"mode_{page}"
    st.session_state[k] = st.session_state["extract_mode"]
    pick = st.radio("모드", MODES, horizontal=True, key=k,
                    on_change=lambda: st.session_state.__setitem__("extract_mode", st.session_state[k]),
                    help="\n\n".join(f"{m}: {n}" for m, n in MODE_NOTES.items()))
    return pick


def _campaign_folders(root: Path, pattern: str) -> list[Path]:
    found = set()
    for d in range(CAMPAIGN_SCAN_DEPTH + 1):
        for f in root.glob("/".join(["*"] * d + [pattern])):
            if "old" not in [x.lower() for x in f.relative_to(root).parts[:-1]]:
                found.add(f.parent)
    return sorted(found, key=lambda p: str(p).lower())


def campaign_reshape():
    root = settings.current_root()
    kind = st.radio("만들 것", list(CAMPAIGN_RESHAPES), horizontal=True, key="cm_kind")
    pattern = CAMPAIGN_RESHAPES[kind]
    folders = _campaign_folders(root, pattern)
    if not folders:
        st.info(f"이 작업 폴더({root.name})에는 Campaign Main 정제 스크립트(`{pattern}`)가 있는 폴더가 없습니다. "
                "캠페인 폴더(cutoff 폴더가 있는 곳)를 사이드바 작업 폴더로 고르세요.")
        return
    folder = st.selectbox("cutoff 폴더  :gray[이 폴더의 output 을 정리합니다. 처음엔 가장 최근에 고친 폴더]", folders,
                          key="cm_folder", index=max(range(len(folders)), key=lambda i: (folders[i] / "output").stat().st_mtime
                                                     if (folders[i] / "output").exists() else folders[i].stat().st_mtime),
                          format_func=lambda p: str(p.relative_to(root)) if p != root else ".",
                          help="각 차수(cutoff) 폴더에 그 차수 전용 정제 스크립트가 있습니다. 환율 파일, 세그 규칙이 "
                               "차수마다 다를 수 있어 폴더의 스크립트를 그대로 씁니다.")
    rel = folder.relative_to(root).as_posix() if folder != root else "."
    render(replace(BY_ID["reshape"], id=f"cm_{'main' if 'main' in pattern else 'others'}", folder=rel,
                   pattern=pattern, fields=[], inputs=[]), header=False)


MODE_TITLES = {("extract", "기본 (범용)"): "Extract", ("extract", "Campaign Main"): "Extract | Campaign Main",
               ("extract", "Contents"): "Extract | Contents", ("reshape", "기본 (범용)"): "Reshape",
               ("reshape", "Campaign Main"): "Reshape | Campaign Main", ("reshape", "Contents"): "Reshape | Contents"}
MODE_PAGE_NOTES = {
    ("extract", "Campaign Main"): "캠페인 성과 프로젝트를 site 별, 기간별로 뽑습니다 (기본과 같은 추출기). 다 뽑으면 Reshape 화면 "
                                  "Campaign Main 모드에서 main raw, others raw 를 만듭니다. 차수별로 나눠 뽑으려면 Extract > Workspaces 를 쓰세요.",
    ("reshape", "Campaign Main"): "Extract 결과(stack_data_extract_*)를 캠페인 리포트 RAW 시트 형식(main raw, others raw)으로 바꿉니다. "
                                  "revenue 환율도 그 폴더 설정대로 적용합니다.",
}


# 추출 결과 파일 2종 중 정제가 쓰는 쪽 안내 (세 모드 공통: 기본, Campaign Main, Contents 정제 모두 stack 을 읽는다)
OUTPUT_FILE_NOTES = {
    "extract": "결과 파일은 2가지입니다. stack_data_extract_* (세로형) 가 Reshape 에 쓰이는 데이터이고, "
               "table_data_extract_* (가로형, AA 표 모양 그대로) 는 눈으로 확인하는 용도입니다.",
    "reshape": "Extract 결과 중 stack_data_extract_* (세로형) 를 읽습니다. table_data_extract_* 는 쓰지 않습니다.",
}


def mode_render(page: str):
    root = settings.current_root()
    mode = st.session_state.get("extract_mode", MODES[0])
    tid = MODE_PAGES[page].get(mode, page)
    tool = BY_ID[tid]
    page_header(f"Extract | {root.name}", MODE_TITLES[(page, mode)],
                MODE_PAGE_NOTES.get((page, mode)) or tool.note)
    mode = _mode_pick(page)
    _small(OUTPUT_FILE_NOTES[page], BD_NOTE_COLOR)
    if page == "reshape" and mode == "Campaign Main":
        campaign_reshape()
        return
    tid = MODE_PAGES[page].get(mode, page)
    if tid != page and resolve(BY_ID[tid])[0] is None:
        st.info(f"이 작업 폴더에는 {mode} 스크립트(`{BY_ID[tid].folder}/{BY_ID[tid].pattern}`)가 없습니다.")
        return
    render(tid, header=False)


# ── Segment Maker (Input CSV Maker, Segment-ref Cache, Create / Update 를 한 화면으로. Extract 처럼 모드를 고른다) ──
SEG_PAGE = "seg_create"                       # 메뉴에 남는 화면 id
SEG_TITLE = "Segment Maker"
SEG_MODES = ["기본 (범용)", "Contents"]
SEG_MODE_NOTES = {
    "기본 (범용)": "직접 쓴 입력 CSV 나 DSL 로 세그를 만들거나 고칩니다. Segment Lookup 으로 받은 정의를 고쳐 넣어도 됩니다. "
                   "참조 세그 캐시와 input maker 는 필요 없습니다.",
    "Contents": "콘텐츠 클릭 분석용 세그(CC_NN 와 그 (Visit), (Delayed Purchase))를 명세 CSV 에서 한 번에 만듭니다. "
                "1. 참조 세그 캐시, 2. Input CSV, 3. Create / Update 순서로 진행합니다.",
}
SEG_STEPS = ["1. 참조 세그 캐시", "2. Input CSV", "3. Create / Update"]
SEG_STEP_TOOLS = {SEG_STEPS[0]: "seg_prewarm", SEG_STEPS[2]: "seg_create"}   # 2단계는 Input CSV Maker 묶음
SEG_HIDDEN = {"seg_prewarm", "seg_input", "seg_input_us", "seg_input_scn", "seg_input_batch"}   # 메뉴에서 뺀 도구
# 다른 화면에서 이 도구로 오면 Segment Maker 의 어느 모드, 단계로 갈지
SEG_CHILD = {"seg_create": (SEG_MODES[0], SEG_STEPS[0]), "seg_create_contents": ("Contents", SEG_STEPS[2]),
             "seg_prewarm": ("Contents", SEG_STEPS[0])} | {
    i: ("Contents", SEG_STEPS[1]) for i in ("seg_input", "seg_input_us", "seg_input_scn", "seg_input_batch")}
SEG_CONTENTS_WHY = """**왜 참조 세그 캐시가 먼저 필요한가**

콘텐츠 세그는 CC_NN 기본 세그 1개마다 두 가지를 더 만듭니다.

| 세그 | 조건 | 참조하는 세그 |
|---|---|---|
| CC_NN (접미사 없음) | 콘텐츠 클릭 (hit) | 없음 |
| CC_NN (Visit) | 같은 방문 안에서 콘텐츠 클릭 + 캠페인 메인 페이지 방문 | Campaign Main Page (Evar 판) |
| CC_NN (Delayed Purchase) | 한 방문에서 (Visit 조건 THEN 장바구니 담기), 그 방문엔 주문 없음 THEN 이후 방문에서 주문 | Campaign Main Page (Evar 판) + Add to Cart Visit |

AA 는 세그 안에서 다른 세그를 id 로 참조하는 정의를 받지 않아서, 참조 세그의 정의를 그대로 펼쳐 넣어야 합니다.
그래서 1단계에서 두 참조 세그의 정의를 캐시 파일(`segment_ref_cache_<이름>.json`)로 받아 두고,
2단계 input maker 가 그 캐시에서 **이름으로** 참조 세그를 찾아 input CSV 에 펼칩니다.
캐시가 없거나 이름이 비어 있으면 참조 조건이 통째로 빠진 CSV 가 나옵니다.

- 캠페인마다: Campaign Main Page_Evar 세그 (Global, US 각 1개). 캠페인이 바뀌면 새로 받습니다
- 캠페인과 무관: Add to Cart Visit (Global, US). 이미 받아 둔 캐시를 그대로 씁니다
- 원본 세그를 AA 에서 고쳤으면 refresh 를 켜고 다시 받아야 합니다. 안 그러면 예전 정의로 만들어집니다
- 3단계 Create / Update 의 `CACHE_NAME` 에 같은 캐시 이름을 넣습니다
"""


def seg_render():
    root = settings.current_root()
    st.session_state.setdefault("seg_mode", SEG_MODES[0])
    mode = st.session_state["seg_mode"]
    page_header(f"Segments | {root.name}", f"{SEG_TITLE} | {mode}" if mode != SEG_MODES[0] else SEG_TITLE,
                SEG_MODE_NOTES[mode])
    st.session_state["seg_mode_w"] = mode          # 다른 화면에서 seg_mode 를 바꿔 보내도 위젯과 부딪히지 않게 따로 둔다
    mode = st.radio("모드", SEG_MODES, horizontal=True, key="seg_mode_w",
                    on_change=lambda: st.session_state.__setitem__("seg_mode", st.session_state["seg_mode_w"]),
                    help="\n\n".join(f"{m}: {n}" for m, n in SEG_MODE_NOTES.items()))
    if mode == SEG_MODES[0]:
        render("seg_create", header=False)
        return
    with st.expander("Contents 세그 만드는 순서와 참조 세그 캐시가 필요한 이유", expanded=False):
        st.markdown(SEG_CONTENTS_WHY)
    st.session_state.setdefault("seg_step", SEG_STEPS[0])
    st.session_state["seg_step_w"] = st.session_state["seg_step"]
    step = st.segmented_control("단계", SEG_STEPS, key="seg_step_w", selection_mode="single",
                                on_change=lambda: st.session_state.__setitem__(
                                    "seg_step", st.session_state["seg_step_w"] or SEG_STEPS[0])) or SEG_STEPS[0]
    if step == SEG_STEPS[1]:
        group_render("seg_input")
    else:
        render(SEG_STEP_TOOLS[step], header=False)


def seg_fn():
    def _f():
        seg_render()
    _f.__name__ = "seg_maker"
    return _f


def mode_fn(page: str):
    def _f():
        mode_render(page)
    _f.__name__ = f"mode_{page}"
    return _f


def group_fn(group: str):
    def _f():
        group_render(group)
    _f.__name__ = f"group_{group}"
    return _f


def page_fn(tool_id: str):
    def _f():
        render(tool_id)
    _f.__name__ = f"tool_{tool_id}"
    return _f
