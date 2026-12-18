#!/bin/bash
# run_web.command
# 2026-12-18  Jonghyun Park w/ Claude
# 맥용 웹 화면 런처 (Finder 에서 더블클릭). 윈도우는 run_web.bat 을 쓴다.
# - 이 파일이 있는 폴더로 이동한 뒤 run_web.py(streamlit) 를 띄운다.
# - AA 인증 파일(AA_AUTH_JSON)이 설정돼 있지 않으면, 흔한 맥 경로가 있으면 자동으로 잡아준다.
cd "$(dirname "$0")" || exit 1

# AA 인증 json 경로: 이미 설정돼 있으면 건드리지 않는다
if [ -z "$AA_AUTH_JSON" ]; then
  for c in "$HOME/aa_auth.json" "$HOME/.config/aa_auth.json"; do
    if [ -f "$c" ]; then export AA_AUTH_JSON="$c"; break; fi
  done
fi
if [ -n "$AA_AUTH_JSON" ]; then
  echo "AA 인증: $AA_AUTH_JSON"
else
  echo "[주의] AA_AUTH_JSON 이 설정돼 있지 않습니다. AA 호출 도구는 인증 파일을 못 찾을 수 있습니다."
  echo "       터미널에서  export AA_AUTH_JSON=/경로/aa_auth.json  후 다시 실행하세요."
fi

# 파이썬 찾기 (python3 우선)
PY=""
for p in python3 python; do command -v "$p" >/dev/null 2>&1 && { PY="$p"; break; }; done
if [ -z "$PY" ]; then
  echo "[오류] python 을 찾지 못했습니다. python3 를 설치하세요."
  read -r -p "엔터를 누르면 닫습니다..." _
  exit 1
fi

"$PY" run_web.py
read -r -p "웹 화면이 종료됐습니다. 엔터를 누르면 닫습니다..." _
