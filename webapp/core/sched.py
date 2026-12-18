# sched.py
# 2026-12-15  Jonghyun Park w/ Claude
# updated: 2026-12-18 14:16 — supported() 추가 — 맥/리눅스에서 예약 등록·조회·삭제 비활성화(겸용)
"""추출 예약 (자리를 비울 때 대비).

- Windows 작업 스케줄러에 '한 번 실행' 작업으로 등록한다 (\\AASegMaker\\<작업 폴더 이름>\\ 아래)
- 실행 내용은 .cmd 파일로 남긴다 (_jobs/schedules/<이름>.cmd) → 무엇이 돌지 열어서 확인 가능
- 출력은 같은 이름의 .log 로. 끝나면 (설정 시) 결과 메일을 내게 보낸다 (Outlook, 실패하면 로그만)
- 놓친 시각이면 PC 가 켜지는 즉시 실행 (StartWhenAvailable)
- PC 가 켜져 있고 로그인 상태여야 한다 (로그인 안 하면 실행 안 됨)
"""
from __future__ import annotations

import base64
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .jobs import show_cmd
from .paths import SCHED_DIR, WEBAPP_DIR

TASK_ROOT = "\\AASegMaker\\"
MAIL_SCRIPT = WEBAPP_DIR / "notify_mail.py"


def supported() -> bool:
    """예약은 Windows 작업 스케줄러(schtasks/PowerShell) 전용. 맥/리눅스에서는 비활성화."""
    return sys.platform.startswith("win")


def task_folder(root: Path) -> str:
    return TASK_ROOT + re.sub(r"[^\w\-]+", "_", root.name)[:60] + "\\"


def _ps(script: str, timeout: int = 60) -> subprocess.CompletedProcess:
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                          capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def write_cmd(name: str, steps: list[tuple[list[str], Path]], mail_to: str = "") -> Path:
    """steps = [(명령, 작업 폴더)] 앞 단계가 실패하면 멈춘다."""
    SCHED_DIR.mkdir(parents=True, exist_ok=True)
    cmdf = SCHED_DIR / f"{name}.cmd"
    log = SCHED_DIR / f"{name}.log"
    lines = ["@echo off", "chcp 65001 >nul", "set PYTHONIOENCODING=utf-8", "set PYTHONUNBUFFERED=1",
             f'echo [%date% %time%] 예약 실행 시작 > "{log}"']
    for i, (cmd, cwd) in enumerate(steps, 1):
        c = show_cmd(cmd).replace("python", f'"{cmd[0]}"', 1)
        lines += [f'cd /d "{cwd}"', f'echo. >> "{log}"', f'echo ===== {i}단계 ===== >> "{log}"',
                  f'{c} >> "{log}" 2>&1', "if errorlevel 1 goto :fail"]
    lines += [f'echo [%date% %time%] 완료 >> "{log}"', "set RESULT=done", "goto :end",
              ":fail", f'echo [%date% %time%] 실패 >> "{log}"', "set RESULT=failed", ":end"]
    if mail_to:
        lines.append(f'"{steps[0][0][0]}" "{MAIL_SCRIPT}" "{mail_to}" "{name}" %RESULT% "{log}"')
    cmdf.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return cmdf


def register(root: Path, name: str, when: datetime, cmdf: Path) -> tuple[bool, str]:
    """when = 한국 시간 (이 PC 시계 기준)."""
    if not supported():
        return False, "예약은 Windows 작업 스케줄러 전용이라 이 OS 에서는 등록할 수 없습니다."
    folder = task_folder(root)
    at = when.strftime("%Y-%m-%dT%H:%M:%S")
    ps = f"""
$ErrorActionPreference = 'Stop'
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "{cmdf}"'
$t = New-ScheduledTaskTrigger -Once -At ([datetime]'{at}')
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 12)
Register-ScheduledTask -TaskPath '{folder}' -TaskName '{name}' -Action $a -Trigger $t -Settings $s -Description 'AA Segment Maker webapp 추출 예약' -Force | Out-Null
'ok'
"""
    r = _ps(ps)
    ok = r.returncode == 0 and "ok" in r.stdout
    return ok, "" if ok else _ps_error(r.stderr or r.stdout)


def list_tasks(root: Path | None = None) -> list[dict]:
    """등록된 예약 (root 를 주면 그 작업 폴더 것만)."""
    if not supported():
        return []
    ps = r"""
$ErrorActionPreference = 'SilentlyContinue'
Get-ScheduledTask -TaskPath '\AASegMaker\*' | ForEach-Object {
  $i = $_ | Get-ScheduledTaskInfo
  '{0}|{1}|{2}|{3}|{4}' -f $_.TaskPath, $_.TaskName, $_.State, $i.NextRunTime, $i.LastTaskResult
}
""".replace("\\\\", "\\")
    r = _ps(ps)
    want = task_folder(root) if root else None
    out = []
    for ln in r.stdout.splitlines():
        p = ln.strip().split("|")
        if len(p) == 5 and (want is None or p[0] == want):
            out.append({"path": p[0], "name": p[1], "state": p[2], "next": p[3], "last_result": p[4],
                        "cmd": str(SCHED_DIR / f"{p[1]}.cmd"), "log": str(SCHED_DIR / f"{p[1]}.log")})
    return out


def delete(path: str, name: str) -> tuple[bool, str]:
    if not supported():
        return False, "예약은 Windows 전용입니다."
    r = _ps(f"Unregister-ScheduledTask -TaskPath '{path}' -TaskName '{name}' -Confirm:$false; 'ok'")
    ok = "ok" in r.stdout
    return ok, "" if ok else _ps_error(r.stderr)


def _ps_error(text: str) -> str:
    """PowerShell 오류 출력(CLIXML)에서 사람이 읽을 줄만."""
    import re as _re
    msgs = _re.findall(r'<S S="Error">(.*?)</S>', text or "")
    out = " ".join(m.replace("_x000D__x000A_", " ") for m in msgs).strip()
    return (out or (text or "").strip())[:500]


def safe_task_name(s: str) -> str:
    return re.sub(r"[^\w\-]+", "_", s)[:80]
