# pcinfo.py
# 2026-12-15  Jonghyun Park w/ Claude
"""추출 동시 site 수(--site-workers) 권장값. 버튼을 누를 때만 잰다 (1초 안쪽, AA 안 부름).

추출은 CPU 보다 AA 응답을 기다리는 시간이 대부분이라, 이 PC 사양은 상한만 정하고
실제로 줄여야 하는 신호는 지난 추출 기록의 '요청이 너무 많음(429)' 같은 AA 거절이다.
"""
from __future__ import annotations

import ctypes
import os
import re

# ════ 기준 ════
MAX_WORKERS = 8              # 화면 입력 상한과 같게
MB_PER_WORKER = 400          # site 하나 추출할 때 잡는 메모리 여유 (보수적으로)
RECENT_JOBS = 10             # 거절 기록을 볼 최근 추출 작업 수
THROTTLE_RE = re.compile(r"\b429\b|Too Many Requests|rate limit|throttl", re.I)


def free_memory_mb() -> int | None:
    if os.name != "nt":
        return None

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return int(m.ullAvailPhys // (1024 * 1024))


SITE_FLAG = "--site-workers"     # extract_data v4.x 이후 동시 site 수 인자
OLD_SITE_FLAG = "--workers"      # 이 웹 화면 v1.0 이 동시 site 수로 잘못 넘기던 인자 (옛 기록 읽기용)


def site_flag(supported: list[str]) -> str | None:
    """스크립트가 아는 동시 site 수 인자. 없으면 None (그 스크립트는 site 병렬이 없음)"""
    return SITE_FLAG if SITE_FLAG in supported else None


def _workers_of(cmd: list[str], default: int) -> int:
    for f in (SITE_FLAG, OLD_SITE_FLAG):
        if f in cmd:
            try:
                return int(cmd[cmd.index(f) + 1])
            except (ValueError, IndexError):
                pass
    return default


def recent_throttles(jm, default: int) -> list[tuple[str, int, int]]:
    """최근 추출 작업 중 AA 거절이 찍힌 것: [(작업 이름, 그때 동시 수, 거절 줄 수)]"""
    out = []
    for j in [j for j in jm.list_jobs(limit=200) if j.get("tool") == "extract"][:RECENT_JOBS]:
        try:
            text = jm.log_path(j["id"]).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        n = len(THROTTLE_RE.findall(text))
        if n:
            out.append((j["label"], _workers_of(j.get("cmd") or [], default), n))
    return out


def recommend(script_default: int, jm) -> tuple[int, list[str]]:
    """(권장 동시 수, 이유 줄들)"""
    why = []
    cores = os.cpu_count() or 2
    rec = script_default
    why.append(f"스크립트 기본값 {script_default}")
    mem = free_memory_mb()
    if mem is not None:
        by_mem = max(1, mem // MB_PER_WORKER)
        why.append(f"남은 메모리 {mem / 1024:.1f}GB → 최대 {min(by_mem, MAX_WORKERS)}")
        rec = min(rec, by_mem)
    why.append(f"CPU {cores}개 → 최대 {min(cores * 2, MAX_WORKERS)} (대부분 AA 응답 대기라 CPU 수보다 조금 많아도 됨)")
    rec = min(rec, cores * 2, MAX_WORKERS)
    th = recent_throttles(jm, script_default)
    if th:
        low = min(w for _, w, _ in th)
        why.append(f"최근 추출에서 AA 거절(요청 과다) {sum(n for *_, n in th)}건, 그때 동시 {low} → {max(1, low - 2)} 이하 권장")
        rec = min(rec, max(1, low - 2))
    else:
        why.append(f"최근 추출 {RECENT_JOBS}개에서 AA 거절 기록 없음")
    return max(1, rec), why
