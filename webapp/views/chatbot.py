# chatbot.py
# 2026-12-15  Jonghyun Park w/ Claude
"""오른쪽 아래 떠 있는 도움말 버튼과 대화창.

기본 답은 core/helpbot.py 가 적어 둔 설명에서 찾는다 (AI, 인터넷 안 씀).
사용자가 'AI 연결하기' 로 자기 PC 의 AI 를 연결하면 core/ailink.py 로 묻고, 실패하면 기본 답으로 대신한다.
"""
from __future__ import annotations

import html
import ipaddress
import json
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from core import ailink, helpbot, nav
from core.paths import JOBS_DIR

# ════ 바꿀 수 있는 값 ════
HELLO = "사용법을 물어보세요. 설명에서 찾아 답하고, 맞는 화면을 열어 드립니다."
SUGGEST = ["환율 기준 어디서 바꿔?", "Workspaces 랑 Extract 차이", "반영 버튼이 안 눌려"]
SUGGEST_AI = ["처음인데 작년이랑 비교해서 뽑으려면?", "세그 만들어서 팀원에게 공유까지 하려면?", "추출이 너무 오래 걸려"]
NOT_FOUND = "맞는 설명을 찾지 못했습니다. 다른 말로 다시 물어보거나 사용 설명 화면을 봐 주세요."
MAX_MSGS = 40               # 대화창에 남길 말 수
SIZES = [(340, 220), (400, 330), (560, 480), (760, 600)]     # 창 크기 단계: 폭, 대화 칸 높이(px). 재구매 웹과 같은 값
FONT_MIN, FONT_MAX, FONT_STEP = 80, 160, 10             # 글자 크기 %
DEFAULT_VIEW = {"size": 1, "font": 100}
VIEW_STORE = JOBS_DIR / "chat_view.json"                # 고른 크기 (이 PC 에만, git 제외)
FAB_ICON = ":material/chat:"

CSS = """
<style>
.st-key-helpbot { position: fixed; right: 24px; bottom: 22px; width: auto !important; z-index: 1000; }
.st-key-helpbot [data-testid="stPopoverButton"] {
  width: 27px; min-width: 27px; height: 27px; min-height: 27px; padding: 0; border-radius: 50%; border: none; justify-content: center;
  background: #4F46E5 !important; box-shadow: 0 3px 9px rgba(0,0,0,.28); }
.st-key-helpbot [data-testid="stPopoverButton"]:hover { filter: brightness(1.1); }
.st-key-helpbot [data-testid="stPopoverButton"] * { color: #fff !important; }
.st-key-helpbot [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] { font-size: 1rem !important; }
.st-key-helpbot [data-testid="stPopoverButton"][aria-expanded="true"] [data-testid="stIconMaterial"] { font-size: 0 !important; transform: none; }
.st-key-helpbot [data-testid="stPopoverButton"][aria-expanded="true"] [data-testid="stIconMaterial"]::after { content: "close"; font-size: 1rem !important; }
.st-key-helpbot [data-testid="stPopoverButton"] > div > :not(:first-child) { display: none; }   /* 펼침 화살표 */
.st-key-helpbot [data-testid="stPopoverButton"], .st-key-helpbot [data-testid="stPopoverButton"] * { margin: 0; gap: 0; line-height: 1; }
.st-key-helpbot [data-testid="stPopoverButton"] div, .st-key-helpbot [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {
  display: flex; align-items: center; justify-content: center; padding: 0; }
.st-key-helpbot [data-testid="stPopoverButton"]:not([aria-expanded="true"]) [data-testid="stIconMaterial"] { transform: translateY(.4px); }   /* 말풍선은 꼬리 때문에 위로 떠 보인다 */
[data-testid="stPopoverBody"]:has(.st-key-helpbot_body) { border-radius: 22px !important; }
.block-container { padding-bottom: 5.5rem; }
.st-key-hb_bat { position: fixed; right: 72px; bottom: 29px; z-index: 1000; width: auto !important; zoom: .82; }   /* 배터리: 재구매 웹과 같은 값 */
.hb-bats { display: inline-flex; gap: 12px; align-items: center; font-size: .74rem; white-space: nowrap; color: light-dark(#111827, #E5E7EB);
  background: light-dark(#FFFFFF, #0E1117); border: 1px solid light-dark(#E5E7EB, #2A2F3A); border-radius: 999px; padding: 4px 11px;
  box-shadow: 0 2px 8px rgba(0,0,0,.16); }
.hb-bats .one { display: inline-flex; gap: 5px; align-items: center; }
.hb-bat { position: relative; width: 26px; height: 12px; border: 1.5px solid currentColor; border-radius: 3px; padding: 1px; opacity: .9; }
.hb-bat::after { content: ""; position: absolute; right: -4px; top: 2.5px; width: 2px; height: 5px; background: currentColor; border-radius: 1px; }
.hb-bat i { display: block; height: 100%; border-radius: 1px; }
</style>
"""


@st.cache_resource
def _pool() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=2, thread_name_prefix="helpbot")


def _title(page: str) -> str:
    from views import guide
    return next((g.title for g in guide.GUIDE if g.id == page), "사용 설명" if page == "guide" else page)


# ── 보기 (창, 글자 크기) ──
def _view() -> dict:
    if "hb_look" not in st.session_state:
        try:
            v = json.loads(VIEW_STORE.read_text(encoding="utf-8"))
            v = {"size": min(max(int(v["size"]), 0), len(SIZES) - 1), "font": min(max(int(v["font"]), FONT_MIN), FONT_MAX)}
        except (OSError, ValueError, KeyError, TypeError):
            v = dict(DEFAULT_VIEW)
        st.session_state["hb_look"] = v
    return st.session_state["hb_look"]


def _resize(key: str, step: int, low: int, high: int):
    v = _view()
    v[key] = min(max(v[key] + step, low), high)
    try:
        VIEW_STORE.parent.mkdir(parents=True, exist_ok=True)
        VIEW_STORE.write_text(json.dumps(v), encoding="utf-8")
    except OSError:
        pass                                            # 저장을 못 해도 지금 화면에는 적용된다


def _view_css() -> str:
    v = _view()
    w, h = SIZES[v["size"]]
    z, body = v["font"] / 100, ".st-key-helpbot_body"
    return f"""<style>
[data-testid="stPopoverBody"]:has({body}) {{ width: min({w}px, 94vw); min-width: 0; max-width: 94vw; max-height: calc(100vh - 70px) !important; }}
.st-key-hb_box, [data-testid="stLayoutWrapper"]:has(> .st-key-hb_box) {{ height: min({h}px, calc(100vh - 330px)) !important; min-height: 140px; flex: 0 0 auto !important; }}
{body} :is([data-testid="stChatMessage"], [data-testid="stChatInput"]) {{ zoom: {z}; }}
.st-key-hb_head [data-testid="stHorizontalBlock"] {{ gap: 2px; flex-wrap: nowrap; }}
.st-key-hb_head [data-testid="stColumn"] {{ min-width: 0 !important; }}
.st-key-hb_head button {{ padding: 2px 4px; min-height: 0; white-space: nowrap; }}
</style>"""


def _head():
    v, last = _view(), len(SIZES) - 1
    with st.container(key="hb_head"):
        cols = st.columns([3, .7, .7, .7, .7, 1.6], vertical_alignment="center")
        cols[0].markdown("**도우미**")
        for col, name, icon, tip, off, args in (
                (cols[1], "win_dn", "close_fullscreen", "창 작게", v["size"] == 0, ("size", -1, 0, last)),
                (cols[2], "win_up", "open_in_full", "창 크게", v["size"] == last, ("size", 1, 0, last)),
                (cols[3], "font_dn", "text_decrease", f"글자 작게 (지금 {v['font']}%)", v["font"] <= FONT_MIN,
                 ("font", -FONT_STEP, FONT_MIN, FONT_MAX)),
                (cols[4], "font_up", "text_increase", f"글자 크게 (지금 {v['font']}%)", v["font"] >= FONT_MAX,
                 ("font", FONT_STEP, FONT_MIN, FONT_MAX))):
            col.button("", key=f"hb_{name}", icon=f":material/{icon}:", help=tip, type="tertiary", disabled=off,
                       on_click=_resize, args=args)
        cols[5].button("새 대화", key="hb_clear", type="tertiary", on_click=_new_chat)


# ── 답 만들기 ──
def _basic(q: str) -> dict:
    hits = helpbot.search(q)
    if not hits:
        return {"role": "assistant", "text": NOT_FOUND, "page": "guide", "more": []}
    d = hits[0][1]
    return {"role": "assistant", "text": f"**{d.title}**\n\n{d.body}", "page": d.page, "more": [x.title for _, x in hits[1:]]}


def _reset(ts: float) -> str:
    return time.strftime("%m/%d %H:%M", time.localtime(ts)) if ts else ""


def _battery(cfg: dict) -> str:
    """도움말 버튼 옆 작은 배터리: 남은 한도. 한도를 알려 주지 않는 AI 는 오늘 쓴 양."""
    if not cfg or cfg["provider"] == "web":
        return ""
    u = ailink.usage(cfg["provider"])
    cells = []
    for w in u.get("windows") or []:
        color = "#22A355" if w["left"] > 50 else "#D98A0B" if w["left"] > 20 else "#E5484D"
        tip = f"{w['label']} 한도 {w['left']}% 남음, {_reset(w['reset'])} 초기화 ({u['at']} 기준)"
        cells.append(f'<span class="one" title="{html.escape(tip)}">{html.escape(w["label"])}<span class="hb-bat">'
                     f'<i style="width:{w["left"]}%;background:{color}"></i></span>{w["left"]}%</span>')
    if cells:
        return f'<span class="hb-bats">{"".join(cells)}</span>'
    if u.get("asks") and cfg["provider"] != "ollama":
        return f'<span class="hb-bats" title="이 AI 는 남은 한도를 알려 주지 않습니다">오늘 {u["tokens"]:,} 토큰</span>'
    return ""


def _usage_line(cfg: dict) -> str:
    u = ailink.usage(cfg["provider"])
    if u.get("windows"):
        return "남은 사용량: " + ", ".join(f"{w['label']} {w['left']}%" for w in u["windows"]) + f" ({u['at']} 기준)"
    if u.get("asks") and cfg["provider"] != "ollama":
        return f"오늘 질문 {u['asks']}번, {u['tokens']:,} 토큰 (남은 한도는 이 AI 가 알려 주지 않음)"
    return ""


def _log() -> list:
    return st.session_state.setdefault("hb_log", [])


def _ask(q: str):
    if st.session_state.get("hb_wait"):
        return
    log = _log()
    cfg = _cfg()
    screen = st.session_state.get("hb_screen", "")
    if cfg and cfg["provider"] == "web":
        log += [{"role": "user", "text": q}, {"role": "assistant", "page": "", "more": [], "copy": ailink.web_prompt(q, screen),
                 "text": "아래 글을 오른쪽 위 단추로 복사해서, 쓰시는 AI 를 열고 붙여 넣으세요."}]
    elif cfg:
        st.session_state["hb_wait"] = (_pool().submit(ailink.ask, cfg, q, list(log), screen), q, time.time())
        log.append({"role": "user", "text": q})
    else:
        log += [{"role": "user", "text": q}, _basic(q)]
    del log[:-MAX_MSGS]


def _stop():
    """답 기다리기를 그만둔다. 설치된 프로그램이면 그 프로그램도 끝낸다."""
    if st.session_state.pop("hb_wait", None):
        ailink.stop()
        _log().append({"role": "assistant", "text": "중지했습니다.", "page": "", "more": []})


def _new_chat():
    if st.session_state.pop("hb_wait", None):
        ailink.stop()
    st.session_state["hb_log"] = []


def _is_local() -> bool:
    """이 PC 에서 연 화면인지. 다른 사람이 접속한 화면에서는 이 PC 의 AI 계정을 쓰지 않는다."""
    ip = st.context.ip_address
    try:
        return ip is None or ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def _cfg() -> dict:
    return ailink.load() if _is_local() else {}


def _show(title: str):
    """비슷한 설명 버튼: 그 글을 그대로 보여 준다."""
    d = next((x[0] for x in helpbot._index()[0] if x[0].title == title), None)
    if d:
        st.session_state["hb_log"] += [{"role": "user", "text": title}, {
            "role": "assistant", "text": f"**{d.title}**\n\n{d.body}", "page": d.page, "more": []}]


def _submit():
    q = (st.session_state.get("hb_in") or "").strip()
    if q:
        _ask(q)


@st.fragment(run_every=1.0)
def _wait():
    """AI 답이 왔는지 1초마다 확인한다. 반복문으로 기다리면 그동안 중지 단추가 먹지 않는다."""
    if "hb_wait" not in st.session_state:
        return
    fut, q, t0 = st.session_state["hb_wait"]
    if not fut.done():
        with st.chat_message("assistant", avatar=":material/support_agent:"):
            st.caption(f"답을 쓰는 중입니다... {int(time.time() - t0)}초")
        return
    try:
        ans = {"role": "assistant", **fut.result()}
    except ailink.AIError as e:
        ans = _basic(q) | {"warn": f"{e} 대신 기본 설명에서 찾았습니다."}
    except Exception as e:                              # 예상 못 한 오류도 대화창은 살아 있게
        ans = _basic(q) | {"warn": f"AI 답을 받지 못했습니다 ({type(e).__name__}). 대신 기본 설명에서 찾았습니다."}
    _log().append(ans)
    st.session_state.pop("hb_wait", None)
    st.rerun()


# ── 그리기 ──
def _bubble(i: int, m: dict, last: bool):
    with st.chat_message(m["role"], avatar=":material/support_agent:" if m["role"] == "assistant" else ":material/person:"):
        if m["role"] == "user":
            st.text(m["text"])
            return
        if m.get("warn"):
            st.caption(f":orange[{m['warn']}]")
        st.markdown(m["text"])
        if m.get("copy"):
            st.code(m["copy"], language=None, height=140)
            cols = st.columns(2)
            for j, (n, u) in enumerate(ailink.WEB_LINKS):
                cols[j % 2].link_button(n, u, width="stretch")
        if m["page"] and st.button(f"{_title(m['page'])} 화면 열기", key=f"hb_go{i}", type="primary",
                                   icon=":material/arrow_forward:"):
            nav.go(m["page"])
        if m["more"] and last:
            titles = {r[0].title for r in helpbot._index()[0]}
            st.caption("이어서 볼 만한 것")
            for j, t in enumerate(m["more"]):
                st.button(t, key=f"hb_m{i}_{j}", on_click=_show if t in titles else _ask, args=(t,), width="stretch")


def _chat(cfg: dict):
    log = _log()
    name = ailink.BY_ID[cfg["provider"]].title if cfg else ""
    _head()
    a, b = st.columns([3, 2], vertical_alignment="center")
    a.caption("웹 AI 에 붙여넣기" if cfg and cfg["provider"] == "web" else f":green[●] {name} 연결됨" if cfg else "기본 답변 (AI 없음)")
    if _is_local():
        b.button("AI 설정" if cfg else "AI 연결하기", key="hb_conn", icon=":material/link:", width="stretch",
                 on_click=lambda: st.session_state.update(hb_view="link"))
    line = st.empty()
    if "hb_wait" in st.session_state:
        line.button("중지", key="hb_stop", icon=":material/stop:", on_click=_stop)
    with st.container(height=SIZES[_view()["size"]][1], border=False, autoscroll=True, key="hb_box"):
        with st.chat_message("assistant", avatar=":material/support_agent:"):
            st.markdown(HELLO)
            if not log:
                for i, s in enumerate(SUGGEST_AI if cfg else SUGGEST):
                    st.button(s, key=f"hb_s{i}", on_click=_ask, args=(s,), width="stretch")
        waiting = "hb_wait" in st.session_state
        for i, m in enumerate(list(log)):
            _bubble(i, m, last=not waiting and i == len(log) - 1)
        if waiting:
            _wait()
    if "hb_wait" not in st.session_state:
        line.caption(_usage_line(cfg)) if cfg and _usage_line(cfg) else line.empty()
    st.chat_input("예: 작년 값도 뽑으려면?", key="hb_in", on_submit=_submit)


@st.cache_data(ttl=20, show_spinner=False)
def _found() -> dict[str, bool]:
    return {p.id: ailink.found(p) for p in ailink.PROVIDERS}


def _state(p) -> str:
    ok = _found()[p.id]
    return {"web": "바로 가능", "cli": "설치됨" if ok else "설치 안 됨", "local": "켜져 있음" if ok else "꺼져 있음",
            "api": "키 있음" if ok else "키 필요"}[p.kind]


def _link(cfg: dict):
    st.markdown("**내 PC 의 AI 연결**")
    ids = [p.id for p in ailink.PROVIDERS]
    ids.sort(key=lambda x: not _found()[x])             # 바로 쓸 수 있는 것부터
    pid = st.selectbox("AI 고르기", ids, index=ids.index(cfg["provider"]) if cfg else 0, key="hb_pid",
                       format_func=lambda x: f"{ailink.BY_ID[x].title} ({_state(ailink.BY_ID[x])})")
    p = ailink.BY_ID[pid]
    st.caption(p.note + (f" [키 만들기]({p.keypage})" if p.keypage else ""))
    if p.kind == "cli" and not _found()[pid]:
        st.caption("이 프로그램이 없으면 API 키나 '웹 AI 에 붙여넣기' 를 고르세요.")
    same = bool(cfg) and cfg["provider"] == pid
    new = {"provider": pid, "model": "", "url": ""}
    if pid == "custom":
        new["url"] = st.text_input("주소", value=cfg.get("url", "") if same else "", placeholder="https://.../v1", key="hb_url")
    if p.kind == "api":
        ailink.set_key(pid, st.text_input("API 키", type="password", key=f"hb_key_{pid}",
                                          placeholder="환경변수에 있으면 비워 두기" if not ailink.get_key(pid) else "이미 있음 (바꿀 때만 입력)",
                                          help=f"아래 '이 PC 에 연결 저장' 을 켜면 암호화해 두고 다음에도 씁니다. 환경변수 {p.env} 에 넣어도 됩니다."))
    if p.kind == "web":
        _link_web(new, _keep_toggle(cfg, pid))
        return _link_foot(cfg)
    listed = st.session_state.get(f"hb_models_{pid}", [])
    if p.kind != "cli" and pid != "claude_api":
        if st.button("모델 목록 불러오기", key="hb_list", width="stretch"):
            try:
                listed = st.session_state[f"hb_models_{pid}"] = ailink.models(new)
                if not listed:
                    st.caption(":orange[모델이 없습니다.]")
            except ailink.AIError as e:
                st.caption(f":red[{e}]")
    cur = cfg.get("model", "") if same else p.model
    if listed:
        new["model"] = st.selectbox("모델", listed, index=listed.index(cur) if cur in listed else 0, key=f"hb_msel_{pid}")
    else:
        new["model"] = st.text_input("모델", value=cur, key=f"hb_mtxt_{pid}",
                                     placeholder="비우면 기본 모델" if p.kind == "cli" else "모델 이름").strip()
    if p.kind == "local":
        st.info("질문과 사용 설명은 이 PC 안에서만 쓰입니다.", icon=":material/lock:")
    else:
        extra = " 프로그램이 로그인 계정 이메일과 임시 폴더 경로를 함께 보낼 수 있습니다." if p.kind == "cli" else ""
        st.info("**보내는 것:** 질문, 앞선 대화, 지금 화면 이름, 사용 설명 글\n\n**안 보내는 것:** 로그, 설정 값, 세그, 프로젝트, 작업 기록\n\n"
                f"질문에 적은 글은 그대로 전송되니 회사 데이터는 적지 마세요.{extra}", icon=":material/shield:")
    keep = _keep_toggle(cfg, pid)
    if st.button("연결하고 시험", key="hb_test", type="primary", width="stretch", disabled=p.kind == "cli" and not _found()[pid]):
        try:
            with st.spinner("짧은 말을 하나 보내 보는 중..."):
                ailink.check(new)
            ailink.save(new, keep)
            st.session_state["hb_view"] = "chat"
            st.rerun(scope="fragment")
        except ailink.AIError as e:
            st.error(str(e))
    _link_foot(cfg)


def _keep_toggle(cfg: dict, pid: str) -> bool:
    """켜면 웹 화면을 다시 켜도 연결이 남는다. 이미 연결된 AI 면 누르는 즉시 반영."""
    key = f"hb_keep_{pid}"
    same = bool(cfg) and cfg["provider"] == pid

    def apply():
        ailink.save(cfg, st.session_state[key])
    keep = st.toggle("이 PC 에 연결 저장", value=bool(cfg.get("keep")) if same else False, key=key, on_change=apply if same else None)
    text = "웹 화면을 다시 켜도 연결이 남습니다." if keep else "웹 화면(터미널)을 끄면 연결이 지워집니다."
    if keep and ailink.BY_ID[pid].kind == "api":
        text += " API 키는 Windows 계정으로 암호화해 이 PC 에만 둡니다." if ailink.CAN_SAVE_KEY else " API 키는 저장하지 못하니 환경변수를 쓰세요."
    st.caption(text)
    return keep


def _link_web(new: dict, keep: bool):
    st.info("이 화면은 아무것도 보내지 않습니다. 붙여 넣은 글은 그 AI 로 전송되니 질문에 회사 데이터는 적지 마세요.", icon=":material/shield:")
    if st.button("이 방식으로 쓰기", key="hb_test", type="primary", width="stretch"):
        ailink.save(new, keep)
        st.session_state["hb_view"] = "chat"
        st.rerun(scope="fragment")


def _link_foot(cfg: dict):
    a, b = st.columns(2)
    a.button("돌아가기", key="hb_back", width="stretch", on_click=lambda: st.session_state.update(hb_view="chat"))
    b.button("연결 끊기", key="hb_off", width="stretch", disabled=not cfg, on_click=_off)


def _off():
    ailink.disconnect()
    st.session_state["hb_view"] = "chat"


@st.fragment
def _window():
    st.markdown(_view_css(), unsafe_allow_html=True)
    with st.popover("", icon=FAB_ICON, key="hb_pop"):
        with st.container(key="helpbot_body"):
            cfg = _cfg()
            if st.session_state.get("hb_view") == "link" and _is_local():
                _link(cfg)
            else:
                _chat(cfg)
    mark = _battery(_cfg())
    if mark:
        with st.container(key="hb_bat"):
            st.markdown(mark, unsafe_allow_html=True)


def render(screen: str = ""):
    st.session_state["hb_screen"] = screen
    st.markdown(CSS, unsafe_allow_html=True)
    with st.container(key="helpbot"):
        _window()
