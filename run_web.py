# run_web.py
# 2026-12-15  Jonghyun Park w/ Claude
"""웹 화면 실행 (VS Code ▶ 로 실행해도 됨).

어느 폴더에서 실행해도 이 파일이 있는 폴더로 옮긴 뒤 streamlit 을 띄운다.
streamlit 이 없으면 webapp/requirements.txt 로 설치한다.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)

try:
    import streamlit  # noqa: F401
    import yaml  # noqa: F401
except ImportError:
    print("streamlit 이 없어 설치합니다...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(HERE / "webapp" / "requirements.txt")])

print("웹 화면을 시작합니다. 브라우저가 안 열리면 http://localhost:8510 로 접속하세요. 끄려면 Ctrl+C.")
sys.exit(subprocess.call([sys.executable, "-m", "streamlit", "run", str(HERE / "webapp" / "app.py")]))
