# runpanel.py
# 2026-12-15  Jonghyun Park w/ Claude
"""실행 버튼 묶음 (모든 도구 화면 공통).

write 도구:  [미리보기] → 성공하면 → [확인 체크] + [AA 에 반영]
  - 반영 버튼은 '지금 화면 값 + 입력 파일 내용' 으로 미리보기가 성공했을 때만 열린다
  - 차단 목록 project id, placeholder 값이 있으면 두 버튼 모두 잠김
read/local 도구: [실행]
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from . import safety, settings
from .jobs import show_cmd, tool_cmd
from .tools import Tool
from .ui import cmd_box, jm, track

USER_LABEL = "local"


def run_panel(tool: Tool, script: Path, sets: dict[str, str], args: list[str], key: str,
              check_values: list[str] | None = None, extra_meta: dict | None = None,
              before_apply=None, watch_dirs: list[Path] | None = None, label: str = "",
              input_paths: list[Path] | None = None, run_label: str = "실행") -> str | None:
    """실행 버튼을 그리고 제출한 작업 id 를 돌려준다 (없으면 None).
    before_apply: 반영 직전에 부를 함수 → dict (작업 기록에 붙임, 예: 되돌리기 정보). 예외를 내면 반영하지 않음."""
    s = settings.load()
    cwd = script.parent
    label = label or f"{tool.title} ({script.name})"
    sk = f"job_{key}"
    problems = []
    bad = safety.blocked_ids(list(sets.values()) + args + (check_values or []), s["block_projects"])
    if bad and tool.kind == "write":
        problems.append(f"차단 목록 project id 가 들어 있습니다: {', '.join(bad)} (고객 공유 워크스페이스 등은 바꾸지 않습니다)")
    ph = safety.placeholder_values(sets)
    if ph:
        problems.append(f"아직 예시 값(YOUR_ 등)인 설정이 있습니다: {', '.join(ph)}")
    for p in problems:
        st.error(p, icon=":material/block:")

    base_cmd = tool_cmd(script, sets, args)
    watch = watch_dirs or [cwd]
    if tool.kind != "write":
        cmd_box(base_cmd, str(cwd))
        if st.button(run_label, key=f"run_{key}", type="primary", icon=":material/play_arrow:", disabled=bool(problems)):
            st.session_state[sk] = jm().submit(label, base_cmd, cwd, lane="read", user=USER_LABEL, tool=tool.id,
                                               mode="run", watch_dirs=watch, extra=extra_meta)
        jid = st.session_state.get(sk)
        if jid and jid == st.session_state.get(f"{sk}_old"):
            m = jm().get(jid) or {}
            st.caption(f"마지막 실행: {m.get('started') or m.get('created') or ''}")
        track(jid, key=key)
        return jid

    flag = tool.apply_flag or "--apply"
    preview_cmd = [c for c in base_cmd if c != flag]
    apply_args = args + [flag] if flag not in args else args
    apply_cmd = tool_cmd(script, sets, apply_args)
    fp = safety.fingerprint(preview_cmd, cwd, flag, [script, *(input_paths or [])])
    prev = jm().find_preview(fp)
    cmd_box(apply_cmd, str(cwd))

    c1, c2, c3 = st.columns([1.1, 1.6, 1.3])
    if c1.button("미리보기", key=f"pv_{key}", icon=":material/visibility:", disabled=bool(problems),
                 help="AA 에 반영하지 않고 무엇이 바뀌는지만 봅니다 (dry-run)."):
        st.session_state[sk] = jm().submit(f"[미리보기] {label}", preview_cmd, cwd, lane="write", user=USER_LABEL,
                                           tool=tool.id, mode="preview", fp=fp, watch_dirs=watch, extra=extra_meta)
    ok = c2.checkbox("미리보기 결과를 확인했고 AA 에 반영합니다", key=f"cf_{key}", disabled=not prev or bool(problems))
    if c3.button("AA 에 반영", key=f"ap_{key}", type="primary", icon=":material/cloud_upload:",
                 disabled=not (prev and ok) or bool(problems)):
        extra = dict(extra_meta or {})
        try:
            if before_apply:
                extra.update(before_apply() or {})
        except Exception as e:  # noqa: BLE001
            st.error(f"반영 전 준비에 실패해 반영하지 않았습니다: {e}")
            return st.session_state.get(sk)
        st.session_state[sk] = jm().submit(f"[반영] {label}", apply_cmd, cwd, lane="write", user=USER_LABEL,
                                           tool=tool.id, mode="apply", fp=fp,
                                           stdin_text="yes\n" if tool.stdin_yes else "", watch_dirs=watch,
                                           extra=extra)
        st.session_state.pop(f"cf_{key}", None)
    if not prev:
        st.caption("반영 버튼은 지금 값으로 미리보기가 성공한 뒤에 열립니다. 값이나 입력 파일을 바꾸면 미리보기를 다시 해야 합니다.")
    else:
        st.caption(f"미리보기 성공: {prev['ended']} (같은 입력)")
    track(st.session_state.get(sk), key=key)
    return st.session_state.get(sk)


def restore_last(tool: Tool, cwd: Path, key: str) -> None:
    """새로고침하면 비는 '방금 실행' 자리에, 이 폴더에서 마지막으로 돌린 작업을 다시 건다 (조회, 로컬 도구만)"""
    sk = f"job_{key}"
    if tool.kind == "write" or st.session_state.get(sk):
        return
    for m in jm().list_jobs():
        if m.get("tool") == tool.id and m.get("cwd") == str(cwd):
            st.session_state[sk] = m["id"]
            st.session_state[f"{sk}_old"] = m["id"]
            return


def next_steps(jid: str | None):
    """결과에 세그 id 가 있으면 다음 단계 바로가기."""
    if not jid:
        return
    m = jm().get(jid)
    if not m or m.get("status") != "done" or not m.get("seg_ids"):
        return
    ids = m["seg_ids"]
    with st.container(border=True):
        st.markdown(f"**다음 단계** | 결과에 세그 id {len(ids)}개가 있습니다.")
        st.code("\n".join(ids[:30]) + ("\n..." if len(ids) > 30 else ""), language="text", height=140)
        if st.button("이 세그들을 팀원에게 공유 (Segment Share)", key=f"ns_{jid}", icon=":material/share:"):
            st.session_state["share_ids"] = "\n".join(ids)
            from .nav import go
            go("seg_share")


__all__ = ["run_panel", "next_steps", "show_cmd"]
