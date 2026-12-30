# helpbot.py
# 2026-12-29  Jonghyun Park w/ Claude
"""도움말 챗봇의 답 찾기. AI 도, 인터넷도 쓰지 않는다: 적어 둔 답(FAQ), 사용 설명(views/guide), 입력 칸 설명(argdocs)에서
질문과 가장 많이 겹치는 글을 고른다. 작업 기록, 로그, 결과 파일은 보지 않는다.

답을 늘리려면 아래 FAQ 에 한 줄 더하면 된다.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache


@dataclass
class Doc:
    title: str
    body: str
    page: str = ""                                  # 화면 id (열기 버튼)
    page_title: str = ""
    keys: list[str] = field(default_factory=list)   # 질문에 나올 만한 말 (제목만큼 무겁게 본다)
    weight: float = 1.0


# ════ 적어 둔 답 ════  (질문에 나올 만한 말, 제목, 답, 화면 id, 화면 이름)
FAQ: list[tuple[list[str], str, str, str, str]] = [
    (["챗봇 AI 연결", "AI 연결하는 법", "ChatGPT 연결", "Claude 연결", "API 키 어디에", "남은 사용량 배터리"], "챗봇에 AI 연결하기",
     "이 대화창의 'AI 연결하기' 를 누르고 쓰는 AI 를 고릅니다. 설치한 것이 없으면 API 키를 넣거나 '웹 AI 에 붙여넣기' 를 고르세요. "
     "보내는 것은 질문, 앞선 대화, 지금 화면 이름, 사용 설명 글뿐이고 로그와 작업 기록은 보내지 않습니다. "
     "'이 PC 에 연결 저장' 을 켜 두면 다음에 다시 연결하지 않아도 됩니다. "
     "Claude Code 와 Codex 는 버튼 옆 배터리에 남은 한도가 나옵니다.", "guide", "사용 설명"),
    (["값 저장되나", "설정 초기화", "리셋", "기본값으로 되돌리기", "이전 값 불러오기", "지난번 설정", "입력한 값 사라짐"], "바꾼 값 저장, 되돌리기",
     "도구 화면에서 바꾼 값은 이 PC 에 저장되어 다음에 켤 때도 남습니다. 설정 칸 위의 **기본값으로** 를 누르면 스크립트 기본값으로 돌아가고, "
     "**이전 값** 에서 되돌리기 전이나 실행했던 값을 최근 10개까지 다시 불러올 수 있습니다. 작업 폴더와 화면마다 따로 기억합니다.", "", ""),
    (["환율 기준 바꾸기", "환율 날짜 어디서", "cutoff 환율", "환율 변경 설정"], "환율 기준 날짜 바꾸기",
     "**Reshape** 화면의 '환율 기준 날짜' 에서 고릅니다. 기본은 cutoff 날짜로 통일이고, site 별 종료일과 시작일도 있습니다. "
     "기간 평균, 날짜 직접 지정 등은 '더 많은 옵션 보기' 를 켜면 나옵니다.", "reshape", "Reshape"),
    (["workspace extract 차이", "워크스페이스랑 추출 뭐가 달라", "둘 중 어느 것", "workspaces extract 구분"],
     "Workspaces 와 Extract 의 차이",
     "둘 다 같은 추출 스크립트를 돌립니다. 한 번만 뽑거나 작년, breakdown 같은 옵션을 바꿀 때는 **Extract**, "
     "차수마다 반복하면서 설정과 결과를 폴더별로 나눠 두려면 **Workspaces** 를 씁니다.", "workspaces", "Workspaces"),
    (["작년 데이터 뽑기", "전년 연도 바꾸기", "year offset", "yoy 작년 추출", "작년까지 뽑고 싶어"], "작년 값도 뽑기",
     "**Extract** 화면의 '뽑을 연도' 에서 작년을 켭니다. sites_input 기간을 연도만 옮겨서 뽑습니다. 여러 개 켜면 연도별 파일로 나옵니다.",
     "extract", "Extract"),
    (["월별 일별 쪼개기", "월별로 뽑기", "일별로 뽑기", "기간 나누기", "period split"], "월별, 일별로 뽑기",
     "**Extract** 화면의 '기간 쪼개기' 에서 월별이나 일별을 고릅니다. 일별은 요청이 많아 오래 걸리니 '미리 세기' 로 시간을 먼저 재 보세요.",
     "extract", "Extract"),
    (["breakdown 켜기", "브레이크다운 단계", "bd1 bd2 bd3 쪼개기", "세부 차원"], "breakdown 단계 켜기",
     "**Extract** 화면의 Breakdown 단계에서 bd1 부터 차례로 켭니다. 위 단계를 켜야 아래 단계가 열립니다. bd3 이상은 매우 느려질 수 있습니다.",
     "extract", "Extract"),
    (["추출 너무 느려", "속도 빠르게", "오래 걸려", "동시 site 수", "시간 얼마나"], "추출이 느릴 때",
     "1. 패널, 표 이름 키워드로 필요한 것만 뽑습니다.\n2. breakdown 단계를 줄입니다.\n"
     "3. 동시 site 수에서 '이 PC 기준 권장값 넣기' 를 누릅니다.\n4. 먼저 '미리 세기' 로 걸릴 시간을 봅니다.", "extract", "Extract"),
    (["반영 버튼 안 눌려", "apply 비활성", "버튼 회색", "반영이 안 열려", "실행 버튼 잠김"], "버튼이 안 눌릴 때",
     "- **AA 에 반영** 은 지금 값으로 미리보기가 성공하고 확인 체크를 해야 열립니다. 값을 바꾸면 미리보기를 다시 합니다.\n"
     "- **실행, 미리보기** 가 잠겼으면 '⚠ 예시 값' 이 붙은 칸에 실제 값을 넣어 주세요. 이유는 실행 칸 위에 나옵니다.", "", ""),
    (["실패 에러 오류 났어", "왜 실패", "로그 어디", "안 돼"], "실행이 실패했을 때",
     "1. **작업 기록**에서 그 작업을 골라 로그 맨 아래 줄을 봅니다.\n2. **점검**에서 인증 파일, 빠진 패키지, 예시 값이 남은 설정을 확인합니다.\n"
     "저는 로그를 읽지 못해서 원인까지는 알려 드릴 수 없습니다.", "jobs", "작업 기록"),
    (["프로젝트 id 어디", "project id 찾기", "프로젝트 아이디 24자리"], "프로젝트 id 찾기",
     "AA Workspace 주소에서 `/workspace/edit/` 뒤의 24자리입니다. 칸에 넣고 '이름 조회' 를 누르면 맞는 프로젝트인지 이름으로 확인할 수 있습니다.",
     "extract", "Extract"),
    (["프로젝트 이름 조회", "이름이 옛날 거야", "이름 바뀌었는데"], "프로젝트 이름 조회",
     "프로젝트 id 칸 아래 '이름 조회' 를 누릅니다. 언제 조회한 이름인지 같이 나오며, AA 에서 이름을 바꿨으면 '이름 다시 조회' 를 누르세요.",
     "extract", "Extract"),
    (["loginid 찾기", "로그인 아이디", "사람 id", "팀원 id"], "loginId 찾기",
     "**AA Users** 에서 이름이나 이메일로 찾습니다. 목록에 없으면 '목록 새로 받기' 를 누르거나 Find User ID 를 씁니다.", "users", "AA Users"),
    (["팀원 추가", "팀원 목록 바꾸기", "공유 대상 추가", "사람 추가", "팀원 새로 들어왔어"], "팀원 목록 바꾸기",
     "`webapp/local_settings.yaml` 의 `team` 에 loginId 와 이름을 넣고 웹 화면을 다시 켭니다. 공유와 owner 이관은 이 목록의 사람에게만 됩니다.",
     "users", "AA Users"),
    (["세그 공유", "세그먼트 공유하기", "share segment"], "세그 공유하기",
     "**Segment Share** 에 세그 id 를 붙여 넣고 팀원을 고른 뒤 미리보기, 반영 순서로 합니다. 이미 공유된 사람은 건너뜁니다.",
     "seg_share", "Segment Share"),
    (["세그 수정", "세그먼트 고치기", "정의 바꾸기", "세그 업데이트"], "세그 고치기",
     "1. **Segment Lookup** 으로 찾아 표에서 세그를 고르고 '고른 세그 고치기' 를 누릅니다 (여러 개 가능). DSL 파일을 골랐으면 '수정하기' 를 누릅니다.\n"
     "2. 정의를 SQL 처럼 글로 고치고 전 / 후를 확인합니다.\n3. 미리보기 후 반영합니다. owner 는 그대로입니다.\n"
     "구조를 크게 바꿀 때는 CSV 로 받아 structure 열을 고친 뒤 **Segment Maker** 기본 모드에서 update 를 켭니다.",
     "seg_lookup_cli", "Segment Lookup"),
    (["세그 되돌리기", "세그 원복", "수정 취소", "이전 정의로"], "고친 세그 되돌리기",
     "**Segment Lookup** 의 '고치기 / 되돌리기' 에서 '되돌리기' 를 고르고 반영 기록을 고릅니다. 이 화면에서 반영한 것만 되돌릴 수 있습니다.",
     "seg_lookup_cli", "Segment Lookup"),
    (["세그 만들기", "세그먼트 생성", "새 세그"], "세그 만들기",
     "**Segment Maker** 에서 모드를 고릅니다.\n- 기본: 직접 쓴 입력 CSV, DSL 로 미리보기 후 반영합니다.\n"
     "- Contents (콘텐츠 세그): 1. 참조 세그 캐시 2. Input CSV 3. Create / Update 순서입니다.\n"
     "끝나면 바로 팀원에게 공유할 수 있습니다.", "seg_create", "Segment Maker"),
    (["밤에 돌리기", "예약 추출", "자동 실행", "새벽에 추출", "스케줄"], "추출 예약하기",
     "**Scheduled Extract** 에서 Workspace 를 고르고 예약할 줄에 체크합니다. PC 가 켜져 있고 Windows 에 로그인돼 있어야 실행됩니다.",
     "schedule", "Scheduled Extract"),
    (["owner 바꾸기", "프로젝트 주인", "소유자 이관"], "프로젝트 owner 넘기기",
     "**Project Share / Owner** 에서 'owner 이관만' 을 고르고 프로젝트 id 를 넣습니다. 내 프로젝트만 되고, 받는 사람은 팀원 목록에서 고릅니다.",
     "project_share", "Project Share / Owner"),
    (["결과 파일 어디", "저장 위치", "csv 어디 있어", "폴더 열기"], "결과 파일 찾기",
     "**결과 파일** 화면에 최근 파일이 모입니다. 파일을 고르고 '폴더 열기' 를 누르면 탐색기로 열립니다.", "files", "결과 파일"),
    (["lookup 폴더 만들기", "룩업 작업 폴더 추가", "새 폴더", "lookup 저장 위치"], "lookup 작업 폴더 나누기",
     "**Segment Lookup** 화면에서 '새 폴더' 를 누르면 용도별 폴더가 생깁니다. "
     "폴더를 고르고 저장하면 결과가 그 폴더에 생깁니다.", "seg_lookup_cli", "Segment Lookup"),
    (["stack table 차이", "파일 두 개", "stack_data_extract table_data_extract"], "stack 파일과 table 파일의 차이",
     "stack_data_extract 는 세로로 긴 데이터로 Reshape 에 씁니다. table_data_extract 는 AA 표 모양 그대로라 눈으로 확인할 때 씁니다.",
     "extract", "Extract"),
    (["다크 모드", "테마 변경", "화면 어둡게 밝게"], "다크 모드 바꾸기",
     "오른쪽 위 ⋮ 메뉴에서 System, Light, Dark 를 고릅니다.", "", ""),
    (["화면 안 바뀜", "새 버전 적용", "업데이트 안 보여", "재시작", "다시 켜기"], "바뀐 내용이 안 보일 때",
     "실행한 검은 창에서 Ctrl+C 로 끄고 `python run_web.py` 로 다시 켭니다. 새로고침만으로는 예전 화면이 남습니다. "
     "돌고 있는 작업이 있으면 끝난 뒤에 끄세요.", "", ""),
    (["특정 site 만 뽑기", "site 필터", "일부 나라만", "site 고르기"], "일부 site 만 뽑기",
     "**Workspaces** 의 'site 와 실행' 탭에서 뽑을 site 만 체크하거나 권역으로 고릅니다. 정제할 때 일부만 넣으려면 Reshape 의 SITES_FILTER 에 적습니다.",
     "workspaces", "Workspaces"),
    (["미국 us 2행", "us_old", "us 두 줄"], "US 를 2행으로 넣는 이유",
     "US 는 도중에 AA R/S 가 바뀌어 구 R/S(us_old)와 신 R/S(us)로 기간을 나눠 넣습니다. 한 행으로 넣으면 앞 기간이 빠집니다. "
     "sites_input 에서 빠져 있으면 화면에 경고가 나옵니다.", "workspaces", "Workspaces"),
]

# 같은 뜻으로 보는 말 (왼쪽 → 오른쪽 말을 질문에 더한다)
SYNONYMS = {
    "세그먼트": "세그 segment", "세그": "segment", "워크스페이스": "workspaces", "추출": "extract", "정제": "reshape",
    "리쉐입": "reshape", "브레이크다운": "breakdown", "예약": "schedule scheduled", "공유": "share", "패널": "panel panels",
    "오너": "owner", "소유자": "owner", "주인": "owner", "삭제": "delete 지울", "지우": "delete 지울", "복사": "복제 copy",
    "커런시": "환율 currency", "기간": "date", "에러": "오류 실패", "나라": "site", "국가": "site", "전년": "작년",
}

# ════ 내부 사용 ════
MIN_SCORE = 0.30          # 이보다 낮으면 '못 찾음'
KEY_WEIGHT = 1.0
BODY_WEIGHT = 0.35
STOP = {"어디", "어떻게", "뭐야", "뭐지", "무엇", "하는", "하나", "해줘", "알려줘", "있어", "싶어", "방법", "하고", "에서", "으로",
        "the", "how", "to", "is", "what"}
WORD = re.compile(r"[a-z0-9_]+|[가-힣]+")


def _grams(text: str) -> set[str]:
    """영문, 숫자는 낱말 그대로, 한글은 두 글자씩 (조사가 붙어도 맞게)."""
    out = set()
    for w in WORD.findall(text.lower()):
        if w in STOP:
            continue
        if re.match(r"[가-힣]", w):
            out |= {w[i:i + 2] for i in range(len(w) - 1)} if len(w) > 1 else set()
        elif len(w) > 1 or w.isdigit():
            out.add(w)
            if "_" in w:
                out |= {x for x in w.split("_") if len(x) > 1}
    return out


def _docs() -> list[Doc]:
    from core import argdocs
    from views import guide
    from views.tool_page import CONST_DOCS
    out = [Doc(t, a, p, pt, k) for k, t, a, p, pt in FAQ]
    for g in guide.GUIDE:
        body = g.when + "\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(g.steps, 1))
        if g.notes:
            body += "\n\n**주의**\n\n" + "\n".join(f"- {n}" for n in g.notes)
        out.append(Doc(g.title, body, g.id, g.title, [g.when], 0.95))
    # 입력 칸 설명
    places = [("lookup", d, "seg_lookup_cli", "Segment Lookup") for d in argdocs.ARG_DOCS.values()]
    places += [("extract", d, "extract", "Extract") for d in argdocs.TOOL_ARG_DOCS.get("extract", {}).values()]
    for _, d, p, pt in places:
        out.append(Doc(f"입력 칸: {d.title}", d.long or d.short, p, pt, [d.short], 0.8))
    for n, (short, ex) in CONST_DOCS.items():
        p = ("reshape", "Reshape") if n in ("SITES_FILTER", "EXCLUDE_OUTPUT_COLUMNS") else ("extract", "Extract")
        out.append(Doc(f"설정: {n}", f"{short}\n\n```\n{ex}\n```", *p, [short], 0.85))
    return out


@lru_cache(maxsize=1)
def _index():
    docs = _docs()
    rows = [(d, [_grams(d.title)] + [_grams(k) for k in d.keys], _grams(d.body)) for d in docs]
    df: dict[str, int] = {}
    for _, heads, body in rows:
        for g in set().union(*heads, body):
            df[g] = df.get(g, 0) + 1
    n = len(rows)
    return rows, {g: math.log(1 + n / c) for g, c in df.items()}, math.log(1 + n)


def _expand(q: str) -> str:
    return " ".join(v for k, v in SYNONYMS.items() if k in q.lower())


def search(q: str, top: int = 3) -> list[tuple[float, Doc]]:
    """점수 높은 순. 점수 = 질문의 낱말 중 얼마나 겹치나 (드문 말일수록 무겁게, 0 ~ 1 정도)."""
    rows, idf, unknown = _index()
    base = _grams(q)
    extra = _grams(_expand(q)) - base
    if not base and not extra:
        return []
    w = {g: idf.get(g, unknown) for g in base} | {g: idf.get(g, 0) * 0.5 for g in extra}
    total = sum(idf.get(g, unknown) for g in base) or sum(w.values())
    out = []
    for d, heads, body in rows:
        head = set().union(*heads)
        s = sum(v * (KEY_WEIGHT if g in head else BODY_WEIGHT if g in body else 0) for g, v in w.items()) / total
        # 적어 둔 질문 하나와 통째로 비슷하면 올린다
        near = max((len(base & h) / len(base | h) for h in heads if h), default=0) if base else 0
        out.append(((s + 0.5 * near) * d.weight, d))
    out.sort(key=lambda x: -x[0])
    return [(s, d) for s, d in out[:top] if s >= MIN_SCORE]
