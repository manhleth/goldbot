@echo off
rem Cài GoldBot trên máy mới (double-click một lần, chạy lại được nếu lỗi giữa chừng).
rem Trước khi chạy: MT5 đã cài + mở + đăng nhập tài khoản (demo hoặc thật), bật Algo Trading, Tools > Options > Charts >
rem Max bars in chart = Unlimited; đã TẮT bot ở máy cũ (hai máy cùng tài khoản sẽ vào lệnh trùng).
rem Các bước: Python 3.14 (winget, nếu chưa có) -> .venv + thư viện -> lịch sử M15 + D1 từ MT5 (nếu chưa chép cache/) -> start_all.bat
cd /d "%~dp0"
chcp 65001 >nul
setlocal

set "PY="
py -3.14 -c "import sys" >nul 2>&1 && set "PY=py -3.14"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not defined PY (
  echo [1/4] Cai Python 3.14 bang winget...
  winget install -e --id Python.Python.3.14 --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
)
if not defined PY (
  echo Khong cai duoc Python tu dong. Tai Python 3.14 64-bit tai https://www.python.org/downloads/windows/
  echo ^(tick "Add python.exe to PATH"^), cai xong chay lai setup.bat.
  goto :fail
)
echo Python: %PY%

if not exist ".venv\Scripts\python.exe" (
  echo [2/4] Tao moi truong .venv...
  "%PY%" -m venv .venv 2>nul || %PY% -m venv .venv || goto :fail
)
echo [2/4] Cai thu vien...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail

echo [3/4] Kiem tra MT5 (loai tai khoan, ten symbol vang cua broker, vd GOLD o XM)...
".venv\Scripts\python.exe" main.py mt5-check || goto :fail
echo [3/4] Lich su gia (bot can M15 dai + D1 dai; chep thu muc cache\ tu may cu thi bo qua buoc nay)...
if not exist "cache\XAUUSD_M15_long.csv" (
  ".venv\Scripts\python.exe" main.py history --tf M15 || goto :mt5
)
if not exist "cache\XAUUSD_D1_long.csv" (
  ".venv\Scripts\python.exe" main.py history --tf D1 || goto :mt5
)

echo [4/4] Mo MT5, giao dien web va 2 bot...
call start_all.bat
echo Xong. Giao dien: http://localhost:8000
start "" http://localhost:8000
pause
exit /b 0

:mt5
echo Khong lay duoc lich su tu MT5: mo MT5, dang nhap tai khoan, chay lai setup.bat.
:fail
echo CAI DAT CHUA XONG - xem loi o tren.
pause
exit /b 1
