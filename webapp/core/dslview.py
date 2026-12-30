# dslview.py
# 2026-12-30  Jonghyun Park w/ Claude
"""세그 DSL 을 색으로 구분해 보여 준다 (VS Code 처럼 괄호 짝마다 같은 색, 예약어, 따옴표 값)."""
from __future__ import annotations

import difflib
import html
import re
import zlib

import streamlit as st

# ─── 색 (밝은 화면, 어두운 화면) ───
BRACKET_COLORS = [("#b8860b", "#ffd700"), ("#af00db", "#da70d6"), ("#0b6fd6", "#179fff"), ("#15803d", "#4ade80")]
COLORS = {"kw": ("#0000c8", "#7fb4ff"), "op": ("#795e26", "#dcdcaa"), "str": ("#a31515", "#ce9178"),
          "name": ("#0f766e", "#4ec9b0"), "scope": ("#267f99", "#9cdcfe"), "num": ("#098658", "#b5cea8"),
          "head": ("#6b7280", "#9ca3af"), "bad": ("#dc2626", "#ff6b6b")}
BOX_HEIGHT = 560                 # 이보다 길면 상자 안에서 스크롤
OPEN_ALL, CLOSE_ALL = "모두 펼치기", "모두 접기"      # 그 사이 숫자는 세그 깊이만큼 나온다
PICK_MODES = ["이것만 펼치기", "이것만 접기"]
VIEW_SIDE, VIEW_STACK, VIEW_DIFF = "좌우로", "위아래로", "다른 줄만"
PICK_MAX = 6                     # 한 번에 고를 수 있는 세그 수 (많으면 화면이 무거워짐)
SIDE_MAX = 3                     # 좌우로 볼 때 한 줄에 놓는 세그 수 (넘으면 다음 줄)
DIFF_CONTEXT = 3                 # 다른 줄만 볼 때 앞뒤로 같이 보여 줄 같은 줄 수
# 세그를 하나도 안 골랐을 때의 빈 자리 = 방금 보던 높이 (화면 길이가 달라지면 보던 위치가 튄다)
CONTROL_HEIGHT, VIEW_HEIGHT, NAME_HEIGHT, LINE_HEIGHT, EMPTY_MIN = 228, 85, 81, 20.4, 400     # 버튼들, 보기 고르기, 컨테이너 고르기, 정의 한 줄, 최소
MAX_CHARS = 120000               # 이보다 긴 세그는 앞부분만 (화면이 무거워지지 않게)

_TOKEN = re.compile(r"""
    (?P<str>"[^"\n]*")
  | (?P<name>'[^\n]*?'!)(?=[\w-]+\()
  | (?P<br>[()\[\]{}])
  | (?P<scope>\b(?:hit|visit|visitor|sequence-all|sequence-prefix|sequence-suffix|sequence)\b(?=\())
  | (?P<kw>\b(?:AND|OR|NOT|THEN|WITHIN|AFTER)\b)
  | (?P<op>(?<![\w-])(?:not-)?(?:contains-any-of|contains-all-of|contains|starts-with|ends-with|event-exists|event-not-exists
        |exists|matches|eq-any-of|eq|ne|gt|ge|lt|le|in)(?![\w-])|!=|<=|>=|[=<>])
  | (?P<num>(?<![\w.-])\d+(?:\.\d+)?(?![\w.-]))
""", re.X)
_HEAD = re.compile(r"^(?:---.*|(?:segment_id|id|name|rsid|owner|description|created|modified|tags)\s*:.*)$")
_CLOSE = {")": "(", "]": "[", "}": "{"}


def _span(cls: str, text: str) -> str:
    return f'<span class="dsl-{cls}">{html.escape(text)}</span>'


def split_segments(text: str) -> list[tuple[str, str]]:
    """lookup 파일을 세그마다 나눈다: (이름, 글자). '---' 줄이 없으면 통째로 1개"""
    parts = [x for x in re.split(r"(?m)^(?=---)", text) if x.strip()]
    out = []
    for x in parts:
        if all(y.lstrip().startswith("#") for y in x.splitlines() if y.strip()):
            continue                            # 파일 맨 위의 설명 주석은 세그가 아니다
        m = re.search(r"(?m)^name:[ \t]*(.+)$", x)
        out.append((m.group(1).strip() if m else "(이름 없음)", x.rstrip() + "\n"))
    return out


def _parse(text: str) -> tuple[list[str], dict[int, int], dict[int, str]]:
    """줄마다 색 입힌 html, 접을 수 있는 구간 {여는 줄: 닫는 줄}, 컨테이너 이름 {여는 줄: 이름}"""
    out, stack, folds, names = [], [], {}, {}   # stack: (괄호, 줄 번호)
    for n, line in enumerate(text.splitlines()):
        if _HEAD.match(line):
            if line.startswith("---"):
                stack = []                      # 세그마다 괄호 깊이를 새로 센다
            out.append(_span("head", line))
            continue
        buf, pos = [], 0
        for m in _TOKEN.finditer(line):
            buf.append(html.escape(line[pos:m.start()]))
            kind, tok = m.lastgroup, m.group(m.lastgroup)
            if kind == "name":
                names.setdefault(n, tok[1:-2])
            if kind != "br":
                buf.append(_span(kind, tok))
            elif tok in "([{":
                buf.append(_span(f"b{len(stack) % len(BRACKET_COLORS)}", tok))
                stack.append((tok, n))
            elif stack and stack[-1][0] == _CLOSE[tok]:
                at = stack.pop()[1]
                buf.append(_span(f"b{len(stack) % len(BRACKET_COLORS)}", tok))
                if n > at + 1:                  # 한 줄에서 둘을 열었으면 바깥 것이 나중에 닫혀 남는다
                    folds[at] = n
            else:
                buf.append(_span("bad", tok))   # 짝이 없는 닫는 괄호
            pos = m.end()
        buf.append(html.escape(line[pos:]))
        out.append("".join(buf))
    return out, folds, {n: x for n, x in names.items() if n in folds}


def containers(text: str) -> dict[str, int]:
    """접을 수 있는 컨테이너 이름 → 나오는 횟수 (나온 순서)"""
    out: dict[str, int] = {}
    for x in _parse(text)[2].values():
        out[x] = out.get(x, 0) + 1
    return out


def max_depth(text: str) -> int:
    """접을 수 있는 묶음이 가장 깊게 겹친 수"""
    best, ends = 0, []
    for n, e in sorted(_parse(text)[1].items()):
        while ends and ends[-1] <= n:
            ends.pop()
        ends.append(e)
        best = max(best, len(ends))
    return best


def _open_lines(folds: dict[int, int], names: dict[int, str], level: int | None, picked: set[str], only: bool) -> set[int]:
    """펼쳐 둘 묶음의 여는 줄"""
    if picked:
        hit = [n for n in folds if names.get(n) in picked]
        if not only:
            return set(folds) - set(hit)
        # 고른 묶음 + 그 안쪽 + 거기까지 가는 바깥쪽
        keep, starts = set(), sorted(folds)
        for h in hit:
            keep |= {n for n in starts if h <= n < folds[h] or n < h < folds[n]}
        return keep
    if level is None:
        return set(folds)
    out, ends = set(), []
    for n in sorted(folds):
        while ends and ends[-1] <= n:
            ends.pop()
        if len(ends) < level:
            out.add(n)
        ends.append(folds[n])
    return out


def to_html(text: str, level: int | None = None, picked=(), only: bool = True) -> str:
    """level: 펼쳐 둘 단계 수 (None 이면 모두). picked: 컨테이너 이름. 있으면 level 대신
    only=True 는 그것만 펼치고, False 는 그것만 접는다"""
    lines, folds, names = _parse(text)
    picked = set(picked)
    opened = _open_lines(folds, names, level, picked, only)
    out, ends = [], []                          # ends: 지금 열려 있는 구간의 닫는 줄
    for n, h in enumerate(lines):
        while ends and ends[-1] == n:           # 닫는 괄호 줄은 접어도 보인다
            ends.pop()
            out.append("</details>")
        if n in folds:
            mark = ' class="dsl-pick"' if names.get(n) in picked else ""
            out.append(f'<details{" open" if n in opened else ""}><summary{mark} data-n=" ⋯ {folds[n] - n - 1}줄">'
                       f"{h}</summary>")
            ends.append(folds[n])
        else:
            out.append(f"<div>{h}</div>")
    return "".join(out)


def color_css() -> str:
    """색 규칙 (보기 화면과 고치기 글 칸이 같이 쓴다)"""
    rules = {f"b{i}": c for i, c in enumerate(BRACKET_COLORS)} | COLORS
    return "".join(f".dsl-{k}{{color:light-dark({a},{b})}}" for k, (a, b) in rules.items())


def _css() -> str:
    body = color_css()
    return (f"<style>.dsl{{margin:0;padding:14px 16px 14px 8px;border-radius:16px;background:rgba(128,128,128,.09);"
            f"overflow:auto;max-height:{BOX_HEIGHT}px;font-size:.85rem;line-height:1.5;white-space:pre;tab-size:2}}"
            ".dsl div,.dsl summary{padding-left:1.5em;min-height:1.5em;position:relative}"
            ".dsl summary{cursor:pointer;list-style:none}.dsl summary::-webkit-details-marker{display:none}"
            ".dsl summary.dsl-pick{background:light-dark(#fff3bf,#4d4416)}"
            ".dsl summary:hover{background:rgba(128,128,128,.16)}"
            ".dsl summary::before{content:'▸';position:absolute;left:.3em;opacity:.65}"
            ".dsl details[open]>summary::before{content:'▾'}"
            ".dsl details:not([open])>summary::after{content:attr(data-n);opacity:.6}"
            f"{body}.dsl-kw,[class^='dsl-b']{{font-weight:700}}</style>")


def _box(text: str, level: int | None, picked, only: bool) -> None:
    st.html(_css() + f'<pre class="dsl">{to_html(text, level, picked, only)}</pre>')


def _diff(a: tuple[str, str], b: tuple[str, str]) -> None:
    """두 세그의 다른 줄만 (앞뒤 몇 줄 같이)"""
    lines = list(difflib.unified_diff(a[1].splitlines(), b[1].splitlines(), f"1. {a[0]}", f"2. {b[0]}",
                                      n=DIFF_CONTEXT, lineterm=""))
    if not lines:
        st.success("두 세그 정의가 글자까지 같습니다.", icon=":material/check:")
        return
    plus = sum(x.startswith("+") and not x.startswith("+++") for x in lines)
    minus = sum(x.startswith("-") and not x.startswith("---") for x in lines)
    st.caption(f"빨간 줄(-)은 1번에만, 초록 줄(+)은 2번에만 있습니다. 1번에만 {minus}줄, 2번에만 {plus}줄")
    body = "\n".join(lines)
    st.code(body, language="diff", height=BOX_HEIGHT if body.count("\n") > 24 else "content")


def _labels(segs: list[tuple[str, str, str]]) -> list[str]:
    """세그 이름. 같은 이름이 여러 개면 소속 파일 이름을 붙인다"""
    count: dict[str, int] = {}
    for n, _, _ in segs:
        count[n] = count.get(n, 0) + 1
    return [f"{n}  [{f}]" if count[n] > 1 and f else n for n, _, f in segs]


def _start_edit(ek: str, editor, picked: list[tuple[str, str, int]]) -> None:
    st.session_state[ek] = editor.find(picked)


def _drop(sk: str, i: int) -> None:
    st.session_state[sk] = [x for x in st.session_state.get(sk, []) if x != i]


def _title(n: int, name: str, sk: str, i: int) -> None:
    """세그 이름 + 선택에서 빼는 X 버튼"""
    a, b = st.columns([12, 1], vertical_alignment="center")
    a.markdown(f"**{n}. {name}**")
    b.button("", key=f"{sk}_off{i}", icon=":material/close:", type="tertiary", on_click=_drop, args=(sk, i),
             help="이 세그를 선택에서 뺍니다")


def show_dsl(text: str | list[tuple[str, str]], key: str, editor=None) -> None:
    """text: DSL 글자 1개, 또는 (파일 이름, 글자) 여러 개 (파일을 여러 개 골랐을 때)
    editor: 있으면 '수정하기' 버튼을 붙인다. find([(파일 이름, 세그 이름, 파일 안 순서)]) -> 상태, render(상태)"""
    sources = text if isinstance(text, list) else [("", text)]
    key = f"{key}_{zlib.crc32(''.join(t for _, t in sources).encode('utf-8')):08x}"   # 다른 파일을 고르면 접기, 컨테이너 선택도 새로
    segs = [(n, x, f) for f, t in sources for n, x in split_segments(t)]
    labels = _labels(segs)
    items = [("", sources[0][1])] if len(segs) <= 1 and len(sources) == 1 else [(labels[0], segs[0][1])] if segs else []
    if not items:
        st.caption("볼 세그가 없습니다.")
        return
    ek = f"dsled_{key}"
    editing = editor is not None and ek in st.session_state
    picks = [0] if segs else []
    sk = f"dslseg_{key}"
    if len(segs) > 1:
        st.session_state.setdefault(sk, [0])     # X 버튼도 이 값을 바꾸므로 default= 를 쓰지 않는다
        files = f", 파일 {len(sources)}개" if len(sources) > 1 else ""
        picks = st.multiselect(f"세그 고르기  :gray[{len(segs)}개{files}. {PICK_MAX}개까지 고르면 나란히 놓고 비교합니다. "
                               "이름이 같은 세그는 [파일 이름] 이 붙습니다. 글자를 치면 찾습니다]",
                               range(len(segs)), format_func=lambda n: f"{n + 1}. {labels[n]}",
                               key=sk, placeholder="세그 이름으로 찾기",
                               max_selections=PICK_MAX, disabled=editing)
        if not picks:
            st.html(f'<div style="box-sizing:border-box;height:{st.session_state.get(f"{sk}_h", EMPTY_MIN)}px;border:1px dashed rgba(128,128,128,.45);border-radius:16px;'
                    'padding:72px 16px;text-align:center;opacity:.75"><div style="position:sticky;top:40vh">세그먼트를 선택해 주세요<br>'
                    '<span style="font-size:.85em">위 세그 고르기에서 고르면 여기에 정의가 나옵니다</span></div></div>')
            return
        items = [(labels[i], segs[i][1]) for i in picks]
        key = f"{key}_{'-'.join(map(str, picks))}"
    if editor is not None:
        if editing:
            st.button("수정 그만하고 보기로", key=f"{ek}_x", icon=":material/arrow_back:",
                      on_click=st.session_state.pop, args=(ek, None), help="반영하지 않은 수정은 사라집니다.")
            editor.render(st.session_state[ek])
            return
        nth = [i for f, t in sources for i in range(len(split_segments(t)))]
        st.button(f"수정하기 ({len(picks)}개)", key=f"{ek}_go", type="primary", icon=":material/edit:", disabled=not picks,
                  on_click=_start_edit, args=(ek, editor, [(segs[i][2], segs[i][0], nth[i]) for i in picks]),
                  help="고른 세그의 지금 정의를 AA 에서 읽어 이 자리에서 고칩니다. 미리보기와 확인을 거쳐 AA 에 반영합니다.")
    view = VIEW_SIDE
    if len(items) > 1:
        views = [VIEW_SIDE, VIEW_STACK] + ([VIEW_DIFF] if len(items) == 2 else [])
        view = st.segmented_control("보기", views, default=VIEW_SIDE, key=f"dslview_{key}",
                                    help=f"좌우로는 한 줄에 {SIDE_MAX}개까지 놓습니다. 다른 줄만은 2개를 골랐을 때 씁니다.") or VIEW_SIDE
    if view == VIEW_DIFF:
        for col, (j, i) in zip(st.columns(2), enumerate(picks, 1)):
            with col:
                _title(j, labels[i], sk, i)
        _diff(*items)
        return
    cuts = [(n, t[:MAX_CHARS]) for n, t in items]
    raw = st.toggle("원문 보기  :gray[복사할 때]", key=f"dslraw_{key}")
    level, picked, only = None, [], True
    if not raw:
        b = st.container()                      # 단계가 많으면(실제 18단계) 한 줄을 다 쓴다
        names: dict[str, int] = {}
        for _, t in cuts:
            for x, c in containers(t).items():
                names[x] = names.get(x, 0) + c
        if names:
            c, d = st.columns([2.4, 1], vertical_alignment="bottom")
            picked = c.multiselect("컨테이너  :gray[이름이 붙은 묶음. 고르면 위 단계 버튼보다 먼저 적용]", list(names),
                                   format_func=lambda x: f"{x} ({names[x]})" if names[x] > 1 else x,
                                   key=f"dslpick_{key}", placeholder="이름으로 찾기")
            only = d.segmented_control("고른 것", PICK_MODES, default=PICK_MODES[0], key=f"dslmode_{key}",
                                       disabled=not picked, label_visibility="collapsed") != PICK_MODES[1]
        steps = [CLOSE_ALL, *map(str, range(1, max(max_depth(t) for _, t in cuts))), OPEN_ALL]
        fold = b.segmented_control("펼칠 단계  :gray[숫자까지 펼치고 더 깊은 것은 접기]", steps, default=OPEN_ALL,
                                   key=f"dslfold_{key}", disabled=bool(picked),
                                   help="1 은 가장 바깥 묶음만, 숫자가 클수록 안쪽까지 폅니다. 괄호 줄을 누르면 그 묶음만 접고 폅니다."
                                        + (" 여러 세그를 고르면 모두에 같이 적용됩니다." if len(cuts) > 1 else ""))
        level = 0 if fold == CLOSE_ALL else int(fold) if fold and fold.isdigit() else None

    lines = max(t.count("\n") for _, t in cuts)
    st.session_state[f"{sk}_h"] = round(max(EMPTY_MIN, CONTROL_HEIGHT + VIEW_HEIGHT * (len(cuts) > 1) + NAME_HEIGHT * bool(not raw and names)
                                            + min(BOX_HEIGHT, lines * LINE_HEIGHT + 28)))

    def one(n: int, name: str, t: str) -> None:
        if len(segs) > 1:
            _title(n, name, sk, picks[n - 1])
        if raw:
            st.code(t, language="text", height=BOX_HEIGHT if t.count("\n") > 24 else "content")
        else:
            _box(t, level, picked, only)

    if view == VIEW_SIDE and len(cuts) > 1:
        for s0 in range(0, len(cuts), SIDE_MAX):
            row = cuts[s0:s0 + SIDE_MAX]
            for col, (j, (name, t)) in zip(st.columns(len(row) if len(cuts) <= SIDE_MAX else SIDE_MAX),
                                           enumerate(row, s0 + 1)):
                with col:
                    one(j, name, t)
    else:
        for j, (name, t) in enumerate(cuts, 1):
            one(j, name, t)
    long = [n or "이 세그" for n, t in items if len(t) > MAX_CHARS]
    if long:
        st.caption(f"정의가 길어 앞부분 {MAX_CHARS:,}자만 보여 줍니다: {', '.join(long)}. 컨테이너 목록도 앞부분 기준입니다.")
