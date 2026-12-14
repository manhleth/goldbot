@echo off
rem Cài / kiểm tra / sửa GoldBot - double-click bất cứ lúc nào (máy mới, sau khi cập nhật, khi bot lỗi), chạy lại được.
rem Trước khi chạy: MT5 đã cài + mở + đăng nhập tài khoản, bật Algo Trading, Tools > Options > Charts >
rem Max bars in chart = Unlimited; đã TẮT bot ở máy cũ (hai máy cùng tài khoản sẽ vào lệnh trùng).
rem Các bước: git pull -> Python 3.14 (winget, nếu chưa có) -> .venv + thư viện -> main.py doctor --fix (symbol broker,
rem lịch sử giá, dừng web + bot cũ) -> start_all.bat -> main.py doctor (báo cáo cuối).
cd /d "%~dp0"
chcp 65001 >nul

rem git pull có thể đổi chính file này: chạy bản mới trong một lần gọi riêng (khối ngoặc được đọc trọn trước khi chạy)
if /i not "%~1"=="--updated" (
  where git >nul 2>&1 && (
    echo [0/5] Cap nhat code bang git pull...
    git pull --ff-only || echo   Khong cap nhat duoc - chay tiep voi code hien tai.
  )
  call "%~f0" --updated
  exit /b
)
setlocal

set "PY="
py -3.14 -c "import sys" >nul 2>&1 && set "PY=py -3.14"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not defined PY (
  echo [1/5] Cai Python 3.14 bang winget...
  winget install -e --id Python.Python.3.14 --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
)
if not defined PY (
  echo Khong cai duoc Python tu dong. Tai Python 3.14 64-bit tai https://www.python.org/downloads/windows/
  echo ^(tick "Add python.exe to PATH"^), cai xong chay lai setup.bat.
  goto :fail
)
echo [1/5] Python: %PY%

if not exist ".venv\Scripts\python.exe" (
  echo [2/5] Tao moi truong .venv...
  "%PY%" -m venv .venv 2>nul || %PY% -m venv .venv || goto :fail
)
echo [2/5] Cai thu vien...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :fail

echo.
echo [3/5] Kiem tra + sua: MT5, tai khoan, symbol vang, lich su gia, web + bot cu...
".venv\Scripts\python.exe" main.py doctor --fix || goto :fail

echo.
echo [4/5] Bat giao dien web va 2 bot...
call start_all.bat

echo.
echo [5/5] Kiem tra lai sau khi bat (bot can vai phut cho chu ky dau)...
timeout /t 20 /nobreak >nul
".venv\Scripts\python.exe" main.py doctor
echo.
echo Giao dien: http://localhost:8000 - co the dong cua so nay, bot van chay ngam.
start "" http://localhost:8000
pause
exit /b 0

:fail
echo.
echo CHUA XONG - sua cac muc [X ] o tren roi chay lai setup.bat.
pause
exit /b 1
