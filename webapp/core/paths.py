# paths.py
# 2026-12-15  Jonghyun Park w/ Claude
# updated: 2026-12-18 14:16 — 파일 관리자 열기를 OS 별로 분기(open_in_file_manager) — 맥/리눅스 겸용
"""경로 모음.

- APP_ROOT = webapp 이 들어 있는 도구 폴더 (마더). webapp 은 여기 하나만 둔다.
- ROOT     = 화면에서 고른 '작업 폴더' (캠페인 폴더). 사이드바에서 바꾼다. 기본 = APP_ROOT.
  캠페인 폴더(BF, holiday 등)도 같은 도구 세트 구조라 그대로 열린다.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# 사이드바 맨 아래 표시. 릴리스 태그(webapp/vN.N)와 맞출 것
APP_VERSION = "v2.1"
APP_VERSION_DATE = "2026-12-18"
# 사이드바 왼쪽 아래에 작게 표시하는 만든 사람, 시작 시점
COPYRIGHT = "Jonghyun Park | since 2026-05"

WEBAPP_DIR = Path(__file__).resolve().parents[1]
APP_ROOT = Path(os.environ.get("SEGMAKER_ROOT") or WEBAPP_DIR.parent)
RUN_WITH = WEBAPP_DIR / "run_with.py"

DATA_DIR = WEBAPP_DIR / "data"                      # 시간대 표 등 webapp 고정 자료
JOBS_DIR = WEBAPP_DIR / "_jobs"                     # 작업 기록 (git 제외)
RESTORE_DIR = JOBS_DIR / "restore"                  # 되돌리기 기록
SCHED_DIR = JOBS_DIR / "schedules"                  # 예약 실행 파일
AUDIT_LOG = JOBS_DIR / "audit.jsonl"                # AA 반영 실행 기록
BACKUP_DIR = WEBAPP_DIR / "_backup"                 # 화면에서 고친 입력 파일의 이전 판
LOCAL_SETTINGS = WEBAPP_DIR / "local_settings.yaml"
LOCAL_SETTINGS_EXAMPLE = WEBAPP_DIR / "local_settings.example.yaml"

# 도구 폴더 이름 (작업 폴더 판정용)
TOOL_DIRS = ["segment_maker", "data_extract", "dateranges", "panel_maker", "panel_collapse",
             "panel_date_update", "segment_share", "project_share_owner", "utils", "column_filler"]

# 백업 한도: 이 크기를 넘는 파일은 백업하지 않고 멈춘다 (폴더 통째 백업 사고 방지)
BACKUP_MAX_BYTES = 20 * 1024 * 1024


def open_in_file_manager(path) -> None:
    """경로를 OS 파일 관리자에서 연다 — 윈도우 탐색기 / 맥 Finder / 리눅스 파일앱.

    이 PC 로컬 실행용 편의 버튼. 지원 안 되거나 실패해도 조용히 무시(화면이 죽지 않게).
    """
    target = str(path)
    try:
        if sys.platform.startswith("win"):
            os.startfile(target)  # noqa: S606  # 윈도우 전용 API
        elif sys.platform == "darwin":
            subprocess.run(["open", target], check=False)
        else:
            subprocess.run(["xdg-open", target], check=False)
    except Exception:  # noqa: BLE001  # 편의 기능이라 실패는 무시
        pass

