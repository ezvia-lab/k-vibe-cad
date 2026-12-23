@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 말로캐딩(k-vibe-cad) 설치를 시작합니다. 몇 분 걸립니다.
where python >nul 2>nul || (echo 파이썬이 없습니다. https://www.python.org 에서 먼저 설치하세요. & pause & exit /b 1)
if not exist .venv python -m venv .venv || (echo 설치 폴더를 만들지 못했습니다. & pause & exit /b 1)
.venv\Scripts\python -m pip install build123d || (echo 3D 엔진 설치에 실패했습니다. 인터넷 연결을 확인하세요. & pause & exit /b 1)
.venv\Scripts\python kcad.py build 이름표 || (echo 시험 만들기에 실패했습니다. & pause & exit /b 1)
echo.
echo 설치가 끝났습니다. 이 폴더에서 Claude Code나 Codex를 열고 "휴대폰 거치대 만들어줘"라고 말하세요.
pause
