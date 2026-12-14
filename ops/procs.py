"""Tìm / dừng tiến trình web của bot trên Windows (web không ghi pid → tìm theo cổng đang nghe)."""
from __future__ import annotations

import os
import subprocess


def _powershell(command: str) -> str:
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, text=True, timeout=30, check=False)
    return result.stdout.strip()


def port_owner(port: int) -> int | None:
    """pid tiến trình đang nghe cổng `port` (None nếu không có / không phải Windows)."""
    if os.name != "nt":
        return None
    out = _powershell(f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue"
                      " | Select-Object -First 1).OwningProcess")
    return int(out) if out.isdigit() else None


def command_line(pid: int) -> str:
    return _powershell(f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine")


def is_bot_web(cmdline: str) -> bool:
    """Dòng lệnh có dạng `... main.py ... web ...` (giao diện web của bot)."""
    tokens = cmdline.replace('"', " ").split()
    return any(t.lower().endswith("main.py") for t in tokens) and "web" in tokens


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
