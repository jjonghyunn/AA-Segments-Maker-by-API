# dslview.py
# 2026-12-17  Jonghyun Park w/ Claude
"""세그 DSL 을 색으로 구분해 보여 준다 (VS Code 처럼 괄호 짝마다 같은 색, 예약어, 따옴표 값)."""
from __future__ import annotations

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


def _css() -> str:
    rules = {f"b{i}": c for i, c in enumerate(BRACKET_COLORS)} | COLORS
    body = "".join(f".dsl-{k}{{color:light-dark({a},{b})}}" for k, (a, b) in rules.items())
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


def show_dsl(text: str, key: str) -> None:
    key = f"{key}_{zlib.crc32(text.encode('utf-8')):08x}"      # 다른 파일을 고르면 접기, 컨테이너 선택도 새로
    segs = split_segments(text)
    if len(segs) > 1:
        i = st.selectbox(f"세그 고르기  :gray[{len(segs)}개 중 1개를 보여 줍니다. 글자를 치면 찾습니다]", range(len(segs)),
                         format_func=lambda n: f"{n + 1}. {segs[n][0]}", key=f"dslseg_{key}")
        text, key = segs[i][1], f"{key}_{i}"
    cut = text[:MAX_CHARS]
    raw = st.toggle("원문 보기  :gray[복사할 때]", key=f"dslraw_{key}")
    if raw:
        st.code(cut, language="text", height=BOX_HEIGHT if cut.count("\n") > 24 else "content")
    else:
        b = st.container()                      # 단계가 많으면(실제 18단계) 한 줄을 다 쓴다
        names = containers(cut)
        picked, only = [], True
        if names:
            c, d = st.columns([2.4, 1], vertical_alignment="bottom")
            picked = c.multiselect("컨테이너  :gray[이름이 붙은 묶음. 고르면 위 단계 버튼보다 먼저 적용]", list(names),
                                   format_func=lambda x: f"{x} ({names[x]})" if names[x] > 1 else x,
                                   key=f"dslpick_{key}", placeholder="이름으로 찾기")
            only = d.segmented_control("고른 것", PICK_MODES, default=PICK_MODES[0], key=f"dslmode_{key}",
                                       disabled=not picked, label_visibility="collapsed") != PICK_MODES[1]
        steps = [CLOSE_ALL, *map(str, range(1, max_depth(cut))), OPEN_ALL]
        fold = b.segmented_control("펼칠 단계  :gray[숫자까지 펼치고 더 깊은 것은 접기]", steps, default=OPEN_ALL,
                                   key=f"dslfold_{key}", disabled=bool(picked),
                                   help="1 은 가장 바깥 묶음만, 숫자가 클수록 안쪽까지 폅니다. 괄호 줄을 누르면 그 묶음만 접고 폅니다.")
        level = 0 if fold == CLOSE_ALL else int(fold) if fold and fold.isdigit() else None
        st.html(_css() + f'<pre class="dsl">{to_html(cut, level, picked, only)}</pre>')
    if len(text) > MAX_CHARS:
        st.caption(f"세그 정의가 길어 앞부분 {MAX_CHARS:,}자만 보여 줍니다 (전체 {len(text):,}자). 컨테이너 목록도 앞부분 기준입니다.")
