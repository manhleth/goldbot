"""Nhận xét chung về xu hướng sau mỗi lần cập nhật tin Mỹ / channel (news/outlook.py)."""
from news import outlook

OC = {"channel_hours": 48, "trend_tfs": ["D1", "H4"], "weights": {"news": 1, "channels": 1, "trend": 1}, "min_score": 2}


def _frame(tf: str, state: int) -> dict:
    return {"tf": tf, "state": state, "close": 1.0, "ema_fast": 1.0, "ema_slow": 1.0}


def _post(i: int, analysis: dict | None) -> dict:
    return {"channel": "A", "post_id": i, "analysis": analysis}


def test_analysis_direction_uses_field_then_proposal():
    assert outlook.analysis_direction(None) is None
    assert outlook.analysis_direction({"stance": "not_analysis", "direction": "BUY"}) is None
    assert outlook.analysis_direction({"stance": "agree", "direction": "SELL"}) == -1
    assert outlook.analysis_direction({"stance": "agree", "proposal": {"block": "SELL"}}) == 1     # chặn SELL → nghiêng BUY
    assert outlook.analysis_direction({"stance": "neutral", "proposal": None}) == 0


def test_build_proposes_when_sources_agree_and_lists_against():
    news = {"direction": "BUY", "score": 1, "events": [{"time": 1, "title": "CPI m/m", "gold": "BUY"}]}
    posts = [_post(1, {"stance": "agree", "direction": "BUY"}), _post(2, None)]
    view = outlook.build(news, posts, [_frame("D1", 1), _frame("H4", -1)], OC, 24)
    assert view["score"] == 2 and view["proposal"] == "BUY" and view["against"] == ["EMA H4"]
    assert view["unread"] == 1 and "1 bài chưa nhận xét" in view["votes"][1]["detail"]
    weak = outlook.build({"direction": "NEUTRAL", "score": 0, "events": []}, [], [_frame("D1", 1)], OC, 24)
    assert weak["proposal"] is None and "để bot tự theo" in weak["comment"]


def test_fingerprint_changes_with_inputs_not_with_time():
    news = {"direction": "NEUTRAL", "score": 0, "events": []}
    a = outlook.build(news, [_post(1, None)], [_frame("H4", 1)], OC, 24)["fingerprint"]
    assert outlook.build(news, [_post(1, None)], [_frame("H4", 1)], OC, 24)["fingerprint"] == a
    assert outlook.build(news, [_post(1, {"stance": "agree", "direction": "SELL"})], [_frame("H4", 1)], OC, 24)["fingerprint"] != a
    assert outlook.build(news, [_post(1, None)], [_frame("H4", -1)], OC, 24)["fingerprint"] != a
