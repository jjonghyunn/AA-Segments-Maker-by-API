# notify_mail.py
# 2026-12-15  Jonghyun Park w/ Claude
"""예약 실행이 끝나면 결과 메일을 보낸다 (Outlook 데스크톱 앱).

    python notify_mail.py <받는 주소> <작업 이름> <done|failed> <로그 파일>

Outlook 을 못 쓰면 (새 Outlook, 꺼져 있음 등) 아무것도 보내지 않고 로그에 한 줄만 남긴다.
"""
from __future__ import annotations

import sys
from pathlib import Path

TAIL_LINES = 60


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 0
    to, name, result, log = argv[:4]
    logp = Path(log)
    tail = ""
    if logp.exists():
        tail = "\n".join(logp.read_text(encoding="utf-8", errors="replace").splitlines()[-TAIL_LINES:])
    subject = f"[AA Segment Maker] 예약 추출 {'완료' if result == 'done' else '실패'}: {name}"
    try:
        import win32com.client as w
        ol = w.Dispatch("Outlook.Application")
        m = ol.CreateItem(0)
        m.To = to
        m.Subject = subject
        m.Body = f"{subject}\n\n로그: {logp}\n\n---- 마지막 {TAIL_LINES}줄 ----\n{tail}"
        m.Send()
    except Exception as e:  # noqa: BLE001
        with open(logp, "a", encoding="utf-8") as f:
            f.write(f"\n[메일 안 보냄] Outlook 을 쓸 수 없습니다: {e}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
