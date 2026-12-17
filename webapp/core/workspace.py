# workspace.py
# 2026-12-15  Jonghyun Park w/ Claude
"""Workspace: 추출을 프로젝트, 차수, 용도(prop 체크 등)별로 나눠 두는 폴더.

두 종류
- 새 방식 (webapp 이 만든 것): data_extract_ws/<이름>/ 안에 workspace.yaml + sites_input.csv + currency.csv + output/
  실행은 작업 폴더의 data_extract/extract_data_v*.py (최신 1개) 를 그대로 쓰고
  run_with --set 으로 PROJECT_ID, SITES_INPUT_CSV, OUTPUT_DIR 만 이 폴더로 바꾼다 → 스크립트 사본이 안 생김
- 예전 방식 (지금까지 손으로 만든 것): data_extract*/ 폴더에 스크립트 사본까지 들어 있는 것
  그 폴더의 스크립트를 그대로 실행하고, 중앙 버전보다 낮으면 화면에 알린다

세그 lookup 결과도 같은 생각으로 segment_maker/lookup_<이름>/ 에 나눠 둔다 (LOOKUP_DIR 만 바꿔 실행).
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from . import scriptmeta

WS_PARENT = "data_extract_ws"
WS_FILE = "workspace.yaml"
COPY_ON_CLONE = ["sites_input.csv", "currency.csv", "currency_code_by_site.csv", "product_category.yaml"]


@dataclass
class Workspace:
    path: Path
    kind: str                     # new | legacy
    name: str
    project_id: str = ""
    note: str = ""
    created: str = ""
    extract: Path | None = None   # 실행할 extract 스크립트
    reshape: Path | None = None
    sites: Path | None = None
    hold: dict = field(default_factory=dict)   # {site: 이전 workspace 경로} 이번엔 뽑지 않고 복사

    @property
    def output(self) -> Path:
        return self.path / "output"


def _read_yaml(p: Path) -> dict:
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _legacy_project_id(script: Path | None) -> str:
    if not script:
        return ""
    m = scriptmeta.read(script)
    c = m.consts.get("PROJECT_ID")
    return str(c.value) if c and c.literal else ""


def central(root: Path) -> tuple[Path | None, Path | None]:
    ex, _ = scriptmeta.latest(root / "data_extract", "extract_data_v*.py")
    rs, _ = scriptmeta.latest(root / "data_extract", "RESHAPE_standard_v*.py")
    return ex, rs


def list_workspaces(root: Path) -> list[Workspace]:
    out = []
    base = root / WS_PARENT
    if base.exists():
        for d in sorted(base.iterdir()):
            if d.is_dir() and (d / WS_FILE).exists():
                y = _read_yaml(d / WS_FILE)
                ex, rs = central(root)
                out.append(Workspace(path=d, kind="new", name=d.name, project_id=str(y.get("project_id", "")),
                                     note=y.get("note", ""), created=y.get("created", ""), extract=ex, reshape=rs,
                                     sites=d / "sites_input.csv", hold=y.get("hold") or {}))
    legacy = [d for d in sorted(root.iterdir()) if d.is_dir() and d.name.startswith("data_extract")
              and d.name not in ("data_extract", WS_PARENT)]
    if (root / "data_extract").exists():          # data_extract 안에 사본째 만든 하위 폴더 (_contents 등)
        legacy += [d for d in sorted((root / "data_extract").iterdir()) if d.is_dir() and d.name != "old"]
    for d in legacy:
        if "test" not in d.name.lower():
            ex, _ = scriptmeta.latest(d, "extract_data_v*.py")
            if not ex:
                continue
            rs, _ = scriptmeta.latest(d, "RESHAPE_*v*.py")
            nm = d.name if d.parent == root else f"data_extract/{d.name}"
            out.append(Workspace(path=d, kind="legacy", name=nm, project_id=_legacy_project_id(ex),
                                 extract=ex, reshape=rs, sites=d / "sites_input.csv"))
    return out


def safe_name(name: str) -> str:
    n = re.sub(r"[\\/:*?\"<>|]+", "_", name.strip())
    return n[:80]


def create(root: Path, name: str, project_id: str, note: str = "", copy_from: Workspace | None = None) -> Workspace:
    d = root / WS_PARENT / safe_name(name)
    if d.exists():
        raise FileExistsError(f"이미 있는 이름입니다: {d.name}")
    d.mkdir(parents=True)
    (d / "output").mkdir()
    src_dir = copy_from.path if copy_from else root / "data_extract"
    for fn in COPY_ON_CLONE:
        if (src_dir / fn).exists():
            shutil.copy2(src_dir / fn, d / fn)
    if not (d / "sites_input.csv").exists():
        (d / "sites_input.csv").write_text("site_code,start_date,end_date\n", encoding="utf-8-sig")
    y = {"project_id": project_id, "note": note, "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
         "cloned_from": str(copy_from.path) if copy_from else "", "hold": {}}
    (d / WS_FILE).write_text(yaml.safe_dump(y, allow_unicode=True, sort_keys=False), encoding="utf-8")
    ex, rs = central(root)
    return Workspace(path=d, kind="new", name=d.name, project_id=project_id, note=note, created=y["created"],
                     extract=ex, reshape=rs, sites=d / "sites_input.csv")


def save_meta(ws: Workspace, **kw):
    p = ws.path / WS_FILE
    y = _read_yaml(p)
    y.update(kw)
    p.write_text(yaml.safe_dump(y, allow_unicode=True, sort_keys=False), encoding="utf-8")


def extract_sets(ws: Workspace) -> dict[str, str]:
    """새 방식 workspace 를 중앙 스크립트로 돌릴 때 바꿀 상수."""
    if ws.kind != "new":
        return {}
    return {"PROJECT_ID": repr(ws.project_id), "SITES_INPUT_CSV": repr(str(ws.sites)),
            "OUTPUT_DIR": repr(str(ws.output))}


def reshape_sets(ws: Workspace, meta: scriptmeta.Meta | None) -> dict[str, str]:
    if ws.kind != "new" or not meta:
        return {}
    s = {}
    for n, v in (("OUTPUT_ROOT", ws.output), ("CURRENCY_CSV", ws.path / "currency.csv"),
                 ("CATEGORY_YAML", ws.path / "product_category.yaml")):
        if n in meta.consts:
            s[n] = repr(str(v))
    return s


def output_files(ws: Workspace) -> list[Path]:
    """output 아래 CSV 전체 (old 폴더 제외). OneDrive 라 한 번만 훑어 site 별로 나눠 쓴다."""
    base = ws.output if ws.output.exists() else None
    if not base:
        return []
    return [p for p in base.rglob("*.csv") if "old" not in p.relative_to(base).parts[:-1]]


def site_outputs(ws: Workspace, site: str, files: list[Path] | None = None) -> list[Path]:
    """그 site 의 추출 결과 파일 (파일 이름에 _<site>_<날짜> 가 들어간 것)."""
    rx = re.compile(rf"(^|_){re.escape(site)}_\d{{6}}", re.I)
    return sorted(p for p in (files if files is not None else output_files(ws)) if rx.search(p.name))


def copy_hold(ws: Workspace, site: str, src: Workspace) -> list[Path]:
    """보류 site: 이번엔 뽑지 않고 이전 workspace 의 결과를 가져온다 (같은 상대 위치)."""
    copied = []
    for p in site_outputs(src, site):
        dst = ws.output / p.relative_to(src.output)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copy2(p, dst)
            copied.append(dst)
    return copied


def sites_diff(a: list[dict], b: list[dict]) -> list[dict]:
    """두 sites_input 비교 → [{site, 상태, 이전, 이번}] 상태 = 추가 | 삭제 | 기간 변경 | 같음"""
    def key(rows):
        out = {}
        for r in rows:
            s = (r.get("site_code") or "").strip().lower()
            if s and not s.startswith("#"):
                out[s] = f"{r.get('start_date', '')} ~ {r.get('end_date', '')}"
        return out
    ka, kb = key(a), key(b)
    rows = []
    for s in sorted(set(ka) | set(kb)):
        if s not in ka:
            st = "추가"
        elif s not in kb:
            st = "삭제"
        elif ka[s] != kb[s]:
            st = "기간 변경"
        else:
            st = "같음"
        rows.append({"site": s, "상태": st, "이전": ka.get(s, ""), "이번": kb.get(s, "")})
    return rows


# ─── 세그 lookup 결과 폴더 ───
LOOKUP_PARENT = "segment_maker"
LOOKUP_DEFAULT = "lookup"                 # 스크립트 기본 LOOKUP_DIR
LOOKUP_SKIP = {"old", "__pycache__"}


def _is_lookup(d: Path) -> bool:
    return d.is_dir() and d.name.lower().startswith("lookup")


def lookup_dirs(root: Path) -> list[Path]:
    """segment_maker 아래 lookup* 폴더와, 작업 폴더 한 단계 아래의 lookup* 폴더. 최근 것부터"""
    sm = root / LOOKUP_PARENT
    if not sm.exists():
        return []
    out = []
    for d in sm.iterdir():
        if _is_lookup(d):
            out.append(d)
        elif d.is_dir() and d.name.lower() not in LOOKUP_SKIP and not d.name.startswith((".", "_")):
            out += [x for x in d.iterdir() if _is_lookup(x)]
    return sorted(out, key=lambda d: d.stat().st_mtime, reverse=True)


def lookup_label(root: Path, d: Path) -> str:
    return d.relative_to(root / LOOKUP_PARENT).as_posix()


def lookup_folder_name(name: str) -> str:
    """입력한 이름 → 폴더 이름. lookup 으로 시작하지 않으면 앞에 lookup_ 을 붙인다 (그래야 목록에 나온다)"""
    n = safe_name(name).strip(" .")
    if not n:
        return ""
    return n if n.lower().startswith("lookup") else f"lookup_{n}"


def create_lookup_dir(root: Path, name: str, note: str = "") -> Path:
    n = lookup_folder_name(name)
    if not n:
        raise ValueError("폴더 이름을 넣어 주세요.")
    d = root / LOOKUP_PARENT / n
    if d.exists():
        raise FileExistsError(f"이미 있는 폴더입니다: {n}")
    d.mkdir()
    if note.strip():
        (d / "README.md").write_text(f"# {n}  \n<sub>{datetime.now():%Y-%m-%d}</sub>  \n\n{note.strip()}\n",
                                     encoding="utf-8")
    return d
