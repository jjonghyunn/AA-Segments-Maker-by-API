# edit_segments.py
# 2026-12-29  Jonghyun Park w/ Claude
"""세그 고치기, 되돌리기 실행 (웹 화면 Segment Lookup > 고치기 / 되돌리기 가 실행하는 스크립트).

계획 파일(PLAN_FILE)의 세그마다: 지금 AA 값이 계획을 만들 때와 같은지 확인 → AA 검사(validate) → 저장 → 다시 읽어 확인.
- 하나라도 그 사이 바뀌었거나 검사에 걸리면 아무것도 저장하지 않는다
- 저장 전에 원본 JSON 을 RECORD_DIR 에 남긴다. 되돌리기는 이 기록을 쓴다
- 인증, DSL 변환은 작업 폴더의 segment_maker/aa_segment_lookup.py 것을 쓴다

    python edit_segments.py            # 미리보기 (저장 안 함)
    python edit_segments.py --apply    # 저장
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# ════ 사용자가 바꿔야 하는 부분 (웹 화면이 run_with --set 으로 넣는다) ════
TOOL_ROOT = ""                 # 작업 폴더 (segment_maker/aa_segment_lookup.py 가 있는 곳)
PLAN_FILE = ""                 # core/segedit.write_plan 이 만든 파일
RECORD_DIR = ""                # 되돌리기 기록 폴더

# ════ 내부 사용 ════
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import segedit as E  # noqa: E402


def load_tool():
    p = Path(TOOL_ROOT) / "segment_maker" / "aa_segment_lookup.py"
    if not p.exists():
        raise SystemExit(f"❌ aa_segment_lookup.py 없음: {p}")
    spec = importlib.util.spec_from_file_location("aa_segment_lookup", p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    if os.environ.get("AA_AUTH_JSON", "").strip():          # 점검 화면에서 고른 인증 파일 (웹이 넘겨 줌)
        mod.AUTH_JSON_PATH = os.environ["AA_AUTH_JSON"].strip()
    return mod


def save(path: Path, rec: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def mark_restored(source: str, ids: set[str]) -> None:
    p = Path(source)
    if not source or not p.is_file():
        return
    rec = json.loads(p.read_text(encoding="utf-8"))
    for s in rec["segments"]:
        if s["id"] in ids:
            s["restored"] = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    save(p, rec)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="실제 저장 (기본은 미리보기)")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    plan = json.loads(Path(PLAN_FILE).read_text(encoding="utf-8"))
    items = plan["items"]
    t = load_tool()
    h, g = t._load_auth_headers()
    print(f"{'APPLY' if a.apply else 'DRY-RUN'}  {'되돌리기' if plan['kind'] == 'restore' else '고치기'}  세그 {len(items)}개\n")

    # 1) 모두 확인 (여기서 하나라도 걸리면 저장하지 않는다)
    live, bad = {}, 0
    for it in items:
        sid = it["id"]
        try:
            now = live[sid] = E.fetch(h, g, sid)
            print(f"■ {now['name']}  ({sid}, owner {now['owner']})")
            if not E.same(now, it["before"]):
                print(f"  ✗ 화면에서 읽은 뒤에 바뀐 세그입니다 (수정 {now['modified']}). 다시 읽고 확인하세요.")
                bad += 1
                continue
            err = E.validate(h, g, {**now, **it["after"]})
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ {sid} {e}")
            bad += 1
            continue
        for ln in E.diff(it["before"], it["after"], t.decompile_definition):
            print(f"    {ln}")
        print(f"  {'✗ AA 검사: ' + err if err else '✓ AA 검사 통과'}\n")
        bad += bool(err)
    if bad:
        print(f"\n❌ 문제 있는 세그 {bad}개. 아무것도 저장하지 않았습니다.")
        return 1
    if not a.apply:
        print("미리보기 끝 (저장 안 함)")
        return 0

    # 2) 원본을 먼저 남기고 저장
    folder = Path(RECORD_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    now_ = datetime.now()
    path = folder / f"{now_:%y%m%d_%H%M%S}_segment.json"
    rec = {"ts": f"{now_:%Y-%m-%d %H:%M:%S}", "kind": plan["kind"], "source": plan.get("source", ""), "root": TOOL_ROOT,
           "segments": [{"id": it["id"], "before": live[it["id"]], "after": it["after"], "status": "pending"} for it in items]}
    save(path, rec)
    print(f"되돌리기 기록: {path}\n")
    fail = 0
    for s in rec["segments"]:
        was, err = s["before"], ""
        try:
            E.put(h, g, was, s["after"])
        except Exception as e:  # noqa: BLE001
            err = str(e)
        try:                                            # 응답이 어떻든 실제로 들어간 값으로 판단한다
            got = E.fetch(h, g, s["id"])
        except Exception as e:  # noqa: BLE001
            s["status"], s["note"] = "unknown", f"{err} / 다시 읽기 실패: {e}"
            got = None
        if got:
            if E.same(got, s["after"]):
                s["status"] = "applied"
            elif E.same(got, was):
                s["status"], s["note"] = "failed", err or "AA 가 값을 바꾸지 않았습니다"
            else:
                s["status"], s["note"] = "applied_diff", "저장됐지만 AA 가 보낸 값과 조금 다르게 저장했습니다. 정의를 확인하세요"
            if s["status"] != "failed":
                s["after"] = E.content(got)
            tags = [{x.get("name") if isinstance(x, dict) else x for x in y["tags"]} for y in (was, got)]
            if got["owner"] != was["owner"] or tags[0] != tags[1]:
                s["note"] = (s.get("note", "") + f" owner 나 tag 가 달라졌습니다 (owner {was['owner']} → {got['owner']})").strip()
                fail += 1
        save(path, rec)
        ok = s["status"] == "applied"
        fail += not ok
        print(f"  {'✓' if ok else '✗'} {s['id']}  {s['after']['name']}  {s['status']}  {s.get('note', '')}")
    if plan["kind"] == "restore":
        mark_restored(plan.get("source", ""), {s["id"] for s in rec["segments"] if s["status"] == "applied"})
    print(f"\n완료: 저장 확인 {sum(s['status'] == 'applied' for s in rec['segments'])}개, 확인 필요 {fail}건")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
