"""Phương án trade từ nét vẽ tay trên chart chính (trang Tổng quan) — chỉ đề xuất, người dùng duyệt; bot không tự vào lệnh.

Luồng: nét vẽ lưu ở journal/reviews.db (scope `chart:<symbol>`). Khi nét vẽ đổi và đã yên `quiet_minutes` phút, lập một đợt
phương án bằng quy tắc xác định (playbook/drawing_plan.py) và lưu (journal/drawing_plans.py). Mỗi lần xem: theo dõi kết quả
các phương án đang chờ / đang mở trên nến đã đóng, tính lại mức ở nến kế tiếp, đối chiếu bộ lọc chiều của bot đang chọn,
và "bot đã học" = thống kê kết quả + đánh giá của người dùng theo loại phương án (không tự đổi quy tắc)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np
import pandas as pd

from core.types import Direction
from journal.drawing_plans import ACTIVE, PlanStore
from journal.reviews import ReviewStore
from playbook.drawing_plan import Plan, frame_for, plans, track
from web.services.bot_overlays import bar_time, key_zones, unix_time
from web.services.market_map import MarketMap, Snapshot, entry_status, gate_reasons, reason

KIND_TEXT = {"tl_bounce": "bật trendline", "tl_break": "phá trendline", "zone_bounce": "bật vùng",
             "zone_break": "phá vùng", "levels": "mức Vào/SL/TP bạn đặt"}
ROLE_TEXT = {1: "hỗ trợ", -1: "kháng cự", 0: "giá đang trong vùng"}


# ---------- lý do ----------
def _tp_text(plan: Plan, dc: dict) -> str:
    tp = plan.facts["tp"]
    if tp["basis"] == "zone":
        lo, hi = tp["zone"]
        return f"TP {plan.tp:.2f}: mép vùng S/R {lo:.2f}–{hi:.2f} phía trước, lùi {dc['tp_buffer_atr']} ATR"
    if tp["basis"] == "user":
        return f"TP {plan.tp:.2f}: mức bạn đặt"
    return f"TP {plan.tp:.2f} = {dc['fallback_rr']}R (không có vùng S/R nào phía trước)"


def _touch_reason(n: int, what: str, dc: dict) -> dict:
    ok = n >= dc["min_touches"]
    return reason(ok, f"{n} đỉnh/đáy swing chạm {what} (cách ≤ {dc['touch_atr']} ATR)"
                   + ("" if ok else f" — chuẩn cần ≥ {dc['min_touches']}, mức này còn yếu"))


def setup_reasons(plan: Plan, dc: dict) -> list[dict]:
    """Lý do theo loại nét vẽ: vai trò, số chạm, điều kiện vào, SL, TP, R:R."""
    d, f, a, tf = int(plan.direction), plan.facts, plan.atr, plan.tf
    up = d > 0
    out: list[dict] = []
    if plan.kind.startswith("tl_"):
        role = f["role"]
        out += [reason(None, f"Trendline {tf} bạn vẽ: giá đang {'trên' if role > 0 else 'dưới'} đường → đường là "
                              f"{ROLE_TEXT[role]}; ở nến kế tiếp {f['line']:.2f}, dốc {f['slope']:+.2f}/nến · ATR {tf} = {a:.2f}"),
                _touch_reason(len(f["touches"]), "đường", dc)]
        if f["crossed"]:
            out.append(reason(False, f"Đã có {f['crossed']} nến đóng cửa xuyên đường sau điểm neo thứ hai — đường kém tin cậy"))
        if plan.kind == "tl_bounce":
            out += [reason(None, f"Vào khi nến {tf} chạm đường rồi đóng cửa {'trên' if up else 'dưới'} đường, thân "
                                  f"{'tăng' if up else 'giảm'} (vào ở giá đóng cửa, ~{plan.entry:.2f})"),
                    reason(None, f"Huỷ nếu nến đóng cửa xuyên đường quá {dc['break_atr']} ATR trước khi bật (xem kịch bản phá)")]
        else:
            out.append(reason(None, f"Vào khi nến {tf} đóng cửa {'trên' if up else 'dưới'} {plan.level:.2f} "
                                     f"(đường {'+' if up else '−'} {dc['break_atr']} ATR)"))
        out.append(reason(None, f"SL {plan.sl:.2f}: {'dưới' if up else 'trên'} đường {dc['line_sl_atr']} ATR"))
    elif plan.kind.startswith("zone_"):
        lo, hi, role = f["low"], f["high"], f["role"]
        out += [reason(None, f"Vùng {tf} bạn vẽ {lo:.2f}–{hi:.2f}: {ROLE_TEXT[role]} · ATR {tf} = {a:.2f}"),
                _touch_reason(len(f["touches"]), "vùng", dc)]
        if plan.kind == "zone_bounce":
            near = hi if up else lo
            out += [reason(None, f"Vào khi nến {tf} chạm mép {near:.2f} rồi đóng cửa ra khỏi vùng, thân "
                                  f"{'tăng' if up else 'giảm'} (~{plan.entry:.2f})"),
                    reason(None, f"Huỷ nếu nến đóng cửa xuyên qua mép xa quá {dc['break_atr']} ATR (xem kịch bản phá)"),
                    reason(None, f"SL {plan.sl:.2f}: ngoài mép xa của vùng {dc['zone_sl_atr']} ATR")]
        else:
            out += [reason(None, f"Vào khi nến {tf} đóng cửa {'trên' if up else 'dưới'} {plan.level:.2f} "
                                  f"(mép {'trên' if up else 'dưới'} {'+' if up else '−'} {dc['break_atr']} ATR)"),
                    reason(None, f"SL {plan.sl:.2f}: ngoài mép kia của vùng {dc['zone_sl_atr']} ATR")]
    else:
        mode = "chờ giá hồi về" if f["mode"] == "limit" else "chờ giá chạy tới"
        risk = plan.risk
        out.append(reason(None, f"Phương án của bạn: {plan.direction.name} {mode} {plan.entry:.2f}, SL {plan.sl:.2f} "
                                 f"→ rủi ro {risk:.2f} ({risk / a:.1f} ATR {tf})"))
        if risk < dc["touch_atr"] * a:
            out.append(reason(False, f"SL quá sát (< {dc['touch_atr']} ATR): dễ bị quét bởi dao động thường"))
    out.append(reason(None, _tp_text(plan, dc)))
    rr = plan.rr
    ok = rr is not None and rr >= dc["min_rr"]
    out.append(reason(ok, f"R:R ước tính {rr:.1f} (cần ≥ {dc['min_rr']})" if rr is not None else "Không tính được R:R",
                       None if ok else "weak_rr"))
    return out


def learned_reason(kind: str, stats: dict, dc: dict) -> dict:
    """"Bot đã học": kết quả các phương án cùng loại đã kết thúc + đánh giá của bạn."""
    s = stats.get(kind)
    if not s or not s["done"]:
        return reason(None, f"Bot đã học ({KIND_TEXT[kind]}): chưa có phương án nào kết thúc — đây là mẫu đầu tiên")
    text = (f"Bot đã học ({KIND_TEXT[kind]}): {s['done']} phương án đã kết thúc, thắng {s['wins']} "
            f"({s['wins'] / s['done']:.0%}), trung bình {s['avg_r']:+.2f}R")
    for v, name in (("agree", "bạn đồng ý"), ("disagree", "bạn không đồng ý")):
        if s[v]["n"]:
            text += f"; {name} {s[v]['n']} lần (TB {s[v]['avg_r']:+.2f}R)"
    enough = s["done"] >= dc["learn_min_done"]
    return reason(s["avg_r"] > 0 if enough else None,
                   text + ("" if enough else f" — cần ≥ {dc['learn_min_done']} mẫu mới đánh giá"))


# ---------- dịch vụ ----------
class DrawingPlans:
    def __init__(self, cfg: dict, root: Path, market_map: MarketMap) -> None:
        self._cfg, self._root, self._map = cfg, root, market_map
        self._dc = cfg["web"]["drawing_plans"]
        self._lock = threading.Lock()

    def _store(self) -> PlanStore:
        return PlanStore(self._root / self._dc["db"])

    def _drawings(self) -> tuple[list[dict], pd.Timestamp | None]:
        with ReviewStore(self._root / self._cfg["review"]["db"]) as store:
            ann = store.get(f"chart:{self._cfg['symbol']}") or {}
        at = ann.get("updated_at")
        return ann.get("shapes") or [], pd.Timestamp(at) if at else None

    def _tp_zones(self, snap: Snapshot) -> np.ndarray:
        sr = self._cfg["web"]["bot_overlays"].get("sr") or snap.p.get("sr")
        if not sr:
            return np.empty((0, 2))
        rows = [(z["low"], z["high"]) for z in key_zones(snap.data, sr, self._dc["tp_zones_each_side"], 0)]
        return np.array(rows, float).reshape(-1, 2)

    def _batch(self, store: PlanStore, shapes: list[dict], drawn_at: pd.Timestamp, snap: Snapshot,
               now: pd.Timestamp) -> None:
        """Nét vẽ đã yên: lập đợt phương án mới từ nét vẽ hiện có."""
        store.sync(plans(shapes, snap.data, self._tp_zones(snap), self._dc), now)
        store.set_meta("drawn_at", drawn_at.isoformat())
        store.set_meta("batch_at", now.isoformat())
        store.set_meta("batch_shapes", json.dumps(shapes, ensure_ascii=False))

    def _track(self, store: PlanStore, snap: Snapshot, now: pd.Timestamp) -> None:
        for r in store.rows(ACTIVE):
            tf, df = frame_for(snap.data, r["tf"])
            o = track(r["kind"], r["direction"], r["shapes"], r["tp"], df, tf, pd.Timestamp(r["created_at"]), self._dc)
            if o.status != r["status"] or o.entry_time is not None and r["entry_time"] is None:
                store.set_outcome(r["id"], o, now)

    def _lines(self, plan: Plan, snap: Snapshot) -> list[dict]:
        """Trendline bạn vẽ + đánh dấu các lần chạm (vùng / mức đã có sẵn trên chart)."""
        if not plan.kind.startswith("tl_"):
            return []
        tf, df = frame_for(snap.data, plan.tf)
        t = df["time"]
        marks = [{"t": unix_time(t.iat[i]), "p": float(df["low" if plan.facts["role"] > 0 else "high"].iat[i])}
                 for i in plan.facts["touches"]]
        return [{"label": "Trendline bạn vẽ", "side": plan.facts["role"], "broken": plan.kind == "tl_break",
                 "points": sorted([p["t"], p["p"]] for p in plan.shapes[0]["points"][:2]),
                 "extend_to": bar_time(df, tf, len(df) + self._cfg["web"]["market_map"]["edge_extend_bars"]),
                 "marks": marks}]

    def _entry(self, plan: Plan, row: dict | None, snap: Snapshot, stats: dict, price: float) -> dict:
        d = int(plan.direction)
        reasons = [*setup_reasons(plan, self._dc), *gate_reasons(d, snap.gates), learned_reason(plan.kind, stats, self._dc)]
        gap = abs(plan.level - price)
        entry = {"id": f"draw:{row['id'] if row else plan.key}", "plan_id": row["id"] if row else None,
                 "source": "drawing", "tf": plan.tf, "kind": plan.kind, "direction": plan.direction.name,
                 "level": plan.level, "line": plan.level, "sl": plan.sl, "target": plan.tp, "atr": plan.atr,
                 "rr": plan.rr, "lines": self._lines(plan, snap), "reasons": reasons, "distance": gap,
                 "start": min(pt["t"] for sh in plan.shapes for pt in sh["points"]),
                 "distance_atr": gap / plan.atr if plan.atr > 0 else None,
                 "condition": next((r["text"] for r in reasons if r["text"].startswith("Vào khi")), reasons[0]["text"])}
        return {**entry, "status": entry_status(entry), **_row_fields(row)}

    def build(self, bot: str) -> dict:
        with self._lock:
            dc, now = self._dc, pd.Timestamp.now(tz="UTC")
            shapes, drawn_at = self._drawings()
            snap = self._map.snapshot(bot)
            if snap is None:
                return {"bot": bot, "error": "Không lấy được nến (MT5/cache)"}
            with self._store() as store:
                last = store.get_meta("drawn_at")
                quiet = pd.Timedelta(minutes=dc["quiet_minutes"])
                changed = drawn_at is not None and (last is None or pd.Timestamp(last) != drawn_at)
                waiting = changed and now - drawn_at < quiet
                if changed and not waiting:
                    self._batch(store, shapes, drawn_at, snap, now)
                self._track(store, snap, now)
                batch = json.loads(store.get_meta("batch_shapes") or "[]")
                stats = store.stats()
                rows = store.rows()
                latest = {}
                for r in rows:  # mới nhất trước: mỗi khoá lấy bản mới nhất
                    latest.setdefault(r["key"], r)
                price = float(snap.data.frame(snap.data.base)["close"].iat[-1])
                current = [self._entry(pl, latest.get(pl.key), snap, stats, price)
                           for pl in plans(batch, snap.data, self._tp_zones(snap), dc)]
                keys = {e["id"] for e in current}
                history = [_history(r) for r in rows if f"draw:{r['id']}" not in keys][: dc["history_limit"]]
                batch_at = store.get_meta("batch_at")
            current.sort(key=lambda e: (e["outcome"]["status"] not in ACTIVE, e["status"] != "ready",
                                        e["distance_atr"] if e["distance_atr"] is not None else 1e9))
            return {"bot": bot, "price": price, "drawings": len(shapes),
                    "state": "empty" if not shapes and not batch else "waiting" if waiting else "ready",
                    "drawn_at": drawn_at.isoformat() if drawn_at is not None else None,
                    "ready_at": (drawn_at + quiet).isoformat() if waiting else None,
                    "batch_at": batch_at, "quiet_minutes": dc["quiet_minutes"],
                    "plans": current, "history": history, "stats": [_stat(s) for s in stats.values()]}

    def review(self, plan_id: int, verdict: str | None, note: str | None) -> dict | None:
        with self._lock, self._store() as store:
            return store.review(plan_id, verdict, note, pd.Timestamp.now(tz="UTC"))


def _outcome(row: dict | None) -> dict:
    if row is None:
        return {"status": "pending"}
    return {k: row[k] for k in ("status", "entry_time", "entry_real", "sl_real", "exit_time", "exit", "r", "outcome_note")}


def _row_fields(row: dict | None) -> dict:
    return {"outcome": _outcome(row), "verdict": row["verdict"] if row else None, "note": row["note"] if row else None,
            "created_at": row["created_at"] if row else None}


def _history(r: dict) -> dict:
    return {"plan_id": r["id"], "kind": r["kind"], "tf": r["tf"], "direction": Direction(r["direction"]).name,
            "level": r["level"], "sl": r["sl"], "tp": r["tp"], "created_at": r["created_at"], **_row_fields(r)}


def _stat(s: dict) -> dict:
    return {k: s[k] for k in ("kind", "total", "done", "wins", "avg_r", "expired", "agree", "disagree")}
