# segedit.py
# 2026-12-29  Jonghyun Park w/ Claude
"""세그 고치기, 되돌리기의 계산 부분 (화면 views/seg_edit.py 와 실행 스크립트 actions/edit_segments.py 가 같이 쓴다).

정의는 AA 가 준 JSON 에서 필요한 값만 바꾼다. DSL 로 풀었다가 다시 만들면 metric 이 든 시퀀스 등이 달라질 수 있어서다.
글(DSL)로 고치는 것도 core/segdsl.py 가 바뀐 부분만 JSON 에 옮긴다.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import requests

from . import segdsl

API = "https://analytics.adobe.io/api/{gcid}/segments"
EXPANSION = "definition,name,description,owner,tags,modified"
TIMEOUT = 60
DIFF_CONTEXT = 3
CHILD_KEYS = ("pred", "preds", "stream", "container")
VALUE_KEYS = ("str", "regex", "list", "num")
CONTENT = ("name", "description", "definition")       # 고치고 비교하는 것. owner, tags, rsid 는 바꾸지 않는다


class EditError(ValueError):
    """이대로는 반영하면 안 되는 고치기 (조건이 통째로 없어지는 경우 등)"""


# ─── AA 읽기, 검사, 쓰기 ───

def fetch(headers: dict, gcid: str, seg_id: str) -> dict:
    r = requests.get(f"{API.format(gcid=gcid)}/{seg_id}", headers=headers, params={"expansion": EXPANSION}, timeout=TIMEOUT)
    if r.status_code != 200:
        raise RuntimeError(f"읽기 실패 {r.status_code}: {r.text[:200]}")
    d = r.json()
    if not d.get("definition"):
        raise RuntimeError("정의가 비어 있습니다")
    return {"id": seg_id, "name": d.get("name") or "", "description": d.get("description") or "", "rsid": d.get("rsid") or "",
            "owner": str((d.get("owner") or {}).get("id") or ""), "tags": d.get("tags") or [],
            "modified": d.get("modified") or "", "definition": d["definition"]}


def validate(headers: dict, gcid: str, seg: dict) -> str:
    """AA 에 정의가 맞는지만 물어본다 (저장 안 함). 문제가 없으면 빈 글자"""
    r = requests.post(f"{API.format(gcid=gcid)}/validate", headers=headers, params={"rsid": seg["rsid"]},
                      json={k: seg[k] for k in ("name", "rsid", "definition")}, timeout=TIMEOUT)
    if r.status_code != 200:
        return f"검사 실패 {r.status_code}: {r.text[:300]}"
    d = r.json()
    return "" if d.get("valid") else "; ".join(map(str, d.get("errors") or [d.get("message") or "정의 오류"]))[:600]


def put(headers: dict, gcid: str, live: dict, after: dict) -> None:
    """owner 는 보내지 않는다 (보내지 않으면 그대로). tags, rsid 는 지금 값 그대로"""
    body = {**{k: after[k] for k in CONTENT}, "rsid": live["rsid"], "tags": live["tags"]}
    r = requests.put(f"{API.format(gcid=gcid)}/{live['id']}", headers=headers, json=body, timeout=TIMEOUT)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"저장 실패 {r.status_code}: {r.text[:600]}")


def content(seg: dict) -> dict:
    return {k: seg[k] for k in CONTENT}


def same(a: dict, b: dict) -> bool:
    return content(a) == content(b)


# ─── 조건 찾기 ───

@dataclass
class Leaf:
    node: dict              # 정의 안의 실제 dict (바꾸면 정의가 바뀐다)
    var: str
    func: str
    key: str                # 값이 든 칸 (str, list ...). 값이 없는 조건이면 빈 글자
    box: str                # 이 조건을 감싼, 이름 있는 가장 가까운 컨테이너

    @property
    def value(self):
        return self.node.get(self.key) if self.key else None


def _is_leaf(n) -> bool:
    return isinstance(n, dict) and bool(n.get("func")) and ("val" in n or "evt" in n) and not any(k in n for k in CHILD_KEYS)


def _var(n: dict) -> str:
    x = n.get("val") or n.get("evt") or {}
    while isinstance(x, dict) and not x.get("name") and (x.get("evt") or x.get("val")):
        x = x.get("evt") or x.get("val")
    return str((x or {}).get("name") or "?").replace("variables/", "")


def leaves(node, box: str = "") -> list[Leaf]:
    if isinstance(node, list):
        return [x for n in node for x in leaves(n, box)]
    if not isinstance(node, dict):
        return []
    if _is_leaf(node):
        return [Leaf(node, _var(node), node["func"], next((k for k in VALUE_KEYS if k in node), ""), box)]
    if node.get("func") == "container" and node.get("description"):
        box = node["description"]
    return [x for k in CHILD_KEYS if k in node for x in leaves(node[k], box)]


# ─── 고치기 (모두 복사본을 고쳐 돌려준다) ───

def replace_text(seg: dict, find: str, new: str, where: set[str]) -> tuple[dict, int]:
    """where: value, name, description, box 중에서. 대소문자를 구분한다. (고친 세그, 바뀐 곳 수)"""
    out, n = copy.deepcopy(seg), 0
    if not find:
        return out, 0
    for k in ("name", "description"):
        if k in where and find in out[k]:
            n += out[k].count(find)
            out[k] = out[k].replace(find, new)
    if "value" in where:
        for lf in leaves(out["definition"]):
            v = lf.value
            if isinstance(v, str) and find in v:
                n += v.count(find)
                lf.node[lf.key] = v.replace(find, new)
                if not lf.value.strip():
                    raise EditError(f"{lf.var} 조건의 값이 비게 됩니다")
            elif isinstance(v, list):
                n += sum(x.count(find) for x in v if isinstance(x, str))
                lf.node[lf.key] = list(dict.fromkeys(x.replace(find, new) if isinstance(x, str) else x for x in v))
                if any(isinstance(x, str) and not x.strip() for x in lf.value):
                    raise EditError(f"{lf.var} 조건의 값이 비게 됩니다")
    if "box" in where:
        def walk(x):
            nonlocal n
            if isinstance(x, list):
                for y in x:
                    walk(y)
            elif isinstance(x, dict):
                d = x.get("description")
                if x.get("func") == "container" and isinstance(d, str) and find in d:
                    n += d.count(find)
                    x["description"] = d.replace(find, new)
                for k in CHILD_KEYS:
                    walk(x.get(k))
        walk(out["definition"])
    if not out["name"].strip():
        raise EditError("이름이 비게 됩니다")
    return out, n


def _bare_leaf(n):
    """이름 없는 컨테이너로만 감싼 조건이면 그 조건"""
    while isinstance(n, dict) and n.get("func") == "container" and not n.get("description"):
        n = n.get("pred")
    return n if _is_leaf(n) else None


def _with_value(child: dict, value: str) -> dict:
    c = copy.deepcopy(child)
    _bare_leaf(c)["str"] = value
    return c


def edit_values(seg: dict, var: str, func: str, boxes: set[str], add: list[str], remove: list[str]) -> tuple[dict, int, list[str]]:
    """var + func 조건의 값을 더하고 뺀다. boxes 가 비면 모든 컨테이너.
    값 목록(any of)이면 목록에서, 값이 1개인 조건이면 OR 로 묶인 형제 조건을 더하거나 뺀다."""
    out, count, notes = copy.deepcopy(seg), 0, []

    def hit(n, box) -> bool:
        return _is_leaf(n) and _var(n) == var and n["func"] == func and (not boxes or box in boxes)

    def edit_list(n):
        nonlocal count
        old = n["list"]
        low = {str(x).casefold() for x in old}
        new = [x for x in old if x not in remove]
        new += [x for x in add if x.casefold() not in low]
        if not new:
            raise EditError(f"{var} 조건의 값이 하나도 남지 않습니다")
        count += len(set(map(str, old)) ^ set(map(str, new)))
        n["list"] = new

    def edit_or(n, box):
        """or 묶음 안에서 같은 조건끼리"""
        nonlocal count
        mine = [c for c in n["preds"] if hit(_bare_leaf(c), box) and "str" in _bare_leaf(c)]
        if not mine or (func.startswith("not-")):
            return n
        have = {_bare_leaf(c)["str"].casefold() for c in mine}
        extra = [_with_value(mine[-1], v) for v in add if v.casefold() not in have]
        gone = [c for c in mine if _bare_leaf(c)["str"] in remove]
        at = max(i for i, c in enumerate(n["preds"]) if any(c is m for m in mine)) + 1
        preds = n["preds"][:at] + extra + n["preds"][at:]
        preds = [c for c in preds if not any(c is g for g in gone)]
        if not preds:
            raise EditError(f"{var} 조건이 통째로 없어집니다")
        count += len(extra) + len(gone)
        n["preds"] = preds
        return preds[0] if len(preds) == 1 else n

    def lone(n, ctx, in_and):
        """혼자 있는 조건 1개: 더할 때는 OR 로 묶고, 뺄 수는 없다"""
        nonlocal count
        if "list" in n:
            edit_list(n)
            return n
        if "str" not in n:
            return n
        if func.startswith("not-"):
            if add or n["str"] in remove:
                notes.append(f"{var} {func} 는 제외 조건이라 값 추가, 삭제를 하지 않았습니다")
            return n
        if n["str"] in remove:
            raise EditError(f"{var} '{n['str']}' 는 하나뿐인 조건이라 빼면 조건이 통째로 없어집니다")
        extra = [_with_value(n, v) for v in add if v.casefold() != n["str"].casefold()]
        if not extra:
            return n
        count += len(extra)
        o = {"func": "or", "preds": [n, *extra]}
        return {"func": "container", "context": ctx, "pred": o} if in_and else o

    def walk(n, box, ctx, parent):
        if _is_leaf(n):
            if not hit(n, box) or (parent == "or" and "str" in n and not func.startswith("not-")):
                return n                                     # or 안의 값 1개 조건은 edit_or 가 한꺼번에
            return lone(n, ctx, parent in ("and", "or", "stream"))
        if not isinstance(n, dict):
            return n
        f = n.get("func")
        if f == "container":
            ctx = n.get("context", ctx)
            if n.get("description"):
                box = n["description"]
            elif parent == "or" and _bare_leaf(n) is not None:
                n["pred"] = walk(n["pred"], box, ctx, "or")
                return n
            n["pred"] = walk(n.get("pred"), box, ctx, "container")
            return n
        if "preds" in n:
            n["preds"] = [walk(c, box, ctx, f if f in ("and", "or") else "stream") for c in n["preds"]]
            return edit_or(n, box) if f == "or" else n
        if "stream" in n:
            n["stream"] = [walk(c, box, n.get("context", ctx), "stream") for c in n["stream"]]
            return n
        if "pred" in n:
            n["pred"] = walk(n["pred"], box, ctx, f)
        return n

    root = out["definition"]
    if isinstance(root.get("container"), dict):
        root["container"] = walk(root["container"], "", "hits", "")
    return out, count, list(dict.fromkeys(notes))


# ─── 전 / 후 비교, 계획 파일 ───

def diff(before: dict, after: dict) -> list[str]:
    """바뀐 줄 (-는 지금, +는 고친 뒤). 이름과 설명, 그다음 정의"""
    out = []
    for k, label in (("name", "이름"), ("description", "설명")):
        if before[k] != after[k]:
            out += [f"- {label}: {x}" for x in before[k].splitlines() or [""]] + [f"+ {label}: {x}" for x in after[k].splitlines() or [""]]
    if before["definition"] != after["definition"]:
        def lines(d, fn):
            return fn(d).splitlines()

        def as_json(d):
            return json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True)
        try:
            a, b = lines(before["definition"], segdsl.render), lines(after["definition"], segdsl.render)
        except Exception:  # noqa: BLE001
            a = b = []
        if a == b:                               # 글로는 안 보이는 차이면 JSON 으로
            a, b = lines(before["definition"], as_json), lines(after["definition"], as_json)
        out += list(difflib.unified_diff(a, b, n=DIFF_CONTEXT, lineterm=""))[2:]
    return out


def write_plan(folder: Path, kind: str, items: list[dict], source: str = "") -> Path:
    """items: {id, before, after}. 이름이 내용으로 정해져, 같은 고치기면 같은 파일이다 (미리보기 → 반영 확인용)"""
    text = json.dumps({"kind": kind, "source": source, "items": items}, ensure_ascii=False, indent=1, sort_keys=True)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"plan_{hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]}.json"
    if not p.exists():
        p.write_text(text, encoding="utf-8")
    return p


def read_records(folder: Path, limit: int = 60) -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(folder.glob("*_segment.json"), reverse=True)[:limit] if folder.exists() else []:
        try:
            out.append((p, json.loads(p.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return out
