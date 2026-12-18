# ui.py
# 2026-12-15  Jonghyun Park w/ Claude
# updated: 2026-12-18 14:16 — '폴더 열기'를 os.startfile 대신 open_in_file_manager 로(맥 겸용)
"""화면 공통 부품: 스타일, 머리말, 상태 칩, 명령 상자, 작업 추적."""
from __future__ import annotations

import time
from pathlib import Path

import streamlit as st

from .jobs import STATUS_LABEL, elapsed, show_cmd

CSS = """
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css');
html, body, [class*="css"], .stMarkdown, button, input, textarea, select { font-family: 'Pretendard Variable', Pretendard, sans-serif !important; }
code, pre, .stCode { font-family: 'D2Coding', Consolas, monospace !important; }
.block-container { padding-top: 2.2rem; max-width: 1280px; }
.pg-eyebrow { font-size: .78rem; letter-spacing: .06em; text-transform: uppercase; color: var(--text-color); opacity: .55; margin-bottom: .1rem; }
.pg-title { font-size: 1.7rem; font-weight: 700; margin: 0 0 .25rem 0; }
.pg-desc { font-size: .875rem; line-height: 1.5; opacity: .7; margin-bottom: 1.1rem; }
.chip { display: inline-block; padding: .08rem .55rem; border-radius: 999px; font-size: .78rem; font-weight: 600; margin-right: .3rem; border: 1px solid transparent; }
.chip-ok { background: rgba(34,160,90,.12); color: #1d8a4e; border-color: rgba(34,160,90,.25); }
.chip-warn { background: rgba(230,150,20,.13); color: #b06d00; border-color: rgba(230,150,20,.3); }
.chip-err { background: rgba(220,60,60,.12); color: #c23030; border-color: rgba(220,60,60,.28); }
.chip-info { background: rgba(60,120,220,.11); color: #2d62c4; border-color: rgba(60,120,220,.25); }
.chip-mute { background: rgba(128,128,128,.12); opacity: .85; border-color: rgba(128,128,128,.2); }
.tile { border: 1px solid rgba(128,128,128,.22); border-radius: 22px; padding: .8rem 1rem; height: 100%; }
[data-testid="stAlertContainer"], [data-testid="stCode"] pre, [data-testid="stFileUploaderDropzone"],
[data-testid="stDataFrameResizable"], [data-testid="stExpander"] details { border-radius: 16px !important; }
label:has(> span > input[type="checkbox"]:not([role="switch"])) > div:not([data-testid]) { border-radius: 5px !important; }   /* 동그래지면 라디오처럼 보인다 */
.tile-k { font-size: .78rem; opacity: .6; }
.tile-v { font-size: 1.45rem; font-weight: 700; line-height: 1.3; }
.tile-s { font-size: .8rem; opacity: .7; }
.kind-write { color: #c23030; font-weight: 700; }
.kind-read { color: #2d62c4; font-weight: 700; }
.kind-local { color: #1d8a4e; font-weight: 700; }
[data-testid="stSidebarContent"] { padding-bottom: 1.6rem; }
[data-testid="stSidebarNav"] a[href$="/guide"] * { color: light-dark(#0b7a72, #4fd1c5) !important; font-weight: 600; }
</style>
"""

TONE = {"done": "ok", "running": "info", "queued": "mute", "failed": "err", "stopped": "warn",
        "cancelled": "mute", "interrupted": "warn"}
KIND_LABEL = {"write": "AA 반영", "read": "AA 조회", "local": "로컬"}


# Streamlit 은 ⋮ 메뉴의 테마(System, Light, Dark)를 '처음 연 화면 주소'별로 따로 저장한다.
# Home 에서 Dark 를 고르고 다른 화면에서 새로고침하면 그 주소엔 값이 없어 System 으로 돌아가므로,
# 바뀐 값을 모든 화면 주소에 같이 적어 둔다.
THEME_SYNC_JS = """<script>
(function () {
  const ls = window.localStorage, P = "stActiveTheme-", V = "-v2", SNAP = "segmaker-theme-snap", VAL = "segmaker-theme-val";
  function themeKeys() {
    const o = {};
    for (let i = 0; i < ls.length; i++) { const k = ls.key(i); if (k && k.startsWith(P) && k.endsWith(V)) o[k] = ls.getItem(k); }
    return o;
  }
  function paths() {                          // 메뉴에 보이는 화면 + 지금 화면
    const s = new Set(["/", location.pathname]);
    document.querySelectorAll('[data-testid="stSidebarNav"] a[href]').forEach(a => { try { s.add(new URL(a.href).pathname); } catch (e) {} });
    return [...s];
  }
  function sync() {
    const cur = themeKeys(); const raw = ls.getItem(SNAP);
    let val = null;
    if (raw === null) {                       // 처음: 값이 하나뿐이면 그 값, 아니면 Home 주소 값
      const vals = [...new Set(Object.values(cur))];
      val = vals.length === 1 ? vals[0] : (cur[P + "/" + V] ?? null);
    } else {
      let snap = {}; try { snap = JSON.parse(raw); } catch (e) {}
      for (const k in cur) if (cur[k] !== snap[k]) val = cur[k];
    }
    if (val !== null) ls.setItem(VAL, val);
    const want = ls.getItem(VAL);             // 마지막으로 고른 값. '더 보기'로 숨은 화면도 열면 1초 안에 채운다
    if (want !== null) for (const p of paths()) if (ls.getItem(P + p + V) !== want) ls.setItem(P + p + V, want);
    ls.setItem(SNAP, JSON.stringify(themeKeys()));
  }
  if (window.__segThemeSync) clearInterval(window.__segThemeSync);
  window.__segThemeSync = setInterval(sync, 1000); sync();
})();
</script>"""


def style():
    st.markdown(CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.html(THEME_SYNC_JS, unsafe_allow_javascript=True)


def copyright_footer(text: str):
    """사이드바 왼쪽 아래 고정 문구. 사이드바 배경을 이어받아 메뉴를 스크롤해도 겹치지 않고, 접으면 같이 숨는다."""
    t = text.replace("\\", "\\\\").replace('"', '\\"')
    st.markdown(f"""<style>
section[data-testid="stSidebar"]::after {{ content: "{t}"; position: absolute; left: 0; right: 0; bottom: 0;
  padding: .3rem 1rem .4rem; font-size: 7.5px; line-height: 1; color: color-mix(in srgb, currentColor 50%, transparent); background: inherit;
  pointer-events: none; z-index: 5; }}
</style>""", unsafe_allow_html=True)


def page_header(eyebrow: str, title: str, desc: str = ""):
    st.markdown(f'<div class="pg-eyebrow">{eyebrow}</div><div class="pg-title">{title}</div>'
                + (f'<div class="pg-desc">{desc}</div>' if desc else ""), unsafe_allow_html=True)


def chip(text: str, tone: str = "mute") -> str:
    return f'<span class="chip chip-{tone}">{text}</span>'


def chips(*items: tuple[str, str]):
    st.markdown(" ".join(chip(t, k) for t, k in items), unsafe_allow_html=True)


def status_chip(status: str) -> str:
    return chip(STATUS_LABEL.get(status, status), TONE.get(status, "mute"))


def kind_chip(kind: str) -> str:
    return chip(KIND_LABEL.get(kind, kind), {"write": "err", "read": "info", "local": "ok"}.get(kind, "mute"))


def tile(col, k: str, v, s: str = ""):
    col.markdown(f'<div class="tile"><div class="tile-k">{k}</div><div class="tile-v">{v}</div>'
                 f'<div class="tile-s">{s}</div></div>', unsafe_allow_html=True)


def cmd_box(cmd: list[str], cwd: str = ""):
    with st.expander("실행 명령 (터미널에서 그대로 실행 가능)", expanded=False):
        st.code((f"cd \"{cwd}\"\n" if cwd else "") + show_cmd(cmd), language="bash")


def jm():
    from .state import job_manager
    return job_manager()


def track(jid: str | None, height: int = 320, key: str = ""):
    """작업 1개의 상태 + 로그 꼬리. 실행 중이면 2초마다 이 칸만 새로 그리고,
    끝나는 순간 화면 전체를 한 번 그린다 (결과 표, 반영 버튼이 바로 나오고 갱신은 멈춤)."""
    if not jid:
        return None
    m = jm().get(jid)
    if not m:
        return None

    @st.fragment(run_every=2 if m["status"] in ("queued", "running") else None)
    def _box():
        meta = jm().get(jid) or m
        if m["status"] in ("queued", "running") and meta["status"] not in ("queued", "running"):
            st.rerun()
        st.markdown(f"{status_chip(meta['status'])} **{meta['label']}** "
                    f"<span style='opacity:.6'>| {elapsed(meta)}</span>", unsafe_allow_html=True)
        log = jm().read_log(jid, tail=400)
        st.code(log or "(출력 대기 중)", language="text", height=height)
        if meta["status"] in ("queued", "running"):
            if st.button("중지", key=f"stop_{jid}_{key}", icon=":material/stop:"):
                jm().stop(jid)
                st.rerun()
        elif meta["status"] == "done" and meta.get("outputs"):
            with st.expander(f"새로 생긴 파일 {len(meta['outputs'])}개"):
                for p in meta["outputs"][:60]:
                    st.caption(p)
        if meta.get("note"):
            st.caption(meta["note"])
    _box()
    return m


def folder_button(col, path: Path | None, key: str):
    """경로 옆 '폴더 열기'. 파일이면 그 파일이 있는 폴더, 없는 폴더면 있는 데까지 올라가 연다 (이 PC 탐색기)"""
    if path is None:
        return
    target = path if path.is_dir() or path.suffix == "" else path.parent
    near = target
    while not near.exists() and near != near.parent:
        near = near.parent
    tip = str(target) + ("" if target.exists() else f"\n\n아직 없는 폴더라 있는 위치까지 엽니다: {near}")
    if col.button("폴더 열기", key=key, icon=":material/folder_open:", help=tip, width="stretch"):
        from .paths import open_in_file_manager
        open_in_file_manager(near)


def running_banner():
    run = jm().running()
    q = jm().queued()
    if run or q:
        names = ", ".join(r["label"] for r in run[:3])
        st.sidebar.info(f"실행 중 {len(run)}개 | 대기 {len(q)}개\n\n{names}", icon=":material/sync:")


def wait_rerun(sec: float = 0.6):
    time.sleep(sec)
    st.rerun()
