# webapp (AA Segment Maker 웹 화면)  
<sub>2026-12-30  Jonghyun Park w/ Claude</sub>  

이 폴더의 도구 스크립트(segment_maker, dateranges, panel_*, data_extract 등)를 브라우저 화면에서 실행합니다.
**도구 스크립트는 고치지 않습니다.** 화면에서 바꾼 설정 상수는 `run_with.py` 가 그 실행에만 넣습니다.

## 실행

```bash
python run_web.py        # 도구 폴더(이 webapp 의 상위)에서. VS Code ▶ 로 실행해도 됨 (윈/맥 공통)
run_web.bat              # 윈도우 더블클릭
run_web.command          # 맥 더블클릭 (AA_AUTH_JSON 자동 설정 시도)
```

- 주소: http://localhost:8510 (이 PC 에서만 열림)
- 처음 켤 때 터미널에 `Email:` 이 나오면 아무것도 쓰지 말고 Enter 를 누르면 됩니다 (Streamlit 소식 메일 신청 칸). 설정에서 꺼 두었으니 보통은 안 나옵니다
- webapp 코드를 바꾸거나 새 판을 받은 뒤에는 실행 창을 Ctrl+C 로 끄고 다시 실행합니다 (새로고침만으로는 이전 코드가 남습니다)
- 처음 한 번: `webapp/local_settings.example.yaml` 을 `local_settings.yaml` 로 복사해 값을 채운다 (git 제외)
  - `me` 내 AA numeric loginId, `team` 공유와 owner 이관을 받을 사람, `block_projects` 바꾸면 안 되는 프로젝트

## 화면

| 메뉴 | 화면 | 하는 일 |
|---|---|---|
| Home | Home, 사용 설명, 작업 기록, 결과 파일, 점검 | 요약, 화면별 사용 설명, 실행 중 작업, 로그, 새 파일, 빠진 것 점검 |
| Extract | Workspaces | 추출을 프로젝트, 차수, 용도별 폴더로 나눔. site 고르기, 권역 고르기, 바뀐 site 만, 보류(이전 결과 복사), 추출 → 정제, AA R/S 고치기 |
| Extract | Scheduled Extract | site / 권역별 추출 예약 (그 나라 종료일 다음 날 01:00 를 한국 시간으로 안내) |
| Extract | Extract, Reshape | 맨 위 모드로 고름: 기본 (범용) / Campaign Main (main raw, others raw) / Contents. 고른 모드는 두 화면이 같이 씀 |
| Extract | Currency CSV | 보통은 안 씀 (Reshape 가 알아서 받음). 환율표만 따로 받을 때 |
| Segments | Segment Maker, Delete, Segment Lookup | Segment Maker 는 Extract 처럼 맨 위에서 모드를 고름. 기본 (범용) 은 직접 쓴 입력 CSV, DSL 로 만들기, 고치기. Contents 는 콘텐츠 세그용 3단계 (1. 참조 세그 캐시, 2. Input CSV, 3. Create / Update) 와 참조 세그 캐시가 필요한 이유 설명. Segment Lookup 은 바로 보기와 파일 저장(조건, owner, 프로젝트)을 화면 안에서 고름. lookup 결과는 용도별 작업 폴더로 나눠 저장. 고른 세그를 고치고 되돌리기 |
| Utils | AA Users, Find User ID, Column Filler | AA Users = 회사 도메인 계정 목록 (팀원 표시) |
| Sharing | Segment Share | 세그 id 를 붙여 넣어 팀원에게 공유 |
| Sharing | Project Share / Owner | 프로젝트 공유, owner 이관 (팀원만, 내 프로젝트만). 되돌리기 기록 |
| Date Ranges | Date Ranges | 목록, 만들기 + 고치기, 만들기만, 고치기만, 하나만 고치기를 화면 안에서 고름 |
| Panels | Panels | 복제 + 세그 교체 (CC, Recomm), 기간 바꾸기, 표 접기를 화면 안에서 고름 |

도구 화면은 모두 같은 틀입니다 (설정, 입력 파일, 입력 칸, 실행). 입력 칸은 이름 옆 회색 글씨가 짧은 설명, ? 가 긴 설명, 칸 안 회색 글씨가 입력 예시입니다. 켜고 끄는 옵션은 스위치, 몇 개 중 고르는 옵션은 버튼입니다 (Extract 의 기간 쪼개기, 뽑을 연도, 뽑을 구간, Breakdown 단계, 동시 site 수 권장값 버튼).

## 화면 미리보기

**Extract** - 프로젝트, 기간, 연도, breakdown 단계를 골라 site 별로 추출

![Extract](docs/screenshots/extract.png)

나머지 화면 (누르면 펼쳐짐). 캡처는 모두 예시 값입니다.

<details>
<summary><b>Workspaces</b></summary>

![Workspaces](docs/screenshots/workspaces.png)

프로젝트, 차수별 추출 폴더. 뽑을 site, 권역, 보류를 고르고 추출 뒤 정제까지 이어서 실행.

</details>
<details>
<summary><b>Reshape</b></summary>

![Reshape](docs/screenshots/reshape.png)

추출 결과를 site 를 합친 표로. breakdown 행 고르기, 뺄 열, 환율 기준 날짜.

</details>
<details>
<summary><b>Segment Lookup</b></summary>

![Segment Lookup](docs/screenshots/segment_lookup.png)

결과 파일을 화면에서 바로 보기. DSL 은 괄호 색, 단계별 / 컨테이너 이름별 접기. 세그를 여러 개 (DSL 파일 여러 개에서도) 골라 좌우로, 위아래로 나란히 보거나 2개의 다른 줄만 볼 수 있음.

</details>

## 안전장치

- **미리보기 → 반영**: AA 를 바꾸는 도구는 먼저 미리보기(dry-run)를 합니다. 지금 화면 값과 입력 파일 내용이 미리보기 때와 같을 때만 반영 버튼이 열립니다. 값을 하나라도 바꾸면 다시 미리보기를 해야 합니다.
- 반영 버튼 앞에 확인 체크. 스크립트가 키보드로 한 번 더 묻는 확인(`input`)은 이 체크로 대신 답합니다.
- 차단 목록 프로젝트, 예시 값(`YOUR_` 등)이 남은 설정은 실행이 잠깁니다.
- sites_input 검사: US 2행 분할, 부모에 포함된 언어변형 site, 언어변형 기간, 시작일 > 종료일.
- AA 반영 작업은 `_jobs/audit.jsonl` 에 남습니다. 화면에서 고친 입력 파일은 저장 전 판을 `_backup/` 에 남깁니다 (파일 1개, 20MB 한도).
- 세그 고치기: 화면에서 읽은 뒤 다른 사람이 바꾼 세그가 있거나 AA 정의 검사에 걸리면 아무것도 저장하지 않습니다. 저장 직전 원본은 `_jobs/restore/` 에 남습니다.
- 프로젝트 owner 이관 직전 상태를 `_jobs/restore/` 에 남기고, 그 기록으로 되돌릴 수 있습니다 (추가된 공유는 기록만).

## 구조

```
run_web.py / run_web.bat     실행
.streamlit/config.toml       테마 (라이트, 다크), 포트 8510
webapp/
  app.py                     화면 목록
  run_with.py                공통 실행기: 스크립트 상수를 바꿔 그대로 실행
  notify_mail.py             예약 실행 결과 메일
  actions/share_segments_by_id.py   Segment Share 가 실행하는 스크립트
  core/segdsl.py             세그 정의와 글(DSL) 사이 변환
  core/complete.py           정의 글 칸의 자동완성, 글자 색
  actions/edit_segments.py   세그 고치기, 되돌리기가 실행하는 스크립트
  core/                      경로, 설정, 작업 대기열, 안전장치, Workspace, 예약, AA 읽기
  views/                     화면
  data/rsid_timezones.csv    AA R/S 시간대 표
  docs/screenshots/          README 캡처
  local_settings.example.yaml
```

## run_with.py (터미널에서도 사용 가능)

```bash
python webapp/run_with.py panel_collapse/collapse_panel_tables.py --set PROJECT_ID=<id> -- --apply
```

- 상수 첫 정의 바로 뒤에 새 값을 넣어 실행하므로, 그 상수로 만드는 다음 줄 값도 새 값으로 다시 계산됩니다.
- 스크립트에 없는 상수 이름을 주면 실행하지 않습니다.
- 화면의 '실행 명령' 상자에 같은 명령이 나옵니다.

## 작업 폴더

사이드바에서 작업 폴더를 고릅니다. 마지막으로 고른 폴더는 이 PC 에 남아 새로고침하거나 웹을 다시 켜도 그대로입니다. 상위 폴더에서 같은 도구 구조(segment_maker, data_extract 등)를 가진 폴더를 찾아 보여 줍니다.
실행은 고른 폴더의 스크립트로 합니다 (버전 파일은 가장 높은 버전).

## 다른 PC, 다른 사람이 볼 때

- 기본은 이 PC 에서만 열립니다. 실행은 화면을 연 PC 가 아니라 **webapp 을 띄운 PC** 에서, 그 PC 의 AA 인증으로 돕니다.
- 같은 네트워크에 열려면 `.streamlit/config.toml` 의 `[server] address` 를 바꿔야 하며, 그 경우 누구나 AA 반영을 실행할 수 있으니 권장하지 않습니다.

## AA 인증 파일 고르기

인증 json 경로는 사람마다 다릅니다. **점검** 화면의 '인증 파일' 에서:

1. **내 PC 에서 찾기**: 홈, 다운로드, 문서, 바탕화면, OneDrive 아래에서 이름에 auth 가 든 json 중 client_id, secret 이 있는 파일을 찾습니다 (최대 30초, 내용은 표시하지 않음). 못 찾으면 경로를 직접 붙여 넣습니다.
2. **이 파일로 저장**: 고른 경로는 이 PC 의 내 Windows 계정 폴더(`%LOCALAPPDATA%\aa_segment_maker\aa_auth_path.txt`)에만 남고 repo 에는 올라가지 않습니다. 화면의 세그, 프로젝트 조회와 웹에서 실행하는 도구(`AA_AUTH_JSON` 을 읽는 스크립트)가 이 파일을 씁니다.
3. **도구 스크립트에도 적용** (선택): 웹 밖에서 스크립트를 직접 실행할 때도 쓰려면 각 스크립트의 `AUTH_JSON_PATH` 줄을 고른 경로로 바꿉니다. 바꾸기 전 파일은 `webapp/_backup` 에 남습니다.
4. **연결 확인**: 그 파일로 AA 에 로그인해 봅니다.

환경변수 `AA_AUTH_JSON` 이 있으면 그것이 가장 먼저입니다.

## 버전 이력

### v2.8 (2026-12-30)

- 정의 글 칸에도 보기 화면과 같은 **글자 색** (괄호 짝, AND / OR, 비교말, 따옴표 값, 컨테이너 이름). 고치는 대로 바로 바뀜
- 짝이 안 맞는 괄호와 안 닫힌 따옴표는 빨간색으로 표시
- DSL 보기: 펼쳐진 정의 위의 X 버튼으로도 그 세그를 선택에서 뺄 수 있음. 세그를 하나도 안 고르면 화면이 위로 튀지 않고 "세그먼트를 선택해 주세요" 가 나옴

### v2.7 (2026-12-30)

- DSL 파일을 고른 비교 화면에 **수정하기** 추가. 고른 세그(6개까지)를 그 자리에서 나란히 놓고 고친 뒤 미리보기, 반영
  - DSL 파일에는 세그 id 가 없어 같은 폴더의 lookup CSV 에서 찾고, 없으면 AA 에서 같은 이름으로 찾음. 같은 이름이 여러 개면 고르지 않고 알려 줌
- 정의 글 칸에 **자동완성**: 글자를 치면 후보가 뜨고 Tab 으로 넣음 (`st` → `starts-with ""`). 지금 세그가 쓰는 변수가 먼저 나옴
- 괄호나 따옴표가 틀리면 글 칸 바로 아래에도 몇째 줄인지 표시

### v2.6 (2026-12-29)

- 세그 고치기를 조건 값 표 대신 **글(DSL)로 고치기** 로 바꿈. `( evar26 contains "a" OR page in ("b", "c") ) AND event26 exists` 처럼 SQL 비슷하게 적음
  - 띄어쓰기와 줄바꿈은 몇 개든 같음 (따옴표 안의 값만 적은 그대로). 틀리면 몇째 줄인지 알려 줌. 여러 세그도 하나씩 펼쳐 고칠 수 있음 (20개까지)
  - 고친 부분만 원본 정의에 옮기고 나머지는 원본 그대로. 글로 풀 수 없는 조건(날짜 범위 등)은 `{{1 ...}}` 로 보이고 원본대로 유지

### v2.5 (2026-12-29)

- Segment Lookup 에 **고치기 / 되돌리기** 추가. 조회 결과나 저장한 lookup CSV 표에서 세그를 1개나 여러 개 고르고 '고른 세그 고치기' 를 누르면 AA 의 지금 정의를 다시 읽어 고침
  - 1개: 이름, 설명, 조건 값 표, 정의 JSON 을 직접 고침
  - 여러 개: 찾아 바꾸기(조건 값, 이름, 설명, 컨테이너 이름), 조건 값 추가 / 삭제(컨테이너 지정 가능), 설명에 한 줄 추가를 한꺼번에
  - 세그마다 전 / 후를 보여 주고, 미리보기에서 AA 에 정의가 맞는지 검사(저장 안 함)한 뒤 반영. 반영하면 다시 읽어 확인
  - 내 세그만 처음부터 체크됨. owner, tag, AA R/S 는 바꾸지 않음
- **되돌리기**: 반영 직전 원본 정의를 기록해 두고 골라서 되돌림. 반영 뒤에 다른 수정이 있던 세그는 덮어쓰지 않음. 이 화면에서 반영한 것만 되돌릴 수 있음

### v2.4 (2026-12-23)

- 점검 화면에 **AA 인증 파일 고르기** 추가: 내 PC 에서 인증 json 찾기, 고른 경로 저장(이 PC 의 내 계정에만), 연결 확인, 도구 스크립트의 `AUTH_JSON_PATH` 일괄 적용
- 화면의 세그, 프로젝트 조회와 웹에서 실행하는 도구가 고른 인증 파일을 씀 (스크립트 파일은 그대로)
- Segment Lookup 에 **owner 로 찾기**: 팀원(나 포함)을 고르거나 loginId, 이메일, 이름 일부(쉼표로 여러 명)를 넣으면 그 사람 소유 세그만 봄. 이름 키워드, AA R/S 와 같이 쓰면 모두 맞는 것만. owner 만 고르면 회사 전체를 훑어 몇 분 걸릴 수 있어 AA R/S 를 같이 넣는 것을 권장 (예: AA R/S 하나 2,813건 중 5초). 결과는 기존처럼 팀원에게 공유, 폴더에 저장 가능 (저장은 `aa_segment_lookup_by_owner.py`)

### v2.3 (2026-12-23)

- zip 으로 받으면 `run_web.bat` 이 실행되지 않던 문제 수정: 파일이 LF 줄바꿈으로 저장돼 cmd 가 줄을 잘못 읽었음 (`'~dp0"' is not recognized` 등). 이제 CRLF 그대로 저장 (`.gitattributes` 에 `*.bat -text`). git clone 으로 받은 경우는 원래 문제 없음

### v2.2 (2026-12-18)

- Input CSV Maker, Segment-ref Cache, Create / Update 세 화면을 **Segment Maker** 한 화면으로 합침. Extract 처럼 맨 위에서 모드를 고름
  - 기본 (범용): 직접 쓴 입력 CSV 나 DSL (Segment Lookup 으로 받아 고친 것 포함) 로 세그를 만들거나 고침
  - Contents: 콘텐츠 세그 (CC_NN, (Visit), (Delayed Purchase)) 용. 1. 참조 세그 캐시, 2. Input CSV, 3. Create / Update 단계를 화면 안에서 고름
- Contents 모드에 참조 세그 캐시가 왜 필요한지 설명을 넣음: (Visit) 는 Campaign Main Page_Evar 세그를, (Delayed Purchase) 는 거기에 Add to Cart Visit 세그를 정의째 펼쳐 넣어야 해서 먼저 받아 둠
- Home 작업 흐름, 사용 설명, 도움말도 새 화면에 맞춤

### v2.1 (2026-12-18)

- DSL 보기에서 세그를 여러 개 (6개까지) 함께 고를 수 있음. 좌우로 (한 줄에 3개까지, 넘으면 다음 줄), 위아래로 나란히 놓아 조건을 비교. 펼칠 단계와 컨테이너 고르기는 고른 세그 모두에 같이 적용되고, 컨테이너 목록은 고른 세그들을 합친 것
- 세그를 2개 고르면 '다른 줄만' 보기: 1번에만 있는 줄은 빨간색(-), 2번에만 있는 줄은 초록색(+)으로 앞뒤 몇 줄과 함께 보여 줌. 두 정의가 같으면 같다고 알려 줌
- Segment Lookup 결과 파일 표에서 DSL 파일을 여러 개 함께 고를 수 있음. 고른 파일들의 세그를 한 목록에서 고르고, 이름이 같은 세그는 뒤에 [파일 이름] 이 붙음
- 시퀀스(THEN) 안에서 Exclude 된 체크포인트 (AA 화면의 빨간 줄) 가 DSL 에 `NOT 'name'!hit(` 처럼 보임. 예전에는 `? exclude-next-checkpoint` 한 줄과 THEN 으로 나와 뜻이 반대로 읽혔음 (lookup 도구 수정, 그 DSL 을 다시 넣어 세그를 만들 수도 있음)

### v1.10 (2026-12-18)

- 윈도우와 맥에서 같은 코드로 실행. '폴더 열기' 가 OS 에 맞게 탐색기, Finder, 파일 앱으로 열림. 맥은 `run_web.command` 더블클릭, AA 인증 경로는 `AA_AUTH_JSON` 환경변수
- 추출 예약은 Windows 작업 스케줄러 전용이라 맥, 리눅스에서는 화면에 안내만 나오고 꺼짐

### v1.9 (2026-12-18)

- 오른쪽 위 ⋮ 메뉴에서 고른 테마 (System, Light, Dark) 가 어느 화면에서 새로고침해도 유지됨. 전에는 Streamlit 이 처음 연 화면 주소별로 따로 저장해서, 다른 화면에서 새로고침하면 System 으로 돌아갔음

### v1.8 (2026-12-17)

- Segment Quick Lookup 과 Lookup (CSV, DSL) 을 Segment Lookup 한 화면으로 합침. '바로 보기' 에서 조회한 뒤 '이 폴더에 저장' 으로 CSV, DSL 을 남김. 날짜와 AA R/S 조건, owner, 프로젝트로 찾기는 같은 화면 위쪽에서 고름
- DSL 을 색으로 구분: 괄호 짝마다 같은 색, AND / OR / THEN 같은 예약어, 조건, 따옴표 값, 컨테이너 이름. 짝이 없는 닫는 괄호는 빨간색. 괄호 줄을 누르면 그 묶음만 접고 펴며, 모두 접기, 모두 펼치기와 단계별 펼치기(세그 깊이만큼 숫자가 나옴)도 됨. 컨테이너 이름을 골라 그것만 펼치거나 그것만 접을 수 있음
- 세그가 여러 개인 DSL 파일은 세그를 골라 1개씩 봄 (긴 파일도 뒤쪽 세그까지 볼 수 있음). '원문 보기' 를 켜면 복사하기 쉬운 글자 그대로
- 저장한 조회 결과를 같은 화면 아래에 표시. 새로고침해도 남고, 0건이면 0건이라고 안내
- 실행이 끝나면 새로고침하지 않아도 결과 표와 반영 버튼이 바로 나옴 (모든 도구 화면)
- 조회, 로컬 도구 화면은 새로고침해도 마지막 실행 로그가 다시 나옴

### v1.7 (2026-12-17)

- lookup 작업 폴더를 웹에서 만들기: Segment Quick Lookup, Lookup (CSV, DSL) 화면의 '새 폴더'. 용도별로 여러 개 둘 수 있고, 이름 앞에 `lookup_` 이 붙음. 메모를 적으면 README.md 로 남음
- Lookup (CSV, DSL) 화면에 '저장할 폴더' 고르기. 고른 폴더는 다음에 열어도 남음. '프로젝트에서' 찾기도 폴더를 고를 수 있음
- 작업 폴더 한 단계 아래에 있는 lookup 폴더도 목록에 나옴
- '폴더 열기' 버튼을 Segment Quick Lookup, Workspaces 에도 추가
- 실행기(`run_with.py`)가 다른 스크립트에서 import 한 상수도 이번 실행에만 바꿀 수 있음

### v1.6 (2026-12-17)

- md 파일을 렌더된 모습으로 표시: 제목, 표, 그림, 코드, 접는 칸. 결과 파일, Segment Quick Lookup 화면에서 md 를 고르면 바로 나오고, '원문 보기' 를 켜면 글자 그대로
- 도구 화면에 '가이드 문서 (md)' 칸 추가. 그 도구 폴더의 설명 md 와 README 를 화면 안에서 봄
- 마지막으로 고른 작업 폴더를 이 PC 에 기억. 새로고침하거나 웹을 다시 켜도 그대로 (`%LOCALAPPDATA%\aa_segment_maker\last_root.json`)

### v1.5 (2026-12-15)

- 도구 화면에서 바꾼 값을 이 PC 에 저장. 웹 화면을 껐다 켜거나 다른 메뉴에 다녀와도 남음. 작업 폴더와 화면마다 따로, 스크립트 기본값과 다른 값만 `%LOCALAPPDATA%\aa_segment_maker\form_values.json` 에 적음 (OneDrive, git 밖)
- '기본값으로' 버튼: 바꾼 값이 있을 때만 켜짐. 스크립트 기본값으로 되돌리고, 되돌리기 전 값은 '이전 값' 에 남김
- '이전 값' 버튼: 되돌리기 전 값과 실행했던 값을 화면마다 최근 10개까지 다시 불러옴
- 7일 넘게 안 고친 값이 들어 있으면 확인하라고 알림. 스크립트 기본값이 그 사이 바뀌었으면 예전 값을 쓰지 않고 '이전 값' 으로 옮김
- 저장하지 않는 것: AA 에 반영 확인 체크, 실행할 버전, 작업 폴더 선택, 모드와 종류 선택, 도구 화면이 아닌 곳(Workspaces, Sharing 등)의 선택

### v1.4 (2026-12-15)

- Extract 'include global for us' 를 'us_old 도 [Global] 패널까지 뽑기' 로 바꿈. 지금 입력(sites_input)에 us_old, us 행이 있는지 보고 켤지 말지, 또는 영향 없음을 알려 줌 (날짜와는 상관없는 옵션)
- Extract '기타 설정' 에서 아래 '입력' 칸과 겹치는 상수를 뺌 (동시 호출 수, 최대 행 수, Breakdown 단계, 총계 행, 미리 세기 등). 스크립트 기본값이 입력 칸으로 되돌릴 수 없는 값이면 '기타 설정' 에 남김
- 고침: Extract, Date Ranges 화면에 입력 파일(sites_input 등) 편집 칸과 us_old 행 빠짐 경고가 나오지 않던 오류. Date Ranges 는 미리보기 뒤 입력 파일이 바뀌면 다시 미리보기를 하게 됨
- 뽑을 연도, 뽑을 구간 버튼의 ? 설명을 버튼마다 다르게. 직전 구간과 그 앞 구간은 날짜 예로 차이를 보여 줌

### v1.3 (2026-12-15)
- 도움말 챗봇: 오른쪽 아래 동그란 버튼을 누르면 대화창이 열림. 사용법을 물으면 적어 둔 설명에서 찾아 답하고 그 화면을 여는 버튼을 보여 줌. 답 추가는 `core/helpbot.py` 의 FAQ
- AI 연결 (선택): 대화창의 'AI 연결하기' 에서 각자 쓰는 AI 를 고르면 앞 대화를 이어서 이해하고 여러 단계도 안내함. 연결하지 않으면 아무것도 밖으로 보내지 않고, AI 가 실패하면 기본 설명으로 답함
  - 설치 없이: API 키 (Claude, OpenAI, Gemini, OpenAI 호환 주소) 또는 '웹 AI 에 붙여넣기' (키도 필요 없음. 복사할 글만 만들어 줌)
  - 설치된 프로그램: Claude Code, Codex 의 로그인을 그대로 사용. PC 안에서만 도는 Ollama 도 가능
  - 다른 PC 에서 접속한 화면에서는 이 PC 의 AI 를 쓸 수 없음
  - 보내는 것은 질문, 앞선 대화, 지금 화면 이름, 사용 설명 글. 로그, 설정 값, 세그, 프로젝트, 작업 기록은 보내지 않음
  - '이 PC 에 연결 저장' 켜고 끄기 (기본 꺼짐): 켜면 웹 화면을 다시 켜도 연결이 남음. API 키는 Windows 계정으로 암호화해 `%LOCALAPPDATA%\aa_segment_maker` 에 저장 (OneDrive, git 밖). 끄면 웹 화면을 끌 때까지만 기억하고 저장해 둔 것도 지움
  - Claude API 키를 쓸 때만 `pip install anthropic` 필요
- 챗봇 창 크기(4단계)와 글자 크기(80 ~ 160%) 조절: 대화창 위쪽 단추. 답을 기다리는 중에는 '중지' 가능. 고른 크기는 이 PC 에 기억
- 남은 사용량 배터리: 챗봇 버튼 왼쪽. Claude Code 와 Codex 는 남은 한도(%), API 키는 오늘 쓴 토큰 수
- 고침: 프로젝트 이름을 조회한 뒤 웹 화면을 다시 켜면 시작하지 못하던 오류 (v1.2)
- 입력 칸, 버튼, 상자 모서리를 더 둥글게
- 화면 제목 아래 설명 글 크기를 조금 줄임

### v1.2 (2026-12-15)
- 사용 설명 화면 추가 (Home 아래): 화면별로 언제 쓰는지, 순서, 주의. 메뉴와 낱말로 찾기
- 프로젝트 id 칸 아래에 프로젝트 이름과 조회 시각 표시. '이름 조회' 로 AA 에서 읽고, 이름이 바뀌면 다시 조회 (이전 이름도 남음). 기록은 `_jobs/project_names.json`
- 처음 켤 때 터미널에서 이메일을 묻는 단계를 건너뜀 (`.streamlit/config.toml` 의 `showEmailPrompt`)
- Workspace 고르기 목록에 id 대신 조회한 프로젝트 이름 표시

### v1.1 (2026-12-15)
- Extract, Reshape 화면 위에서 모드 고르기: 기본(범용), Campaign Main, Contents
- AA Users 화면 추가 (계정 조회, 명단 CSV)
- Extract 입력을 스위치, 버튼으로: breakdown 단계(bd1 ~ bd4, 위 단계를 켜야 아래가 열림), 연도(올해, 작년, 2년 전), 직전 구간, 기간 쪼개기(전체, 월별, 일별)
- site 동시 처리 수: 이 PC 기준 권장값 넣기 버튼
- Reshape 환율 기준 날짜: cutoff 통일, site 별 종료일, 시작일 + 더 많은 옵션(끝난 차수의 cutoff, 날짜 지정, 기간 평균, 월 평균, 작년도 올해 환율). `RESHAPE_standard` v1.11 이상에서 보임
- 경로 설정마다 폴더 열기 버튼, 입력칸 예시 글씨, 설정별 짧은 설명
- 도구를 종류별로 한 화면에 묶음 (Lookup, Input CSV Maker, Date Ranges, Panels)
- README 에 화면 캡처 추가
- 고침: Workspaces 의 site 동시 처리 수가 표 동시 호출 수로 들어가던 오류

### v1.0 (2026-12-15)
- 첫 공개. 도구 27개를 같은 틀(설정 상수, 입력 파일, 인자, 실행)의 화면으로 실행
- 공통 실행기 `run_with.py`: 스크립트 수정 없이 설정 상수를 그 실행에만 바꿔 넣음
- 미리보기 후 반영: 화면 값과 입력 파일이 미리보기 때와 같을 때만 반영 버튼이 열림, 반영 기록(`_jobs/audit.jsonl`)
- Workspaces: 추출을 프로젝트, 차수, 용도별 폴더로 관리. site / 권역 고르기, 바뀐 site 만, 보류(이전 결과 복사), 추출 후 정제 이어 실행
- Scheduled Extract: site / 권역별 추출 예약 (그 나라 종료일 다음 날 01:00 를 한국 시간으로 안내), 끝나면 결과 메일(선택)
- Segment Share, Project Share / Owner: 받는 사람은 설정한 팀원 목록에서만, owner 이관은 내 프로젝트만, 되돌리기 기록
- Segment Quick Lookup: id, 이름으로 바로 조회, DSL 보기, CSV 받기
- 점검 화면: 인증 파일, 예시 값(`YOUR_` 등) 남은 설정, 중앙보다 오래된 추출 사본
