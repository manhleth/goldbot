"""Phương án trade từ nét vẽ tay (playbook/drawing_plan.py): mỗi lần nét vẽ trên chart chính ổn định lập một đợt phương
án; mỗi phương án lưu mức lúc lập, kết quả theo dõi (kích hoạt → thắng / thua / hết giờ) và đánh giá của người dùng —
dữ liệu cho thống kê "bot đã học" theo loại phương án. Bot không tự đổi quy tắc từ đây (CLAUDE.md mục 18)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from playbook.drawing_plan import RESOLVED, Outcome, Plan

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, created_at TEXT, shape_id TEXT, kind TEXT, tf TEXT,
    direction INTEGER, level REAL, entry REAL, sl REAL, tp REAL, atr REAL, shapes TEXT, facts TEXT,
    status TEXT, entry_time TEXT, entry_real REAL, sl_real REAL, exit_time TEXT, exit REAL, r REAL, outcome_note TEXT,
    verdict TEXT, note TEXT, reviewed_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS plans_key ON plans (key);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""
ACTIVE = ("pending", "open")
VERDICTS = ("agree", "disagree")


def _iso(t: pd.Timestamp | None) -> str | None:
    return None if t is None else pd.Timestamp(t).isoformat()


def _decode(row: sqlite3.Row) -> dict:
    out = dict(row)
    out["shapes"] = json.loads(out["shapes"] or "[]")
    out["facts"] = json.loads(out["facts"] or "{}")
    return out


class PlanStore:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> PlanStore:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ---------- meta ----------
    def get_meta(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM meta WHERE key = ?", [key]).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", [key, value])
        self._conn.commit()

    # ---------- phương án ----------
    def sync(self, plans: list[Plan], now: pd.Timestamp) -> None:
        """Đợt mới: phương án đang chờ mà nét vẽ đã xoá/sửa → `withdrawn`; phương án mới (chưa có bản đang chờ / đang
        mở cùng khoá) → thêm `pending`. Lệnh đã kích hoạt vẫn theo dõi tới khi kết thúc."""
        keys = {p.key for p in plans}
        live = {r["key"] for r in self.rows(ACTIVE)}
        for r in self.rows(("pending",)):
            if r["key"] not in keys:
                self._conn.execute("UPDATE plans SET status = 'withdrawn', updated_at = ? WHERE id = ?",
                                   [now.isoformat(), r["id"]])
        for p in plans:
            if p.key in live:
                continue
            self._conn.execute(
                "INSERT INTO plans (key, created_at, shape_id, kind, tf, direction, level, entry, sl, tp, atr, shapes, "
                "facts, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
                [p.key, now.isoformat(), p.shape_id, p.kind, p.tf, int(p.direction), p.level, p.entry, p.sl, p.tp,
                 p.atr, json.dumps(list(p.shapes), ensure_ascii=False), json.dumps(p.facts, ensure_ascii=False),
                 now.isoformat()])
        self._conn.commit()

    def rows(self, statuses: tuple[str, ...] | None = None, limit: int | None = None) -> list[dict]:
        where = f"WHERE status IN ({', '.join('?' * len(statuses))})" if statuses else ""
        tail = f" LIMIT {int(limit)}" if limit else ""
        sql = f"SELECT * FROM plans {where} ORDER BY id DESC{tail}"
        return [_decode(r) for r in self._conn.execute(sql, list(statuses or ()))]

    def get(self, plan_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM plans WHERE id = ?", [plan_id]).fetchone()
        return _decode(row) if row else None

    def set_outcome(self, plan_id: int, o: Outcome, now: pd.Timestamp) -> None:
        self._conn.execute(
            "UPDATE plans SET status = ?, entry_time = ?, entry_real = ?, sl_real = ?, exit_time = ?, exit = ?, r = ?, "
            "outcome_note = ?, updated_at = ? WHERE id = ?",
            [o.status, _iso(o.entry_time), o.entry, o.sl, _iso(o.exit_time), o.exit, o.r, o.note, now.isoformat(),
             plan_id])
        self._conn.commit()

    def review(self, plan_id: int, verdict: str | None, note: str | None, now: pd.Timestamp) -> dict | None:
        if verdict is not None and verdict not in VERDICTS:
            raise ValueError(f"verdict phải là một trong {VERDICTS}")
        self._conn.execute("UPDATE plans SET verdict = ?, note = ?, reviewed_at = ? WHERE id = ?",
                           [verdict, note, now.isoformat(), plan_id])
        self._conn.commit()
        return self.get(plan_id)

    def stats(self) -> dict[str, dict]:
        """Theo loại phương án: số đã kết thúc, thắng, R trung bình; tách theo đánh giá đồng ý / không đồng ý."""
        out: dict[str, dict] = {}
        for r in self.rows():
            s = out.setdefault(r["kind"], {"kind": r["kind"], "total": 0, "done": 0, "wins": 0, "sum_r": 0.0,
                                           "expired": 0, "agree": [0, 0.0], "disagree": [0, 0.0]})
            s["total"] += 1
            s["expired"] += r["status"] in ("expired", "invalidated")
            if r["status"] in RESOLVED and r["r"] is not None:
                s["done"] += 1
                s["wins"] += r["r"] > 0
                s["sum_r"] += r["r"]
                if r["verdict"] in VERDICTS:
                    s[r["verdict"]][0] += 1
                    s[r["verdict"]][1] += r["r"]
        for s in out.values():
            s["avg_r"] = s["sum_r"] / s["done"] if s["done"] else None
            for v in VERDICTS:
                n, total = s[v]
                s[v] = {"n": n, "avg_r": total / n if n else None}
        return out
