"""Bot ONE với broker/engine giả: khối lượng theo % equity, SL, dry-run, dời SL, đóng lệnh trong ngày."""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from core.types import Direction
from execution.one_bot import OneBot
from playbook.live_engine import Decision
from playbook.orders import MARKET, Order
from risk.sizing import SymbolSpec

SPEC = SymbolSpec(point=0.01, tick_size=0.01, tick_value=0.1, volume_min=0.01, volume_step=0.01, volume_max=100)
T = pd.Timestamp("2026-11-23 10:15", tz="UTC")


class FakeBroker:
    def __init__(self, equity=100_000.0):
        self._equity, self.sent, self.modified, self.closed = equity, [], [], []
        self.open = {}

    def quote(self):
        return 3600.0, 3600.2

    def equity(self):
        return self._equity

    def symbol_spec(self):
        return SPEC

    def positions(self):
        return self.open

    def market_order(self, direction, volume, sl, tp, comment):
        self.sent.append((direction, volume, sl, tp, comment))
        self.open[1] = SimpleNamespace(ticket=1, price_open=3600.2, sl=sl)
        return 1

    def modify_sl(self, pos, sl):
        self.modified.append(sl)

    def round_price(self, price):
        return round(price, 2)

    def close_position(self, pos, comment="invalidation"):
        self.closed.append(pos.ticket)
        self.comment = comment

    def is_connected(self):
        return True

    def direction(self, pos):
        return Direction(getattr(pos, "d", 1))

    def closed_result(self, ticket):
        return SimpleNamespace(price=3610.0, time=T, profit=50.0, reason="market")


class FakeStore:
    def __init__(self, legs=()):
        self.legs, self.updates = list(legs), []

    def add_leg(self, row):
        self.legs.append(row)

    def open_legs(self):
        return [leg for leg in self.legs if leg.get("status") == "open"]

    def update_leg(self, ticket, **fields):
        self.updates.append((ticket, fields))


class FakeEngine:
    p = {"max_positions": 5, "risk_pct": 5.0, "risk_per_trade_money": 20}

    def __init__(self, level=None, exits=None):
        self.level, self.exits = level, exits or {}

    def deferred_exits(self, data):
        return self.exits

    def stop_distance(self, order, price):
        return order.sl_dist

    def trail_level(self, data, bars, tf, direction, entry_time):
        return self.level


class FakeJournal:
    def __init__(self, initial=100_000.0, realized=0.0):
        self.initial, self.realized = initial, realized

    def get_kv(self, key):
        return str(self.initial) if key == "live_initial_equity" else None

    def rows(self, sql, params=()):
        return [{"s": self.realized}]


def _bot(broker, store, engine, dry_run=False, share=1.0, journal=None):
    bot = OneBot.__new__(OneBot)
    bot._broker, bot._store, bot._engine, bot._dry_run = broker, store, engine, dry_run
    bot._share, bot._journal = share, journal or FakeJournal()
    bot.name, bot.bc, bot._run_id = "swing", {"comment": "ONE-SW"}, "r1"
    bot._charts, bot._base = None, None
    bot._chart = lambda *a, **k: None
    return bot


def _decision(sl_dist=30.0):
    order = Order("one_swing:flag@H4:202611231015:BUY", T, Direction.BUY, MARKET, sl_dist=sl_dist,
                  reasons=("flag H4",), meta={}, trail="hold_tf@H4")
    return Decision(order, None)


def test_open_sizes_by_equity_percent_and_sets_sl():
    broker, store = FakeBroker(), FakeStore()
    assert _bot(broker, store, FakeEngine())._open(_decision(), T, data=None)
    direction, volume, sl, tp, comment = broker.sent[0]
    # 5% × 100.000 = 5.000$; SL 30$ → 30 / 0.01 × 0.1 = 300$/lot → 16.66 lot làm tròn xuống
    assert direction == Direction.BUY and volume == pytest.approx(16.66) and tp is None
    assert sl == pytest.approx(3600.2 - 30.0) and comment.startswith("ONE-SW|flag@H4")
    assert store.legs[0]["trail"] == "H4" and store.legs[0]["initial_sl"] == pytest.approx(3570.2)


def test_dry_run_never_sends_orders():
    broker = FakeBroker()
    assert not _bot(broker, FakeStore(), FakeEngine(), dry_run=True)._open(_decision(), T, data=None)
    assert broker.sent == []


def _open_leg(**extra):
    return {"ticket": 1, "status": "open", "direction": 1, "opened_at": T.isoformat(), "trail": "H4",
            "setup_key": "k", "exit_at": None, **extra}


def test_manage_trails_stop_only_when_it_improves_and_is_behind_price():
    broker = FakeBroker()
    broker.open[1] = SimpleNamespace(ticket=1, sl=3570.0)
    _bot(broker, FakeStore([_open_leg()]), FakeEngine(level=3590.0))._manage(None, None, T)
    assert broker.modified == [3590.0]
    broker.modified.clear()
    _bot(broker, FakeStore([_open_leg()]), FakeEngine(level=3560.0))._manage(None, None, T)  # nới SL → bỏ qua
    assert broker.modified == [] and broker.closed == []
    _bot(broker, FakeStore([_open_leg()]), FakeEngine(level=3605.0))._manage(None, None, T)  # mức mới trên giá → đóng
    assert broker.closed == [1]


def test_manage_skips_trail_equal_to_current_sl_after_rounding():
    broker = FakeBroker()
    broker.open[1] = SimpleNamespace(ticket=1, sl=3590.0)
    # mức dời chỉ hơn SL hiện tại ở phần lẻ: MT5 sẽ trả 10025 No changes làm hỏng cả chu kỳ → bỏ qua
    _bot(broker, FakeStore([_open_leg()]), FakeEngine(level=3590.004))._manage(None, None, T)
    assert broker.modified == [] and broker.closed == []


def test_manage_closes_intraday_trade_at_exit_time():
    broker = FakeBroker()
    broker.open[1] = SimpleNamespace(ticket=1, sl=3570.0)
    leg = _open_leg(exit_at=(T - pd.Timedelta(minutes=1)).isoformat())
    _bot(broker, FakeStore([leg]), FakeEngine(level=3590.0))._manage(None, None, T)
    assert broker.closed == [1] and broker.modified == []


def test_manage_closes_on_signal_exit_found_after_entry():
    """Lệnh Ichimoku: giờ thoát (Tenkan cắt ngược Kijun) chỉ biết sau giờ vào → đóng khi tín hiệu đã có, ghi lý do."""
    broker = FakeBroker()
    broker.open[1] = SimpleNamespace(ticket=1, sl=3570.0)
    leg = _open_leg(trail=None, setup_key="one_swing_wave_tp:ichimoku@H4:202611221600:BUY")
    store = FakeStore([leg])
    _bot(broker, store, FakeEngine(exits={"other": T}))._manage(None, None, T)  # chưa cắt ngược → giữ
    assert broker.closed == []
    store = FakeStore([leg])
    _bot(broker, store, FakeEngine(exits={leg["setup_key"]: T - pd.Timedelta(minutes=5)}))._manage(None, None, T)
    assert broker.closed == [1] and broker.comment == "signal_exit"
    assert store.updates[0][1]["exit_reason"] == "signal_exit"


def test_risk_uses_bot_capital_share_plus_own_realized_pnl():
    broker, store = FakeBroker(), FakeStore()
    engine = FakeEngine()
    engine.p = {**engine.p, "risk_pct": 10.0}
    # phần vốn = 100.000 × 0,5 + 2.000 lãi đã chốt của bot = 52.000 → rủi ro 10% = 5.200$; SL 30$ = 300$/lot → 17,33 lot
    bot = _bot(broker, store, engine, share=0.5, journal=FakeJournal(100_000.0, 2_000.0))
    assert bot._open(_decision(), T, data=None)
    assert broker.sent[0][1] == pytest.approx(17.33)


class KVJournal:
    def __init__(self, trades=()):
        self.kv, self.trades = {"live_initial_equity": "100000"}, list(trades)

    def get_kv(self, key):
        return self.kv.get(key)

    def set_kv(self, key, value):
        self.kv[key] = value

    def rows(self, sql, params=()):
        if "SUM(pnl)" in sql:
            return [{"s": sum(t["pnl"] for t in self.trades)}]
        return list(self.trades)


def test_bot_settings_capital_override_counts_only_pnl_after_setting():
    from execution import bot_settings
    j = KVJournal([{"exit_time": "2026-11-01 10:00:00+00:00", "pnl": 500.0},
                   {"exit_time": "2026-11-28T10:00:00+00:00", "pnl": -100.0}])
    assert bot_settings.capital(j, 0.5, 0.0) == pytest.approx(50_400.0)      # 100k × 0.5 + 500 − 100
    bot_settings.save(j, 2000.0, 1.5, pd.Timestamp("2026-11-27", tz="UTC"))
    assert bot_settings.capital(j, 0.5, 0.0) == pytest.approx(1900.0)        # chỉ lệnh sau lúc đặt
    assert bot_settings.risk_pct(j, 10.0) == 1.5
    bot_settings.save(j, None, None, pd.Timestamp("2026-11-29", tz="UTC"), caps=[])
    assert bot_settings.risk_caps(j, [[500, 10]]) == []                      # [] = không chặn, khác mặc định
    bot_settings.save(j, None, None, pd.Timestamp("2026-11-29", tz="UTC"))
    assert bot_settings.risk_caps(j, [[500, 10]]) == [[500, 10]]             # None = theo playbook
    assert bot_settings.risk_pct(j, 10.0) == 10.0 and bot_settings.capital(j, 0.5, 0.0) == pytest.approx(50_400.0)
    with pytest.raises(ValueError):
        bot_settings.save(j, None, 80.0, pd.Timestamp("2026-11-29", tz="UTC"))


def test_close_manual_closes_own_open_leg_and_marks_reason():
    broker, store = FakeBroker(), FakeStore([_open_leg()])
    broker.open[1] = SimpleNamespace(ticket=1, sl=3570.0)
    bot = _bot(broker, store, FakeEngine())
    assert bot._close_manual(1) is None
    assert broker.closed == [1] and broker.comment == "manual" and store.updates == [(1, {"exit_reason": "manual"})]
    assert bot._close_manual(2) == "close_missing"                       # không phải lệnh mở của bot
    del broker.open[1]
    assert bot._close_manual(1) == "close_missing" and broker.closed == [1]   # vừa đóng trên MT5


def test_close_manual_dry_run_sends_nothing():
    broker = FakeBroker()
    broker.open[1] = SimpleNamespace(ticket=1, sl=3570.0)
    assert _bot(broker, FakeStore([_open_leg()]), FakeEngine(), dry_run=True)._close_manual(1) == "dry_run"
    assert broker.closed == []


def test_sync_keeps_manual_exit_reason():
    store, recorded = FakeStore([_open_leg(exit_reason="manual")]), []
    bot = _bot(FakeBroker(), store, FakeEngine())
    bot._record_trade = lambda leg, data: recorded.append(leg)
    bot._sync(None)
    assert recorded[0]["exit_reason"] == "manual" and store.updates[0][1]["exit_reason"] == "manual"


def test_serve_always_answers_and_removes_request(tmp_path):
    bot = _bot(FakeBroker(), FakeStore(), FakeEngine(), journal=KVJournal())
    req = tmp_path / "bot_swing.close.json"
    req.write_text('{"id": "a", "ticket": 1}', encoding="utf-8")
    assert bot._serve(req, "close_result", lambda r: None)
    assert not req.exists() and json.loads(bot._journal.kv["close_result"]) == {"id": "a", "ticket": 1, "ok": True,
                                                                                "reason": None}
    req.write_text('{"id": "b", "ticket": 1}', encoding="utf-8")
    assert not bot._serve(req, "close_result", lambda r: 1 / 0)
    assert json.loads(bot._journal.kv["close_result"])["reason"] == "request_error"


def test_limit_reason_blocks_stacking_until_same_direction_trade_is_protected(tmp_path):
    broker, engine = FakeBroker(), FakeEngine()
    engine.p = {**engine.p, "stacking": "protected"}
    bot = _bot(broker, FakeStore(), engine)
    bot._stop_file = tmp_path / "STOP"
    broker.open[1] = SimpleNamespace(ticket=1, price_open=3600.0, sl=3570.0)        # BUY còn rủi ro
    assert bot._limit_reason(T, _order(Direction.BUY)) == "same_direction_at_risk"
    assert bot._limit_reason(T, _order(Direction.SELL)) is None                             # ngược chiều không bị chặn
    broker.open[1].sl = 3600.0                                                      # đã dời về hòa vốn
    assert bot._limit_reason(T, _order(Direction.BUY)) is None
    engine.p["stacking"] = "none"
    assert bot._limit_reason(T, _order(Direction.BUY)) == "same_direction_open"


def _order(d, group=None, **kw):
    return Order(f"k:{d.name}:{group}", T, d, MARKET, sl_dist=30.0, meta={"group": group} if group else {}, **kw)


def test_separate_group_has_own_slot(tmp_path):
    broker, engine = FakeBroker(), FakeEngine()
    engine.p = {**engine.p, "max_positions": 1, "separate_groups": ["reversal"], "group_limits": {"reversal": 1}}
    store = FakeStore([{"ticket": 1, "status": "open", "meta": "{}"}])
    legs = store.legs
    bot = _bot(broker, store, engine)
    bot._stop_file = tmp_path / "STOP"
    broker.open[1] = SimpleNamespace(ticket=1, price_open=3600.0, sl=3570.0)          # 1 lệnh chính đang mở
    assert bot._limit_reason(T, _order(Direction.BUY)) == "max_open_trades"
    assert bot._limit_reason(T, _order(Direction.BUY, "reversal")) is None             # lệnh sóng: suất riêng
    legs.append({"ticket": 2, "status": "open", "meta": json.dumps({"group": "reversal"})})
    broker.open[2] = SimpleNamespace(ticket=2, price_open=3600.0, sl=3570.0)
    assert bot._limit_reason(T, _order(Direction.BUY, "reversal")) == "max_open_reversal"
    broker.open.pop(1)
    legs[0]["status"] = "closed"
    assert bot._limit_reason(T, _order(Direction.BUY)) is None                         # lệnh sóng không chiếm suất chính


def test_fixed_tp_and_max_hold_for_wave_orders():
    keep = Order("k:SELL:reversal", T, Direction.SELL, MARKET, sl_dist=30.0, tp_dist=120.0, max_hold=pd.Timedelta(days=40),
                 meta={"group": "reversal", "keep_tp": True})
    assert OneBot._take_profit(keep, 3600.0) == 3480.0
    assert OneBot._exit_at(keep, T) == (T + pd.Timedelta(days=40)).isoformat()
    trail = _order(Direction.BUY, tp_dist=120.0)                                       # gồng: biến thể đã bỏ TP
    assert OneBot._take_profit(trail, 3600.0) is None and OneBot._exit_at(trail, T) is None


# ---------- tin mạnh / spread: hoãn rồi vào khi ổn định ----------
class GuardJournal(KVJournal):
    def __init__(self):
        super().__init__()
        self.inserted, self.updated = [], []

    def insert(self, table, rows):
        self.inserted += rows

    def update(self, table, column, key, fields):
        self.updated.append((key, fields))


class DecideEngine(FakeEngine):
    def __init__(self, decisions):
        super().__init__()
        self.decisions = decisions

    def decide(self, data, since, force=None):
        return self.decisions


def _guard_bot(tmp_path, decisions=()):
    broker, journal = FakeBroker(), GuardJournal()
    bot = _bot(broker, FakeStore(), DecideEngine(list(decisions)), journal=journal)
    bot._stop_file, bot._cfg = tmp_path / "STOP", {}
    bot.bc = {"comment": "ONE-SW", "method": "one_swing"}
    bot._base = pd.DataFrame({"time": [T - pd.Timedelta(minutes=15)], "close_time": [T]})
    return bot, broker, journal


def _late(order, reason=None):
    from playbook.late_entry import LateCheck
    return LateCheck(order, reason, 3600.0, 3570.0, 3600.2, 0.0, T + pd.Timedelta(hours=48))


def test_guard_defers_signal_then_enters_when_clear(tmp_path):
    from news.guard import GuardBlock
    order = _decision().order
    bot, broker, journal = _guard_bot(tmp_path, [Decision(order, None)])
    guard = GuardBlock("news_window", "FOMC", None, T + pd.Timedelta(minutes=30))
    bot._enter(None, T, T, guard)
    assert broker.sent == [] and journal.inserted[0]["reject_reason"] == "news_window"
    assert [p["key"] for p in bot._pending()] == [order.key]
    bot._retry_pending(None, None, T, guard)                                  # vẫn đang chặn → chờ
    assert broker.sent == [] and len(bot._pending()) == 1
    bot._late_checks = lambda data, bars, now, before=None: [_late(order)]
    bot._retry_pending(None, None, T + pd.Timedelta(hours=1), None)          # hết chặn, còn hiệu lực → vào
    assert len(broker.sent) == 1 and bot._pending() == []
    assert journal.updated == [(order.key, {"accepted": 0, "reject_reason": "guard_delayed"})]
    assert bot._store.legs[0]["reasons"][-1].startswith("Vào sau khi hết hoãn (news_window)")


def test_pending_kept_only_for_temporary_reasons(tmp_path):
    from dataclasses import replace
    base = _decision().order
    chased, hit, gone = (replace(base, key=k) for k in ("chased", "hit", "gone"))
    bot, broker, _ = _guard_bot(tmp_path)
    bot._save_pending([{"key": o.key, "reason": "news_window", "at": T.isoformat()} for o in (chased, hit, gone)])
    bot._late_checks = lambda data, bars, now, before=None: [_late(chased, "late_chased"), _late(hit, "late_sl_hit")]
    bot._retry_pending(None, None, T, None)
    assert broker.sent == [] and [p["key"] for p in bot._pending()] == ["chased"]


def test_limit_reason_wins_over_guard(tmp_path):
    """Đủ suất lệnh → bỏ như thường (không hoãn), chỉ chặn tin/spread mới hoãn."""
    from news.guard import GuardBlock
    order = _decision().order
    bot, broker, journal = _guard_bot(tmp_path, [Decision(order, None)])
    bot._engine.p = {**bot._engine.p, "max_positions": 0}
    bot._enter(None, T, T, GuardBlock("spread_wide", "spread 80 point > 40"))
    assert journal.inserted[0]["reject_reason"] == "max_open_trades" and bot._pending() == []


def test_max_positions_set_on_web_overrides_playbook(tmp_path):
    from execution import bot_settings
    broker, engine, journal = FakeBroker(), FakeEngine(), KVJournal()
    engine.p = {**engine.p, "max_positions": 1}
    bot = _bot(broker, FakeStore([{"ticket": 1, "status": "open", "meta": "{}"}]), engine, journal=journal)
    bot._stop_file = tmp_path / "STOP"
    broker.open[1] = SimpleNamespace(ticket=1, price_open=3600.0, sl=3570.0)
    assert bot._limit_reason(T, _order(Direction.BUY)) == "max_open_trades"
    bot_settings.save(journal, None, None, T, positions=2)                       # đặt tay trên web: 2 lệnh
    assert bot_settings.max_positions(journal, 1) == 2
    assert bot._limit_reason(T, _order(Direction.BUY)) is None
    bot_settings.save(journal, None, None, T)                                    # về mặc định → playbook
    assert bot._limit_reason(T, _order(Direction.BUY)) == "max_open_trades"
    with pytest.raises(ValueError):
        bot_settings.save(journal, None, None, T, positions=0)


def test_restart_on_processed_bar_refreshes_guard_status_without_rescanning():
    """Bot vừa bật lại trên nến đã xử lý: tính ngay chặn/hoãn/vào trễ (config mới), không quét tín hiệu lại."""
    calls = []
    bot = OneBot.__new__(OneBot)
    bot.bc, bot._status_ready = {"base_tf": "M15", "signal_days": 400, "experience_refresh_hours": 24}, False
    bot._refresh_base = lambda now: pd.DataFrame({"time": [T - pd.Timedelta(minutes=15)], "close_time": [T]})
    bot._store = SimpleNamespace(last_bar=lambda: T.isoformat(), set_last_bar=lambda v: calls.append("set_last_bar"))
    bot._broker = SimpleNamespace(ensure_allowed=lambda: None)
    bot._engine = SimpleNamespace(needs_refresh=lambda now, h: False, market=lambda df, tf, now: (None, None))
    for name in ("_sync", "_refresh_bias", "_manage", "_enter", "_retry_pending", "_publish_guard", "_publish_late"):
        setattr(bot, name, lambda *a, _n=name, **k: calls.append(_n))
    bot._news_events, bot._guard, bot._late_checks = (lambda now: []), (lambda now, ev: None), (lambda *a: [])
    bot.cycle(T)
    assert calls == ["_retry_pending", "_publish_guard", "_publish_late", "set_last_bar"]
    calls.clear()
    bot.cycle(T)                                    # cùng nến, đã tính → không làm gì
    assert calls == []


def test_dismissed_signal_not_listed_and_not_auto_entered(tmp_path):
    from execution import late_dismiss
    order = _decision().order
    bot, broker, journal = _guard_bot(tmp_path)
    bot._save_pending([{"key": order.key, "reason": "spread_wide", "at": T.isoformat()}])
    late_dismiss.dismiss(journal, order.key, (T + pd.Timedelta(hours=48)).isoformat(), T)
    bot._late_checks = lambda data, bars, now, before=None: [_late(order)]
    bot._retry_pending(None, None, T, None)                        # hết chặn nhưng người dùng đã bỏ qua → không vào
    assert broker.sent == [] and bot._pending() == []
    bot._publish_late([_late(order)], T)
    assert json.loads(journal.get_kv("late_candidates"))["items"] == []


def test_late_list_hides_direction_blocked_by_manual_bias(tmp_path):
    """Đang ép BUY (chặn SELL) → tín hiệu SELL bị lỡ không hiện "còn vào được" (bấm vào cũng bị manual_bias)."""
    from execution import manual_bias
    buy = _decision().order
    sell = _order(Direction.SELL)
    bot, _, journal = _guard_bot(tmp_path)
    bot._base = bot._base.assign(close=3600.0)
    manual_bias.save(journal, [manual_bias.new_item(None, T - pd.Timedelta(hours=1), hours=24, force="BUY", risk_ack=True)])
    bot._publish_late([_late(buy), _late(sell)], T)
    assert [i["direction"] for i in json.loads(journal.get_kv("late_candidates"))["items"]] == ["BUY"]


def test_open_min_lot_only_within_max_risk_option():
    from execution import bot_settings
    j = KVJournal()
    bot_settings.save(j, 100.0, None, T)                       # vốn bot 100$, rủi ro 5% = 5$
    broker, store = FakeBroker(), FakeStore()
    bot = _bot(broker, store, FakeEngine(), journal=j)
    loss = SPEC.money(100.0, SPEC.volume_min)                  # lỗ tại SL 100$ với lot tối thiểu
    assert loss > 5.0 and not bot._open(_decision(sl_dist=100.0), T, data=None) and broker.sent == []
    bot_settings.save(j, 100.0, None, T, min_lot=loss - 0.01)  # mức tối đa thấp hơn lỗ → vẫn bỏ
    assert not bot._open(_decision(sl_dist=100.0), T, data=None)
    bot_settings.save(j, 100.0, None, T, min_lot=loss)         # % vốn 100$ = đúng số tiền lỗ → vào lot tối thiểu
    assert bot._open(_decision(sl_dist=100.0), T, data=None)
    assert broker.sent[0][1] == SPEC.volume_min and "Vào lot tối thiểu" in store.legs[0]["reasons"][-1]
    with pytest.raises(ValueError):
        bot_settings.save(j, None, None, T, min_lot=80.0)
