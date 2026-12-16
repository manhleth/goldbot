"""Các service dùng chung của ứng dụng web."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import Request

from core.config import load_config
from journal.db import Journal
from news.store import NewsStore
from web.services.bot_overlays import BotOverlays, market_data
from web.services.feed_sync import FeedSyncer
from web.services.freshness import BarClock
from web.services.market import MarketData
from web.services.drawing_plans import DrawingPlans
from web.services.market_map import MarketMap
from web.services.mt5_gateway import MT5Gateway
from web.services.processes import ManagedProcess
from web.services.line_replay import LineReplay
from web.services.reversal_lab import ReversalLab
from web.services.warmup import Job, Warmer


class AppState:
    def __init__(self, root: Path, config_path: Path) -> None:
        self.root = root
        self.config_path = config_path
        self.bot = ManagedProcess("live", root, config_path)
        self.backtest = ManagedProcess("backtest", root, config_path)
        self._load()
        self.bots = {name: ManagedProcess(f"bot_{name}", root, config_path) for name in self.cfg.get("bots", {})}
        self.feed_syncer = FeedSyncer(lambda: self.cfg["feeds"])  # chạy khi web khởi động (web/app.py lifespan)
        self.warmer = Warmer(lambda: self.clock.stamp(), self._warm_jobs, self.cfg["web"]["warmup"]["poll_seconds"])

    def reload(self) -> None:
        self._load()
        self.warmer.reset()

    def _load(self) -> None:
        self.cfg = load_config(self.config_path)
        self.gateway = MT5Gateway(self.cfg)
        self.market = MarketData(self.cfg, self.gateway)
        self.clock = BarClock(self.cfg, self.gateway, self.cfg["web"]["bar_probe_seconds"])
        self.overlays = BotOverlays(self.cfg, self.gateway, self.root, self.clock)
        self.market_map = MarketMap(self.cfg, self.root,
                                    lambda days, now: market_data(self.cfg, self.gateway, days, now), self.clock)
        self.drawing_plans = DrawingPlans(self.cfg, self.root, self.market_map)
        self.reversal_lab = ReversalLab(self.cfg, self.gateway, self.root, self.clock)
        self.line_replay = LineReplay(self.cfg, self.gateway, self.root, self.clock)
        self.news = NewsStore(self.cfg["news"]["db"])

    def bot_map(self, bot: str) -> dict:
        """Bản đồ thị trường của bot kèm kinh nghiệm (lớp học) trong journal của nó."""
        with self.journal(f"bot:{bot}") as journal:
            experience = json.loads(journal.get_kv("experience") or "{}")
        return self.market_map.build(bot, experience)

    def _warm_jobs(self) -> list[Job]:
        """Việc tính sẵn, thứ người dùng thấy đầu tiên đứng trước: bản đồ + lớp vẽ từng bot, rồi các trang phân tích."""
        web, bots = self.cfg["web"], self.cfg.get("bots", {})
        follow = web["bot_overlays"].get("follow_chart_tf")
        tfs = web.get("chart_timeframes", []) if follow else [None]
        jobs: list[Job] = [(f"bản đồ {bot}", lambda b=bot: self.bot_map(b)) for bot in bots]
        jobs += [(f"lớp vẽ {bot} {tf}", lambda m=bc["method"], t=tf: self.overlays.structure(m, t))
                 for bot, bc in bots.items() for tf in tfs]
        jobs += [(f"kênh & trendline {tf}", lambda t=tf: self.line_replay.items(t)) for tf in web["line_replay"]["timeframes"]]
        lc = web["reversal_lab"]
        days = {lc["periods"][lc.get("default_period", 0)], (lc.get("review_set") or {}).get("days")} - {None}
        jobs += [(f"đảo chiều {d} ngày", lambda d=d: self.reversal_lab.signals(lc["default_method"], d)) for d in days]
        return jobs

    def journal(self, mode: str) -> Journal:
        """live | backtest | bot:<tên> (journal riêng của từng bot ONE)."""
        if mode.startswith("bot:"):
            name = mode.split(":", 1)[1]
            if name not in self.cfg.get("bots", {}):
                raise ValueError(f"không có bot {name}")
            return Journal(self.cfg["bots"][name]["journal"])
        if mode not in ("live", "backtest"):
            raise ValueError("mode phải là live, backtest hoặc bot:<tên>")
        return Journal(self.cfg["journal"][f"{mode}_db"])

    @property
    def stop_file(self) -> Path:
        return self.root / self.cfg["live"]["stop_file"]


def get_state(request: Request) -> AppState:
    return request.app.state.app_state


def is_live(mode: str) -> bool:
    return mode == "live" or mode.startswith("bot:")
