# fileedit.py
# 2026-12-15  Jonghyun Park w/ Claude
"""입력 파일(CSV 등)을 화면에서 고치고 저장. 저장 전 이전 판을 _backup 에 남긴다 (파일 1개, 크기 한도)."""
from __future__ import annotations

import io
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from .paths import BACKUP_DIR, BACKUP_MAX_BYTES


def backup(p: Path) -> Path | None:
    if not p.is_file():
        return None
    if p.stat().st_size > BACKUP_MAX_BYTES:
        raise RuntimeError(f"{p.name} 이 {BACKUP_MAX_BYTES // 1024 // 1024}MB 를 넘어 백업하지 않았습니다. 저장을 멈춥니다.")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUP_DIR / f"{datetime.now():%y%m%d_%H%M%S}_{p.parent.name}_{p.name}"
    shutil.copy2(p, dst)
    return dst


def read_csv(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def write_csv(p: Path, df: pd.DataFrame):
    b = backup(p)
    buf = io.StringIO()
    df.to_csv(buf, index=False, lineterminator="\n")
    p.write_text(buf.getvalue(), encoding="utf-8-sig")
    return b


def csv_editor(p: Path, key: str, height: int = 300) -> bool:
    """CSV 편집기. 저장하면 True."""
    if not p.exists():
        st.warning(f"파일이 없습니다: {p}")
        return False
    try:
        df = read_csv(p)
    except Exception as e:  # noqa: BLE001
        st.error(f"CSV 를 읽지 못했습니다: {e}")
        return False
    st.caption(f"{p} | {len(df)}행")
    ed = st.data_editor(df, key=f"ed_{key}", num_rows="dynamic", width="stretch", height=height)
    c1, c2 = st.columns([1, 4])
    changed = not ed.equals(df)
    if c1.button("저장", key=f"save_{key}", disabled=not changed, icon=":material/save:", type="primary"):
        try:
            b = write_csv(p, ed)
            st.toast(f"저장했습니다. 이전 판: {b.name if b else '-'}")
            return True
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    if changed:
        c2.caption("바뀐 내용이 있습니다. 저장해야 실행에 반영됩니다.")
    return False


def text_editor(p: Path, key: str, height: int = 260) -> bool:
    if not p.exists():
        st.warning(f"파일이 없습니다: {p}")
        return False
    txt = p.read_text(encoding="utf-8-sig", errors="replace")
    new = st.text_area(str(p.name), txt, key=f"tx_{key}", height=height)
    if st.button("저장", key=f"save_{key}", disabled=new == txt, icon=":material/save:"):
        backup(p)
        p.write_text(new, encoding="utf-8-sig")
        st.toast("저장했습니다.")
        return True
    return False
