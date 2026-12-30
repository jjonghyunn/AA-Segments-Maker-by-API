# guide.py
# 2026-12-29  Jonghyun Park w/ Claude
"""사용 설명: 화면(메뉴)마다 언제 쓰는지, 쓰는 순서, 주의할 점. 글만 고치려면 아래 GUIDE 만 바꾸면 된다."""
from __future__ import annotations

from dataclasses import dataclass, field

import streamlit as st

from core import nav
from core.ui import chips, page_header


@dataclass
class G:
    id: str                 # 화면 id (열기 버튼이 가는 곳)
    menu: str
    title: str
    kind: str               # write(AA 반영) / read(AA 조회) / local(로컬)
    when: str               # 언제 쓰나 한 줄
    steps: list[str]
    notes: list[str] = field(default_factory=list)


# ════ 설명 글 ════
COMMON = [
    "왼쪽 아래 **작업 폴더**가 맞는지 먼저 봅니다. 실행은 고른 폴더의 스크립트로 합니다.",
    "칸 이름 옆 회색 글씨는 짧은 설명, **?** 는 긴 설명, 칸 안의 흐린 글씨는 입력 예시입니다.",
    "화면에서 바꾼 값은 그 실행에만 쓰입니다. 스크립트 파일은 바뀌지 않습니다.",
    "**⚠ 예시 값** 이 붙은 칸은 실제 값을 넣어야 실행됩니다.",
    "AA 를 바꾸는 도구는 **미리보기 → 확인 체크 → AA 에 반영** 순서입니다. 값을 바꾸면 미리보기를 다시 합니다.",
    "실행 중에 화면을 옮기거나 닫아도 작업은 계속됩니다. 로그는 작업 기록에서 이어 봅니다.",
]

PICK = [
    ("한 번만 뽑아 보고 싶다, 작년이나 월별, breakdown 을 켜고 싶다", "extract", "Extract"),
    ("1차, 2차처럼 같은 추출을 차수마다 반복한다", "workspaces", "Workspaces"),
    ("밤이나 쉬는 날에 추출을 돌리고 싶다", "schedule", "Scheduled Extract"),
    ("세그 이름이나 정의를 잠깐 확인하고 싶다", "seg_lookup", "Segment Lookup"),
    ("세그를 새로 만들거나 고치고 싶다 (입력 CSV, DSL 을 직접 씀)", "seg_create", "Segment Maker | 기본"),
    ("콘텐츠 세그(CC_NN, (Visit), (Delayed Purchase))를 명세 CSV 로 만들고 싶다", "seg_create_contents", "Segment Maker | Contents"),
    ("세그를 팀원에게 공유하고 싶다", "seg_share", "Segment Share"),
    ("지난 프로젝트 패널을 새 프로젝트로 옮기고 싶다", "panel_contents", "Panels"),
]

GUIDE: list[G] = [
    # ── 기본 ──
    G("home", "기본", "Home", "local", "무엇부터 할지 고를 때. 작업별 순서와 최근 작업을 봅니다.", [
        "'작업 흐름' 에서 하려는 일의 탭을 고릅니다.", "단계 버튼을 왼쪽부터 누르면 그 화면으로 갑니다."]),
    G("jobs", "기본", "작업 기록", "local", "실행한 작업이 끝났는지, 왜 실패했는지 볼 때.", [
        "표에서 작업을 고르면 아래에 로그가 나옵니다.", "'AA 반영 기록' 탭에는 AA 를 바꾼 작업만 모입니다."]),
    G("files", "기본", "결과 파일", "local", "방금 만든 CSV 를 찾거나 내용을 잠깐 볼 때.", [
        "표에서 파일을 고르면 미리보기가 나옵니다.", "'폴더 열기' 로 탐색기에서 엽니다."]),
    G("health", "기본", "점검", "local", "처음 설치했을 때, 또는 실행이 막힐 때.", [
        "❌ 표시된 패키지, 예시 값이 남은 도구를 확인합니다. '인증 파일' 에서 내 PC 의 AA 인증 json 을 찾아 고르고 연결을 확인합니다.",
        "'오래된 사본' 은 중앙보다 예전 추출 스크립트를 쓰는 폴더입니다."]),
    # ── Extract ──
    G("workspaces", "Extract", "Workspaces", "read",
      "같은 추출을 차수마다 반복할 때. 프로젝트 id, site, 기간, 결과가 폴더별로 따로 남습니다.", [
          "'새 Workspace 만들기' 에서 이름과 프로젝트 id 를 넣습니다. 이전 차수를 고르면 sites_input 과 환율 파일을 가져옵니다.",
          "'sites_input 편집' 탭에서 기간을 이번 차수로 고치고 저장합니다.",
          "'site 와 실행' 탭에서 뽑을 site 를 체크합니다. 이전 Workspace 를 고르면 바뀐 site 만 고를 수 있습니다.",
          "'추출 뒤 정제까지' 를 켠 채 실행하면 정리된 표까지 한 번에 나옵니다."],
      ["보류에 체크한 site 는 뽑지 않고 이전 Workspace 결과를 복사합니다.",
       "'AA R/S' 탭에서 고친 내용은 같은 파일을 쓰는 모든 Workspace 에 적용됩니다.",
       "US 는 구 AA R/S 와 신 AA R/S 를 나눠 2행으로 넣습니다. 빠지면 화면에 경고가 나옵니다."]),
    G("schedule", "Extract", "Scheduled Extract", "read",
      "종료일 다음 날 새벽처럼 자리에 없을 때 추출을 돌릴 때.", [
          "Workspace 를 고르고 묶는 단위(권역, site, 전체)를 정합니다.",
          "예약할 줄에 체크하고 시각을 확인합니다. 기본값은 그 나라 종료일 다음 날 01:00 을 한국 시간으로 바꾼 것입니다.",
          "'예약 등록' 을 누릅니다. 취소는 '등록된 예약' 탭에서 합니다."],
      ["PC 가 켜져 있고 Windows 에 로그인돼 있어야 합니다. 놓친 시각은 PC 가 켜지면 바로 실행합니다."]),
    G("extract", "Extract", "Extract", "read",
      "한 번만 뽑아 볼 때, 또는 작년, 월별, breakdown 처럼 옵션을 바꿔 뽑을 때.", [
          "모드를 고릅니다. 보통은 '기본 (범용)' 입니다.",
          "PROJECT_ID 를 넣고 '이름 조회' 로 맞는 프로젝트인지 확인합니다.",
          "패널, 표 이름 키워드를 넣어 필요한 것만 고릅니다. 비우면 전부 뽑습니다.",
          "sites_input 표에서 site 와 기간을 확인합니다.",
          "연도, 기간 쪼개기, breakdown 단계를 켜고 실행합니다."],
      ["bd3 이상은 매우 느려질 수 있습니다. 먼저 site 하나로 시험하세요.",
       "stack_data_extract 는 Reshape 에 쓰는 파일, table_data_extract 는 눈으로 확인하는 파일입니다."]),
    G("reshape", "Extract", "Reshape", "local",
      "추출 결과를 site 를 합친 표 하나로 만들 때. revenue 는 USD 로 바꿉니다.", [
          "추출할 때와 같은 모드를 고릅니다.",
          "INPUT_DATE_DIR 은 보통 latest 그대로 둡니다 (가장 최근 추출 폴더).",
          "환율 기준 날짜를 고릅니다. 기본은 cutoff 날짜로 통일입니다.",
          "실행한 뒤 로그 끝의 경고를 확인합니다."],
      ["'총계 + 쪼갠 행' 으로 만든 표를 그대로 합치면 두 번 더해집니다. 합계만 쓸 때는 '총계만' 을 고르세요.",
       "환율을 못 찾은 site 는 바뀌지 않은 값으로 나오고 로그에 경고가 뜹니다."]),
    G("currency", "Extract", "Currency CSV (xe.com)", "local",
      "환율표만 따로 필요할 때. 보통은 Reshape 가 알아서 받으므로 쓸 일이 없습니다.", [
          "추출 폴더를 고르고 실행하면 그 폴더에 currency.csv 가 생깁니다."]),
    # ── Segments ──
    G("seg_lookup_cli", "Segments", "Segment Lookup", "read",
      "세그 이름, owner, 정의를 화면에서 바로 보거나, 파일로 받아 고치고 보관할 때.", [
          "맨 위에서 종류를 고릅니다. 잠깐 볼 때는 '바로 보기', 날짜나 owner, 프로젝트로 찾을 때는 나머지를 씁니다.",
          "바로 보기: 세그 id 나 이름 키워드를 넣으면 결과와 정의(DSL)가 나옵니다. 남기려면 아래 '이 폴더에 저장' 을 누릅니다.",
          "owner 로 찾기: 팀원을 고르거나 loginId, 이메일, 이름 일부를 넣으면 그 사람 세그만 나옵니다. owner 만 고르면 몇 분 걸리니 AA R/S 를 같이 넣으면 빠릅니다.",
          "정의(DSL)가 길면 괄호 줄을 눌러 접거나, 컨테이너 이름을 골라 '이것만 펼치기' 로 그 조건만 봅니다.",
          "작업 폴더는 용도별로 나눌 수 있습니다. '새 폴더' 로 만들고 '폴더 열기' 로 탐색기에서 봅니다.",
          "고치기: 결과 표에서 세그를 1개나 여러 개 고르고 '고른 세그 고치기' 를 누릅니다. 정의를 SQL 처럼 글로 고치고(띄어쓰기, 줄바꿈은 상관없음, Tab 은 자동완성), 전 / 후를 보고 미리보기, 반영 순서로 합니다.",
          "DSL 파일에서 고치기: 아래 파일 표에서 DSL 을 고르고 세그를 6개까지 고른 뒤 '수정하기' 를 누르면 그 자리에서 나란히 고칩니다.",
          "되돌리기: 종류에서 '고치기 / 되돌리기' > '되돌리기' 를 고르고 반영 기록을 고릅니다. 그 사이 다른 수정이 있던 세그는 덮어쓰지 않습니다.",
          "저장한 CSV 의 structure 열을 고쳐 Segment Maker 기본 모드에 넣으면 세그가 고쳐집니다.",
          "'팀원에게 공유하기' 를 누르면 id 가 Segment Share 로 넘어갑니다."]),
    G("seg_create", "Segments", "Segment Maker | 기본", "write",
      "직접 쓴 입력 CSV 나 DSL 로 세그를 만들거나 고칠 때 (Segment Lookup 으로 받은 정의를 고친 것도 됨).", [
        "맨 위 모드에서 '기본 (범용)' 을 고릅니다.", "입력 CSV 를 고르고 내용을 확인합니다.",
        "새로 만들면 기본 그대로, 있는 세그를 고치면 update 를 켭니다.",
        "미리보기에서 만들 세그와 고칠 세그 수를 확인합니다.", "확인 체크 후 'AA 에 반영' 을 누르고, 끝나면 바로 팀원에게 공유할 수 있습니다."],
      ["update 는 owner 를 바꾸지 않습니다.",
       "eVar 로 바꾸기와 update 를 같이 켤 때는 CSV 의 id 가 eVar 세그의 id 인지 꼭 확인하세요. 원본 id 면 원본이 덮어써집니다."]),
    G("seg_create_contents", "Segments", "Segment Maker | Contents", "write",
      "콘텐츠 클릭 분석 세그(CC_NN 와 그 (Visit), (Delayed Purchase))를 명세 CSV 로 만들 때.", [
          "맨 위 모드에서 'Contents' 를 고릅니다. 단계 3개를 순서대로 진행합니다.",
          "참조 세그 캐시 단계: (Visit) 는 Campaign Main Page_Evar 세그를, (Delayed Purchase) 는 거기에 Add to Cart Visit 세그를 "
          "정의째 펼쳐 넣습니다. 그 정의를 캐시 파일로 받아 둡니다. Add to Cart 는 캠페인과 무관해 보통 이미 있고, Campaign Main Page 는 캠페인마다 받습니다.",
          "Input CSV 단계: 종류(기본, US, CC 하위 breakdown, Ref Batch)를 고르고 명세 CSV 를 입력 CSV 로 바꿉니다. 캐시에서 참조 세그를 이름으로 찾습니다.",
          "Create / Update 단계: CACHE_NAME 에 캐시 단계의 캐시 이름을 넣고, 2단계 CSV 로 미리보기 후 반영합니다."],
      ["참조 세그를 AA 에서 고쳤으면 캐시 단계에서 refresh 를 켜야 합니다. 안 켜면 예전 정의로 세그가 만들어집니다.",
       "캐시가 없거나 이름이 비어 있으면 참조 조건이 빠진 입력 CSV 가 나옵니다. Input CSV 단계의 경고(_WARN.csv)를 확인하세요."]),
    G("seg_delete", "Segments", "Delete", "write", "잘못 만든 세그를 지울 때.", [
        "세그를 만들 때 나온 result CSV 를 고릅니다.", "SAFE_NAME_PREFIX 를 넣습니다. 이름이 이 글자로 시작하는 세그만 지웁니다.",
        "미리보기 목록을 한 줄씩 확인한 뒤 반영합니다."], ["지운 세그는 되돌릴 수 없습니다."]),
    # ── Utils ──
    G("users", "Utils", "AA Users", "read", "팀원이나 다른 사람의 loginId 를 찾을 때.", [
        "이름이나 이메일로 찾습니다.", "목록이 오래됐으면 '목록 새로 받기' 를 누릅니다."]),
    G("find_user", "Utils", "Find User ID", "read", "AA Users 목록에 없는 사람을 AA 에서 바로 찾을 때.", [
        "이름, 이메일, login 중 하나만 넣고 실행합니다."]),
    G("column_filler", "Utils", "Column Filler", "local",
      "예전 추출기의 매핑 CSV 에서 빈 열 이름을 채울 때. 지금 Extract 와 Reshape 만 쓰면 필요 없습니다.", [
          "OLD_CSV 에 열 이름이 채워진 이전 매핑, NEW_CSV 에 비어 있는 매핑을 넣고 실행합니다."]),
    # ── Sharing ──
    G("seg_share", "Sharing", "Segment Share", "write", "세그를 팀원에게 공유할 때.", [
        "세그 id 를 붙여 넣고 받을 팀원을 고릅니다.", "미리보기에서 새로 공유될 사람을 확인한 뒤 반영합니다."],
      ["이미 공유된 팀원은 건너뜁니다.", "팀원 목록은 `webapp/local_settings.yaml` 의 team 에서 고칩니다."]),
    G("project_share", "Sharing", "Project Share / Owner", "write", "AA 프로젝트를 공유하거나 owner 를 넘길 때.", [
        "하는 일(공유, owner 이관, 둘 다)을 고르고 프로젝트 주소나 id 를 붙여 넣습니다.",
        "'지금 상태 읽기' 로 현재 owner 와 공유 상태를 확인합니다.", "미리보기 후 반영합니다."],
      ["owner 이관은 내 프로젝트만 됩니다.", "바꾸기 전 상태는 '되돌리기 기록' 탭에 남습니다."]),
    # ── Date Ranges, Panels ──
    G("dr_list", "Date Ranges", "Date Ranges", "write", "AA 의 기간 컴포넌트를 찾거나 site 별로 한 번에 만들 때.", [
        "'목록 보기' 로 이름 키워드를 넣어 지금 있는 것을 확인합니다 (읽기만).",
        "여러 개는 '만들기 + 고치기' 를 씁니다. 있으면 고치고 없으면 만듭니다.",
        "하나만 바꿀 때는 '하나만 고치기' 를 씁니다."]),
    G("panel_contents", "Panels", "Panels", "write", "패널을 다른 프로젝트로 복사하거나, 패널 기간을 바꾸거나, 표를 접을 때.", [
        "위에서 종류를 고릅니다.",
        "복제: 원본과 대상 프로젝트 id 를 넣고 '이름 조회' 로 확인합니다. 바꿀 세그 이름의 예전 글자와 새 글자를 넣습니다.",
        "미리보기에서 세그가 어떻게 짝지어졌는지, 못 찾은 세그가 있는지 확인합니다.",
        "기간 바꾸기, 표 접기는 패널 이름 패턴에 맞는 패널만 바꿉니다."],
      ["대상 프로젝트는 AA 에서 미리 만들어 둡니다.", "원본과 대상 id 를 바꿔 넣지 않았는지 꼭 확인하세요."]),
]

# ════ 내부 사용 ════
ALL = "전체"
KIND = {"write": ("AA 반영", "err"), "read": ("AA 조회", "info"), "local": ("로컬", "ok")}


def _hit(g: G, q: str) -> bool:
    text = " ".join([g.title, g.menu, g.when, *g.steps, *g.notes]).lower()
    return all(w in text for w in q.lower().split())


def _card(g: G, opened: bool):
    with st.expander(f"**{g.title}**  :gray[{g.when}]", expanded=opened):
        chips(KIND[g.kind])
        st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(g.steps, 1)))
        if g.notes:
            st.markdown("**주의**\n\n" + "\n".join(f"- {n}" for n in g.notes))
        if st.button(f"{g.title} 화면 열기", key=f"gd_{g.id}", icon=":material/arrow_forward:"):
            nav.go(g.id)


def render():
    page_header("Guide", "사용 설명", "화면마다 언제 쓰는지, 어떤 순서로 쓰는지 모았습니다.")
    t1, t2 = st.tabs(["화면별 설명", "처음 쓸 때"])
    with t1:
        menus = [ALL, *dict.fromkeys(g.menu for g in GUIDE)]
        a, b = st.columns([3, 2], vertical_alignment="bottom")
        menu = a.segmented_control("메뉴", menus, default=ALL, key="gd_menu") or ALL
        q = b.text_input("찾기", key="gd_q", placeholder="예: 환율, 공유, breakdown").strip()
        shown = [g for g in GUIDE if menu in (ALL, g.menu) and _hit(g, q)]
        if not shown:
            st.info("맞는 설명이 없습니다. 메뉴를 '전체' 로 바꾸거나 다른 말로 찾아보세요.")
        last = None
        for g in shown:
            if g.menu != last:
                st.markdown(f"##### {g.menu}")
                last = g.menu
            _card(g, opened=len(shown) <= 2)
    with t2:
        st.markdown("##### 모든 화면에 공통")
        st.markdown("\n".join(f"- {c}" for c in COMMON))
        st.markdown("##### 하고 싶은 일로 고르기")
        for i, (want, pid, name) in enumerate(PICK):
            a, b = st.columns([4, 2], vertical_alignment="center")
            a.markdown(want)
            if b.button(name, key=f"gp_{i}", width="stretch"):
                nav.go(pid)
