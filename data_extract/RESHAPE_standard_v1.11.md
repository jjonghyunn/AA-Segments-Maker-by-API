# RESHAPE_standard_v1.11.py  
<sub>2026-12-15  Jonghyun Park w/ Claude</sub>  

`extract_data_v*.py` 가 site 별로 떨군 추출 CSV(`stack_data_extract_*`, 구버전 `extract_data_*`) 들을 **하나로 합치고(union) 보기 좋게 정리**해주는 범용 정제 스크립트.
특정 디멘션(`campaign`, `evar26` 등)에 묶이지 않는다 — 디멘션 컬럼을 **자동 감지**하므로, 어떤 추출본이든 거의 설정 없이 그대로 돌릴 수 있다.

> 입력은 `stack_data_extract_*.csv` (디멘션 **항목별** 값이 들어있는 long 형식, 구버전 `extract_data_*` 호환) 이다.
> `table_data_extract_*.csv` (가로형, 기존 `column_mapping_*` 대체)가 아니다 — RESHAPE 가 쓰는 long 형식은 stack 쪽이다.

---

## 한눈에 — 무엇을 해주나

`output/` 폴더의 `stack_data_extract_{site}_{날짜}.csv` (구버전 `extract_data_*` 포함) 들을 모아:

1. **site 별 최신 파일 1개씩만** 골라서 세로로 union
2. 분석에 바로 쓰기 좋은 컬럼들로 재배치 + 아래 가공 추가
3. `output/_union_standard_{날짜시간}.csv` (long) + `_union_standard_wide_*.csv` (wide) 저장

### 입력 → 출력 (한 행 예시)

입력 `stack_data_extract_*.csv` 의 한 행:

| site_code | … | campaign | value_n | metric | segments | value1 |
|---|---|---|---|---|---|---|
| us | … | `tracking-code-example` | value1 | Entries | `Landing Page; Email` | 1234 |

출력 `_union_standard_*.csv` 의 한 행:

| TIER | SUBS | COUNTRY | SITE CODE | ITEM | VALUE | … | campaign | segments |
|---|---|---|---|---|---|---|---|---|
| | | United States | us | **Email** | 1234 | … | `tracking-code-example` | `Landing Page; Email` |

- **ITEM** = `segments` 의 `;` 로 나눈 **맨 오른쪽 값**(양끝 공백 제거) → `Landing Page; Email` 에서 `Email`
- **COUNTRY** = `site_registry` 로 site_code 를 국가명으로
- **SITE CODE** = `SITE_CODE_RENAME` 표기 치환 + **`_old` 접미사 일괄 제거** (v1.1, `uk_old`→`uk` 등 — `SITE_CODE_STRIP_OLD`)
- 디멘션 컬럼명(`campaign`)은 **추출한 디멘션 그대로** 따라온다 (evar26 이면 `evar26` 으로)

### metric_origin / 정제 metric · value_origin · wide union (v1.5)

- **metric_origin / metric** — 입력 `metric_origin`(원본 metric 명) 그대로 + `metric` 은 **정제본**. RESHAPE 가 `metric_origin` 에서 직접 정제(`_normalize_metric`)하므로 미정제 stack 이 섞여도 일관:
  - 끝 괄호 제거(이벤트/맥락): `Order (purchase event)` → `Order`, `Visits (for External Order)` → `Visits`
  - 단위 괄호 유지: `Time Spent per Visit (seconds)` → 그대로
  - 별칭: `AppBounce` → `Bounces` (`METRIC_ALIASES`, extract_data 와 동기화)
- **value_origin** — 환율 적용 시 원본값 컬럼 (이전 `VALUE (원본)` 에서 이름 통일).
- **wide union** — `_union_standard_wide_{날짜시간}.csv` 추가 출력. **정제 metric 값들을 열 헤더로 승격**(가로 나열, fx `VALUE` 채움). 행 식별(index) = metric/value 계열 제외 전부(디멘션값·segments·device·panel·variable 등 포함). long(`_union_standard`)과 함께 2종 출력.
  - **(v1.6) revenue 분리** — revenue 계열 metric(이름에 `revenue` 포함, value_origin 있을 때)은 wide 에서 **`<metric>_org`(원본) + `<metric>`(fx)** 두 열로 분리(`Revenue` → `Revenue_org` + `Revenue`). 비-revenue metric 은 단일 열 유지.

### variable 컬럼 (v1.6)

extract 의 `dimension`(예: `variables/evar26`)에서 `variables/` 앞부분을 떼고 **뒤 토큰**(`evar26`·`product`·`marketingchannel` 등)만 `variable` 컬럼으로 출력한다(**long·wide 둘 다**). 어떤 변수(evar/prop/marketingchannel)에서 나온 dim 값인지 식별용. `INCLUDE_VARIABLE_COLUMN`(기본 True)로 on/off, extract 에 `dimension` 컬럼이 없으면(구버전) 자동 skip.

### product category 분류 (v1.4)

panel/table/reportlet 이름에 **product 키워드**(`Multi Purchase` / `Multi Order` / `Best Selling Product`, 대소문자·언더바 무시)가 있으면, 그 행의 **제품코드(자동 감지된 디멘션 값)** 를 `product_category.yaml`(divisions → categories → include/exclude regex)로 분류해 `category` 컬럼을 추가한다.

- **multi 모드** (`Multi Purchase` / `Multi Order`): 디멘션 값이 콤마로 묶인 다제품 (예: `AAA-000,BBB-000`) →
  - `category` = 각 제품 카테고리를 **알파벳 오름차순**으로 콤마 조인 (ACC·Unknown 포함, 중복 유지)
  - `category_non_acc_unknown_excl` = 같은 리스트에서 **ACC·Unknown 제외**
- **single 모드** (`Best Selling Product`): 단일 제품 → `category` 만 (`category_non_acc_unknown_excl` 은 빈칸)
- 어느 카테고리에도 안 걸리는 제품코드 → **`Unknown`**.
- 분류 룰은 `product_category.yaml` 만 사용 (파일 순서대로 첫 매칭, division 은 매칭된 카테고리와 함께 결정).
- `ADD_CATEGORY_COLUMN = True` 로 on/off. **yaml 이 없을 때**: 키워드 매칭 행이 있으면 경고만 하고 분류 skip, 매칭 행이 없으면 조용히 pass (정제는 정상 진행).
- 키워드가 없는 행(예: Cross-Sell / Total Order)은 두 컬럼이 빈칸.

> 모드 판정은 **table+reportlet(구체 필드) 우선**, 거기서 신호 없으면 panel fallback. 한 패널에 두 키워드가 다 있어도(예: `Multi Purchase & Best Selling Products`) table/reportlet 으로 정확히 구분된다.

### 입력 파일명 개편 대응 (v1.3)

- extract_data_v3.7 부터 출력이 `stack_data_extract_*`(long unpivot) / `table_data_extract_*`(가로형) 2종으로 분리 — RESHAPE 입력은 **stack** 쪽.
- 구버전 `extract_data_*` 파일명도 계속 인식 (같은 site 면 ts 최신 파일 승리).

### extract_data_v3.5 출력 대응 (v1.1)

- **breakdown 행 모드** — v3.5 출력은 dim1 총계 행 + breakdown 행(`bd{k}_itemId` 채워짐)이 같이 있음. `BREAKDOWN_ROWS_MODE` 로 선택:
  - `"include"` (기본): 둘 다 union — Workspace 테이블 그대로. ⚠ 단순 합산 시 이중집계 주의 (`bd{k}_itemId` 빈칸 여부로 총계/breakdown 구분해서 합산)
  - `"exclude"`: dim1 총계만 (v1.0 semantics)
  - `"only"`: breakdown 행만
- **passthrough 컬럼** — 입력에 `device` / `period` / `bd{k}_dimension/itemId/value` 컬럼이 있으면 출력에 그대로 따라옴 (`PASSTHROUGH_COLUMNS` 상수 + `bd{k}_*` 정규식). v3.4 이하 출력(bd 컬럼 없음)은 모드 무관 전체 처리.
  - **(v1.7) `period`** — `extract_data_v4.4` 를 `MONTHLY=True` 로 뽑으면 월 라벨(`Jul 2026`)이 `period` 컬럼에 들어온다 (v5.0 부터는 `PERIOD_SPLIT="monthly"`/`"daily"` — daily 라벨은 `2026-05-14`). v1.6 은 이걸 안 넘겨서 월 라벨이 유실됐다(행은 `start_date`/`end_date` 로 분리 유지). long·wide 양쪽에 실린다.

### 출력 컬럼 추가 (v1.2)

- **metric** — 입력 `metric` 컬럼 passthrough (`value_n` 다음 위치). 어떤 metric 의 값인지 바로 확인.
- **Panel name** — 입력 `panel` 컬럼 passthrough (`reportlet` 왼쪽). 어느 panel 에서 온 값인지 검수용.
- **`EXCLUDE_OUTPUT_COLUMNS`** — 출력에서 빼고 싶은 컬럼명 나열 (대소문자 무시). 빈 리스트(기본)면 전부 유지. 예) `["Panel name", "value_n"]`

---

## ⚠ 새 추출 구성(한 파일에 여러 패널) 사용 시 주의 (2026-07-31)

`extract_data` 를 **site 당 1행 · 전 패널 한 파일** 구성으로 쓰면 아래를 확인할 것.
(`RESHAPE_standard` 자체는 수정 없이 그대로 동작한다.)

- **분류 구분은 `Panel name` 컬럼으로** — 입력 `panel` 이 출력에 그대로 실린다. 한 파일에 분류가
  섞여도 사후에 이 컬럼으로 나눌 수 있다.
- **dim 컬럼 자동 감지는 이미 대응** — `detect_dim_column()` 이 헤더의 `itemId` 다음 컬럼을 잡으므로
  여러 차원이 섞여 `dim_value` 로 나와도 그대로 읽는다.
- ⚠ **`DIM_EXCLUDE_VALUES` 기본값이 `Unspecified` 를 버린다.** 디멘션 미지정 라벨이라 보통은 맞지만,
  **분류가 섞인 패널에서는 `Unspecified` 가 "그 분류가 아님"을 뜻하는 신호일 수 있다**(예: store 값이
  안 찍힌 행 = 비-전용 트래픽). 그런 raw 를 돌릴 땐 이 목록에서 빼야 조용히 사라지지 않는다.
- ⚠ **`SITES_FILTER` 는 raw `site_code` 기준**이다(`SITE_CODE_STRIP_OLD` 적용 **전**). 출력
  `SITE CODE` 는 `_old` 가 떨어진 값이라 서로 다르다 — `us_old` 를 거르려면 `us_old` 라고 적을 것.
- **(site × year) 조합 제외 수단은 없다** — `SITES_FILTER` 는 site 단위 화이트리스트뿐이다.
  구/신 suite 가 같은 기간을 이중으로 담는 경우처럼 연도까지 봐야 하면, 캠페인 전용 RESHAPE 쪽에
  조합 제외 룰을 두거나 추출 단계에서 걸러야 한다.

## 거르기 / 가공 동작

- **디멘션 값 제외** — `DIM_EXCLUDE_VALUES` 에 (대소문자 무시) **정확히 일치**하는 디멘션값 행은 버린다.
  - 기본: `Unspecified`, `null` ← 미지정/빈값 라벨. 디멘션 종류에 따라 추가·제거.
- **환율 적용 (revenue 한정)** — `metric` 에 `revenue` 글자가 **포함되면**(부분일치, 대소문자 무시) `currency.csv` 환율을 곱한다.
  - `Revenue`, `Revenue (KRW)`, `Total Revenue` 등 전부 해당. `Entries`/`Visits` 같은 비-금액 metric 은 그대로.
  - revenue 행이 **있는데** `currency.csv` 가 **없으면** → 정제를 **멈추고** 파일을 넣어달라고 물어본다(조용히 미환산 진행 방지).
  - 환율이 적용된 경우 `VALUE` = 환산값 + `value_origin` 컬럼이 추가된다.
- **0 값 제외 (옵션)** — `DROP_ZERO_VALUE = True` 면 VALUE 가 0 인 행 제거.

---

## 사용자 설정 (파일 상단 상수만 만지면 됨)

| 상수 | 무슨 일 | 언제 바꾸나 |
|---|---|---|
| `INPUT_DATE_DIR` | 입력·출력 폴더 (v1.10). `"latest"`=output/ 아래 최신 YYMMDD 폴더(없으면 루트) / `"261106"`=그 폴더 / `""`=루트 | extract_data `OUTPUT_DATE_SUBDIR=True` 로 날짜 폴더에 뽑을 때, 지난 회차를 다시 정제할 때 |
| `SITES_FILTER` | 특정 site 만 처리 (빈 리스트=전체) | 일부 site 만 뽑을 때 |
| `OUTPUT_BASENAME` | 출력 파일명 앞부분 | 결과 이름 바꿀 때 |
| `SEG_SPLIT_CHAR` | ITEM 뽑을 구분자 (기본 `;`) | segments 구분자가 다를 때 |
| `DIM_COLUMN` | 디멘션 값 컬럼. `""` 면 자동 감지 | 자동 감지가 틀릴 때만 수동 지정 |
| `DIM_OUTPUT_HEADER` | 출력 디멘션 컬럼명. `""` 면 원래 이름 | 컬럼명 고정하고 싶을 때(예: `CID`) |
| `DIM_EXCLUDE_VALUES` | 이 값들과 일치하는 디멘션 행 제외 | 디멘션 따라 거를 라벨 추가/제거 |
| `SITE_CODE_RENAME` | 출력 SITE CODE 표기 치환 dict | 구코드→정식코드 정리할 때 |
| `SITE_CODE_STRIP_OLD` | `_old` 접미사 일괄 제거 (기본 True) | 구 suite 코드 그대로 두고 싶을 때만 False |
| `BREAKDOWN_ROWS_MODE` | v3.5 breakdown 행 처리 (`include`/`exclude`/`only`) | 총계만·breakdown만 필요할 때 |
| `CURRENCY_DATE_MODE` (+ `CURRENCY_FIXED_DATE`, `CURRENCY_CUTOFF_DATES`, `CURRENCY_CONSTANT_YOY`) | 어느 날 환율로 환산할지 (v1.11). 아래 "v1.11" 절 참고 | site 마다 종료일이 다르거나, 차수별 환율을 고정하거나, YoY 에서 환율 효과를 뺄 때 |
| `APPLY_CURRENCY` · `CURRENCY_CSV` · `CURRENCY_METRIC_KEYWORD` | revenue 환율 적용 | 금액 metric 환산할 때 |
| `DROP_ZERO_VALUE` | VALUE==0 행 제외 | 0 행이 많아 빼고 싶을 때 |
| `INCLUDE_REPORTLET` | 검수용 reportlet 컬럼 추가 | 출처 확인 필요할 때 |
| `EXCLUDE_OUTPUT_COLUMNS` | 출력에서 뺄 컬럼명 리스트 (대소문자 무시, 빈 리스트=전부 유지) | 안 쓰는 컬럼 빼고 가볍게 뽑을 때 |
| `PASSTHROUGH_COLUMNS` | 입력에 있으면 출력에 그대로 싣는 컬럼명 (기본 `["device", "period"]`, v1.7). `bd{k}_*` 는 정규식으로 자동 | extract 에 새 부가 컬럼이 생겼을 때 |
| `INCLUDE_VARIABLE_COLUMN` · `VARIABLE_SOURCE_COLUMN` · `VARIABLE_OUTPUT_HEADER` | dimension(`variables/evar26`)에서 뒤 토큰만 `variable` 컬럼 추가 (v1.6) | 어떤 변수(evar/prop)에서 온 dim 값인지 표기할 때 |
| `ADD_CATEGORY_COLUMN` | product 키워드 행에 category 컬럼 추가 (v1.4) | 제품코드 카테고리 분류가 필요할 때 |
| `CATEGORY_YAML` | 분류 룰 yaml 경로 (기본 같은 폴더 `product_category.yaml`) | yaml 위치/룰 바꿀 때 |
| `CATEGORY_UNKNOWN_LABEL` | 미분류 제품 라벨 (기본 `Unknown`) | 미분류 표기 바꿀 때 |
| `CATEGORY_KEYWORD_RULES` | 키워드→모드(multi/single) 매핑 (우선순위 순) | 대상 테이블 키워드 추가/변경할 때 |
| `CATEGORY_MULTI_SPLIT` · `CATEGORY_JOIN` | 멀티 제품 split / 결과 조인 구분자 (기본 `,`) | 구분자가 다를 때 |

---

## 출력 컬럼

```
TIER, SUBS, COUNTRY, SITE CODE, ITEM, VALUE, [value_origin],
rsid, start_date, end_date, value_n, metric_origin, metric, [variable], <디멘션>,
[category, category_non_acc_unknown_excl,] segments
[, device, period, bd1_dimension, bd1_itemId, bd1_value, …], Panel name [, reportlet]
```
- `<디멘션>` = 자동 감지된 디멘션 이름(`campaign`, `evar26` …)
- `[ ]` 표기 컬럼은 **조건부**로만 들어감 — `value_origin`(환율 적용 시), `variable`(extract 에 `dimension` 컬럼 있을 때, v1.6), `category` / `category_non_acc_unknown_excl`(`ADD_CATEGORY_COLUMN`+yaml 있을 때), `device` / `period`(v1.7) / `bd{k}_*`(입력에 있을 때). 각 컬럼의 동작·이유는 위 해당 기능 섹션 참고.
- `EXCLUDE_OUTPUT_COLUMNS` 로 위 목록 중 원하는 컬럼을 출력에서 제외 가능.

## 실행

```bash
python RESHAPE_standard_v1.11.py
```
- 같은 폴더에 `site_registry.py` 필요 (site_code → 국가/rsid)
- `ADD_CATEGORY_COLUMN=True` 면 같은 폴더에 `product_category.yaml` 필요 (없고 키워드 매칭 행 있으면 경고 후 분류 skip)
- 입력: 같은 폴더 `output/stack_data_extract_*.csv` (+구버전 `extract_data_*.csv`). 날짜 폴더를 쓰면 `output/<YYMMDD>/` — `INPUT_DATE_DIR` 참고 (v1.10)
- 결과: 입력과 같은 폴더에 `_union_standard_{날짜시간}.csv` (long) + `_union_standard_wide_{날짜시간}.csv` (wide)
- 형식 예시: `output/_union_standard_example.csv` (long) / `output/_union_standard_wide_example.csv` (wide) — `output/stack_data_extract_example.csv`(campaign) + `stack_data_extract_prior_example.csv`(prior) 두 파일을 정제한 결과다. `period_type` 으로 campaign / prior 가 구분되고, 선택 열 `start_time`/`end_time`/`period`/`period_type`/`bd1_*`/`bd2_*` 가 `PASSTHROUGH_COLUMNS` 로 따라온다. 파일명에 타임스탬프가 없어 RESHAPE 입력으로는 잡히지 않는다
- revenue 행이 있으면 `currency.csv` (1열 site_code + 헤더에 `YYYY-MM-DD` 컬럼들) 도 같은 폴더에 필요

> ⚠️ **`product_category.yaml` 과 `currency.csv` 는 repo 에 포함돼 있지 않다** (운영 데이터라 제외).
> 같은 폴더의 **`product_category_example.yaml` / `currency_example.csv`** 로 형식을 확인한 뒤,
> `_example` 을 뗀 이름(`product_category.yaml` / `currency.csv`)으로 본인 데이터를 채워 저장할 것.
> 코드가 찾는 파일명은 `_example` 없는 쪽이다.

## 의존성

표준 라이브러리(csv, re, pathlib 등) + `pyyaml`(category 분류용) + 같은 폴더 `site_registry.py`.

## v1.11 (2026-12-15) - 환율 기준 날짜 선택 `CURRENCY_DATE_MODE`

revenue 를 어느 날 환율로 USD 로 바꿀지 고른다. 기본 `"cutoff"` 는 v1.10 과 결과가 같다.

| 값 | 쓰는 환율 | 쓸 때 |
|---|---|---|
| `"cutoff"` (기본) | 전 site 를 `sites_input.csv` 의 max `end_date` 로 통일. 작년 행은 그 1년 전 | 보통의 차수 리포트 |
| `"site_end"` | 각 행의 `end_date` | site 마다 종료일이 다를 때 |
| `"site_start"` | 각 행의 `start_date` | 시작일 기준 환산 |
| `"site_cutoff"` | 각 site 가 끝난 차수의 cutoff. `CURRENCY_CUTOFF_DATES` 중 `end_date` 당일이나 그 뒤 첫 날짜 | 일찍 끝난 site 를 그 차수 환율로 고정할 때 |
| `"fixed"` | `CURRENCY_FIXED_DATE` 한 날짜. 작년 행은 그 1년 전 | 정해진 기준일이 있을 때 |
| `"period_avg"` | `start_date` ~ `end_date` 매일 환율의 평균 | 긴 기간, 환율 변동이 클 때 |
| `"month_avg"` | `end_date` 가 속한 달의 매일 환율 평균 | 월별 쪼개기 결과 |

- `CURRENCY_CONSTANT_YOY = True`: 작년 행도 올해 환율로 환산해 YoY 에서 환율 효과를 뺀다 (constant currency). 위 모든 방식과 같이 쓸 수 있다.
- `"cutoff"` 가 아니면 행마다 필요한 날짜를 모아 `currency_csv_from_xecom.py` (2026-12-15 이후 판) 에 넘긴다. `currency.csv` 의 기존 날짜 열은 두고 없는 날짜 열만 더한다.
- 평균 방식은 날짜 수만큼 xe.com 에서 받으므로 하루에 2초쯤 걸린다 (한 번 받은 날짜는 다시 받지 않음).
- 어제보다 뒤 날짜는 환율표가 아직 없어 어제 환율을 쓴다.
- 환율을 못 찾은 행은 `rate=1.0` 으로 나가고 실행 끝에 site, 날짜별로 경고한다. 평균에서 일부 날짜만 있으면 있는 날짜로 평균하고 따로 경고한다.

## v1.10 (2026-11-12) — 날짜 폴더 선택 `INPUT_DATE_DIR`

`extract_data_v5.1` 의 `OUTPUT_DATE_SUBDIR=True` 는 추출물을 `output/<실행 YYMMDD>/` 에 저장한다.
RESHAPE 는 어느 날짜 폴더를 정제할지 상단 상수 하나로 고르고, 결과도 **그 폴더에** 쓴다.

```python
INPUT_DATE_DIR = "latest"   # 최신 날짜 폴더 (기본)
INPUT_DATE_DIR = "261106"   # 그 날짜 폴더 — 지난 회차를 다시 정제할 때
INPUT_DATE_DIR = ""         # output/ 루트 (날짜 폴더를 안 쓰는 종전 방식)
```

- `"latest"` = `output/` 아래 이름이 6자리 숫자인 폴더 중 **이름순 마지막**. 날짜 폴더가 하나도 없으면 `output/` 루트를 읽으므로, 날짜 폴더를 안 쓰는 기존 사용처는 v1.9 와 동작이 같다.
- 지정한 날짜 폴더가 없거나 형식이 틀리면 에러로 멈춘다 (엉뚱한 폴더를 조용히 읽지 않게).
- 실행하면 첫 줄에 실제로 읽는 폴더가 찍힌다 — `[input/output dir] …\output\261106`.

### 매일 반복 추출할 때 쓰는 법

1. `extract_data_v5.1.py` (`OUTPUT_DATE_SUBDIR=True`) → `output/261106/` 생성
2. `RESHAPE_standard_v1.11.py` (`INPUT_DATE_DIR="latest"`) → 같은 폴더에 `_union_standard_*`
3. **부분 재추출** — 기간이 바뀐 site 만 `python extract_data_v5.1.py --site de --site in` 으로 다시 뽑고,
   나머지 site 의 `stack_data_extract_*` 는 전날 폴더에서 오늘 폴더로 **복사**한다. RESHAPE 는 오늘 폴더만 보고 전체 site 를 합친다.
4. **제외 처리** — 이번 회차에서 빠질 site 파일은 그 날짜 폴더의 `old/` 로 옮긴다. RESHAPE 는 하위 폴더를 읽지 않는다.

- 같은 날 다시 돌리면 같은 폴더에 쌓이지만, site·태그별 **최신 타임스탬프 1개**만 쓰므로 문제없다.
- 추출이 자정을 넘겨 끝나도 추출 쪽은 **시작일 폴더**에 쓴다. 그 뒤 RESHAPE 를 다음 날 돌릴 때 사이에 다른 날짜 폴더가 생겼다면 `"latest"` 대신 날짜를 지정할 것.

## v1.9 (2026-09-21) — prior 라벨 passthrough + 환율 조용한 실패 차단

`PASSTHROUGH_COLUMNS` 에 `period_type` 추가. `extract_data_v4.5` 가 `PRIOR_OFFSETS` 를 켜면
stack CSV 에 붙이는 `campaign`/`prior` 라벨 컬럼이다.

```python
PASSTHROUGH_COLUMNS: list[str] = ["device", "period", "start_time", "end_time", "period_type"]
```

- 등록하면 metric/value 계열이 아니므로 **wide 피봇의 `index_cols` 에 자동으로 들어가**
  campaign / prior 가 별도 행으로 분리된다. (SITE CODE 는 `_old` 접미 제거로 정규화되므로
  날짜와 이 컬럼이 유일한 구분자다.)
- **v1.8 이하로 돌리면 `period_type` 이 에러 없이 조용히 사라진다** — 행 수·값은 같아서
  눈으로는 티가 안 난다. prior 산출물은 반드시 v1.9 이상으로 정제할 것.
- 입력에 없는 이름은 무시되므로 prior 를 안 쓴 기존 추출물은 무영향 (출력 컬럼도 안 늘어남).

### 환율 미조회 경고 (신규)

환율을 못 찾아 `rate=1.0` 이 적용된 행을 `(site, 연도)` 별로 세어 **실행 끝에 경고로 찍는다.**
v1.8 까지는 아무 표시가 없어서 현지통화 금액이 USD 인 척 나갔다.

```
  ⚠ 환율 미조회로 rate=1.0 적용 (현지통화 그대로 나감 — 확인 필요):
      site=fr  연도=2024  1 rows
```

환율 조회 키는 `end_date` 의 **연도**다. prior 기간이 전년으로 넘어가면(예: 1월 캠페인)
`currency.csv` 에 그 연도 열이 없어 여기 걸리기 쉽다.

## v1.8 (2026-08-18) — 시각 컷 컬럼 passthrough

`PASSTHROUGH_COLUMNS` 에 `start_time` / `end_time` 추가.
extract_data v4.4 의 시각 컷 산출물에 붙는 두 컬럼을 정제 출력까지 그대로 실어 보낸다.

```python
PASSTHROUGH_COLUMNS: list[str] = ["device", "period", "start_time", "end_time", "period_type"]
```

⚠ 이 리스트는 **화이트리스트**다 — 빠뜨린 컬럼은 에러 없이 조용히 사라진다.
(v1.6 이 `period` 를, v1.7 이 시각 컬럼을 빠뜨린 전례가 있다.)

⚠ passthrough 대상은 **첫 입력 파일의 헤더**로 정해진다. 시각 컷 산출물과 달력일 산출물을
같은 `output/` 에 섞어두면 첫 파일에 시각 컬럼이 없을 때 전체에서 빠진다.

## currency.csv 자동 갱신 (2026-09-23 추가)

- 입력(추출 CSV)에 `revenue` 가 있으면 정제 전에 `currency_csv_from_xecom.py` 를 불러 `currency.csv` 를 새로 만든다 — 기준일 = `sites_input.csv` 의 max `end_date`, 비교일 = 그 1년 전 (xe.com, 값 = USD per unit).
- 도구는 **이 폴더 → 상위 2단계** 순으로 찾는다 (추출 폴더 최상단에 1개). 사용법·출력 형식은 `currency_csv_from_xecom.md`.
- 헤더 날짜가 이미 같으면 다시 받지 않는다. 받기에 실패하면(아직 확정 전 날짜 404, 네트워크) **경고 후 기존 `currency.csv` 로 진행**한다.
- 끄려면 상단 `AUTO_CURRENCY_CSV = False`. 새 site 의 통화는 도구 옆 `currency_code_by_site.csv` 에 추가.
