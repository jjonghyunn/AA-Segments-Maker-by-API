# jobs.py
# 2026-12-23  Jonghyun Park w/ Claude
"""
작업 실행기: 도구 스크립트를 백그라운드로 실행하고 기록을 남긴다.

- 대기열 두 갈래
    write : AA 를 바꾸는 작업 (미리보기 포함). 한 번에 하나씩 순서대로
    read  : 조회, 추출, 로컬 변환. 기다리지 않고 바로 (동시에 READ_PARALLEL 개까지)
- 화면(브라우저)을 닫아도 계속 실행. 다시 열면 로그를 이어서 봄
- 기록: _jobs/<id>.json (상태) + <id>.log (전체 출력)
- 스크립트가 키보드 확인(input)을 물으면 stdin_text 로 대신 답한다 (화면 확인 체크를 했을 때만 'yes')
- chain: 같은 값을 준 작업 묶음. 앞 작업이 실패하면 뒤에 대기 중인 같은 묶음 작업을 취소
- 끝나면 실행 중 새로 생긴 파일(작업 폴더 + 출력 폴더)을 결과로 기록
- AA 반영(--apply) 작업은 _jobs/audit.jsonl 에 한 줄씩 남긴다 (누가, 언제, 무엇을)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from . import authfile
from .paths import AUDIT_LOG, JOBS_DIR, RUN_WITH

READ_PARALLEL = 3
SEG_ID_RE = re.compile(r"s\d{9}_[0-9a-f]{24}")
OUTPUT_SUFFIXES = {".csv", ".dsl", ".xlsx", ".json", ".txt", ".md"}

STATUS_LABEL = {
    "queued": "대기 중", "running": "실행 중", "done": "완료", "failed": "실패",
    "stopped": "중지됨", "cancelled": "취소됨", "interrupted": "중단됨",
}


def tool_cmd(script: Path, sets: dict[str, str] | None = None, args: list[str] | None = None) -> list[str]:
    """[python, run_with.py, script, --set K=V..., --, args...]"""
    cmd = [sys.executable, str(RUN_WITH), str(script)]
    for k, v in (sets or {}).items():
        cmd += ["--set", f"{k}={v}"]
    if args:
        cmd += ["--", *args]
    return cmd


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class JobManager:
    def __init__(self):
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._wq: list[str] = []
        self._procs: dict[str, subprocess.Popen] = {}
        self._wrun: str | None = None
        self._rrun: set[str] = set()
        self._rq: list[str] = []
        for meta in self.list_jobs():
            if meta["status"] in ("running", "queued"):
                meta["status"] = "interrupted"
                meta["ended"] = meta.get("ended") or _now()
                self._save(meta)

    # ── 저장/조회 ──
    def _meta_path(self, jid):
        return JOBS_DIR / f"{jid}.json"

    def log_path(self, jid) -> Path:
        return JOBS_DIR / f"{jid}.log"

    def _save(self, meta):
        p = self._meta_path(meta["id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)

    def get(self, jid) -> dict | None:
        p = self._meta_path(jid)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None

    def list_jobs(self, limit: int | None = None) -> list[dict]:
        metas = []
        for p in JOBS_DIR.glob("[0-9]*_[0-9]*_*.json"):
            try:
                metas.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001
                continue
        metas.sort(key=lambda m: m.get("created", ""), reverse=True)
        return metas[:limit] if limit else metas

    def running(self) -> list[dict]:
        with self._lock:
            ids = ([self._wrun] if self._wrun else []) + list(self._rrun)
        return [m for m in (self.get(j) for j in ids) if m]

    def queued(self) -> list[dict]:
        with self._lock:
            return [m for m in (self.get(j) for j in self._wq + self._rq) if m]

    def find_preview(self, fp: str, max_age_h: float = 12) -> dict | None:
        """같은 입력 지문으로 성공한 미리보기 (가장 최근)."""
        for m in self.list_jobs(limit=300):
            if m.get("fp") == fp and m.get("mode") == "preview":
                if m.get("status") == "done":
                    t = datetime.strptime(m["ended"], "%Y-%m-%d %H:%M:%S")
                    if (datetime.now() - t).total_seconds() <= max_age_h * 3600:
                        return m
                return None if m.get("status") in ("running", "queued") else None
        return None

    # ── 실행 ──
    def submit(self, label: str, cmd: list[str], cwd: Path, lane: str = "read", user: str = "", tool: str = "",
               mode: str = "", fp: str = "", stdin_text: str = "", watch_dirs: list[Path] | None = None,
               chain: str | None = None, extra: dict | None = None, after: str | None = None) -> str:
        """after: 이 작업이 끝나야(성공) 시작. 실패하면 같은 chain 으로 취소된다."""
        jid = datetime.now().strftime("%y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
        meta = {"id": jid, "label": label, "cmd": cmd, "cwd": str(cwd), "lane": lane, "user": user, "tool": tool,
                "mode": mode, "fp": fp, "stdin": bool(stdin_text), "chain": chain, "after": after,
                "watch": [str(p) for p in (watch_dirs or [cwd])], "status": "queued", "created": _now(),
                "started": None, "ended": None, "returncode": None, "outputs": [], "seg_ids": [], **(extra or {})}
        self._save(meta)
        self.log_path(jid).write_text("", encoding="utf-8")
        self._stdin = getattr(self, "_stdin", {})
        self._stdin[jid] = stdin_text
        with self._lock:
            (self._wq if lane == "write" else self._rq).append(jid)
        self._kick()
        return jid

    def _kick(self):
        with self._lock:
            ready = [j for j in self._wq if not (self.get(j) or {}).get("after")
                     or (self.get((self.get(j) or {}).get("after")) or {}).get("status") == "done"]
            if not self._wrun and ready:
                jid = ready[0]
                self._wq.remove(jid)
                if self._start(jid):
                    self._wrun = jid
                else:
                    return self._kick()
            for jid in list(self._rq):
                if len(self._rrun) >= READ_PARALLEL:
                    break
                dep = (self.get(jid) or {}).get("after")
                if dep and (self.get(dep) or {}).get("status") != "done":
                    continue                      # 앞 작업이 아직 안 끝남
                self._rq.remove(jid)
                if self._start(jid):
                    self._rrun.add(jid)

    def _start(self, jid) -> bool:
        meta = self.get(jid)
        if not meta:
            return False
        log = open(self.log_path(jid), "a", encoding="utf-8", errors="replace")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        auth, _ = authfile.chosen()                   # 점검 화면에서 고른 인증 파일 (AA_AUTH_JSON 을 읽는 실행기에 전달)
        if auth:
            env[authfile.AUTH_ENV_VAR] = auth
        log.write(f"$ {show_cmd(meta['cmd'])}\n(작업 폴더: {meta['cwd']})\n\n")
        log.flush()
        stdin_text = getattr(self, "_stdin", {}).pop(jid, "")
        try:
            proc = subprocess.Popen(meta["cmd"], cwd=meta["cwd"], stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.PIPE if stdin_text else subprocess.DEVNULL, env=env,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if stdin_text:
                try:
                    proc.stdin.write((stdin_text * 5).encode("utf-8"))   # 확인을 여러 번 묻는 경우 대비
                    proc.stdin.close()
                except OSError:
                    pass
        except Exception as e:  # noqa: BLE001
            log.write(f"\n[실행 실패] {e}\n")
            log.close()
            meta.update(status="failed", started=_now(), ended=_now(), returncode=-1)
            self._save(meta)
            return False
        meta.update(status="running", started=_now(), pid=proc.pid, t0=time.time())
        self._save(meta)
        self._procs[jid] = proc
        threading.Thread(target=self._watch, args=(jid, proc, log), daemon=True).start()
        return True

    def _watch(self, jid, proc, log):
        rc = proc.wait()
        log.close()
        with self._lock:
            meta = self.get(jid) or {"id": jid}
            if meta.get("status") != "stopped":
                meta["status"] = "done" if rc == 0 else "failed"
            meta["returncode"] = rc
            meta["ended"] = _now()
            meta["outputs"] = self._new_files(meta)
            meta["seg_ids"] = sorted(set(SEG_ID_RE.findall(self.read_log(jid))))[:500]
            self._save(meta)
            self._procs.pop(jid, None)
            if self._wrun == jid:
                self._wrun = None
            self._rrun.discard(jid)
            if meta.get("chain") and meta["status"] in ("failed", "stopped"):
                self._cancel_chain(meta["chain"], meta.get("label", ""))
            if meta.get("mode") == "apply":
                _audit(meta)
        self._kick()

    def _new_files(self, meta) -> list[str]:
        t0 = float(meta.get("t0") or 0) - 2
        out = []
        for d in meta.get("watch") or []:
            base = Path(d)
            if not base.exists():
                continue
            for p in base.rglob("*"):
                try:
                    if p.is_file() and p.suffix.lower() in OUTPUT_SUFFIXES and p.stat().st_mtime >= t0 \
                            and "_jobs" not in p.parts and "__pycache__" not in p.parts:
                        out.append(str(p))
                except OSError:
                    continue
                if len(out) >= 200:
                    break
        return sorted(set(out))

    def _cancel_chain(self, chain: str, why: str):
        for q in (self._wq, self._rq):
            for qid in list(q):
                m = self.get(qid)
                if m and m.get("chain") == chain:
                    q.remove(qid)
                    m.update(status="cancelled", ended=_now(), note=f"앞 단계 '{why}' 실패로 취소")
                    self._save(m)

    def stop(self, jid) -> bool:
        with self._lock:
            for q in (self._wq, self._rq):
                if jid in q:
                    q.remove(jid)
                    meta = self.get(jid)
                    meta.update(status="cancelled", ended=_now())
                    self._save(meta)
                    return True
            proc = self._procs.get(jid)
            if proc and proc.poll() is None:
                meta = self.get(jid)
                meta["status"] = "stopped"
                self._save(meta)
                proc.terminate()
                return True
        return False

    def read_log(self, jid, tail: int | None = None) -> str:
        p = self.log_path(jid)
        if not p.exists():
            return ""
        text = p.read_text(encoding="utf-8", errors="replace")
        if tail:
            text = "\n".join(text.splitlines()[-tail:])
        return text

    def wait(self, jid, timeout: float = 600) -> dict | None:
        """테스트용: 끝날 때까지 기다림."""
        t = time.time()
        while time.time() - t < timeout:
            m = self.get(jid)
            if m and m["status"] not in ("queued", "running"):
                return m
            time.sleep(0.2)
        return self.get(jid)


def _audit(meta: dict):
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    row = {k: meta.get(k) for k in ("id", "ended", "user", "tool", "label", "status", "returncode", "cwd")}
    row["cmd"] = show_cmd(meta.get("cmd") or [])
    row["seg_ids"] = meta.get("seg_ids", [])[:50]
    row["restore"] = meta.get("restore")
    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def show_cmd(cmd: list[str]) -> str:
    """화면 표시용 명령 (파이썬 경로는 python 으로, 공백 있는 인자는 따옴표)."""
    out = []
    for i, c in enumerate(cmd):
        c = "python" if i == 0 else c
        out.append(f'"{c}"' if (" " in c or not c) else c)
    return " ".join(out)


def elapsed(meta: dict) -> str:
    if not meta.get("started"):
        return "-"
    fmt = "%Y-%m-%d %H:%M:%S"
    t0 = datetime.strptime(meta["started"], fmt)
    t1 = datetime.strptime(meta["ended"], fmt) if meta.get("ended") else datetime.now()
    s = int((t1 - t0).total_seconds())
    if s >= 3600:
        return f"{s // 3600}시간 {s % 3600 // 60}분"
    return f"{s // 60}분 {s % 60}초" if s >= 60 else f"{s}초"
