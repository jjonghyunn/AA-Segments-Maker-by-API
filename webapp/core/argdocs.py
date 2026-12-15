# argdocs.py
# 2026-12-15  Jonghyun Park w/ Claude
"""스크립트 인자(argparse)를 화면에 보여 줄 때 쓰는 이름, 짧은 설명, 긴 설명, 묶음, 쓰는 예.

- 키는 argparse dest (예: --created-after → created_after). 여러 스크립트가 같은 dest 를 쓰면 같은 설명을 쓴다
- 여기 없는 인자는 argparse help 에서 만든다 (fallback)
- 화면: 제목 옆 회색 = short, ? 호버 = long (+ 스크립트 원래 help)
- split: 여러 값을 받는 인자의 나누는 방식. "ws" = 공백, 쉼표, 줄바꿈 / "line" = 한 줄에 하나 (값에 공백이 들어갈 수 있을 때)
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ArgDoc:
    title: str
    short: str = ""
    long: str = ""
    group: str = ""          # 비우면 맨 위. 이름이 있으면 그 이름의 접는 칸에 모은다
    placeholder: str = ""
    split: str = "line"


DATE = "YYYY-MM-DD"

ARG_DOCS: dict[str, ArgDoc] = {
    # ── 세그 lookup 공통 ──
    "ids": ArgDoc("세그 id", "여러 개는 공백, 쉼표, 줄바꿈으로",
                  "찾을 세그 id. AA 세그 URL 이나 목록에서 복사한 s로 시작하는 id 를 그대로 붙여 넣으면 됩니다. "
                  "이름 키워드, owner 와 같이 쓰지 않습니다.", placeholder="예: s000000000_(세그 id)",
                  split="ws"),
    "from_file": ArgDoc("id 목록 파일", "한 줄에 id 하나인 txt 경로",
                        "id 가 많을 때 파일로 넘깁니다. 이 작업 폴더 기준 경로나 전체 경로."),
    "search": ArgDoc("이름 키워드", "한 줄에 하나, 모두 들어간 세그만",
                     "세그 이름(과 설명)에 이 글자가 그대로 들어간 세그를 찾습니다. 여러 줄이면 모두 들어간 것만 (AND). "
                     "대소문자는 가리지 않고, 공백도 글자로 봅니다.\n\n예: 첫 줄 [US], 둘째 줄 Visit → 이름에 [US] 와 Visit 가 "
                     "둘 다 있는 세그", placeholder="[US]\nVisit"),
    "owner": ArgDoc("owner", "loginId, 이메일, 이름 일부. 한 줄에 하나",
                    "이 사람이 owner 인 세그. 여러 줄이면 그중 한 명이라도 (OR). 이름 키워드와 같이 넣으면 둘 다 맞는 것만. "
                    "owner 만 넣으면 회사 전체를 훑어 느리니 AA R/S 를 같이 넣으면 빠릅니다. "
                    "loginId 는 Utils > AA Users 에서 찾을 수 있습니다.", placeholder="name@example.com"),
    "rsid": ArgDoc("AA R/S", "이 R/S 세그만 (비우면 전체)",
                   "검색을 한 AA R/S(report suite) 로 좁힙니다. 결과가 빨리 나옵니다."),
    "limit": ArgDoc("최대 건수", "검색 결과 상한 (비우면 스크립트 기본값)", "검색 결과를 이 개수까지만 받습니다."),
    "created_after": ArgDoc("만든 날 이후", f"{DATE}, 그날 포함", "이 날짜 이후에 만든 세그만.",
                            group="날짜 조건", placeholder=DATE),
    "created_before": ArgDoc("만든 날 이전", f"{DATE}, 그날 포함", "이 날짜 이전에 만든 세그만.",
                             group="날짜 조건", placeholder=DATE),
    "modified_after": ArgDoc("고친 날 이후", "이름, 설명만 고친 것도 포함",
                             "이 날짜 이후에 무엇이든(이름, 설명, 정의) 고친 세그만.", group="날짜 조건", placeholder=DATE),
    "modified_before": ArgDoc("고친 날 이전", "이름, 설명만 고친 것도 포함", "이 날짜 이전에 마지막으로 고친 세그만.",
                              group="날짜 조건", placeholder=DATE),
    "definition_modified_after": ArgDoc("정의 바꾼 날 이후", "조건(로직)을 바꾼 것만",
                                        "이 날짜 이후에 세그 조건(정의)이 바뀐 세그만. 이름, 설명만 고친 건 안 잡힙니다. "
                                        "이 값이 없는 오래된 세그는 빠집니다.", group="날짜 조건", placeholder=DATE),
    "definition_modified_before": ArgDoc("정의 바꾼 날 이전", "조건(로직)을 바꾼 것만",
                                         "이 날짜 이전에 조건이 마지막으로 바뀐 세그만.", group="날짜 조건", placeholder=DATE),
    "accessed_after": ArgDoc("쓴 날 이후", "리포트에서 마지막으로 쓴 날", "이 날짜 이후에 쓰인 세그만.",
                             group="날짜 조건", placeholder=DATE),
    "accessed_before": ArgDoc("쓴 날 이전", "안 쓰는 세그 정리할 때", "이 날짜 이후로는 안 쓰인 세그만. 정리 대상 찾기에 씁니다.",
                              group="날짜 조건", placeholder=DATE),
    # ── by owner: 사용 프로젝트 열 ──
    "with_projects": ArgDoc("사용 프로젝트 열 추가", "세그를 쓰는 프로젝트. 2 ~ 3분 더 걸림",
                            "결과에 project_count, project_ids, project_names 열을 붙입니다. AA 에 거꾸로 찾는 API 가 없어 "
                            "프로젝트를 훑습니다. 기본은 세그 owner 와 같은 owner 의 프로젝트만 봅니다.", group="사용 프로젝트"),
    "all_projects": ArgDoc("전 프로젝트 훑기", "아주 느림 (회사 전체, 몇 시간)",
                           "사용 프로젝트 열을 owner 제한 없이 회사 전체 프로젝트에서 찾습니다. 몇 시간 걸립니다.",
                           group="사용 프로젝트"),
    "projects_owner": ArgDoc("훑을 프로젝트 owner", "loginId, 이메일, 이름 일부. 한 줄에 하나",
                             "사용 프로젝트를 이 사람들의 프로젝트에서만 찾습니다.", group="사용 프로젝트"),
    "refresh_projects": ArgDoc("프로젝트 목록 새로 받기", "저장해 둔 목록 무시",
                               "프로젝트 목록을 캐시에서 쓰지 않고 새로 받습니다.", group="사용 프로젝트"),
    "yes": ArgDoc("대량 확인 건너뛰기", "많이 훑을 때 묻지 않음", "훑을 프로젝트가 많을 때 나오는 확인 질문을 건너뜁니다.",
                  group="사용 프로젝트"),
    # ── from project ──
    "project_id": ArgDoc("프로젝트 id", "Workspace URL 의 24자리",
                         "AA Workspace 주소의 /workspace/edit/ 뒤 24자리. 비우면 스크립트에 적힌 PROJECT_ID 를 씁니다.",
                         placeholder="예: (프로젝트 id 24자리)"),
    "panel": ArgDoc("패널 이름", "일부만 써도 됨. 한 줄에 하나",
                    "이 글자가 들어간 패널의 세그만 (대소문자 무시). 여러 줄이면 그중 하나라도. 비우면 프로젝트 전체.",
                    placeholder="[US]"),
    "panel_id": ArgDoc("패널 id", "정확히 일치. 여러 개는 공백으로", "패널 id 로 고릅니다. 패널 이름과 같이 쓰면 합쳐서 봅니다.",
                       split="ws"),
    "suffix": ArgDoc("파일 이름 꼬리", "결과 파일 이름 끝에 붙일 말",
                     "결과 파일 이름 뒤에 붙습니다. 예: my_check → segment_lookup_pjt_<시각>_my_check.csv",
                     placeholder="my_check"),
}

# 도구별 쓰는 예 (화면 위 '쓰는 예' 칸)
EXAMPLES: dict[str, list[str]] = {
    "seg_lookup_cli": [
        "**id 로 찾기**: '세그 id' 에 id 를 붙여 넣기 (여러 개 가능)",
        "**이름으로 찾기**: '이름 키워드' 에 `[US]` 와 `Visit` 를 두 줄로 → 이름에 둘 다 있는 세그",
        "**최근 만든 것만**: 이름 키워드 + 날짜 조건의 '만든 날 이후' 에 `2026-12-01`",
        "**안 쓰는 세그 찾기**: 이름 키워드 + 날짜 조건의 '쓴 날 이전'",
    ],
    "seg_lookup_owner": [
        "**한 사람 세그 전부**: 'owner' 에 이메일이나 loginId, 'AA R/S' 도 넣으면 빠름",
        "**owner + 이름**: 'owner' 와 '이름 키워드' 를 같이 → 둘 다 맞는 세그",
        "**어느 프로젝트에서 쓰는지**: 사용 프로젝트의 '사용 프로젝트 열 추가' 켜기",
    ],
    "seg_lookup_pjt": [
        "**프로젝트 전체 세그**: '프로젝트 id' 만",
        "**특정 패널만**: '패널 이름' 에 `[US]` 처럼 일부",
        "**결과 파일 구분**: '파일 이름 꼬리' 에 차수나 용도",
    ],
}

# 스크립트 help 안의 버전 표시 "(v4.2)", "[v5.0 추가]" 등. 사용자에겐 의미 없어 지운다
_VER_TAG = re.compile(r"\s*[(\[]v\d+(?:\.\d+)*[^)\]]*[)\]]\s*")
_FIRST = re.compile(r"^(.{1,40}?)(?:[.(—\n]|  |$)")


# 같은 인자 이름이 도구마다 뜻이 다를 때 (도구 id 앞부분 → {dest: 설명}). ARG_DOCS 보다 먼저 본다
TOOL_ARG_DOCS: dict[str, dict[str, ArgDoc]] = {
    "extract": {
        "limit": ArgDoc("1단계 최대 행 수", "표 1개당 첫 차원 행 상한, 0 = 무제한",
                        "표(reportlet) 하나에서 첫 차원(dim1) 행을 이 개수까지만 받습니다. 쪼갠 단계 상한은 위 Breakdown 단계에서."),
        "estimate": ArgDoc("미리 세기 (estimate)", "얼마나 걸릴지만 재고 끝냄, 파일 안 만듦",
                           "실제로 뽑기 전에 '이대로 돌리면 AA 에 몇 번 요청하고 몇 분쯤 걸리는지' 를 알려 주고 끝냅니다. "
                           "breakdown 을 깊게 켜면 요청 수가 곱으로 늘어나는데, 다 돌려 보기 전엔 알 수 없으니 "
                           "단계마다 표본으로 몇 번만 불러 보고 전체를 어림합니다. 몇십 초 안쪽이고 결과 CSV 는 만들지 않습니다. "
                           "bd3 이상이나 일별 쪼개기처럼 오래 걸릴 것 같을 때 먼저 켜서 돌려 보세요."),
        "dry_run": ArgDoc("요청 내용만 확인 (dry run)", "AA 에 데이터 요청 안 함",
                          "어떤 패널, 표, 기간으로 요청할지 만들어 보기만 하고 실제 데이터는 받지 않습니다. "
                          "설정이 의도대로 잡혔는지 확인할 때 씁니다."),
        "workers": ArgDoc("표 동시 호출 수", "site 하나 안에서 같이 부르는 표 수",
                          "site 하나를 뽑을 때 표(reportlet)를 몇 개씩 같이 부를지. 동시 site 수와 곱해진 만큼 AA 에 요청이 갑니다. "
                          "AA 가 요청 과다로 거절하면 줄이세요."),
    },
}


def doc_for(dest: str, name: str, help_: str, tool_id: str = "") -> ArgDoc:
    for prefix, docs in TOOL_ARG_DOCS.items():
        if tool_id.startswith(prefix) and dest in docs:
            return docs[dest]
    d = ARG_DOCS.get(dest)
    if d:
        return d
    h = re.sub(r"\*\*", "", (help_ or "").strip())
    h = _VER_TAG.sub("", h).strip()
    m = _FIRST.match(h)
    return ArgDoc(title=name.lstrip("-").replace("-", " ").replace("_", " "), short=(m.group(1).strip() if m else ""),
                  long=h)


def split_values(text: str, how: str) -> list[str]:
    if how == "ws":
        return [x for x in re.split(r"[\s,]+", text) if x]
    return [x.strip() for x in text.splitlines() if x.strip()]
