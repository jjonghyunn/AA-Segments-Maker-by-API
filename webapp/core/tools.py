# tools.py
# 2026-12-15  Jonghyun Park w/ Claude
"""도구 등록표. 화면 1개 = 도구 1개.

각 도구는 '작업 폴더(ROOT)/folder' 안에서 pattern 에 맞는 최신 파일을 실행한다 (버전 파일은 _v* 로 자동 선택).

kind
  write : AA 를 바꾼다. 미리보기(dry-run) 먼저 → 같은 입력으로 미리보기가 성공해야 Apply 가 열린다
  read  : AA 를 읽기만 한다 (조회, 추출). 대기열을 기다리지 않고 바로 실행
  local : AA 를 부르지 않는다 (CSV 변환, 정제)
apply_flag   : 실제 반영 인자 (--apply / --yes). write 만
stdin_yes    : --apply 때 스크립트가 키보드 확인(input)을 한 번 더 묻는다 → 화면 확인 체크로 대신 'yes' 입력
fields       : 화면 위쪽에 바로 보여 줄 설정 상수 (나머지는 '기타 설정' 에 접어 둠)
inputs       : 화면에서 편집할 입력 파일 상수 (값이 파일 이름인 상수)
project_consts : project id 가 들어가는 상수 (차단 목록 검사)
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Tool:
    id: str
    menu: str
    title: str
    folder: str
    pattern: str
    kind: str = "read"
    apply_flag: str | None = None
    stdin_yes: bool = False
    fields: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    project_consts: list[str] = field(default_factory=list)
    icon: str = ":material/play_arrow:"
    note: str = ""
    hidden_args: list[str] = field(default_factory=list)   # 화면에서 숨길 인자 (전용 화면이 따로 다룸)


TOOLS: list[Tool] = [
    # ── Segments ──
    Tool("seg_input", "Segments", "Input CSV Maker", "segment_maker", "input_csv_maker.py", "local",
         fields=["SEG_MAKE_REF_CSV", "COMMON_SEGMENT_REF", "NAME_CAMPAIGN_BEFORE", "NAME_CAMPAIGN_AFTER",
                 "SCOPE_MODE", "CACHE_NAME", "DEFAULT_RSID"], icon=":material/table_rows:",
         note="seg_make_ref CSV 를 aa_create_segment 입력 CSV 로 바꿉니다. AA 는 부르지 않습니다."),
    Tool("seg_input_us", "Segments", "Input CSV Maker (US)", "segment_maker", "input_csv_maker_us.py", "local",
         icon=":material/table_rows:"),
    Tool("seg_input_scn", "Segments", "Input CSV Maker (Scenario)", "segment_maker", "input_csv_maker_scenario.py",
         "local", fields=["SEG_MAKE_REF_CSV"], icon=":material/table_rows:"),
    Tool("seg_input_batch", "Segments", "Input CSV Maker (Ref Batch)", "segment_maker",
         "input_csv_maker_from_ref_batch.py", "local",
         fields=["INPUT_CSV", "OUTPUT_MODE", "SEG_REF_SOURCE_CSV", "SCOPE_MODE"], inputs=["INPUT_CSV"],
         icon=":material/table_rows:"),
    Tool("seg_create", "Segments", "Create / Update", "segment_maker", "aa_create_segment_v*.py", "write",
         apply_flag="--apply", fields=["OWNER_ID", "DEFAULT_RSID", "CACHE_NAME", "CONVERT_TO_EVAR", "EVAR_TARGET_RSID"],
         inputs=["INPUT_CSV"], icon=":material/add_circle:",
         note="input CSV 로 세그를 만들거나 고칩니다. --update 는 기존 세그 정의를 바꿉니다 (owner 는 그대로)."),
    Tool("seg_delete", "Segments", "Delete", "segment_maker", "aa_delete_segment.py", "write", apply_flag="--yes",
         fields=["SAFE_NAME_PREFIX"], icon=":material/delete:",
         note="result CSV 에 있는 세그 중 이름 prefix 가 맞는 것만 지웁니다. 지운 세그는 되돌릴 수 없습니다."),
    Tool("seg_lookup_cli", "Segments", "Lookup (CSV, DSL)", "segment_maker", "aa_segment_lookup.py", "read",
         fields=["SEARCH_RESULT_LIMIT", "LOOKUP_DIR"], icon=":material/manage_search:",
         note="결과를 CSV, DSL 파일로 저장합니다. 화면에서 바로 보려면 Segment Quick Lookup 을 쓰세요."),
    Tool("seg_lookup_owner", "Segments", "Lookup by Owner", "segment_maker", "aa_segment_lookup_by_owner.py", "read",
         fields=["LOOKUP_DIR"], icon=":material/person_search:"),
    Tool("seg_lookup_pjt", "Segments", "Lookup from Project", "segment_maker", "aa_segment_lookup_from_pjt.py", "read",
         icon=":material/folder_special:"),
    Tool("seg_prewarm", "Segments", "Segment-ref Cache", "segment_maker", "prewarm_seg_ref_cache.py", "read",
         icon=":material/cached:"),
    # ── Date Ranges ──
    Tool("dr_list", "Date Ranges", "List", "dateranges", "aa_dateranges_list.py", "read", fields=["NAME_INCLUDES"],
         icon=":material/list:"),
    Tool("dr_create", "Date Ranges", "Create (batch)", "dateranges", "aa_dateranges_create.py", "write",
         apply_flag="--apply", inputs=["SITES_INPUT_CSV"], icon=":material/event:"),
    Tool("dr_update", "Date Ranges", "Update (batch)", "dateranges", "aa_dateranges_update.py", "write",
         apply_flag="--apply", inputs=["SITES_INPUT_CSV"], icon=":material/edit_calendar:"),
    Tool("dr_upsert", "Date Ranges", "Upsert (batch)", "dateranges", "aa_dateranges_upsert.py", "write",
         apply_flag="--apply", stdin_yes=True,
         fields=["THIS_YEAR_YY", "LAST_YEAR_YY", "CAMPAIGN_TAG", "POST_TRANSFER_TO_OWNER_ID"],
         inputs=["SITES_INPUT_CSV"], icon=":material/event_repeat:"),
    Tool("dr_single", "Date Ranges", "Single Date Range", "dateranges", "aa_daterange.py", "write",
         apply_flag="--apply", fields=["DATERANGE_ID", "NEW_NAME", "NEW_DEFINITION", "NEW_OWNER_ID", "NEW_TAGS"],
         icon=":material/today:"),
    # ── Panels ──
    Tool("panel_contents", "Panels", "Copy + Swap (CC)", "panel_maker", "panel_contents.py", "write",
         apply_flag="--apply", stdin_yes=True,
         fields=["SOURCE_PROJECT_ID", "TARGET_PROJECT_ID", "SOURCE_PANEL_INDICES", "OLD_KEYWORDS", "NEW_KEYWORDS",
                 "SWAP_REQUIRED_KEYWORDS", "PREFERRED_OWNER_ID", "MANUAL_OVERRIDES"],
         project_consts=["TARGET_PROJECT_ID"], icon=":material/content_copy:"),
    Tool("panel_recomm", "Panels", "Copy + Swap (Recomm)", "panel_maker", "panel_contents_recomm_v*.py", "write",
         apply_flag="--apply", stdin_yes=True,
         fields=["SOURCE_PROJECT_ID", "TARGET_PROJECT_ID", "SOURCE_PANEL_INDICES", "OLD_KEYWORDS", "NEW_KEYWORDS",
                 "SWAP_REQUIRED_KEYWORDS", "PREFERRED_OWNER_ID", "MANUAL_OVERRIDES"],
         project_consts=["TARGET_PROJECT_ID"], icon=":material/content_copy:"),
    Tool("panel_collapse", "Panels", "Collapse Tables", "panel_collapse", "collapse_panel_tables.py", "write",
         apply_flag="--apply", fields=["PROJECT_ID", "PANEL_NAME_PATTERN"], project_consts=["PROJECT_ID"],
         icon=":material/unfold_less:"),
    Tool("panel_date", "Panels", "Panel Dates", "panel_date_update", "update_panel_date.py", "write",
         apply_flag="--apply", fields=["PROJECT_IDS", "PANEL_NAME_PATTERN", "NEW_START_DATE", "NEW_END_DATE",
                                       "OLD_START_DATE", "OLD_END_DATE"],
         project_consts=["PROJECT_IDS"], icon=":material/date_range:"),
    # ── Extract (Workspace 화면이 주로 씀, 여기는 폴더 그대로 실행) ──
    Tool("extract", "Extract", "Extract Data", "data_extract", "extract_data_v*.py", "read",
         fields=["PROJECT_ID", "SITES_INPUT_CSV", "OUTPUT_DIR", "OUTPUT_DATE_SUBDIR", "REQUIRED_PANEL_KEYWORDS",
                 "REQUIRED_TABLE_KEYWORDS", "PERIOD_SPLIT", "YEAR_OFFSETS", "PRIOR_OFFSETS"],
         inputs=["SITES_INPUT_CSV"], icon=":material/download:",
         note="data_extract 폴더 그대로 실행합니다. 프로젝트, 차수별로 나눠 쓰려면 Workspaces 화면을 쓰세요."),
    Tool("reshape", "Extract", "Reshape (standard)", "data_extract", "RESHAPE_standard_v*.py", "local",
         fields=["OUTPUT_ROOT", "INPUT_DATE_DIR", "SITES_FILTER", "APPLY_CURRENCY", "CURRENCY_CSV",
                 "BREAKDOWN_ROWS_MODE", "EXCLUDE_OUTPUT_COLUMNS"], icon=":material/transform:"),
    Tool("currency", "Extract", "Currency CSV (xe.com)", "data_extract", "currency_csv_from_xecom.py", "local",
         icon=":material/currency_exchange:"),
    Tool("extract_contents", "Extract", "Extract (contents)", "data_extract/_contents_tier1_2_uni",
         "extract_data_v*_contents.py", "read", fields=["PROJECT_ID"], icon=":material/download:"),
    Tool("reshape_contents", "Extract", "Reshape (contents)", "data_extract/_contents_tier1_2_uni",
         "RESHAPE_contents_tier1_2_v*.py", "local", icon=":material/transform:"),
    # ── Utils ──
    Tool("find_user", "Utils", "Find User ID", "utils", "find_user_id.py", "read", icon=":material/badge:"),
    Tool("column_filler", "Utils", "Column Filler", "column_filler", "fill_column_by_similarity.py", "local",
         fields=["OLD_CSV", "NEW_CSV"], icon=":material/auto_fix_high:"),
]

# 전용 화면이 있는 도구 (등록표는 실행 정보로만 씀)
SPECIAL = {
    "seg_share": Tool("seg_share", "Sharing", "Segment Share", "segment_share", "add_segment_shares.py", "write",
                      apply_flag="--apply", stdin_yes=True),
    "project_share": Tool("project_share", "Sharing", "Project Share / Owner", "project_share_owner",
                          "project_share_owner.py", "write", apply_flag="--apply", stdin_yes=True,
                          project_consts=["TARGET_PROJECT_IDS_RAW"]),
}

BY_ID = {t.id: t for t in TOOLS} | SPECIAL
MENUS = ["Segments", "Date Ranges", "Panels", "Extract", "Utils"]
