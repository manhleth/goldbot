"""Kiểm tra + sửa máy chạy bot trong một lần (`python main.py doctor [--fix]`; setup.bat gọi bản --fix).

Kiểm tra: MT5 (nối server, Algo Trading), tài khoản (loại, quyền giao dịch tự động), symbol vàng của broker (tên,
thông số, spread so với ngưỡng chặn), lịch sử cache bot cần, web + bot đang chạy (đúng code/config mới chưa, nhịp,
lỗi gần nhất). --fix: ghi tên symbol vào config.local.yaml, tải lại lịch sử thiếu/cũ, dừng web + bot đang chạy để
setup.bat / start_all.bat bật lại bằng code + config mới.
"""
from __future__ import annotations

import json
import re
import subprocess
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import load_config, local_path, save_local
from core.mt5_client import broker_symbol, connect, find_symbol, initialize, tradable_symbols
from core.timeframes import tf_delta
from data.history import load_csv, long_path, save_long, spec_path

MARKS = {"ok": "[OK]", "warn": "[! ]", "fail": "[X ]"}
LOG_LINE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")  # đầu dòng log mới (main._setup_logging)


@dataclass(frozen=True, slots=True)
class Check:
    level: str   # ok | warn | fail (fail = chưa chạy được, dừng trước khi bật bot)
    name: str
    detail: str

    def line(self) -> str:
        return f"{MARKS[self.level]} {self.name}: {self.detail}"


@dataclass(frozen=True, slots=True)
class MT5Facts:
    terminal: Any
    account: Any | None
    demo: bool
    names: list[str]
    symbol: str | None   # tên vàng giao dịch được ở broker
    info: Any | None     # symbol_info
    tick: Any | None


@dataclass(frozen=True, slots=True)
class HistoryFile:
    tf: str
    path: Path
    max_age: pd.Timedelta
    min_span: pd.Timedelta | None


# ---------- đọc trạng thái ----------
def read_mt5(cfg: dict) -> MT5Facts:
    """Đọc MT5 một lần bằng kết nối riêng của tiến trình này (không ảnh hưởng web/bot)."""
    mt5 = initialize(cfg)
    try:
        names = tradable_symbols(mt5)
        current = broker_symbol(cfg)
        symbol = current if current in names else find_symbol(names, cfg["mt5"]["symbol_aliases"])
        if symbol is not None:
            mt5.symbol_select(symbol, True)
        account = mt5.account_info()
        demo = account is not None and account.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO
        return MT5Facts(mt5.terminal_info(), account, demo, names, symbol,
                        mt5.symbol_info(symbol) if symbol else None, mt5.symbol_info_tick(symbol) if symbol else None)
    finally:
        mt5.shutdown()


def history_files(cfg: dict) -> list[HistoryFile]:
    bc = cfg["bot_common"]
    base = bc["base_tf"]
    return [HistoryFile(base, Path(bc["cache_file"]), tf_delta(base) * bc["fetch_bars"],
                        pd.Timedelta(days=bc["history_days"])),
            HistoryFile("D1", long_path(Path(cfg["data"]["cache_dir"]), cfg["symbol"], "D1"),
                        pd.Timedelta(days=bc["d1_long_max_age_days"]), None)]


def _git_head(root: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%h %cd", "--date=format:%d/%m %H:%M"],
                             capture_output=True, text=True, timeout=10, check=False).stdout.strip()
    except OSError:
        return "không có git"
    return out or "không rõ"


def _kv(journal: str, key: str) -> str | None:
    from journal.db import Journal

    if not Path(journal).exists():
        return None
    with Journal(journal) as db:
        return db.get_kv(key)


def _last_error(log_file: Path, lines: int = 400) -> str | None:
    if not log_file.exists():
        return None
    with open(log_file, encoding="utf-8", errors="replace") as fh:
        return last_error(fh.readlines()[-lines:])


def last_error(lines: list[str]) -> str | None:
    """Dòng ERROR/CRITICAL cuối + nguyên nhân (dòng cuối traceback ngay sau nó, nếu có)."""
    marks = [i for i, ln in enumerate(lines) if " ERROR " in ln or " CRITICAL " in ln]
    if not marks:
        return None
    head, cause = lines[marks[-1]].strip(), None
    for ln in lines[marks[-1] + 1:]:
        if LOG_LINE.match(ln):
            break
        cause = ln.strip() or cause
    return f"{head} → {cause}" if cause else head


def _web_status(port: int) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=20) as resp:
            return json.load(resp)
    except (OSError, ValueError):
        return None


# ---------- đánh giá (thuần) ----------
def terminal_checks(f: MT5Facts) -> list[Check]:
    t = f.terminal
    return [
        Check("ok" if t.connected else "fail", "MT5",
              f"{t.company} — {t.path}" + ("" if t.connected else " — CHƯA nối được server broker (mạng / đăng nhập)")),
        Check("ok" if t.trade_allowed else "warn", "Algo Trading",
              "đang bật" if t.trade_allowed else "đang TẮT — bấm nút Algo Trading trên MT5, không thì bot không đặt được lệnh"),
    ]


def account_checks(f: MT5Facts, cfg: dict) -> list[Check]:
    a = f.account
    if a is None:
        return [Check("fail", "Tài khoản", "MT5 chưa đăng nhập tài khoản nào — đăng nhập rồi chạy lại")]
    kind = "DEMO" if f.demo else "TÀI KHOẢN THẬT (tiền thật)"
    checks = [Check("ok", "Tài khoản", f"{a.login} @ {a.server} — {kind}, {a.balance:,.2f} {a.currency}, "
                                       f"đòn bẩy 1:{a.leverage}")]
    if not f.demo and cfg["account"]["require_demo"]:
        checks.append(Check("fail", "Loại tài khoản", "account.require_demo: true — bot chỉ chạy tài khoản demo"))
    if a.equity <= 0:
        checks.append(Check("warn", "Vốn", f"equity {a.equity:,.2f} {a.currency} — nạp tiền thì bot mới vào được lệnh"))
    if not (a.trade_allowed and a.trade_expert):
        checks.append(Check("warn", "Quyền giao dịch", "broker không cho tài khoản này giao dịch tự động — bot không "
                                                        "đặt được lệnh"))
    return checks


def symbol_checks(f: MT5Facts, cfg: dict) -> list[Check]:
    if f.symbol is None:
        return [Check("fail", "Symbol vàng", f"không thấy ({', '.join(cfg['mt5']['symbol_aliases'])} …) trong "
                                             f"{len(f.names)} symbol giao dịch được — ghi tên đúng vào mt5.symbol "
                                             "của config.local.yaml")]
    i = f.info
    checks = [Check("ok", "Symbol vàng", f"{f.symbol} — {i.digits} số lẻ, hợp đồng {i.trade_contract_size:g}, "
                                         f"lot {i.volume_min:g}–{i.volume_max:g} bước {i.volume_step:g}")]
    if f.symbol != broker_symbol(cfg):
        checks.append(Check("fail", "Tên symbol trong config", f"đang là {broker_symbol(cfg)}, broker dùng {f.symbol}"
                                                               " — chạy với --fix để ghi config.local.yaml"))
    guard = cfg["bot_common"]["news_guard"]
    if f.tick is not None and f.tick.ask > 0 and guard.get("enabled") and i.point:
        spread, limit = round((f.tick.ask - f.tick.bid) / i.point), guard.get("max_spread_points")
        wide = limit is not None and spread > limit
        tip = (" → bot hoãn mọi lệnh khi spread vượt ngưỡng (bot_common.news_guard.max_spread_points)" if wide else "")
        checks.append(Check("warn" if wide else "ok", "Spread", f"{spread} point lúc kiểm tra, "
                            f"{'không chặn theo spread' if limit is None else f'ngưỡng chặn {limit}'}{tip}"))
    return checks


def history_check(h: HistoryFile, frame: pd.DataFrame | None, now: pd.Timestamp) -> Check:
    name = f"Lịch sử {h.tf}"
    if frame is None or frame.empty:
        return Check("fail", name, f"chưa có {h.path} — chạy với --fix để tải từ MT5")
    first, last = frame["time"].iat[0], frame["time"].iat[-1]
    span = f"{first:%d/%m/%Y} → {last:%d/%m/%Y %H:%M} UTC ({len(frame)} nến)"
    if now - last > h.max_age:
        return Check("warn", name, f"{span} — cũ quá {h.max_age.days} ngày, chạy với --fix để tải lại")
    if h.min_span is not None and now - first < h.min_span:
        return Check("warn", name, f"{span} — ngắn hơn {h.min_span.days} ngày bot cần: tăng Tools > Options > Charts >"
                                   " Max bars in chart rồi chạy lại --fix")
    return Check("ok", name, span)


def web_check(status: dict | None, cfg: dict) -> Check:
    port = cfg["web"]["port"]
    if status is None:
        return Check("warn", "Web", f"không chạy ở cổng {port}")
    mt5 = status.get("mt5") or {}
    state = "MT5 đã nối" if mt5.get("connected") else f"MT5 CHƯA nối ({mt5.get('error')})"
    if status.get("symbol") != broker_symbol(cfg) or "require_demo" not in status:
        return Check("warn", "Web", f"cổng {port}, {state} — đang chạy code/config cũ (symbol {status.get('symbol')}),"
                                    " cần khởi động lại")
    return Check("ok" if mt5.get("connected") else "warn", "Web", f"cổng {port}, {state}")


def bot_check(name: str, running: bool, started: pd.Timestamp | None, heartbeat: str | None, error: str | None,
              now: pd.Timestamp, stale: pd.Timedelta) -> Check:
    tip = f" — lỗi gần nhất: {error}" if error else ""
    if not running:
        return Check("warn", f"Bot {name}", f"đang dừng{tip}")
    beat = pd.Timestamp(heartbeat) if heartbeat else None
    if beat is not None and now - beat <= stale:
        return Check("ok", f"Bot {name}", f"đang chạy, nhịp {beat.tz_convert(None):%d/%m %H:%M} UTC")
    if started is not None and (beat is None or beat < started) and now - started <= stale:
        return Check("ok", f"Bot {name}", "vừa khởi động, đang chạy chu kỳ đầu")
    return Check("warn", f"Bot {name}", f"KHÔNG PHẢN HỒI (nhịp cuối {heartbeat or 'chưa có'}){tip}")


# ---------- sửa ----------
def download_history(cfg: dict, files: list[HistoryFile], now: pd.Timestamp) -> list[Check]:
    from data.mt5_source import MT5Source

    mt5 = connect(cfg)
    try:
        source = MT5Source(mt5, broker_symbol(cfg), cfg["data"]["server_time"])
        spec = spec_path(Path(cfg["data"]["cache_dir"]), cfg["symbol"])
        starts = {h.tf: pd.Timestamp(cfg["data"]["long_history_from"][h.tf], tz="UTC") for h in files}
        return [_download(source, h, spec, starts[h.tf], now, cfg["data"]["fetch_chunk_bars"]) for h in files]
    finally:
        mt5.shutdown()


def _download(source, h: HistoryFile, spec: Path, start: pd.Timestamp, now: pd.Timestamp, chunk: int) -> Check:
    from data.mt5_source import DataError

    try:
        return Check("ok", f"Sửa: tải lịch sử {h.tf}", f"{len(save_long(source, h.path, spec, h.tf, start, now, chunk))}"
                                                       f" nến → {h.path}")
    except DataError as exc:
        return Check("fail", f"Sửa: tải lịch sử {h.tf}", str(exc))


def stop_running(root: Path, config_path: Path, cfg: dict) -> list[Check]:
    """Dừng êm các bot (lệnh đang mở giữ SL trên MT5) rồi tắt web đang nghe cổng của bot."""
    from execution.one_bot import bot_shutdown_file
    from ops.procs import command_line, is_bot_web, kill_tree, port_owner
    from web.services.processes import ManagedProcess

    done = []
    for name in cfg["bots"]:
        proc = ManagedProcess(f"bot_{name}", root, config_path)
        if proc.is_running():
            proc.stop(bot_shutdown_file(root, name), timeout=cfg["bot_common"]["request_timeout_seconds"])
            done.append(Check("ok", "Sửa: dừng bot", f"{name} (bật lại ngay sau đây)"))
    port = cfg["web"]["port"]
    pid = port_owner(port)
    if pid is not None:
        cmdline = command_line(pid)
        if is_bot_web(cmdline):
            kill_tree(pid)
            done.append(Check("ok", "Sửa: dừng web", f"pid {pid} (bật lại ngay sau đây)"))
        else:
            done.append(Check("fail", "Web", f"cổng {port} đang bị chương trình khác dùng (pid {pid}: {cmdline[:120]})"))
    return done


# ---------- chạy ----------
def run(root: Path, config_path: Path, fix: bool, out: Callable[[str], None] = print) -> int:
    """In từng mục kiểm tra; trả 1 nếu còn lỗi chặn (không nên bật bot), 0 nếu chạy được."""
    from web.services.processes import ManagedProcess

    failed = False

    def report(checks: list[Check]) -> None:
        nonlocal failed
        for check in checks:
            failed |= check.level == "fail"
            out(check.line())

    now = pd.Timestamp.now(tz="UTC")
    cfg = load_config(config_path)
    local = local_path(config_path)
    report([Check("ok", "Code", _git_head(root)),
            Check("ok", "Config", f"{config_path.name}" + (f" + {local.name}" if local.exists() else "")
                  + f", symbol MT5 {broker_symbol(cfg)}, require_demo {cfg['account']['require_demo']}")])

    try:
        facts = read_mt5(cfg)
    except ConnectionError as exc:
        facts = None
        report([Check("fail", "MT5", f"{exc} — mở MT5, đăng nhập rồi chạy lại")])
    if facts is not None:
        if fix and facts.symbol is not None and facts.symbol != broker_symbol(cfg):
            save_local(config_path, {"mt5": {"symbol": facts.symbol}})
            cfg = load_config(config_path)
            report([Check("ok", "Sửa: symbol", f"ghi mt5.symbol: {facts.symbol} vào {local.name}")])
        report(terminal_checks(facts) + account_checks(facts, cfg) + symbol_checks(facts, cfg))

    files = history_files(cfg)
    frames = {h.tf: load_csv(h.path, h.tf) if h.path.exists() else None for h in files}
    checks = {h.tf: history_check(h, frames[h.tf], now) for h in files}
    stale = [h for h in files if checks[h.tf].level != "ok"]
    if fix and stale and facts is not None and facts.symbol is not None and not failed:
        report(download_history(cfg, stale, now))
        checks.update({h.tf: history_check(h, load_csv(h.path, h.tf), now) for h in stale})
    report(list(checks.values()))

    beat_limit = tf_delta(cfg["bot_common"]["base_tf"]) * 2 + pd.Timedelta(minutes=5)
    report([web_check(_web_status(cfg["web"]["port"]), cfg)])
    for name, bot in cfg["bots"].items():
        proc = ManagedProcess(f"bot_{name}", root, config_path)
        started = (pd.Timestamp(proc.pid_file.stat().st_mtime, unit="s", tz="UTC")
                   if proc.pid_file.exists() else None)
        report([bot_check(name, proc.is_running(), started, _kv(bot["journal"], "heartbeat"),
                          _last_error(root / "logs" / f"bot_{name}.log"), now, beat_limit)])

    if failed:
        out("=> CHƯA CHẠY ĐƯỢC: sửa các mục [X ] ở trên rồi chạy lại.")
        return 1
    if fix:
        report(stop_running(root, config_path, cfg))
    return 1 if failed else 0
