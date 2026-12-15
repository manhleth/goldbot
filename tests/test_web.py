"""Smoke test API web với config cô lập (không MT5, cache giả lập trong thư mục tạm)."""
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from data.candles import resample
from tests.conftest import ROOT, random_walk_m15
from web.app import create_app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("web")
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["mt5"]["path"] = str(tmp / "no-terminal.exe")
    cfg["data"]["cache_dir"] = str(tmp / "cache")
    cfg["journal"] = {"live_db": str(tmp / "live.db"), "backtest_db": str(tmp / "backtest.db")}
    cfg["news"]["db"] = str(tmp / "news.db")
    cfg["feeds"]["db"] = str(tmp / "feeds.db")
    for name, bot in cfg["bots"].items():
        bot["journal"] = str(tmp / f"bot_{name}.db")
    cfg["live"]["stop_file"] = str(tmp / "STOP")
    (tmp / "cache").mkdir()
    m5 = random_walk_m15(days=60, tf="M5")  # đủ >200 nến H4 cho EMA200
    for tf in ("M5", "M15", "H1", "H4"):
        frame = m5 if tf == "M5" else resample(m5, tf)
        frame.drop(columns="close_time").to_csv(tmp / "cache" / f"XAUUSD_{tf}.csv", index=False)
    config_path = tmp / "config.yaml"
    config_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return TestClient(create_app(ROOT, config_path)), config_path


def test_status_and_market(client):
    c, _ = client
    status = c.get("/api/status").json()
    assert status["mt5"]["connected"] is False and status["bot"]["running"] is False
    candles = c.get("/api/candles", params={"tf": "M15", "bars": 50}).json()
    assert candles["source"] == "cache" and len(candles["candles"]) == 50 and "50" in candles["ema"]
    analysis = c.get("/api/analysis", params={"tf": "M15"}).json()
    assert analysis["ready"] and set(analysis["biases"]) == {"H4"}
    assert c.get("/api/candles", params={"tf": "D1"}).status_code == 400  # D1 không còn trong config


def test_journal_endpoints_empty(client):
    c, _ = client
    assert c.get("/api/positions").json() == {"legs": [], "unmanaged": []}
    assert c.get("/api/trades", params={"mode": "live"}).json() == []
    assert c.get("/api/report", params={"mode": "live"}).json()["summary"] is None
    assert c.get("/api/report", params={"mode": "backtest"}).status_code == 404
    assert c.get("/api/trades", params={"mode": "x"}).status_code == 400


def test_kill_switch_and_news_import(client):
    c, _ = client
    assert c.post("/api/killswitch", json={"enabled": True}).json()["kill_switch"] is True
    assert c.post("/api/killswitch", json={"enabled": False}).json()["kill_switch"] is False
    csv = b"time,title,country,impact,forecast,previous\n2030-01-10T13:30:00Z,CPI m/m,USD,High,0.4%,0.2%\n"
    assert c.post("/api/news/import", files={"file": ("n.csv", csv)}).json() == {"count": 1}
    events = c.get("/api/news", params={"days_back": 0, "days_ahead": 4000}).json()["events"]
    assert events[-1]["gold"] == "SELL"


def test_config_validation_keeps_file(client):
    c, path = client
    before = Path(path).read_text(encoding="utf-8")
    bad = before.replace("require_demo: false", "require_demo: maybe")
    assert c.put("/api/config", json={"text": bad}).status_code == 400
    assert Path(path).read_text(encoding="utf-8") == before


def test_bias_force_needs_risk_ack_and_end_force_clears_all_bots(client):
    import pandas as pd

    from execution import manual_bias
    from journal.db import Journal

    c, config_path = client
    body = {"bots": ["swing"], "force": "BUY", "risk_ack": False, "release_above": 4100, "release_below": None,
            "hours": None, "note": ""}
    assert c.post("/api/bias", json=body).status_code == 400                     # thiếu xác nhận rủi ro
    block = c.post("/api/bias", json={**body, "force": None, "block": "SELL"}).json()
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    now = pd.Timestamp.now(tz="UTC")
    force = manual_bias.new_item(None, now, release_above=4100.0, force="BUY", risk_ack=True)
    for name in cfg["bots"]:
        with Journal(cfg["bots"][name]["journal"]) as j:
            manual_bias.save(j, manual_bias.load(j) + [force])
    assert c.delete("/api/bias/force").json() == {"ended": len(cfg["bots"])}
    items = {(i["bot"], i["id"]): i for i in c.get("/api/bias").json()}
    assert all(items[(name, force["id"])]["ended_by"] == "manual" for name in cfg["bots"])
    assert items[("swing", block["id"])]["ended_by"] is None                     # chặn chiều thường giữ nguyên


def test_late_chart_needs_listed_signal_with_pattern_geometry(client):
    import json

    from journal.db import Journal

    c, config_path = client
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    name = next(iter(cfg["bots"]))
    with Journal(cfg["bots"][name]["journal"]) as journal:
        journal.set_kv("late_candidates", json.dumps({"checked_at": "2030-01-01T00:00:00+00:00", "items": [
            {"key": "k1", "direction": "SELL", "time": "2030-01-01T00:00:00+00:00", "reasons": [], "meta": None}]}))
    assert c.get(f"/api/bots/{name}/late-chart", params={"key": "khac"}).status_code == 404
    missing = c.get(f"/api/bots/{name}/late-chart", params={"key": "k1"})
    assert missing.status_code == 404 and "hình học" in missing.json()["detail"]


def test_dismissed_late_signal_hidden_and_pruned_after_expiry(client):
    import json

    import pandas as pd

    from execution import late_dismiss
    from journal.db import Journal

    c, config_path = client
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    name = next(iter(cfg["bots"]))
    item = {"key": "k2", "direction": "BUY", "time": "2030-01-01T00:00:00+00:00", "expires": "2099-01-01T00:00:00+00:00",
            "reasons": [], "meta": None}
    with Journal(cfg["bots"][name]["journal"]) as journal:
        journal.set_kv("late_candidates", json.dumps({"checked_at": None, "items": [item]}))
        journal.set_kv(late_dismiss.KEY, json.dumps({"old": "2000-01-01T00:00:00+00:00"}))
    summary = lambda: next(b for b in c.get("/api/bots/summary").json() if b["name"] == name)
    assert [i["key"] for i in summary()["late"]] == ["k2"]
    assert c.post(f"/api/bots/{name}/late/dismiss", json={"key": "k2"}).json()["dismissed"] is True
    assert summary()["late"] == []
    with Journal(cfg["bots"][name]["journal"]) as journal:
        assert json.loads(journal.get_kv(late_dismiss.KEY)) == {"k2": item["expires"]}  # "old" hết hạn → xoá


def test_late_item_carries_signal_id_and_signal_review_uses_meta_entry_sl(client):
    import json

    from journal.db import Journal
    from web.services.review_chart import load_item

    c, config_path = client
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    name = next(iter(cfg["bots"]))
    key = "m:neckline_break@H4:203001010000:BUY"
    with Journal(cfg["bots"][name]["journal"]) as journal:
        journal.insert("signals", [{"time": "2030-01-01T00:00:00+00:00", "setup": "m", "direction": "BUY",
                                    "accepted": 0, "reject_reason": "learning_insufficient", "setup_key": key,
                                    "meta": json.dumps({"tf": "H4", "entry": 3707.4, "sl_dist": 50.0})}])
        journal.set_kv("late_candidates", json.dumps({"checked_at": None, "items": [
            {"key": key, "direction": "BUY", "time": "2030-01-01T00:00:00+00:00", "expires": "2099-01-01T00:00:00+00:00",
             "reasons": [], "meta": None}, {**{"key": "khac", "direction": "BUY", "time": "2030-01-01T00:00:00+00:00",
                                              "expires": "2099-01-01T00:00:00+00:00", "reasons": [], "meta": None}}]}))
        late = next(b for b in c.get("/api/bots/summary").json() if b["name"] == name)["late"]
        ids = {i["key"]: i["signal_id"] for i in late}
        assert ids["khac"] is None and ids[key] is not None
        item = load_item(journal, "signal", ids[key], None)
    assert item["entry"] == 3707.4 and item["sl"] == 3657.4


def test_outlook_asks_again_after_decision_only_when_inputs_change(client):
    from feeds.store import FeedStore

    c, config_path = client
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    first = c.get("/api/outlook").json()
    assert first["pending"] is True and first["votes"][0]["source"] == "news" and first["comment"]
    assert c.post("/api/outlook/decide", json={"fingerprint": first["fingerprint"], "choice": "force:BUY"}).status_code == 400
    assert {b["bot"] for b in first["own"]} == set(cfg["bots"]) and all("allow" in b for b in first["own"])
    c.post("/api/bias", json={"bots": list(cfg["bots"]), "block": "SELL", "hours": 5, "note": ""})
    done = c.post("/api/outlook/decide", json={"fingerprint": first["fingerprint"], "choice": "auto"}).json()
    assert done["choice"] == "auto" and "kết thúc" in done["note"]          # bot tự quyết = bỏ điều chỉnh tay
    assert not [i for i in c.get("/api/bias").json() if i["active"] and not i.get("ended_by")]
    again = c.get("/api/outlook").json()
    assert again["pending"] is False and again["decisions"][0]["id"] == done["id"]
    with FeedStore(cfg["feeds"]["db"]) as store:   # bài mới có nhận xét → hỏi lại
        store._conn.execute("INSERT INTO posts VALUES (?,?,?,?,?,?,?,?)",
                            ["MJCapitalChannel", 1, pd_now(), "gold buy", "[]", "", 0, pd_now()])
        store._conn.commit()
        store.save_analyses([{"channel": "MJCapitalChannel", "post_id": 1, "channel_view": "mua vàng", "my_view": "",
                              "stance": "neutral", "direction": "BUY", "proposal": None, "levels": [], "lessons": []}])
    after = c.get("/api/outlook").json()
    assert after["pending"] is True
    assert next(v for v in after["votes"] if v["source"] == "channels")["direction"] == 1


def pd_now() -> str:
    import pandas as pd
    return pd.Timestamp.now(tz="UTC").isoformat()


def test_bias_change_on_main_page_counts_as_outlook_decision(client):
    c, config_path = client
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    view = c.get("/api/outlook").json()
    if not view["pending"]:  # đảm bảo đang có cập nhật chưa quyết: đổi nhận xét bằng một bài mới
        from feeds.store import FeedStore
        with FeedStore(cfg["feeds"]["db"]) as store:
            store._conn.execute("INSERT INTO posts VALUES (?,?,?,?,?,?,?,?)",
                                ["MJCapitalChannel", 2, pd_now(), "gold sell", "[]", "", 0, pd_now()])
            store._conn.commit()
        assert c.get("/api/outlook").json()["pending"] is True
    item = c.post("/api/bias", json={"bots": list(cfg["bots"]), "block": "BUY", "hours": 5, "note": ""}).json()
    assert c.get("/api/outlook").json()["pending"] is False          # chặn ở trang chính = đã quyết
    for name in cfg["bots"]:
        c.delete(f"/api/bias/{name}/{item['id']}")
