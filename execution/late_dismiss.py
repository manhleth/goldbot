"""Tín hiệu bị lỡ người dùng bấm "Bỏ qua" trên web (kv `late_dismissed` của journal bot).

Tín hiệu bỏ qua: không hiện trong danh sách vào trễ và bot không tự vào khi hết hoãn tin/spread. Lưu kèm hạn vào trễ
của tín hiệu; quá hạn thì xoá khỏi kv (tín hiệu đã hết hiệu lực, không cần nhớ).
"""
from __future__ import annotations

import json

import pandas as pd

from execution.bot_settings import KV

KEY = "late_dismissed"


def _load(journal: KV) -> dict[str, str]:
    return json.loads(journal.get_kv(KEY) or "{}")


def dismissed(journal: KV) -> set[str]:
    return set(_load(journal))


def dismiss(journal: KV, key: str, expires: str, now: pd.Timestamp) -> None:
    items = {k: v for k, v in _load(journal).items() if pd.Timestamp(v) > now}
    items[key] = expires
    journal.set_kv(KEY, json.dumps(items))
