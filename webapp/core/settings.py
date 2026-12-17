# settings.py
# 2026-12-15  Jonghyun Park w/ Claude
"""로컬 설정 (local_settings.yaml, git 제외) + 작업 폴더(ROOT) 선택.

local_settings.yaml 에 두는 것 (운영값이라 repo 에 올리지 않음):
  me:               내 AA numeric loginId (내 프로젝트 판정)
  team:             {loginId: 이름}  share, owner 이관 대상은 여기서만 고른다
  block_projects:   AA 반영을 막을 project id (고객 공유 워크스페이스 등)
  mail_to:          예약 실행 결과 메일 받을 주소 (비우면 메일 안 보냄)
  root_parent:      작업 폴더 후보를 찾을 상위 폴더 (비우면 APP_ROOT 의 상위 폴더)
  user_domain:      AA Users 화면에서 볼 이메일 도메인 (비우면 전체 사용자)
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .paths import APP_ROOT, LOCAL_SETTINGS, LOCAL_SETTINGS_EXAMPLE, TOOL_DIRS

DEFAULTS = {"me": 0, "team": {}, "block_projects": [], "mail_to": "", "root_parent": "", "user_domain": ""}


def load() -> dict:
    p = LOCAL_SETTINGS if LOCAL_SETTINGS.exists() else LOCAL_SETTINGS_EXAMPLE
    data = {}
    if p.exists():
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out = {**DEFAULTS, **data}
    out["team"] = {int(k): str(v) for k, v in (out.get("team") or {}).items() if str(k).strip().isdigit()}
    out["block_projects"] = [str(x).strip() for x in (out.get("block_projects") or []) if str(x).strip()]
    out["me"] = int(out.get("me") or 0)
    out["_source"] = p.name
    return out


def team_label(uid: int, team: dict[int, str] | None = None) -> str:
    team = team if team is not None else load()["team"]
    return f"{team.get(int(uid), '?')} ({uid})"


# ─── 작업 폴더 ─────────────────────────────────────────────

def is_tool_root(p: Path) -> bool:
    return p.is_dir() and sum((p / d).is_dir() for d in TOOL_DIRS[:4]) >= 2


def candidate_roots() -> list[Path]:
    s = load()
    parent = Path(s["root_parent"]) if s.get("root_parent") else APP_ROOT.parent
    roots = [APP_ROOT]
    try:
        for d in sorted(parent.iterdir(), key=lambda x: x.name, reverse=True):
            if d != APP_ROOT and not d.name.startswith((".", "_")) and is_tool_root(d):
                roots.append(d)
    except OSError:
        pass
    return roots


def _root_store() -> Path:
    from .formmem import store_path
    return store_path().with_name("last_root.json")


def last_root() -> str:
    """이 PC 에서 마지막으로 고른 작업 폴더. 없으면 빈 글자"""
    try:
        d = json.loads(_root_store().read_text(encoding="utf-8"))
        return str(d.get(str(APP_ROOT)) or "")
    except (OSError, ValueError, AttributeError):
        return ""


def remember_root(root: Path) -> None:
    """작업 폴더를 바꿨을 때만 부른다. 웹 설치 폴더마다 따로 1줄. 실패해도 화면은 계속"""
    p = _root_store()
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    d[str(APP_ROOT)] = str(root)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def current_root() -> Path:
    """고른 폴더. 새로고침, 새 창처럼 아직 고른 게 없으면 이 PC 에서 마지막으로 고른 폴더"""
    import streamlit as st
    if "root" not in st.session_state:
        st.session_state["root"] = last_root() or str(APP_ROOT)
    p = Path(st.session_state["root"])
    return p if p.exists() else APP_ROOT
