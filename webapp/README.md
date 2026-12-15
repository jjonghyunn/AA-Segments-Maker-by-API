# webapp (AA Segment Maker 웹 화면)  
<sub>2026-12-15  Jonghyun Park w/ Claude</sub>  

이 폴더의 도구 스크립트(segment_maker, dateranges, panel_*, data_extract 등)를 브라우저 화면에서 실행합니다.
**도구 스크립트는 고치지 않습니다.** 화면에서 바꾼 설정 상수는 `run_with.py` 가 그 실행에만 넣습니다.

## 실행

```bash
python run_web.py        # 도구 폴더(이 webapp 의 상위)에서. VS Code ▶ 로 실행해도 됨
run_web.bat              # 더블클릭
```

- 주소: http://localhost:8510 (이 PC 에서만 열림)
- 처음 한 번: `webapp/local_settings.example.yaml` 을 `local_settings.yaml` 로 복사해 값을 채운다 (git 제외)
  - `me` 내 AA numeric loginId, `team` 공유와 owner 이관을 받을 사람, `block_projects` 바꾸면 안 되는 프로젝트

## 화면

| 메뉴 | 화면 | 하는 일 |
|---|---|---|
| Home | Home, 작업 기록, 결과 파일, 점검 | 요약, 실행 중 작업, 로그, 새 파일, 빠진 것 점검 |
| Extract | Workspaces | 추출을 프로젝트, 차수, 용도별 폴더로 나눔. site 고르기, 권역 고르기, 바뀐 site 만, 보류(이전 결과 복사), 추출 → 정제 |
| Extract | Scheduled Extract | site / 권역별 추출 예약 (그 나라 종료일 다음 날 01:00 를 한국 시간으로 안내) |
| Sharing | Segment Share | 세그 id 를 붙여 넣어 팀원에게 공유 |
| Sharing | Project Share / Owner | 프로젝트 공유, owner 이관 (팀원만, 내 프로젝트만). 되돌리기 기록 |
| Segments | Segment Quick Lookup + 도구 10개 | 조회는 화면에서 바로. 생성, 수정, 삭제, input CSV 만들기 |
| Date Ranges / Panels / Extract / Utils | 도구별 화면 | 스크립트마다 같은 틀 (설정, 입력 파일, 인자, 실행) |

## 안전장치

- **미리보기 → 반영**: AA 를 바꾸는 도구는 먼저 미리보기(dry-run)를 합니다. 지금 화면 값과 입력 파일 내용이 미리보기 때와 같을 때만 반영 버튼이 열립니다. 값을 하나라도 바꾸면 다시 미리보기를 해야 합니다.
- 반영 버튼 앞에 확인 체크. 스크립트가 키보드로 한 번 더 묻는 확인(`input`)은 이 체크로 대신 답합니다.
- 차단 목록 프로젝트, 예시 값(`YOUR_` 등)이 남은 설정은 실행이 잠깁니다.
- sites_input 검사: US 2행 분할, 부모에 포함된 언어변형 site, 언어변형 기간, 시작일 > 종료일.
- AA 반영 작업은 `_jobs/audit.jsonl` 에 남습니다. 화면에서 고친 입력 파일은 저장 전 판을 `_backup/` 에 남깁니다 (파일 1개, 20MB 한도).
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
  core/                      경로, 설정, 작업 대기열, 안전장치, Workspace, 예약, AA 읽기
  views/                     화면
  data/rsid_timezones.csv    AA R/S 시간대 표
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

사이드바에서 작업 폴더를 고릅니다. 상위 폴더에서 같은 도구 구조(segment_maker, data_extract 등)를 가진 폴더를 찾아 보여 줍니다.
실행은 고른 폴더의 스크립트로 합니다 (버전 파일은 가장 높은 버전).

## 다른 PC, 다른 사람이 볼 때

- 기본은 이 PC 에서만 열립니다. 실행은 화면을 연 PC 가 아니라 **webapp 을 띄운 PC** 에서, 그 PC 의 AA 인증으로 돕니다.
- 같은 네트워크에 열려면 `.streamlit/config.toml` 의 `[server] address` 를 바꿔야 하며, 그 경우 누구나 AA 반영을 실행할 수 있으니 권장하지 않습니다.

## 버전 이력

### v1.0 (2026-12-15)
- 첫 공개. 도구 27개를 같은 틀(설정 상수, 입력 파일, 인자, 실행)의 화면으로 실행
- 공통 실행기 `run_with.py`: 스크립트 수정 없이 설정 상수를 그 실행에만 바꿔 넣음
- 미리보기 후 반영: 화면 값과 입력 파일이 미리보기 때와 같을 때만 반영 버튼이 열림, 반영 기록(`_jobs/audit.jsonl`)
- Workspaces: 추출을 프로젝트, 차수, 용도별 폴더로 관리. site / 권역 고르기, 바뀐 site 만, 보류(이전 결과 복사), 추출 후 정제 이어 실행
- Scheduled Extract: site / 권역별 추출 예약 (그 나라 종료일 다음 날 01:00 를 한국 시간으로 안내), 끝나면 결과 메일(선택)
- Segment Share, Project Share / Owner: 받는 사람은 설정한 팀원 목록에서만, owner 이관은 내 프로젝트만, 되돌리기 기록
- Segment Quick Lookup: id, 이름으로 바로 조회, DSL 보기, CSV 받기
- 점검 화면: 인증 파일, 예시 값(`YOUR_` 등) 남은 설정, 중앙보다 오래된 추출 사본
