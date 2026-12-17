# mdview.py
# 2026-12-17  Jonghyun Park w/ Claude
"""md 파일을 GitHub 처럼 보여 준다 (렌더 뷰).

st.markdown 만으로 안 되는 것을 따로 처리한다:
  - 파일 옆 그림(상대 경로) → st.image
  - <details><summary> → 접는 칸
  - 다른 파일로 가는 상대 링크 → 글자로 (눌러도 열 수 없는 주소라서)
  - $ → 수식으로 읽히지 않게
코드 칸(```, `) 안은 건드리지 않는다.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import streamlit as st

MAX_CHARS = 200_000
NESTED_HEIGHT = 560              # 도구 화면 안에서는 이 높이에서 스크롤 (설정 칸이 멀어지지 않게)
# 문서 제목이 화면 제목보다 커지지 않게
HEAD_CSS = "<style>" + "".join(
    f'[class*="st-key-mdview_"] {h} {{ font-size: {s}rem !important; padding: {p}rem 0 .3rem !important; }}'
    for h, s, p in [("h1", 1.5, .4), ("h2", 1.25, .9), ("h3", 1.08, .7), ("h4", 1, .5)]) + "</style>"
IMG_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
_FENCE = re.compile(r"^\s*(```|~~~)")
_IMG = re.compile(r"^\s*!\[([^\]]*)\]\(([^)\s]+)\)\s*$")
_SUMMARY = re.compile(r"<summary>(.*?)</summary>", re.I | re.S)
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\((?!https?://|mailto:)([^)]+)\)")
_VER = re.compile(r"_v\d+(?:\.\d+)*$")


def _inline(line: str) -> str:
    """코드(`...`) 밖의 글자만 고친다"""
    parts = re.split(r"(`[^`]*`)", line)
    for i in range(0, len(parts), 2):
        t = parts[i].replace("$", r"\$")
        parts[i] = _LINK.sub(lambda m: m.group(1), t)
    return "".join(parts)


def blocks(text: str) -> list[tuple]:
    """[("md", 글) | ("img", 설명, 경로) | ("details", 제목, 안쪽 글)]"""
    out, buf, lines, i, fence = [], [], text.splitlines(), 0, ""

    def flush():
        if "\n".join(buf).strip():
            out.append(("md", "\n".join(buf)))
        buf.clear()

    while i < len(lines):
        ln = lines[i]
        m = _FENCE.match(ln)
        if m and (not fence or fence == m.group(1)):
            fence = "" if fence else m.group(1)
        elif not fence:
            im = _IMG.match(ln)
            if im:
                flush()
                out.append(("img", im.group(1), im.group(2)))
                i += 1
                continue
            if ln.strip().lower().startswith("<details"):
                end = next((j for j in range(i, len(lines)) if "</details>" in lines[j].lower()), None)
                body = "\n".join(lines[i:end + 1]) if end is not None else ""
                s = _SUMMARY.search(body)
                if s:
                    flush()
                    inner = re.sub(r"</?details[^>]*>", "", body[:s.start()] + body[s.end():], flags=re.I)
                    title = html.unescape(re.sub(r"<[^>]+>", "", s.group(1))).strip()
                    out.append(("details", title or "더 보기", inner))
                    i = end + 1
                    continue
            ln = _inline(ln) + ("  " if ln.endswith("  ") and not _inline(ln).endswith("  ") else "")
        buf.append(ln)
        i += 1
    flush()
    return out


def _draw(text: str, base: Path, nested: bool = False) -> None:
    for b in blocks(text):
        if b[0] == "md":
            st.markdown(b[1], unsafe_allow_html=True)        # <sub>, <br> 등. 스크립트는 Streamlit 이 걸러낸다
        elif b[0] == "img":
            p = base / b[2]
            if b[2].startswith(("http://", "https://")):
                st.caption(f"그림 (웹 주소): {b[2]}")         # 밖으로 요청을 보내지 않는다
            elif p.suffix.lower() in IMG_EXTS and p.exists():
                st.image(str(p), caption=b[1] or None)
            else:
                st.caption(f"그림 없음: {b[2]}")
        elif nested:
            st.markdown(f"**{b[1]}**")
            _draw(b[2], base, True)
        else:
            with st.expander(b[1]):
                _draw(b[2], base, True)


def md_file(p: Path, key: str, nested: bool = False) -> None:
    """md 파일 1개. '원문' 을 켜면 글자 그대로. nested = 이미 접는 칸 안일 때"""
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    raw = st.toggle("원문 보기", key=f"mdraw_{key}", help="렌더하지 않은 md 글자 그대로 봅니다.")
    if len(text) > MAX_CHARS:
        st.caption(f"길어서 앞 {MAX_CHARS:,}자만 보여 줍니다.")
        text = text[:MAX_CHARS]
    if raw:
        st.code(text, language="markdown")
    else:
        st.markdown(HEAD_CSS, unsafe_allow_html=True)
        with st.container(border=True, key=f"mdview_{key}", height=NESTED_HEIGHT if nested else "content"):
            _draw(text, p.parent, nested)


def guides_for(script: Path) -> list[Path]:
    """스크립트 옆의 가이드 md: 이름이 같은 것(버전 표시는 무시) 먼저, 그다음 README.md"""
    def base(stem: str) -> str:
        return _VER.sub("", stem).lower()
    try:
        mds = sorted(script.parent.glob("*.md"))
    except OSError:
        return []
    own = [m for m in mds if base(m.stem) == base(script.stem)]
    return own + [m for m in mds if m.name.lower() == "readme.md" and m not in own]


def guide_box(script: Path, key: str) -> None:
    """도구 화면의 '가이드 문서' 접는 칸. 고른 것만 읽는다"""
    files = guides_for(script)
    if not files:
        return
    with st.expander("가이드 문서 (md)", expanded=False, icon=":material/description:"):
        names = [f.name for f in files]
        pick = st.pills("문서", names, key=f"mdpick_{key}", label_visibility="collapsed")
        if pick in names:
            md_file(files[names.index(pick)], f"g_{key}", nested=True)
        else:
            st.caption("볼 문서를 누르세요.")
