import pandas as pd
import pytest

from execution import manual_bias as mb

T0 = pd.Timestamp("2026-12-01 08:00", tz="UTC")


def _bars(closes):
    t = pd.date_range(T0, periods=len(closes), freq="15min")
    return pd.DataFrame({"close_time": t + pd.Timedelta(minutes=15), "close": closes})


def test_block_until_close_above_release_level():
    item = mb.new_item("BUY", T0, release_above=4400.0, note="đỉnh D1")
    now = T0 + pd.Timedelta(hours=2)
    assert mb.block_reason([item], "BUY", now, _bars([4380, 4395, 4399])) == "manual_bias"
    assert mb.block_reason([item], "SELL", now, _bars([4380])) is None          # chỉ chặn BUY
    assert mb.block_reason([item], "BUY", now, _bars([4380, 4401])) is None     # đã đóng cửa vượt mốc → hết
    items, changed = mb.refresh([item], now, _bars([4380, 4401]))
    assert changed and items[0]["ended_by"] == "price_above"


def test_expiry_and_validation():
    item = mb.new_item("BOTH", T0, hours=4)
    assert mb.block_reason([item], "SELL", T0 + pd.Timedelta(hours=3), None) == "manual_bias"
    assert mb.block_reason([item], "SELL", T0 + pd.Timedelta(hours=5), None) is None
    with pytest.raises(ValueError):
        mb.new_item("BUY", T0)                                                   # thiếu điều kiện kết thúc
    with pytest.raises(ValueError):
        mb.new_item("LONG", T0, hours=1)
