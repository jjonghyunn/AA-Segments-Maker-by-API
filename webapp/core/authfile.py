# authfile.py
# 2026-12-23  Jonghyun Park w/ Claude
"""AA 인증 json 경로: 내 PC 에서 찾기, 고르기, 도구 스크립트에 적용.

경로는 사람마다 다르다. 고른 경로는 repo 가 아니라 이 PC 의 Windows 계정 폴더에 저장하고,
웹 화면의 세그, 프로젝트 조회는 그 경로로 로그인한다. 도구(스크립트)는 각자 상단 AUTH_JSON_PATH 를 쓰므로
'도구 스크립트에도 적용' 으로 그 줄만 바꾼다 (바꾸기 전 파일은 _backup 에 남음).
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

# ─── 설정 ───
LOCAL_AUTH_FILE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "aa_segment_maker" / "aa_auth_path.txt"
AUTH_ENV_VAR = "AA_AUTH_JSON"                       # 환경변수로 줘도 됨 (가장 먼저)
SEARCH_DIRS = [".cmp-pipeline", "", "Downloads", "Documents", "Desktop", "OneDrive*"]
SEARCH_DEPTH = 5
SEARCH_SECONDS = 25
SEARCH_SKIP = {"appdata", "node_modules", ".git", "site-packages", "__pycache__", ".venv", "venv", "output", "_backup", "old"}
FILE_MAX_BYTES = 50_000
SCRIPT_SKIP_DIRS = {"old", "output", "__pycache__", "_backup", "tests", "webapp"}

# ─── 내부 ───
# AUTH_JSON_PATH = r"..."  또는  AUTH_JSON_PATH = os.environ.get("AA_AUTH_JSON", r"...")  (repo 판은 뒤쪽 형식)
_ASSIGN_RE = re.compile(r'^(AUTH_JSON_PATH\s*(?::\s*str\s*)?=\s*(?:os\.environ\.get\(\s*["\']\w+["\']\s*,\s*)?)(r?)(["\'])(.*?)\3', re.M)


def chosen() -> tuple[str, str]:
    """(경로, 출처). 환경변수 > 화면에서 고른 경로. 없으면 ('', '')."""
    if os.environ.get(AUTH_ENV_VAR, "").strip():
        return os.environ[AUTH_ENV_VAR].strip(), f"환경변수 {AUTH_ENV_VAR}"
    try:
        p = LOCAL_AUTH_FILE.read_text(encoding="utf-8").strip()
        if p:
            return p, "화면에서 고른 경로"
    except OSError:
        pass
    return "", ""


def save(path: str) -> None:
    LOCAL_AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    if path.strip():
        LOCAL_AUTH_FILE.write_text(path.strip(), encoding="utf-8")
    elif LOCAL_AUTH_FILE.exists():
        LOCAL_AUTH_FILE.unlink()


def is_auth_json(p: Path) -> bool:
    """AA OAuth 인증 json 인지 (client_id 와 secret 키). 내용은 화면에 내보내지 않는다."""
    try:
        if p.stat().st_size > FILE_MAX_BYTES:
            return False
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return isinstance(d, dict) and bool(d.get("client_id")) and bool(d.get("secret"))
    except (OSError, ValueError, UnicodeDecodeError):
        return False


def find_candidates() -> list[Path]:
    """홈, 다운로드, 문서, 바탕화면, OneDrive 아래에서 이름에 auth 가 든 인증 json. 최근 수정 순."""
    home, found, t0 = Path.home(), {}, time.time()
    roots = []
    for d in SEARCH_DIRS:
        roots += sorted(home.glob(d)) if "*" in d else [home / d]
    for root in roots:
        if not root.is_dir():
            continue
        top = len(root.parts)
        for cur, dirs, files in os.walk(root):
            depth = len(Path(cur).parts) - top
            dirs[:] = [] if (depth >= SEARCH_DEPTH or root == home) else \
                [x for x in dirs if x.lower() not in SEARCH_SKIP and not x.startswith(".")]
            for f in files:
                if f.lower().endswith(".json") and "auth" in f.lower():
                    p = Path(cur) / f
                    if str(p).lower() not in found and is_auth_json(p):
                        found[str(p).lower()] = p
            if time.time() - t0 > SEARCH_SECONDS:
                break
        if time.time() - t0 > SEARCH_SECONDS:
            break
    return sorted(found.values(), key=lambda p: p.stat().st_mtime, reverse=True)


def scripts(root: Path, tool_dirs: list[str]) -> list[tuple[Path, str]]:
    """작업 폴더 도구 스크립트 중 AUTH_JSON_PATH = "..." 줄이 있는 것 [(파일, 지금 값)]."""
    out = []
    for d in tool_dirs:
        base = root / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.py")):
            if SCRIPT_SKIP_DIRS & {x.lower() for x in p.relative_to(root).parts[:-1]}:
                continue
            try:
                m = _ASSIGN_RE.search(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            if m:
                out.append((p, m.group(4)))
    return out


def apply(files: list[Path], path: str, backup=None) -> int:
    """각 파일의 AUTH_JSON_PATH 값만 path 로 바꾼다 (줄바꿈 형식 유지). 바뀐 파일 수."""
    if '"' in path or path.endswith("\\"):
        raise ValueError("경로에 큰따옴표가 있거나 \\ 로 끝나면 쓸 수 없습니다.")
    n = 0
    for p in files:
        txt = p.read_bytes().decode("utf-8")
        new = _ASSIGN_RE.sub(lambda m: f'{m.group(1)}r"{path}"', txt, count=1)
        if new != txt:
            if backup:
                backup(p)
            p.write_bytes(new.encode("utf-8"))
            n += 1
    return n