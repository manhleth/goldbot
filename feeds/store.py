"""Lưu bài đăng channel vào SQLite (idempotent theo channel + post_id)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from feeds.telegram_public import Post

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    channel TEXT, post_id INTEGER, time TEXT, text TEXT, photos TEXT, views TEXT, edited INTEGER, fetched_at TEXT,
    PRIMARY KEY (channel, post_id)
);
CREATE TABLE IF NOT EXISTS calls (
    channel TEXT, post_id INTEGER, time TEXT, symbol TEXT, is_analysis INTEGER, timeframe TEXT, direction TEXT,
    price_at_chart REAL, targets TEXT, invalidation REAL, horizon TEXT, tools TEXT, fib_levels TEXT, drawing TEXT,
    confidence TEXT, note TEXT, label_source TEXT, PRIMARY KEY (channel, post_id)
);
CREATE TABLE IF NOT EXISTS media (
    channel TEXT, post_id INTEGER, idx INTEGER, url TEXT, path TEXT, PRIMARY KEY (channel, post_id, idx)
);
CREATE TABLE IF NOT EXISTS channels (
    name TEXT PRIMARY KEY, added_at TEXT, last_sync TEXT, last_error TEXT
);
CREATE TABLE IF NOT EXISTS analyses (
    channel TEXT, post_id INTEGER, analyzed_at TEXT, channel_view TEXT, my_view TEXT, stance TEXT, proposal TEXT,
    levels TEXT, lessons TEXT, status TEXT, PRIMARY KEY (channel, post_id)
);
CREATE TABLE IF NOT EXISTS outlook_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT, decided_at TEXT, choice TEXT, proposal TEXT, comment TEXT,
    bias_id TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS outlook_seen (fingerprint TEXT PRIMARY KEY, first_seen TEXT);
"""
ANALYSIS_COLS = ("channel_view", "my_view", "stance", "direction", "proposal", "levels", "lessons")
JSON_COLS = ("proposal", "levels", "lessons")


class FeedStore:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        self._conn.executescript(SCHEMA)
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(analyses)")}
        if "direction" not in cols:  # chiều vàng của channel (BUY | SELL | NEUTRAL), thêm 2026-12-15
            self._conn.execute("ALTER TABLE analyses ADD COLUMN direction TEXT")
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "FeedStore":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def upsert(self, posts: list[Post]) -> int:
        """Ghi/cập nhật bài; trả số bài mới."""
        if not posts:
            return 0
        known = self.known_ids(posts[0].channel)
        now = pd.Timestamp.now(tz="UTC").isoformat()
        self._conn.executemany(
            "INSERT OR REPLACE INTO posts VALUES (?,?,?,?,?,?,?,?)",
            [(p.channel, p.post_id, p.time.isoformat(), p.text, json.dumps(p.photos), p.views, int(p.edited), now)
             for p in posts])
        self._conn.commit()
        return sum(p.post_id not in known for p in posts)

    def known_ids(self, channel: str) -> set[int]:
        return {row[0] for row in self._conn.execute("SELECT post_id FROM posts WHERE channel = ?", [channel])}

    def oldest_id(self, channel: str) -> int | None:
        row = self._conn.execute("SELECT MIN(post_id) FROM posts WHERE channel = ?", [channel]).fetchone()
        return row[0]

    def posts(self, channel: str) -> pd.DataFrame:
        return pd.read_sql("SELECT * FROM posts WHERE channel = ? ORDER BY post_id", self._conn, params=[channel])

    def missing_media(self, channel: str, only_ids: set[int] | None = None) -> list[tuple[int, int, str]]:
        rows = self._conn.execute("SELECT post_id, photos FROM posts WHERE channel = ?", [channel]).fetchall()
        rows = [r for r in rows if only_ids is None or r[0] in only_ids]
        have = {(r[0], r[1]) for r in self._conn.execute("SELECT post_id, idx FROM media WHERE channel = ?", [channel])}
        return [(pid, i, url) for pid, photos in rows for i, url in enumerate(json.loads(photos))
                if (pid, i) not in have]

    def save_calls(self, channel: str, labels: list[dict]) -> None:
        """Nhãn nhận định (ghi tay hoặc đọc ảnh), một dòng mỗi bài."""
        cols = ("post_id", "time", "symbol", "is_analysis", "timeframe", "direction", "price_at_chart", "targets",
                "invalidation", "horizon", "tools", "fib_levels", "drawing", "confidence", "note", "label_source")
        rows = []
        for lab in labels:
            values = [json.dumps(lab.get(c) or [], ensure_ascii=False) if c in ("targets", "tools", "fib_levels")
                      else (int(bool(lab.get(c))) if c == "is_analysis" else lab.get(c)) for c in cols]
            rows.append([channel, *values])
        self._conn.executemany(f"INSERT OR REPLACE INTO calls VALUES ({','.join('?' * (len(cols) + 1))})", rows)
        self._conn.commit()

    def calls(self, channel: str) -> pd.DataFrame:
        return pd.read_sql("SELECT * FROM calls WHERE channel = ? ORDER BY post_id", self._conn, params=[channel])

    def add_media(self, channel: str, post_id: int, idx: int, url: str, path: str) -> None:
        self._conn.execute("INSERT OR REPLACE INTO media VALUES (?,?,?,?,?)", [channel, post_id, idx, url, path])
        self._conn.commit()

    # ---------- channel người dùng thêm trên web (cộng với feeds.channels trong config) ----------
    def channels(self) -> list[dict]:
        cur = self._conn.execute("SELECT name, added_at, last_sync, last_error FROM channels ORDER BY added_at")
        return [dict(zip(("name", "added_at", "last_sync", "last_error"), row)) for row in cur]

    def add_channel(self, name: str) -> None:
        self._conn.execute("INSERT OR IGNORE INTO channels (name, added_at) VALUES (?, ?)",
                           [name, pd.Timestamp.now(tz="UTC").isoformat()])
        self._conn.commit()

    def remove_channel(self, name: str) -> None:
        self._conn.execute("DELETE FROM channels WHERE name = ?", [name])
        self._conn.commit()

    def mark_sync(self, name: str, error: str | None) -> None:
        self._conn.execute("INSERT OR IGNORE INTO channels (name, added_at) VALUES (?, ?)",
                           [name, pd.Timestamp.now(tz="UTC").isoformat()])
        self._conn.execute("UPDATE channels SET last_sync = ?, last_error = ? WHERE name = ?",
                           [pd.Timestamp.now(tz="UTC").isoformat(), error, name])
        self._conn.commit()

    def recent(self, channels: list[str], limit: int, before: str | None = None) -> list[dict]:
        """Bài mới nhất của các channel (kèm đường dẫn ảnh đã tải), mới trước."""
        if not channels:
            return []
        marks = ",".join("?" * len(channels))
        sql = f"SELECT channel, post_id, time, text, photos, views FROM posts WHERE channel IN ({marks})"
        params: list = list(channels)
        if before:
            sql += " AND time < ?"
            params.append(before)
        rows = self._conn.execute(sql + " ORDER BY time DESC LIMIT ?", params + [limit]).fetchall()
        media = {(c, p, i) for c, p, i in self._conn.execute(
            f"SELECT channel, post_id, idx FROM media WHERE channel IN ({marks})", channels)}
        return [{"channel": c, "post_id": p, "time": t, "text": text, "views": v,
                 "photos": [i for i in range(len(json.loads(photos))) if (c, p, i) in media],
                 "photo_count": len(json.loads(photos))} for c, p, t, text, photos, v in rows]

    # ---------- nhận xét bài (Claude đọc local qua `main.py feeds-digest` → `feeds-analysis --import`) ----------
    def save_analyses(self, rows: list[dict]) -> int:
        """rows: {channel, post_id, channel_view, my_view, stance, proposal, levels, lessons}; ghi đè, trạng thái pending
        (giữ trạng thái đã duyệt/bỏ nếu bài đã có nhận xét)."""
        now = pd.Timestamp.now(tz="UTC").isoformat()
        for r in rows:
            old = self._conn.execute("SELECT status FROM analyses WHERE channel = ? AND post_id = ?",
                                     [r["channel"], int(r["post_id"])]).fetchone()
            values = [json.dumps(r.get(c), ensure_ascii=False) if c in JSON_COLS else r.get(c) for c in ANALYSIS_COLS]
            self._conn.execute(f"INSERT OR REPLACE INTO analyses (channel, post_id, analyzed_at, {', '.join(ANALYSIS_COLS)}, "
                               f"status) VALUES ({','.join('?' * (len(ANALYSIS_COLS) + 4))})",
                               [r["channel"], int(r["post_id"]), now, *values, old[0] if old else "pending"])
        self._conn.commit()
        return len(rows)

    def analyses(self, keys: list[tuple[str, int]]) -> dict[tuple[str, int], dict]:
        out = {}
        for channel, post_id in keys:
            row = self._conn.execute(f"SELECT analyzed_at, {', '.join(ANALYSIS_COLS)}, status "
                                     "FROM analyses WHERE channel = ? AND post_id = ?", [channel, post_id]).fetchone()
            if row:
                item = dict(zip(("analyzed_at", *ANALYSIS_COLS, "status"), row))
                out[(channel, post_id)] = {k: json.loads(v) if k in JSON_COLS and v else v for k, v in item.items()}
        return out

    def set_analysis_status(self, channel: str, post_id: int, status: str) -> None:
        self._conn.execute("UPDATE analyses SET status = ? WHERE channel = ? AND post_id = ?", [status, channel, post_id])
        self._conn.commit()

    def unanalyzed(self, channels: list[str], since: pd.Timestamp) -> list[dict]:
        """Bài từ `since` chưa có nhận xét, cũ trước (để đọc theo thứ tự thời gian)."""
        marks = ",".join("?" * len(channels))
        rows = self._conn.execute(
            f"SELECT p.channel, p.post_id, p.time, p.text FROM posts p LEFT JOIN analyses a "
            f"ON a.channel = p.channel AND a.post_id = p.post_id WHERE p.channel IN ({marks}) AND p.time >= ? "
            f"AND a.post_id IS NULL ORDER BY p.time", [*channels, since.isoformat()]).fetchall()
        media = {}
        for c, p, path in self._conn.execute(f"SELECT channel, post_id, path FROM media WHERE channel IN ({marks}) "
                                             f"ORDER BY idx", channels):
            media.setdefault((c, p), []).append(path)
        return [{"channel": c, "post_id": p, "time": t, "text": text, "images": media.get((c, p), [])}
                for c, p, t, text in rows]

    # ---------- quyết định xu hướng sau mỗi lần cập nhật tin / channel (news/outlook.py) ----------
    def save_decision(self, fingerprint: str, choice: str, proposal: str | None, comment: str, bias_id: str | None,
                      note: str) -> dict:
        now = pd.Timestamp.now(tz="UTC").isoformat()
        cur = self._conn.execute("INSERT INTO outlook_decisions (fingerprint, decided_at, choice, proposal, comment, bias_id, "
                                 "note) VALUES (?,?,?,?,?,?,?)", [fingerprint, now, choice, proposal, comment, bias_id, note])
        self._conn.commit()
        return self.decisions(1)[0] if cur.lastrowid else {}

    def first_seen(self, fingerprint: str, now: pd.Timestamp) -> pd.Timestamp:
        """Lúc nhận xét này xuất hiện lần đầu (ghi lại nếu mới)."""
        self._conn.execute("INSERT OR IGNORE INTO outlook_seen VALUES (?, ?)", [fingerprint, now.isoformat()])
        self._conn.commit()
        row = self._conn.execute("SELECT first_seen FROM outlook_seen WHERE fingerprint = ?", [fingerprint]).fetchone()
        return pd.Timestamp(row[0])

    def decisions(self, limit: int = 20) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM outlook_decisions ORDER BY id DESC LIMIT ?", [limit])
        names = [c[0] for c in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def media_path(self, channel: str, post_id: int, idx: int) -> str | None:
        row = self._conn.execute("SELECT path FROM media WHERE channel = ? AND post_id = ? AND idx = ?",
                                 [channel, post_id, idx]).fetchone()
        return row[0] if row else None
