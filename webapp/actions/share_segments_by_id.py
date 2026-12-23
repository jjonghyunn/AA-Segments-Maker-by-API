# share_segments_by_id.py
# 2026-12-23  Jonghyun Park w/ Claude
"""세그 id 를 직접 받아 팀원에게 공유 (웹 화면 Segment Share 가 실행하는 스크립트).

add_segment_shares.py 는 이름 키워드로 회사 전체 세그를 훑은 뒤 좁히는 구조라, id 몇 개만 공유할 때 느리다.
이 스크립트는 id 마다 GET 1번 → 아직 공유 안 된 사람만 POST /componentmetadata/shares 단건.
인증, POST 함수는 작업 폴더의 segment_share/add_segment_shares.py 것을 그대로 불러 쓴다.

    python share_segments_by_id.py            # 미리보기 (누구에게 무엇이 추가되는지만)
    python share_segments_by_id.py --apply    # 실제 공유
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import os
import sys
from pathlib import Path

import requests

# ════ 사용자가 바꿔야 하는 부분 (웹 화면이 run_with --set 으로 넣는다) ════
TOOL_ROOT = ""                 # 작업 폴더 (segment_share/add_segment_shares.py 가 있는 곳)
SEGMENT_IDS_RAW = """
"""                            # 한 줄에 세그 id 하나
SHARE_USER_IDS: list[int] = []  # 공유할 numeric loginId

# ════ 내부 사용 ════
SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")
SEGMENT_IDS = list(dict.fromkeys(SEG_ID_RE.findall(SEGMENT_IDS_RAW)))


def load_tool():
    p = Path(TOOL_ROOT) / "segment_share" / "add_segment_shares.py"
    if not p.exists():
        raise SystemExit(f"❌ add_segment_shares.py 없음: {p}")
    spec = importlib.util.spec_from_file_location("add_segment_shares", p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    if os.environ.get("AA_AUTH_JSON", "").strip():          # 점검 화면에서 고른 인증 파일 (웹이 넘겨 줌)
        mod.AUTH_JSON_PATH = os.environ["AA_AUTH_JSON"].strip()
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="실제 공유 (기본은 미리보기)")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    if not SEGMENT_IDS or not SHARE_USER_IDS:
        print("❌ 세그 id 와 공유할 사람을 넣어 주세요.")
        return 1
    t = load_tool()
    h, g = t.load_auth_headers()
    print(f"{'APPLY' if a.apply else 'DRY-RUN'}  세그 {len(SEGMENT_IDS)}개 × 팀원 {len(SHARE_USER_IDS)}명")
    added = fail = 0
    for sid in SEGMENT_IDS:
        r = requests.get(f"{t.API_BASE}/{g}/segments/{sid}", headers=h,
                         params={"expansion": "shares,ownerFullName"}, timeout=60)
        if r.status_code != 200:
            print(f"  ✗ {sid}  GET 실패 {r.status_code}")
            fail += 1
            continue
        seg = r.json()
        have = {t.normalize_share_id(x) for x in seg.get("shares") or []}
        todo = [u for u in SHARE_USER_IDS if u not in have]
        owner = (seg.get("owner") or {}).get("id")
        print(f"  {sid}  {seg.get('name', '')}  (owner {owner})  추가 {todo or '-'}")
        for u in todo:
            if not a.apply:
                continue
            try:
                t.post_share(h, g, sid, int(u))
                added += 1
            except Exception as e:  # noqa: BLE001
                print(f"    ✗ {u}: {e}")
                fail += 1
    print(f"\n완료: 추가 {added}건, 실패 {fail}건" if a.apply else "\n미리보기 끝 (반영 안 함)")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
