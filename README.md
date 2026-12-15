# AA-Segments-Maker-by-API  
<sub>2026-12-15  Jonghyun Park w/ Claude</sub>  

Adobe Analytics 세그먼트 및 Workspace 데이터 자동화 도구 모음.

---

## 폴더 구조

```
AA-Segments-Maker-by-API/
├── segment_maker/          # 세그먼트 생성·조회·삭제
│   ├── aa_create_segment_v*.py     (CSV 입력, 생성+업데이트, AA validator patch. **현재 권장**)
│   ├── aa_segment_lookup.py        (ID/이름 검색 → CSV + .dsl 역변환)
│   ├── aa_segment_lookup_by_owner.py (위 사본 + --owner 검색: loginId/이메일/이름)
│   ├── aa_segment_lookup_from_pjt.py (project 안 panel 의 segment 들 일괄 lookup)
│   ├── aa_delete_segment.py        (안전 삭제, 3중 안전장치)
│   ├── prewarm_seg_ref_cache.py    (참조 세그 캐시 사전 채움 — 캐시별 id 그룹 / --all / --refresh)
│   ├── input_csv_maker.py          (raw seg_make_ref → input CSV 자동 변환)
│   └── input_csv_maker_us.py / _from_ref_batch.py  (us / from_ref 일괄 variant)
├── utils/                  # 유틸리티
│   └── find_user_id.py             (AA 사용자 numeric loginId 검색)
├── data_extract/           # Workspace 리포트 데이터 추출 (extract_data_v*.py 권장 + _contents_tier1_2_uni 등 캠페인 variant)
│   ├── extract_data_v*.py          (사이트별 RSID + dateRange override + N단계 breakdown + device 컬럼 + site 병렬)
│   ├── RESHAPE_standard_v*.py      (추출본 union 정제 — **(v1.11) 환율 기준 날짜 선택 `CURRENCY_DATE_MODE`** + (v1.10) 날짜 폴더 선택 `INPUT_DATE_DIR` + (v1.9) `period_type`(prior) passthrough + 환율 미조회 경고 + breakdown 행 모드 + device/bd passthrough + metric/Panel name 컬럼·컬럼 제외 옵션 + product category 분류)
│   ├── site_registry.py            (site_code ↔ rsid 매핑)
│   ├── currency_csv_from_xecom.py  (sites_input max end_date 기준 xe.com 환율 → currency.csv. RESHAPE 가 revenue 있을 때 자동 호출)
│   ├── aa_segment_lookup.py        (extract_data 가 import 하는 필수 의존 — 원본은 segment_maker/, 갱신 시 동기화)
│   ├── sites_input.csv             (추출 대상 site/기간 입력 템플릿)
│   ├── *_example.csv / *_example.yaml  (입력 형식 예시 — 실제 입력 파일은 repo 미포함, README 참조)
│   ├── output/                     (추출·정제 출력 폴더 — 형식 예시 `stack`(`_prior`)/`table_data_extract_example.csv` + `_union_standard(_wide)_example.csv`)
│   └── _contents_tier1_2_uni/ …    (콘텐츠 CC_xx Tier1+Tier2 통합 추출·정제)
├── dateranges/             # Date Range 도구 (aa_daterange 단건 + list/update/create/upsert 일괄)
├── panel_collapse/         # panel 안 subPanel 일괄 collapse=True
├── panel_date_update/      # panel 시작/종료일 일괄 치환
├── panel_maker/            # source project panel 복제 + segment swap (기본 전체 panel, recomm variant 포함)
├── segment_share/          # 본인 owner segment 키워드 매칭 → 일괄 share 추가
├── project_share_owner/    # 프로젝트(Workspace) 일괄 share / owner 이관 (MODE 상수로 전환)
├── column_filler/          # tb_column_name_mapping 빈 컬럼 유사도 자동 채움
├── webapp/                 # 위 도구들을 브라우저 화면에서 실행 (Streamlit, run_web.py / run_web.bat)
└── (루트 유지)             cleanup_recent_json.py, requirements.txt, LICENSE, run_web.py, run_web.bat, .streamlit/
```

> 구버전은 정리 완료 (2026-06-17). 활성 경로엔 항상 최신 1개만.

---

## 빠른 시작 (end-to-end 예시)

세그먼트 생성 → 조회 → 데이터 추출까지의 기본 흐름. 각 단계 입력/출력 형식은 각 폴더의 `*_example.*` 파일 참고.

```bash
# 1) raw 명세(seg_make_ref CSV) → v2.4 입력 CSV/DSL 자동 변환
cd segment_maker
python input_csv_maker.py                  # → segments_input_<ts>.csv  (형식: segments_input_example.csv)

# 2) 참조 세그 캐시 준비 (선택 — v2.4 dry-run 이 자동으로 채우기도 함)
python prewarm_seg_ref_cache.py --all      # → segment_ref_cache_<name>.json

# 3) dry-run 으로 파싱 검증 → 문제 없으면 실제 생성
python aa_create_segment_v2.4.py --input segments_input_<ts>.csv                     # dry-run
python aa_create_segment_v2.4.py --input segments_input_<ts>.csv --update-or-create --apply
#   → segment_result_<ts>.csv  (형식: segments_result_example.csv)

# 4) 만든 세그먼트 이름으로 재조회 (id/structure 확인)
python aa_segment_lookup.py --search "[CAMPAIGN NAME]"     # → lookup/segment_lookup_<ts>.csv

# 5) Workspace 프로젝트 패널 데이터 추출
cd ../data_extract
python extract_data_v5.1.py                # sites_input.csv 의 site 별로 추출
#   → stack_data_extract_<site>_<ts>.csv  (형식: output/stack_data_extract_example.csv)
#   → table_data_extract_<site>_<ts>.csv  (형식: output/table_data_extract_example.csv)
python RESHAPE_standard_v1.11.py            # union 정제
```

> 입력 CSV·structure DSL·결과 CSV 의 구체 형식은 `segment_maker/segments_input_example.csv` · `.dsl` · `segments_result_example.csv`, `data_extract/table_data_extract_example.csv` · `stack_data_extract_example.csv`, `panel_maker/panel_contents_mapping_example.csv` 참고. (모두 placeholder 값)

## 핵심 도구 요약

### segment_maker/ — 세그먼트 생성·관리

| 도구 | 설명 |
|---|---|
| **`aa_create_segment_v*.py` (CSV) — 권장** | CSV 입력 (structure 칼럼) → 생성(POST) / 업데이트(PUT). dry-run CSV 자동, AA validator patch (event-exists / segment-ref auto-fetch + cache / NOT container) |
| `input_csv_maker(_*).py` | raw `seg_make_ref_*.csv` → input CSV + `.dsl` + `_WARN.csv` 자동 변환. variant: us / from_ref_batch 룰 차이 |
| `aa_segment_lookup.py` | ID 또는 이름 키워드로 검색 → CSV (owner 이름/이메일 + structure 포함) + `.dsl` 역변환. 결과는 `lookup/` 하위. `--search` 는 모든 키워드(첫 키워드 포함)를 이름 **연속 substring** 으로 AND (v1.2), owner 보강은 AA `GET /users` (v1.1). `SEARCH_RESULT_LIMIT` 상수로 상한 조정. 날짜 필터는 생성일·수정일·정의변경일·사용일 4종 (`--created-after/before`, `--modified-*`, `--definition-modified-*`, `--accessed-*`, both inclusive) |
| `aa_segment_lookup_by_owner.py` | 위 lookup 의 사본 + **`--owner` 검색** — numeric loginId / 이메일 / 이름 부분일치(여러 개면 OR)로 그 사람 소유 세그만. `--search` 와 같이 주면 AND, 단독 사용도 가능. AA 가 ownerId 서버 필터를 미지원해 **클라이언트측 필터** — owner 단독 스캔은 전체 페이징(병렬 fetch)이라 `--rsid` 병행 권장. 결과는 `lookup/segment_lookup_owner_<ts>.*` |
| `aa_segment_lookup_from_pjt.py` | project 의 panel 들이 참조하는 segment 목록 일괄 lookup (출력 포맷 동일, `lookup/` 하위) |
| `aa_delete_segment.py` | result CSV 기반 안전 삭제 (3중 안전장치: CSV 강제 / 이름 prefix / `--yes`) |
| `prewarm_seg_ref_cache.py` | 참조 세그 캐시(`segment_ref_cache_<name>.json`) 사전 채움 — `SEGMENT_IDS_BY_CACHE` 캐시별 id 그룹, `--cache <key>` / `--all` / `--refresh` |

### utils/ — 유틸리티

| 도구 | 설명 |
|---|---|
| `find_user_id.py` | AA 사용자 numeric loginId 검색 |

### data_extract/ — Workspace 리포트 데이터 추출

Workspace 리포트 데이터를 API로 추출 → CSV 출력. dimension 칼럼 포함.

- **추출** (`extract_data_v*.py`, 권장) — `sites_input.csv` 의 row 별로 RSID + dateRange override → 같은 panel 구조를 여러 site 에 적용. `site_registry.py` 로 site_code ↔ RSID 매핑 분리. N단계 dimension breakdown (행 item 을 하위 차원으로 재귀 분해, `bd{k}_*` 컬럼) + device 컬럼 + site 단위 병렬 (`SITE_WORKERS`) + 레벨별 limit cap + device 케이스별 반복 추출 (`DEVICE_CASES` / `app_O_X.csv`). site 별 별도 CSV
- **정제** (`RESHAPE_standard_v*.py`) — 추출본 union 정제. breakdown 행 모드(`include`/`exclude`/`only`) + device/bd passthrough + `_old` SITE CODE 정규화 + metric / Panel name 출력 컬럼·`EXCLUDE_OUTPUT_COLUMNS` 컬럼 제외 옵션 + product 키워드 행 `product_category.yaml` category 분류

> **입력 참조 파일은 repo 미포함** — `app_O_X.csv`(App 론치 O/X) · `currency.csv`(환율) · `product_category.yaml`(제품 분류 룰) 은 운영 데이터라 제외했다. 같은 폴더의 `*_example` 3종으로 형식을 확인하고 `_example` 을 뗀 이름으로 채워 쓸 것. 자세한 건 [`data_extract/README.md`](data_extract/README.md).

구버전 lineage·상세 변경이력: `data_extract/extract_data.md`

### Panel 운영 도구 (운영 사본 모음)

로컬 운영 작업본은 코드 상단에 실제 PROJECT_ID·키워드를 박아 쓰지만, **공개 repo 사본은 placeholder**. 캠페인 바꿀 때 상수만 교체. generic 변경은 repo 사본에도 동기화.

| 폴더 | 용도 |
|---|---|
| `panel_collapse/` | panel 안 모든 subPanel `collapsed=True` 강제 (panel 자체 헤더는 유지) |
| `panel_date_update/` | panel 시작/종료일 일괄 치환 — ISO interval / start*·end* 키 자동 탐지 |
| `panel_maker/` | source project 의 panel(들) 을 빈 target project 로 복제 + segment ID 자동 swap. panel_contents (CC 패턴) / panel_contents_recomm (recomm fallback) |
| `segment_share/` | 본인 owner segment 중 키워드 매칭된 것에 SHARE_USER_IDS 일괄 추가 (`POST /componentmetadata/shares`) |
| `project_share_owner/` | 프로젝트(Workspace) 일괄 share / owner 이관 — `MODE` 상수로 `share` / `owner` / `both` 전환 |

### webapp/ - 웹 화면

| 도구 | 설명 |
|---|---|
| `run_web.py` / `run_web.bat` (루트) | 웹 화면 실행 (http://localhost:8510, 이 PC 에서만). 처음엔 `webapp/local_settings.example.yaml` 을 `local_settings.yaml` 로 복사해 채운다 |
| `webapp/run_with.py` | 공통 실행기. 스크립트를 고치지 않고 설정 상수를 그 실행에만 바꿔 넣는다 (`--set NAME=값`) |

도구별 화면, 미리보기 후 반영, Workspace(추출 폴더) 관리, site / 권역별 추출 예약, 세그 / 프로젝트 공유. 자세한 내용은 [`webapp/README.md`](webapp/README.md).

#### 화면 미리보기

**Extract** - 프로젝트, 기간, 연도, breakdown 단계를 골라 site 별로 추출

![Extract](webapp/docs/screenshots/02_extract.png)

나머지 화면 (누르면 펼쳐짐)

※ 캡처는 예시 값으로 채운 화면입니다.

<details>
<summary><b>Home</b></summary>

![Home](webapp/docs/screenshots/01_home.png)

작업 흐름별 바로가기, 최근 작업, 도구 목록.

</details>
<details>
<summary><b>Reshape</b></summary>

![Reshape](webapp/docs/screenshots/03_reshape.png)

추출 결과를 site 를 합친 표로. breakdown 행 고르기, 뺄 열, 환율 기준 날짜 ('더 많은 옵션 보기' 를 켠 모습).

</details>
<details>
<summary><b>Workspaces</b></summary>

![Workspaces](webapp/docs/screenshots/04_workspaces.png)

프로젝트, 차수별 추출 폴더. 뽑을 site, 권역, 보류를 고르고 추출 뒤 정제까지 이어서 실행.

</details>
<details>
<summary><b>Scheduled Extract</b></summary>

![Scheduled Extract](webapp/docs/screenshots/05_scheduled_extract.png)

site, 권역별 추출 예약. 그 나라 종료일 다음 날 01:00 를 한국 시간으로 바꿔 권장.

</details>
<details>
<summary><b>Segment Quick Lookup</b></summary>

![Segment Quick Lookup](webapp/docs/screenshots/06_segment_quick_lookup.png)

세그 id 나 이름 키워드로 바로 조회.

</details>
<details>
<summary><b>Input CSV Maker</b></summary>

![Input CSV Maker](webapp/docs/screenshots/07_input_csv_maker.png)

세그 명세 CSV 를 생성용 입력 CSV 로. 종류(Global, US, Ref Batch)는 화면 위에서 고름.

</details>
<details>
<summary><b>Segment Share</b></summary>

![Segment Share](webapp/docs/screenshots/08_segment_share.png)

세그 id 를 붙여 넣어 아직 공유 안 된 팀원에게만 공유.

</details>
<details>
<summary><b>Project Share / Owner</b></summary>

![Project Share / Owner](webapp/docs/screenshots/09_project_share_owner.png)

프로젝트 공유, owner 이관, 되돌리기 기록.

</details>
<details>
<summary><b>Date Ranges</b></summary>

![Date Ranges](webapp/docs/screenshots/10_date_ranges.png)

Date Range 조회, 만들기, 고치기를 한 화면에서.

</details>
<details>
<summary><b>Panels</b></summary>

![Panels](webapp/docs/screenshots/11_panels.png)

패널 복제 + 세그 교체, 기간 바꾸기, 표 접기.

</details>

### 기타 도구

| 도구 | 설명 |
|---|---|
| `dateranges/` | Date Range 도구 모음 — `aa_daterange.py` 단건 CRUD + `aa_dateranges_list/update/create/upsert.py` 일괄 (입력 CSV: `dateranges_sites_input*.csv`) |
| `column_filler/` | `tb_column_name_mapping` CSV 의 빈 column 을 유사도로 자동 채움 (`fill_column_by_similarity.py`) |
| `cleanup_recent_json.py` (루트) | extract 재실행 전 최근 생성된 JSON 을 일괄 삭제 (키워드 제외 지원) |

---

## 인증

모든 스크립트 공통: `aanalytics2` 라이브러리 + OAuth Server-to-Server auth JSON.

```python
AUTH_JSON_PATH = r"C:\path\to\your\aanalytics_auth.json"
COMPANY_ID = "your_aa_company_id"
```

---

## Segment 조건 빠른 참조

| 어도비 UI 라벨 | API func | 보조 필드 |
|---|---|---|
| equals | `streq` | `"str": "값"` |
| contains | `contains` | `"str": "값"` |
| contains any of | `contains-any-of` | `"list": [...]` |
| contains all of | `contains-all-of` | `"list": [...]` |
| equals any of | `streq-in` | `"list": [...]` |
| starts with | `starts-with` | `"str": "값"` |
| ends with | `ends-with` | `"str": "값"` |
| matches (정규식) | `matches-regex` | `"regex": "패턴"` |
| exists | `exists` | (없음) |
| event<N> exists | `event-exists` | `"evt": event` (metric 컨테이너) |
| 숫자 비교 | `eq` / `gt` / `lt` / `ge` / `le` | `"num": 숫자` |
| NOT (컨테이너 부정) | `without` wrapper | `"pred": {...}` |
| does not equal | `not-streq` (DSL `not-equals`) | `"str": "값"` |
| does not equal any of | `not-streq-in` (DSL `not-equal-any-of`) | `"list": [...]` |
| does not contain | `not-contains` | `"str": "값"` |
| does not contain any of | `not-contains-any-of` | `"list": [...]` |
| does not start with | `not-starts-with` | `"str": "값"` |
| does not end with | `not-ends-with` | `"str": "값"` |
| does not exist | `not-exists` | (없음) |
| AND / OR | `and` / `or` | `"preds": [{...}]` |

Container 스코프: `"hits"` / `"visits"` / `"visitors"`

> **부정(negation) 2가지**: ① 컨테이너 전체 부정 = `without` wrapper, ② leaf 단일 조건 부정 = 위 native `not-*` func (`not-streq`→DSL `not-equals`, `not-streq-in`→`not-equal-any-of`, `not-contains`/`not-starts-with`/`not-exists` …). lookup 이 native func 을 DSL 로 표기하고 maker 가 그대로 되읽어 왕복(round-trip). (⚠ `event-exists`(metric) / numeric `eq` 의 부정은 아직 미매핑.)

---

## 의존성

```
pip install aanalytics2 requests pyyaml
```

- `pyyaml` 은 `data_extract/RESHAPE_standard_v*.py` 의 product 카테고리 분류(`product_category.yaml`)에만 필요.

---

## 릴리스 / 태그

도구가 여러 개라 **repo 단일 버전이 아니라 컴포넌트 스코프 태그**를 씁니다 → [Releases](../../releases)

| 항목 | 규칙 |
|---|---|
| 태그 형식 | `<도구>/vN.N` — 예: `extract_data/v4.4`, `RESHAPE_standard/v1.8` |
| 태그 지점 | 그 버전 파일을 **마지막으로 수정한 커밋** |
| 노트 원천 | 각 스크립트 **상단 헤더 changelog** |
| 묶음 | 두 도구가 **같은 커밋**에서 올라가면 그게 곧 호환 묶음 (태그 2개가 같은 SHA) |

### 호환 묶음이 왜 필요한가

`extract_data` 의 출력 CSV 컬럼을 `RESHAPE_standard` 가 그대로 읽습니다. `extract_data` 가
새 컬럼을 내보내는데 정제 쪽 `PASSTHROUGH_COLUMNS` 에 그 이름이 없으면 **에러 없이 조용히
유실**됩니다 — 실행은 되고 데이터만 빠지므로 발견이 늦습니다.

| RESHAPE | 요구 extract_data | 계기 |
|---|---|---|
| v1.6 | v3.9 이상 | (extract 변경 없음) |
| v1.7 | **v4.2 이상** | `period` 컬럼 (`MONTHLY` → v5.0 `PERIOD_SPLIT`) |
| v1.8 | **v4.4 이상** | `start_time` / `end_time` (시각 컷) |

반대로 `extract_data` 는 신규 기능을 **기본값에서 끄고** 내보내므로, 기능을 안 쓰면 이전
버전과 출력이 100% 동일합니다 (v4.1→v4.0, v4.2→v4.1, v4.4→v4.3). 즉 **기능을 실제로
쓸 때만** 짝을 맞추면 됩니다.

### 새 버전 릴리스하는 법

1. 코드 수정 + 파일 rename (`extract_data_vN.N.py`)
2. **헤더 changelog 에 새 버전 블록 추가** — 이게 릴리스 노트가 되므로 먼저 써야 합니다
3. 커밋 후 태그 push (묶음이면 같은 커밋에 태그 2개):
   ```bash
   git tag -a extract_data/v4.5     -m "extract_data v4.5"
   git tag -a RESHAPE_standard/v1.9 -m "RESHAPE_standard v1.9"
   git push origin extract_data/v4.5 RESHAPE_standard/v1.9
   ```
4. `.github/workflows/release.yml` 이 헤더에서 노트를 뽑고, **같은 커밋에 두 도구의 버전
   파일이 함께 올라갔으면 묶음 릴리스로 자동 인식**합니다

노트 미리보기는 Actions 탭의 **Release** 워크플로를 `workflow_dispatch` 로 실행하거나:

```bash
python .github/make_release_notes.py extract_data/v4.5
```

> 커밋 메시지 기반 자동 노트(`--generate-notes`)는 쓰지 않습니다 — 커밋 제목이 그대로
> 공개 릴리스 노트로 재발행되기 때문입니다. 노트 원천은 헤더 changelog 하나로 고정입니다.
