# formmem.py
# 2026-12-15  Jonghyun Park w/ Claude
"""도구 화면에서 바꾼 값을 이 PC 에 기억한다. 기본값으로 되돌리기, 이전 값 다시 불러오기.

- 저장 위치: %LOCALAPPDATA%\\aa_segment_maker\\form_values.json (OneDrive, git 밖. PC 마다 따로)
- 스크립트 폴더 + 도구 화면마다 따로 기억한다. 스크립트 기본값과 달라진 값만 적는다
- 스크립트 기본값이 그 사이 바뀌었으면 기억한 값을 쓰지 않고 '이전 값' 으로 옮긴다 (옛 값이 새 값을 덮지 않게)
- 이전 값(history)은 되돌리기, 실행 때마다 쌓는다 (화면마다 최근 HISTORY_MAX 개)
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

import streamlit as st

from .paths import JOBS_DIR

HISTORY_MAX = 10
OLD_DAYS = 7                     # 마지막으로 고친 지 이만큼 지나면 확인하라고 알림
PREVIEW_CHARS = 40
WHY = {"reset": "되돌리기 전", "run": "실행한 값", "default": "기본값이 바뀌어 뺀 값", "load": "다른 값을 불러오기 전"}
_LOCK = threading.Lock()


def store_path() -> Path:
    env = os.environ.get("SEGMAKER_FORM_STORE")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) / "aa_segment_maker" if base else JOBS_DIR) / "form_values.json"


def _read() -> dict:
    try:
        d = json.loads(store_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _update(scope: str, fn) -> None:
    """파일을 새로 읽어 이 화면 것만 고쳐 쓴다 (다른 탭이 쓴 다른 화면 값을 지우지 않게). 실패해도 화면은 계속"""
    with _LOCK:
        d = _read()
        rec = d.get(scope) or {}
        fn(rec)
        d[scope] = rec
        p = store_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass


def _push(rec: dict, values: dict, why: str, at: str = "") -> None:
    if not values:
        return
    plain = {k: x["v"] for k, x in values.items()}
    hist = [h for h in rec.get("history", []) if {k: x["v"] for k, x in h["values"].items()} != plain]
    hist.insert(0, {"at": at or _now(), "why": why, "values": values})
    rec["history"] = hist[:HISTORY_MAX]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _short(v) -> str:
    t = {True: "켬", False: "끔"}.get(v) if isinstance(v, bool) else " / ".join(str(v).split("\n"))
    t = t or "(비움)"
    return t if len(t) <= PREVIEW_CHARS else t[:PREVIEW_CHARS] + "..."


def summary(values: dict) -> list[str]:
    return [f"{x.get('label') or k} = {_short(x['v'])}" for k, x in values.items()]


class FormMem:
    """화면 1개를 한 번 그리는 동안 쓴다. slot() → 위젯 → finish()"""

    def __init__(self, folder: Path, key: str):
        self.key, self.scope = key, f"{folder}|{key}"
        self.rec = _read().get(self.scope) or {}
        self.saved = self.rec.get("values") or {}
        self.defaults: dict[str, object] = {}
        self.labels: dict[str, str] = {}
        self.dropped: dict[str, dict] = {}
        ss = st.session_state
        # 작업 폴더를 바꾸면 같은 위젯에 다른 폴더 값이 남지 않게 전부 다시 채운다
        self.fresh = ss.get(f"_fm_scope_{key}") != self.scope
        self.last = {} if self.fresh else ss.get(f"_fm_def_{key}", {})

    def slot(self, k: str, default, label: str = "") -> None:
        """위젯을 그리기 바로 전에 부른다. 기억한 값(없으면 기본값)을 넣어 둔다"""
        ss = st.session_state
        self.defaults[k], self.labels[k] = default, label.split("  ")[0].strip()
        if not self.fresh and k in ss and self.last.get(k, default) == default:
            return
        s = self.saved.get(k)
        if s and s.get("d") != default:
            self.dropped[k] = s
            s = None
        ss[k] = s["v"] if s else default

    def changed(self) -> dict[str, dict]:
        out = {}
        for k, d in self.defaults.items():
            v = st.session_state.get(k)
            if v is not None and v != d:
                out[k] = {"v": v, "d": d, "label": self.labels[k]}
        return out

    def finish(self) -> dict[str, dict]:
        """위젯을 다 그린 뒤. 달라진 값을 저장하고 돌려준다"""
        ss = st.session_state
        ss[f"_fm_scope_{self.key}"], ss[f"_fm_def_{self.key}"] = self.scope, dict(self.defaults)
        now = self.changed()
        if now != self.saved:
            def _f(rec):
                _push(rec, self.dropped, "default", rec.get("at", ""))
                rec["values"], rec["at"] = now, _now()
            _update(self.scope, _f)
            self.rec = _read().get(self.scope) or self.rec
        return now

    def ran(self, values: dict) -> None:
        _update(self.scope, lambda rec: _push(rec, values, "run"))

    def _apply(self, values: dict, why: str) -> None:
        cur = self.changed()

        def _f(rec):
            _push(rec, cur, why)
            rec["values"], rec["at"] = values, _now()
        _update(self.scope, _f)
        for k, d in self.defaults.items():
            st.session_state[k] = values[k]["v"] if k in values else d
        for k in values.keys() - self.defaults.keys():       # 접혀 있다가 이번에 나타날 칸 (예: bd2 최대 행 수)
            st.session_state[k] = values[k]["v"]

    def bar(self, box, now: dict) -> None:
        """설정 위쪽 한 줄: 바꾼 값 안내 + 기본값으로 + 이전 값"""
        hist = self.rec.get("history") or []
        if not self.defaults:
            return
        with box:
            a, b, c = st.columns([5, 1.3, 1.3], vertical_alignment="center")
            at = self.rec.get("at", "")
            if now:
                names = [x["label"] or k for k, x in now.items()]
                a.caption(f"기본값과 다른 값 {len(now)}개 (마지막으로 고친 때 {at}): " + ", ".join(names[:6])
                          + (" ..." if len(names) > 6 else ""))
            else:
                a.caption("모두 스크립트 기본값입니다. 바꾼 값은 이 PC 에 저장되어 다음에 켤 때도 남습니다.")
            b.button("기본값으로", key=f"fmreset_{self.key}", icon=":material/restart_alt:", disabled=not now, width="stretch",
                     on_click=self._apply, args=({}, "reset"),
                     help="이 화면에서 바꾼 값을 모두 스크립트 기본값으로 되돌립니다. 지금 값은 '이전 값' 에 남습니다. "
                          "저장한 입력 파일은 바뀌지 않습니다.")
            with c.popover("이전 값", icon=":material/history:", disabled=not hist, width="stretch",
                           help="되돌리기 전, 실행했던 값을 다시 불러옵니다." if hist else "아직 쌓인 값이 없습니다."):
                st.caption(f"최근 {HISTORY_MAX}개까지 이 PC 에 남습니다. 불러오면 지금 값도 여기에 남습니다.")
                for i, h in enumerate(hist):
                    with st.container(border=True):
                        st.markdown(f"**{h['at']}**  :gray[{WHY.get(h['why'], h['why'])}]")
                        st.text("\n".join(summary(h["values"])))
                        st.button("불러오기", key=f"fmload_{self.key}_{i}", on_click=self._apply, args=(h["values"], "load"))
            days = _days_since(at) if now else 0
            if days >= OLD_DAYS:
                st.warning(f"{days}일 전에 쓰던 값이 그대로 들어 있습니다. 프로젝트, 기간이 지금 할 일과 맞는지 확인하고, "
                           "새로 시작하려면 '기본값으로' 를 누르세요.", icon=":material/schedule:")
            if self.dropped:
                st.info("스크립트 기본값이 바뀌어 예전에 넣은 값을 쓰지 않았습니다 ('이전 값' 에 있음): "
                        + ", ".join(x.get("label") or k for k, x in self.dropped.items()))


def _days_since(at: str) -> int:
    try:
        return (datetime.now() - datetime.strptime(at, "%Y-%m-%d %H:%M")).days
    except ValueError:
        return 0


def begin(folder: Path, key: str) -> FormMem:
    m = FormMem(folder, key)
    st.session_state["_fm"] = m
    return m


def slot(k: str, default, label: str = "") -> None:
    st.session_state["_fm"].slot(k, default, label)
