from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from ops.doctor import (HistoryFile, MT5Facts, account_checks, bot_check, history_check, symbol_checks,
                        terminal_checks, web_check)
from ops.procs import is_bot_web

NOW = pd.Timestamp("2026-12-15 10:00", tz="UTC")


def _facts(demo=True, symbol="XAUUSD", spread=0.15, trade_allowed=True, expert=True, equity=100.0):
    terminal = SimpleNamespace(connected=True, trade_allowed=trade_allowed, company="Broker", path="C:/MT5")
    account = SimpleNamespace(login=1, server="S", balance=equity, equity=equity, currency="USD", leverage=500,
                              trade_allowed=True, trade_expert=expert)
    info = SimpleNamespace(digits=2, point=0.01, trade_contract_size=100.0, volume_min=0.01, volume_max=100.0,
                           volume_step=0.01)
    tick = SimpleNamespace(bid=3600.0, ask=3600.0 + spread)
    return MT5Facts(terminal, account, demo, [symbol] if symbol else [], symbol, info if symbol else None,
                    tick if symbol else None)


def _levels(checks):
    return {c.name: c.level for c in checks}


def test_algo_trading_off_warns_and_real_account_fails_only_when_demo_required(cfg):
    assert _levels(terminal_checks(_facts(trade_allowed=False)))["Algo Trading"] == "warn"
    cfg["account"]["require_demo"] = False
    assert all(c.level == "ok" for c in account_checks(_facts(demo=False), cfg))
    cfg["account"]["require_demo"] = True
    assert _levels(account_checks(_facts(demo=False), cfg))["Loại tài khoản"] == "fail"
    assert _levels(account_checks(_facts(expert=False), cfg))["Quyền giao dịch"] == "warn"
    assert _levels(account_checks(_facts(equity=0.0), cfg))["Vốn"] == "warn"


def test_last_error_adds_traceback_cause():
    from ops.doctor import last_error

    lines = ["2026-12-15 00:12:13,968 ERROR execution.one_bot: [swing] Lỗi chu kỳ, sẽ kết nối lại\n",
             "Traceback (most recent call last):\n", '  File "x.py", line 1, in f\n',
             "ConnectionError: Không chọn được symbol XAUUSD\n",
             "2026-12-15 00:13:00,000 INFO execution.one_bot: [swing] ok\n"]
    assert last_error(lines).endswith("→ ConnectionError: Không chọn được symbol XAUUSD")
    assert last_error(lines[:1]) == lines[0].strip()
    assert last_error(lines[4:]) is None


def test_symbol_mismatch_fails_and_wide_spread_warns(cfg):
    cfg["bot_common"]["news_guard"]["max_spread_points"] = 40
    levels = _levels(symbol_checks(_facts(symbol="GOLDmicro", spread=0.55), cfg))
    assert levels["Tên symbol trong config"] == "fail"
    assert levels["Spread"] == "warn"  # 55 point > ngưỡng 40
    cfg["mt5"]["symbol"] = "GOLDmicro"
    assert all(c.level == "ok" for c in symbol_checks(_facts(symbol="GOLDmicro"), cfg))
    assert _levels(symbol_checks(_facts(symbol=None), cfg))["Symbol vàng"] == "fail"
    cfg["bot_common"]["news_guard"]["max_spread_points"] = None
    spread = [c for c in symbol_checks(_facts(symbol="GOLDmicro", spread=5.0), cfg) if c.name == "Spread"][0]
    assert spread.level == "ok" and "không chặn" in spread.detail


def test_history_missing_stale_or_short():
    h = HistoryFile("M15", Path("x.csv"), pd.Timedelta(days=20), pd.Timedelta(days=1100))
    times = pd.date_range("2015-01-01", "2026-12-15 09:45", freq="15min", tz="UTC")
    assert history_check(h, None, NOW).level == "fail"
    assert history_check(h, pd.DataFrame({"time": times}), NOW).level == "ok"
    assert history_check(h, pd.DataFrame({"time": times[times < "2026-11-01"]}), NOW).level == "warn"
    assert history_check(h, pd.DataFrame({"time": times[times > "2025-06-01"]}), NOW).level == "warn"


def test_web_running_old_code_is_flagged(cfg):
    fresh = {"symbol": "XAUUSD", "require_demo": False, "mt5": {"connected": True}}
    assert web_check(fresh, cfg).level == "ok"
    assert "code/config cũ" in web_check({"symbol": "XAUUSD", "mt5": {"connected": False}}, cfg).detail
    assert web_check(None, cfg).level == "warn"


def test_bot_states():
    stale = pd.Timedelta(minutes=35)
    beat = (NOW - pd.Timedelta(minutes=10)).isoformat()
    assert bot_check("swing", True, None, beat, None, NOW, stale).level == "ok"
    started = NOW - pd.Timedelta(minutes=2)
    assert "vừa khởi động" in bot_check("swing", True, started, None, None, NOW, stale).detail
    old = bot_check("day", True, NOW - pd.Timedelta(hours=3), "2026-12-14T00:00:00+00:00", "ERROR x", NOW, stale)
    assert old.level == "warn" and "lỗi gần nhất: ERROR x" in old.detail
    assert bot_check("day", False, None, None, None, NOW, stale).detail == "đang dừng"


def test_is_bot_web_matches_only_web_command():
    assert is_bot_web('"C:\\Py\\pythonw.exe" main.py web --no-browser')
    assert is_bot_web("D:\\gold-bot\\.venv\\Scripts\\python.exe D:\\gold-bot\\main.py --config x.yaml web")
    assert not is_bot_web("python.exe D:\\gold-bot\\main.py --config x.yaml bot --name swing")
    assert not is_bot_web("node server.js web")
