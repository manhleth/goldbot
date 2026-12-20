"""Bot live phương pháp ONE trên MT5 (demo, hoặc cả tài khoản thật nếu `account.require_demo: false`): mỗi bot một tiến trình, magic + journal riêng, chạy song song được.

Chu kỳ (mỗi khi nến khung gốc đóng):
1. cập nhật nến khung gốc (cache lịch sử + MT5), bỏ nến khung lớn chưa đóng;
2. làm mới kinh nghiệm (trade nháp lịch sử) theo chu kỳ `experience_refresh_hours`;
3. đồng bộ lệnh đã đóng → journal trades (+ chart lý do có điểm thoát);
4. quản lý lệnh mở: đóng lệnh trong ngày khi tới giờ, dời SL theo đỉnh/đáy khung mẫu hình (chỉ siết);
5. tín hiệu mới → lọc (hướng channel, kinh nghiệm, số lệnh, STOP) → lệnh market có SL, ghi lý do + chart;
6. tín hiệu bị lỡ còn hiệu lực (playbook/late_entry.py) → kv `late_candidates`; người dùng bấm "Vào lệnh" trên web →
   web ghi file yêu cầu `run/bot_<tên>.late.json` → bot kiểm tra lại ngay với giá hiện tại rồi mới vào, trả kết quả
   vào kv `late_result`.
7. đóng tay: người dùng bấm "Đóng" ở bảng lệnh mở → web ghi `run/bot_<tên>.close.json` → bot đóng lệnh, trả kết quả vào
   kv `close_result`, ghi trade với lý do thoát `manual`.
8. tin mạnh / spread (news/guard.py, `bot_common.news_guard`): tín hiệu gặp cửa sổ tin, thị trường chưa ổn định sau tin
   hoặc spread quá rộng → hoãn (kv `guard_pending`); hết chặn thì vào nếu còn hiệu lực theo đúng quy tắc vào trễ
   (playbook/late_entry.py), lý do `guard_delayed`. Trạng thái chặn + tin kế tiếp → kv `news_guard` cho web.
Mọi lệnh đi qua MT5Broker._send → kiểm tra tài khoản (`ensure_allowed`) trước mỗi lệnh.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import replace
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

from core.mt5_client import broker_symbol
from core.types import Direction
from data.history import load_csv
from data.mt5_source import MT5Source
from execution.live import seconds_until_next_close
from execution.live_store import LiveStore
from execution import bot_settings, late_dismiss, manual_bias
from execution.mt5_broker import BrokerError, DemoAccountRequired, MT5Broker
from journal.db import Journal
from news.calendar import build_calendar
from news.guard import GUARD_REASONS, GuardBlock, news_block, spread_block, upcoming
from news.models import NewsEvent
from news.store import NewsStore
from playbook import chart_svg
from playbook.late_entry import LateCheck
from playbook.orders import Order
from playbook.live_engine import Decision, Force, OneEngine
from playbook.portfolio import stack_reason
from playbook.runner import load_playbook, signal_row
from playbook.simulator import Outcome
from risk.management import improves, trading_date
from risk.sizing import capped, capped_risk, lot_size

log = logging.getLogger(__name__)

# tín hiệu đang hoãn vẫn chờ khi kiểm tra lại gặp các lý do tạm thời này; lý do khác → bỏ (như tín hiệu thường)
RETRY_REASONS = (*GUARD_REASONS, "late_not_filled", "late_chased")


def bot_shutdown_file(root: Path, name: str) -> Path:
    return root / "run" / f"bot_{name}.shutdown"


def bot_late_file(root: Path, name: str) -> Path:
    """Yêu cầu vào lệnh trễ từ web: {"id": ..., "key": setup_key}."""
    return root / "run" / f"bot_{name}.late.json"


def bot_close_file(root: Path, name: str) -> Path:
    """Yêu cầu đóng tay một lệnh từ web: {"id": ..., "ticket": ...}."""
    return root / "run" / f"bot_{name}.close.json"


class OneBot:
    def __init__(self, cfg: dict, name: str, connect: Callable[[dict], Any], root: Path, dry_run: bool = False) -> None:
        self._cfg = cfg
        self._dry_run = dry_run  # chạy đủ quy trình nhưng không gửi lệnh (kiểm tra an toàn)
        self.name = name
        self.bc = {**cfg["bot_common"], **cfg["bots"][name]}
        self._root = root
        self._connect = connect
        self._pb = load_playbook(root / self.bc["playbook"])
        self._journal = Journal(self.bc["journal"])
        self._store = LiveStore(self._journal)
        self._news = NewsStore(cfg["news"]["db"])
        self._broker: MT5Broker | None = None
        self._source: MT5Source | None = None
        self._engine: OneEngine | None = None
        self._base: pd.DataFrame | None = None
        self._stop_file = root / cfg["live"]["stop_file"]
        self._shutdown = bot_shutdown_file(root, name)
        self._late_file = bot_late_file(root, name)
        self._close_file = bot_close_file(root, name)
        self._skew_warned = False
        self._status_ready = False  # đã tính trạng thái chặn / tín hiệu hoãn / vào trễ ở lần chạy này chưa
        self._charts = Path(self.bc["journal"]).parent / "charts" / f"live_{name}"
        p = {**self._pb["common"], **self._pb["methods"][self.bc["method"]]}
        self._share = float(p.get("capital_share", 1.0))
        self._run_id = self._journal.create_run("live", {**cfg, "bot": self.bc, "playbook": p})

    # ---------- kết nối & dữ liệu ----------
    def _ensure(self) -> MT5Broker:
        if self._broker is not None and self._broker.is_connected():
            return self._broker
        mt5 = self._connect(self._cfg)
        conn = self._cfg["mt5"]
        broker = MT5Broker(mt5, broker_symbol(self._cfg), self.bc["magic"], conn["deviation_points"],
                           self._cfg["data"]["server_time"], self._cfg["account"]["require_demo"])
        broker.ensure_allowed()
        if self._journal.get_kv("live_initial_equity") is None:
            self._journal.set_kv("live_initial_equity", str(broker.equity()))
        self._journal.set_kv("capital_share", str(self._share))
        self._broker, self._source = broker, MT5Source(mt5, broker_symbol(self._cfg), self._cfg["data"]["server_time"])
        self._engine = OneEngine(self._cfg, self._pb, self.bc["method"], self.bc["variant"], broker.symbol_spec())
        kind = "DEMO" if broker.is_demo() else "TÀI KHOẢN THẬT (tiền thật)"
        log.log(logging.INFO if broker.is_demo() else logging.WARNING, "[%s] Đã kết nối MT5 %s, magic %s, phương pháp %s",
                self.name, kind, self.bc["magic"], self.bc["method"])
        return broker

    def _refresh_base(self, now: pd.Timestamp) -> pd.DataFrame:
        tf = self.bc["base_tf"]
        if self._base is None:
            cache = Path(self.bc["cache_file"])
            self._base = load_csv(cache, tf) if cache.exists() else None
        fresh = self._source.fetch_last(tf, self.bc["fetch_bars"], now)
        merged = fresh if self._base is None else pd.concat([self._base, fresh])
        merged = merged.drop_duplicates("time", keep="last").sort_values("time")
        keep = now - pd.Timedelta(days=self.bc["history_days"])
        self._base = merged[merged["time"] >= keep].reset_index(drop=True)
        return self._base

    # ---------- vòng lặp ----------
    def run_forever(self) -> None:
        self._shutdown.unlink(missing_ok=True)
        # trạng thái chặn của lần chạy trước có thể sai với config mới; chu kỳ (nến M15 đóng) kế tiếp ghi lại
        self._journal.set_kv("news_guard", "null")
        backoff = self._cfg["live"]["reconnect_backoff_seconds"]
        failures = 0
        while True:
            try:
                self._ensure()
                self.cycle(self._now())
                self._journal.set_kv("heartbeat", pd.Timestamp.now(tz="UTC").isoformat())
                failures = 0
                wait = seconds_until_next_close(self._now(), self.bc["base_tf"],
                                                self.bc["poll_delay_seconds"])
            except DemoAccountRequired:
                raise
            except Exception:  # noqa: BLE001 — giữ bot sống qua lỗi mạng/terminal
                log.exception("[%s] Lỗi chu kỳ, sẽ kết nối lại", self.name)
                self._broker = None
                wait = backoff[min(failures, len(backoff) - 1)]
                failures += 1
            if self._sleep(wait):
                self._shutdown.unlink(missing_ok=True)
                log.info("[%s] Dừng theo yêu cầu (lệnh đang mở vẫn giữ SL trên MT5).", self.name)
                return

    def _now(self) -> pd.Timestamp:
        """Giờ tham chiếu theo tick server (data/mt5_source.server_now); cảnh báo một lần nếu đồng hồ máy lệch."""
        local = pd.Timestamp.now(tz="UTC")
        if self._source is None:
            return local
        clock = self.bc["clock"]
        now = self._source.server_now(local, pd.Timedelta(seconds=clock["max_skew_seconds"]))
        skew = (local - now).total_seconds()
        if abs(skew) > clock["warn_skew_seconds"] and not self._skew_warned:
            log.warning("[%s] Đồng hồ máy lệch giờ tick server %+.0f giây — bot dùng giờ server; nên đồng bộ giờ "
                        "Windows", self.name, skew)
            self._skew_warned = True
        return now

    def _sleep(self, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self._shutdown.exists():
                return True
            if self._late_file.exists():
                self._serve(self._late_file, "late_result", lambda req: self._enter_late(req.get("key"), self._now()))
            if self._close_file.exists() and self._serve(self._close_file, "close_result",
                                                         lambda req: self._close_manual(req.get("ticket"))):
                self._sync_now()
            time.sleep(min(1.0, max(0.0, deadline - time.monotonic())))
        return self._shutdown.exists()

    def cycle(self, now: pd.Timestamp) -> None:
        base = self._refresh_base(now)
        t = base["close_time"].iat[-1]
        new_bar = self._store.last_bar() != t.isoformat()
        if not new_bar and self._status_ready:
            return
        # vừa khởi động trên nến đã xử lý: không quét tín hiệu lại, chỉ tính ngay chặn tin/spread (config mới),
        # tín hiệu đang hoãn và danh sách vào trễ — không phải chờ nến M15 kế tiếp
        self._broker.ensure_allowed()
        engine = self._engine
        if engine.needs_refresh(now, self.bc["experience_refresh_hours"]):
            full, full_bars = engine.market(base, self.bc["base_tf"], now)
            summary = engine.refresh_experience(full, full_bars, now)
            self._journal.set_kv("experience", json.dumps(summary, ensure_ascii=False))
            log.info("[%s] Kinh nghiệm: %s", self.name,
                     ", ".join(f"{k} {n} lệnh nháp {e:+.2f}R" for k, (n, e) in summary.items()))
        window = base[base["time"] >= now - pd.Timedelta(days=self.bc["signal_days"])].reset_index(drop=True)
        data, bars = engine.market(window, self.bc["base_tf"], now)
        if new_bar:
            self._sync(data)
            self._refresh_bias(now)
            self._manage(data, bars, now)
        events = self._news_events(now)
        guard = self._guard(now, events)
        if new_bar:
            self._enter(data, t, now, guard)
        self._retry_pending(data, bars, now, guard)
        self._publish_guard(now, guard, events)
        self._publish_late(self._late_checks(data, bars, now), now)
        self._store.set_last_bar(t.isoformat())
        self._status_ready = True

    # ---------- đồng bộ lệnh đã đóng ----------
    def _sync(self, data) -> None:
        positions = self._broker.positions()
        for leg in self._store.open_legs():
            if leg["ticket"] in positions:
                continue
            result = self._broker.closed_result(leg["ticket"])
            if result is None:
                continue
            reason = leg.get("exit_reason") or result.reason  # "manual" đã ghi sẵn khi đóng tay qua web
            self._store.update_leg(leg["ticket"], status="closed", exit_price=result.price, exit_time=result.time,
                                   exit_reason=reason, profit=result.profit)
            self._record_trade({**leg, "exit_price": result.price, "exit_time": result.time,
                                "exit_reason": reason, "profit": result.profit}, data)

    def _sync_now(self) -> None:
        """Ghi ngay trade vừa đóng tay; lỗi thì chu kỳ kế tiếp tự đồng bộ lại."""
        try:
            self._sync(self._market(self._now())[0])
        except Exception:  # noqa: BLE001
            log.exception("[%s] Lỗi đồng bộ sau khi đóng tay", self.name)

    def _record_trade(self, leg: dict, data) -> None:
        d = int(leg["direction"])
        risk = abs(leg["entry"] - leg["initial_sl"])
        r = (leg["exit_price"] - leg["entry"]) * d / risk if risk > 0 else 0.0
        chart = self._chart(leg, data, pd.Timestamp(leg["exit_time"]), leg["exit_price"], r)
        self._journal.insert("trades", [{
            "run_id": leg["run_id"], "setup_key": leg["setup_key"], "setup": leg["setup"],
            "direction": Direction(d).name, "bias": "", "score": 0, "entry_time": leg["opened_at"],
            "exit_time": leg["exit_time"], "entry": leg["entry"], "sl": leg["initial_sl"], "tp1": None, "tp2": None,
            "volume": leg["volume"], "r_multiple": r, "pnl": leg["profit"] or 0.0, "exit_reason": leg["exit_reason"],
            "mae_r": None, "mfe_r": None, "spread_entry": leg["spread_entry"], "news": "none",
            "reasons": json.loads(leg["reasons"]) if leg["reasons"] else [], "chart": chart, "meta": leg.get("meta"),
        }])
        self._journal.insert("equity", [{"run_id": self._run_id, "time": leg["exit_time"],
                                         "equity": self._broker.equity(), "drawdown_pct": None}])
        log.info("[%s] Đóng %s: %+.2fR, %+.2f$", self.name, leg["setup_key"], r, leg["profit"] or 0.0)

    # ---------- quản lý lệnh mở ----------
    def _manage(self, data, bars, now: pd.Timestamp) -> None:
        positions = self._broker.positions()
        bid, ask = self._broker.quote()
        deferred = self._engine.deferred_exits(data) if self._store.open_legs() else {}
        for leg in self._store.open_legs():
            pos = positions.get(leg["ticket"])
            if pos is None:
                continue
            d = Direction(int(leg["direction"]))
            if leg.get("exit_at") and now >= pd.Timestamp(leg["exit_at"]):
                self._broker.close_position(pos)
                log.info("[%s] %s: hết thời gian giữ lệnh → đóng", self.name, leg["setup_key"])
                continue
            signal_exit = deferred.get(leg["setup_key"])
            if signal_exit is not None and now >= signal_exit:  # vd Ichimoku: Tenkan cắt ngược Kijun
                self._broker.close_position(pos, comment="signal_exit")
                self._store.update_leg(leg["ticket"], exit_at=signal_exit.isoformat(), exit_reason="signal_exit")
                log.info("[%s] %s: tín hiệu thoát lúc %s → đóng", self.name, leg["setup_key"], signal_exit)
                continue
            if not leg.get("trail"):
                continue
            level = self._engine.trail_level(data, bars, leg["trail"], d, pd.Timestamp(leg["opened_at"]))
            if level is None:
                continue
            level = self._broker.round_price(level)  # so sánh đúng mức gửi lên MT5 (lệch phần lẻ → 10025 No changes)
            if not improves(d, level, pos.sl):
                continue
            exit_price = bid if d == Direction.BUY else ask
            if (exit_price - level) * d > 0:
                self._broker.modify_sl(pos, level)
                self._store.update_leg(leg["ticket"], sl=level)
                log.info("[%s] %s: dời SL %.2f → %.2f (đỉnh/đáy %s)", self.name, leg["setup_key"], pos.sl, level,
                         leg["trail"])
            else:  # giá đã vượt mức SL mới (như backtest: thoát ở giá mở nến kế)
                self._broker.close_position(pos)
                log.info("[%s] %s: giá đã phá đỉnh/đáy %s → đóng", self.name, leg["setup_key"], leg["trail"])

    def _force(self, now: pd.Timestamp) -> Force | None:
        """Ép chiều bằng tay đang hiệu lực (web, kv `manual_bias`) → các bộ lọc chiều được bỏ qua cho chiều đó."""
        item = manual_bias.active_force(manual_bias.load(self._journal), now, self._base)
        if item is None:
            return None
        mf = self.bc.get("manual_force") or {}
        return Force(Direction[item["force"]], mf.get("overrides") or {}, item["id"], item.get("note") or "",
                     bool(mf.get("skip_learning")))

    def _refresh_bias(self, now: pd.Timestamp) -> None:
        """Đánh dấu điều chỉnh xu hướng bằng tay đã hết hiệu lực (hết giờ / giá đóng cửa phá mốc) để web hiển thị."""
        items, changed = manual_bias.refresh(manual_bias.load(self._journal), now, self._base)
        if changed:
            manual_bias.save(self._journal, items)
            for item in items:
                if item.get("ended_at") == now.isoformat():
                    what = f"ép {item['force']}" if item.get("force") else f"chặn {item['block']}"
                    log.info("[%s] Điều chỉnh xu hướng %s (%s) hết hiệu lực: %s", self.name, item["id"], what,
                             item["ended_by"])

    # ---------- vào lệnh ----------
    def _enter(self, data, t: pd.Timestamp, now: pd.Timestamp, guard: GuardBlock | None = None) -> None:
        step = self._base["close_time"].iat[-1] - self._base["time"].iat[-1]
        since = pd.Timestamp(self._journal.get_kv("last_signal_time") or (t - step).isoformat())
        decisions = sorted(self._engine.decide(data, since, self._force(t)), key=lambda x: x.order.time)
        deferred = []
        for decision in decisions:
            reason = decision.reject or self._block_reason(decision, t, step, guard)
            accepted = reason is None and self._open(decision, now, data)
            self._journal.insert("signals", [signal_row(
                self._run_id, self.bc["method"],
                Outcome(decision.order, "filled" if accepted else "skipped", "" if accepted else (reason or "order_failed")))])
            if reason in GUARD_REASONS:
                deferred.append({"key": decision.order.key, "reason": reason, "at": now.isoformat()})
                reason = f"{reason} — {guard.detail} → hoãn, vào khi ổn định nếu còn hiệu lực"
            log.info("[%s] Tín hiệu %s: %s", self.name, decision.order.key, "VÀO LỆNH" if accepted else reason)
        if deferred:
            self._save_pending(self._pending() + deferred)
        if decisions:
            self._journal.set_kv("last_signal_time", max(x.order.time for x in decisions).isoformat())
        elif since < t - step:
            self._journal.set_kv("last_signal_time", (t - step).isoformat())

    def _block_reason(self, decision: Decision, t: pd.Timestamp, step: pd.Timedelta,
                      guard: GuardBlock | None = None) -> str | None:
        if self._stop_file.exists():
            return "stop_file"
        if decision.order.time < t - step:
            return "stale_signal"  # tín hiệu cũ (vd bot vừa khởi động) → không tự đuổi theo; vào trễ bằng nút bấm
        return self._limit_reason(t, decision.order) or (guard.reason if guard else None)

    # ---------- tin mạnh / spread: hoãn rồi vào khi ổn định ----------
    def _guard_cfg(self) -> dict | None:
        g = self.bc.get("news_guard")
        return g if g and g.get("enabled") else None

    def _news_events(self, now: pd.Timestamp) -> list[NewsEvent]:
        """Lịch tin đã lọc (`news`: tiền tệ, impact, manual_events); làm mới feed khi cũ (lỗi mạng chỉ log)."""
        if self._guard_cfg() is None:
            return []
        nc = self._cfg["news"]
        self._news.refresh_if_stale(nc["source_url"], now, nc["refresh_minutes"])
        return build_calendar(self._news.all(), nc).events

    def _guard(self, now: pd.Timestamp, events: list[NewsEvent] | None = None) -> GuardBlock | None:
        """Lý do hoãn mở lệnh mới lúc này (spread, cửa sổ tin, chưa ổn định sau tin); None = được vào."""
        g = self._guard_cfg()
        if g is None:
            return None
        bid, ask = self._broker.quote()
        events = self._news_events(now) if events is None else events
        return spread_block((ask - bid) / self._broker.symbol_spec().point, g) or news_block(now, events, self._base, g)

    def _pending(self) -> list[dict]:
        return json.loads(self._journal.get_kv("guard_pending") or "[]")

    def _save_pending(self, items: list[dict]) -> None:
        self._journal.set_kv("guard_pending", json.dumps(items, ensure_ascii=False))

    def _retry_pending(self, data, bars, now: pd.Timestamp, guard: GuardBlock | None) -> None:
        """Tín hiệu đang hoãn: còn chặn → chờ; hết chặn → vào nếu còn hiệu lực theo quy tắc vào trễ."""
        listed = self._pending()
        skip = late_dismiss.dismissed(self._journal)
        pending = [p for p in listed if p["key"] not in skip]
        if len(pending) != len(listed):
            self._save_pending(pending)  # người dùng bấm "Bỏ qua" trên web → không tự vào nữa
        if not pending or guard is not None:
            return
        checks = {c.order.key: c for c in self._late_checks(data, bars, now, before=now)}
        keep = []
        for item in pending:
            note = f"Vào sau khi hết hoãn ({item['reason']}) {now:%d/%m %H:%M} UTC"
            reason = self._enter_check(checks.get(item["key"]), now, data, note, "guard_delayed", guard)
            log.info("[%s] Tín hiệu hoãn %s: %s", self.name, item["key"], "VÀO LỆNH" if reason is None else reason)
            if reason in RETRY_REASONS:
                keep.append(item)
        self._save_pending(keep)

    def _publish_guard(self, now: pd.Timestamp, guard: GuardBlock | None, events: list[NewsEvent]) -> None:
        if self._guard_cfg() is None:
            self._journal.set_kv("news_guard", "null")
            return
        self._journal.set_kv("news_guard", json.dumps({
            "checked_at": now.isoformat(), "block": guard.as_dict() if guard else None,
            "next": upcoming(now, events), "pending": [p["key"] for p in self._pending()],
        }, ensure_ascii=False))

    def _open_groups(self, positions: dict) -> dict[int, str | None]:
        """Nhóm (meta `group`, vd lệnh sóng `reversal`) của từng vị thế đang mở, đọc từ live_legs."""
        groups = {}
        for leg in self._store.open_legs():
            if leg["ticket"] in positions:
                groups[leg["ticket"]] = (json.loads(leg["meta"]) if leg.get("meta") else {}).get("group")
        return groups

    def _limit_reason(self, t: pd.Timestamp, order: Order) -> str | None:
        """Giới hạn chung cho mọi lệnh mới: kill switch, số lệnh mở (nhóm có suất riêng `separate_groups` chỉ bị giới
        hạn bởi `group_limits`, như playbook/portfolio.simulate), nhồi lệnh cùng chiều, số lệnh trong ngày."""
        p = self._engine.p
        direction = order.direction
        if self._stop_file.exists():
            return "stop_file"
        positions = self._broker.positions()
        groups = self._open_groups(positions)
        separate = set(p.get("separate_groups") or ())
        group = order.meta.get("group")
        shared = [tk for tk in positions if groups.get(tk) not in separate]
        if group not in separate and len(shared) >= bot_settings.max_positions(self._journal, p["max_positions"]):
            return "max_open_trades"
        cap = (p.get("group_limits") or {}).get(group) if group else None
        if cap is not None and sum(g == group for g in groups.values()) >= cap:
            return f"max_open_{group}"
        same = [(pos.sl - pos.price_open) * int(direction) >= 0 for pos in positions.values()
                if self._broker.direction(pos) == direction]
        stacked = stack_reason(p.get("stacking"), same)
        if stacked:
            return stacked
        manual = manual_bias.block_reason(manual_bias.load(self._journal), direction.name, t, self._base)
        if manual:
            return manual  # người dùng đang chặn chiều này (điều chỉnh xu hướng bằng tay trên web)
        if p.get("max_per_day"):
            today = trading_date(t, self._cfg["sessions"])
            opened = [leg for leg in self._journal.rows("SELECT opened_at FROM live_legs")
                      if trading_date(pd.Timestamp(leg["opened_at"]), self._cfg["sessions"]) == today]
            if len(opened) >= p["max_per_day"]:
                return "max_trades_per_day"
        return None

    # ---------- vào lệnh trễ (bấm tay trên web) ----------
    def _late_rules(self) -> dict | None:
        lc = self.bc.get("late_entry")
        return lc if lc and lc.get("enabled") else None

    def _late_checks(self, data, bars, now: pd.Timestamp, before: pd.Timestamp | None = None) -> list[LateCheck]:
        lc = self._late_rules()
        if lc is None:
            return []
        if before is None:  # mặc định: tín hiệu từ giờ mở nến gốc mới nhất bot tự xử lý trong chu kỳ
            before = self._base["time"].iat[-1]
        taken = {r["setup_key"] for r in self._journal.rows("SELECT setup_key FROM live_legs")}
        bid, ask = self._broker.quote()
        return self._engine.late_checks(data, bars, now, before, taken,
                                        lambda d: ask if d == Direction.BUY else bid, lc, self._force(now))

    def _publish_late(self, checks: list[LateCheck], now: pd.Timestamp) -> None:
        """Danh sách vào trễ cho web: chỉ tín hiệu vào được thật — bỏ cái người dùng đã "Bỏ qua" và cái ngược chiều
        đang bị chặn bằng tay (điều chỉnh / ép xu hướng), vì bấm vào lệnh cũng sẽ bị từ chối `manual_bias`."""
        skip = late_dismiss.dismissed(self._journal)
        bias = manual_bias.load(self._journal)
        valid = [c.as_dict() for c in checks if c.reason is None and c.order.key not in skip
                 and manual_bias.block_reason(bias, c.order.direction.name, now, self._base) is None]
        self._journal.set_kv("late_candidates", json.dumps(
            {"checked_at": pd.Timestamp.now(tz="UTC").isoformat(), "items": valid}, ensure_ascii=False))

    # ---------- yêu cầu từ web (file run/bot_<tên>.*.json) ----------
    def _serve(self, path: Path, kv: str, act: Callable[[dict], str | None]) -> bool:
        """Xử lý một yêu cầu, luôn trả kết quả vào kv (kể cả lỗi) để web không phải chờ hết giờ; True = thành công."""
        try:
            req = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            req = {}
        path.unlink(missing_ok=True)
        try:
            reason = act(req)
        except Exception:  # noqa: BLE001 — báo lỗi về web, giữ bot sống
            log.exception("[%s] Lỗi xử lý %s %s", self.name, path.name, req)
            reason = "request_error"
        self._journal.set_kv(kv, json.dumps({**req, "ok": reason is None, "reason": reason}))
        log.info("[%s] Yêu cầu %s %s: %s", self.name, path.name, req, "XONG" if reason is None else reason)
        return reason is None

    def _market(self, now: pd.Timestamp):
        base = self._refresh_base(now)
        window = base[base["time"] >= now - pd.Timedelta(days=self.bc["signal_days"])].reset_index(drop=True)
        return self._engine.market(window, self.bc["base_tf"], now)

    def _close_manual(self, ticket: int | None) -> str | None:
        """Đóng tay một lệnh của bot (người dùng thấy lệnh không hợp lý); None = đã đóng, ngược lại mã lý do."""
        if not any(leg["ticket"] == ticket for leg in self._store.open_legs()):
            return "close_missing"
        pos = self._ensure().positions().get(ticket)
        if pos is None:
            return "close_missing"  # vừa đóng trên MT5 (chạm SL) — chu kỳ kế tiếp ghi trade
        if self._dry_run:
            return "dry_run"
        self._broker.close_position(pos, comment="manual")
        self._store.update_leg(ticket, exit_reason="manual")
        return None

    def _enter_late(self, key: str | None, now: pd.Timestamp) -> str | None:
        """Kiểm tra lại với dữ liệu + giá mới nhất rồi vào lệnh; trả None nếu đã vào, ngược lại mã lý do."""
        if self._late_rules() is None:
            return "late_disabled"
        self._ensure().ensure_allowed()
        data, bars = self._market(now)
        checks = self._late_checks(data, bars, now)
        self._publish_late(checks, now)
        found = next((c for c in checks if c.order.key == key), None)
        reason = self._enter_check(found, now, data, f"Vào trễ bằng tay {now:%d/%m %H:%M} UTC", "late_manual",
                                   self._guard(now))
        if reason is None:
            self._publish_late([c for c in checks if c.order.key != key], now)
        return reason

    def _enter_check(self, found: LateCheck | None, now: pd.Timestamp, data, note: str, tag: str,
                     guard: GuardBlock | None) -> str | None:
        """Vào một tín hiệu bị lỡ/hoãn nếu vẫn còn hiệu lực + qua giới hạn chung + không bị chặn tin/spread;
        None = đã vào (signals: dòng cũ đổi lý do thành `tag`, thêm dòng filled), ngược lại mã lý do."""
        if found is None:
            return "late_missing"
        reason = found.reason or self._limit_reason(self._base["close_time"].iat[-1], found.order) or (
            guard.reason if guard else None)
        if reason:
            return reason
        # SL tuyệt đối = mức SL gốc của tín hiệu → lot tính lại theo khoảng từ giá hiện tại
        note = f"{note}, giá {found.price:.2f} (gốc {found.ref_entry:.2f})"
        order = replace(found.order, sl=found.sl, reasons=(*found.order.reasons, note))
        if not self._open(Decision(order, None), now, data):
            return "order_failed"
        self._journal.update("signals", "setup_key", found.order.key, {"accepted": 0, "reject_reason": tag})
        self._journal.insert("signals", [signal_row(self._run_id, self.bc["method"], Outcome(order, "filled"))])
        return None

    def _open(self, decision: Decision, now: pd.Timestamp, data) -> bool:
        order, p = decision.order, self._engine.p
        d = order.direction
        bid, ask = self._broker.quote()
        price = ask if d == Direction.BUY else bid
        dist = self._engine.stop_distance(order, price)
        if dist is None:
            return False
        spec = capped(self._broker.symbol_spec(), bot_settings.max_lot(self._journal, p.get("max_lot")))
        capital = self._capital()
        pct = bot_settings.risk_pct(self._journal, p.get("risk_pct"))
        if pct:  # chặn % rủi ro theo mốc vốn của bot (vd ≥ 5.000$ → tối đa 5%)
            pct = capped_risk(pct, bot_settings.risk_caps(self._journal, p.get("risk_caps")), capital)
        risk_money = capital * pct / 100 if pct else p["risk_per_trade_money"]
        risk_money *= order.risk_scale
        min_pct = bot_settings.min_lot_risk(self._journal, p.get("min_lot_max_risk_pct"))
        max_loss = capital * min_pct / 100 if min_pct else None
        volume = lot_size(risk_money, dist, spec, bool(p.get("min_lot_fallback")), max_loss)
        min_loss = spec.money(dist, spec.volume_min)
        if volume <= 0:
            log.warning("[%s] Bỏ %s: lot tối thiểu %g lỗ %.2f$ tại SL (cách %.2f) > rủi ro %.2f$%s", self.name, order.key,
                        spec.volume_min, min_loss, dist, risk_money,
                        f" và > mức tối đa khi vào lot tối thiểu {min_pct:g}% = {max_loss:.2f}$" if max_loss else
                        " — đặt \"Rủi ro tối đa khi vào lot tối thiểu\" trên thẻ bot để vẫn vào")
            return False
        if min_loss > risk_money and max_loss is not None:
            risk_money = min_loss
            order = replace(order, reasons=(*order.reasons, f"Vào lot tối thiểu {spec.volume_min:g}: lỗ tại SL {min_loss:.2f}$ "
                                                              f"(≤ {min_pct:g}% vốn = {max_loss:.2f}$)"))
        sl = price - int(d) * dist
        tp = self._take_profit(order, price)
        kind = order.key.split(":")[1]
        if self._dry_run:
            log.info("[%s] DRY-RUN: sẽ mở %s %s %.2f lot @ %.2f SL %.2f TP %s (rủi ro %.0f$)", self.name, d.name,
                     kind, volume, price, sl, f"{tp:.2f}" if tp else "—", risk_money)
            return False
        try:
            ticket = self._broker.market_order(d, volume, sl, tp, f"{self.bc['comment']}|{kind}")
        except BrokerError:
            log.exception("[%s] Không gửi được lệnh %s", self.name, order.key)
            return False
        pos = self._broker.positions().get(ticket)
        entry = float(pos.price_open) if pos is not None else price
        leg = {
            "ticket": ticket, "run_id": self._run_id, "setup_key": order.key, "setup": kind, "leg": "single",
            "direction": int(d), "volume": volume, "entry": entry, "initial_sl": sl, "sl": sl, "tp": tp,
            "tp1": None, "tp2": None, "invalidation": None, "zone_low": None, "zone_high": None, "bias": "",
            "score": 0, "reasons": list(order.reasons), "spread_entry": (ask - bid) / spec.point, "news": "none",
            "opened_at": now, "status": "open", "mae": 0.0, "mfe": 0.0, "meta": json.dumps(order.meta),
            "exit_at": self._exit_at(order, now),
            "trail": order.trail.split("@")[1] if order.trail else None, "bot": self.name,
        }
        leg["chart"] = self._chart({**leg, "reasons": json.dumps(leg["reasons"])}, data, now, entry, 0.0)
        self._store.add_leg(leg)
        log.info("[%s] Đã mở %s %s %.2f lot @ %.2f SL %.2f (rủi ro %.0f$, ticket %d) — %s", self.name, d.name, kind,
                 volume, entry, sl, risk_money, ticket, " · ".join(order.reasons))
        return True

    @staticmethod
    def _take_profit(order: Order, price: float) -> float | None:
        """TP cố định của lệnh tự đặt TP (meta `keep_tp`, vd lệnh sóng): tuyệt đối hoặc `tp_dist` tính từ giá vào —
        giống OrderSimulator. Lệnh gồng (biến thể bỏ TP) → None."""
        d = int(order.direction)
        if order.tp is not None and (order.tp - price) * d > 0:
            return float(order.tp)
        if order.meta.get("keep_tp") and order.tp_dist:
            return float(price + d * order.tp_dist)
        return None

    @staticmethod
    def _exit_at(order: Order, now: pd.Timestamp) -> str | None:
        """Giờ đóng bắt buộc: `exit_at` của lệnh, hoặc lúc vào + `max_hold` (vd lệnh sóng giữ tối đa N ngày)."""
        ends = [x for x in (order.exit_at, now + order.max_hold if order.max_hold is not None else None) if x is not None]
        return min(ends).isoformat() if ends else None

    def _capital(self) -> float:
        """Vốn riêng của bot (execution/bot_settings.py): vốn đặt tay trên giao diện, hoặc equity ban đầu × phần vốn;
        cộng lãi/lỗ đã chốt của chính bot."""
        return bot_settings.capital(self._journal, self._share, self._broker.equity())

    def _chart(self, leg: dict, data, exit_time: pd.Timestamp, exit_price: float, r: float) -> str | None:
        meta = json.loads(leg["meta"]) if isinstance(leg.get("meta"), str) else (leg.get("meta") or {})
        tf = chart_svg.frame_tf(meta)
        if tf not in data.frames:
            return None
        reasons = json.loads(leg["reasons"]) if isinstance(leg.get("reasons"), str) else leg.get("reasons") or []
        view = chart_svg.TradeView(int(leg["direction"]), pd.Timestamp(leg["opened_at"]), leg["entry"],
                                   leg["initial_sl"], exit_time, exit_price, r,
                                   f"BOT {self.name.upper()} · {leg['setup']}", tuple(reasons), meta)
        self._charts.mkdir(parents=True, exist_ok=True)
        path = self._charts / f"{leg['setup_key'].replace(':', '_').replace('@', '-')}.svg"
        path.write_text(chart_svg.render(data.frames[tf], view), encoding="utf-8")
        return str(path)
