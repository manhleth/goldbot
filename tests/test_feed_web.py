import pytest

from feeds.store import FeedStore
from web.services.feed_sync import all_channels, normalize


def test_normalize_channel_names():
    assert normalize("https://t.me/Lucytraining") == "Lucytraining"
    assert normalize("@Lucytraining") == "Lucytraining"
    assert normalize("t.me/s/MJCapitalChannel/") == "MJCapitalChannel"
    with pytest.raises(ValueError):
        normalize("bad name!")


def test_channels_merge_config_and_user_added(tmp_path):
    with FeedStore(tmp_path / "f.db") as store:
        store.add_channel("Lucytraining")
        store.add_channel("OtherChan")
        assert all_channels({"channels": ["MJCapitalChannel", "Lucytraining"]}, store) == \
            ["MJCapitalChannel", "Lucytraining", "OtherChan"]
        store.mark_sync("OtherChan", "timeout")
        assert next(c for c in store.channels() if c["name"] == "OtherChan")["last_error"] == "timeout"


def test_analyses_saved_and_hidden_from_unanalyzed(tmp_path):
    import json

    import pandas as pd

    from feeds.digest import import_file
    from feeds.telegram_public import Post

    db = tmp_path / "f.db"
    with FeedStore(db) as store:
        t = pd.Timestamp.now(tz="UTC")
        store.upsert([Post("Chan", 1, t, "vàng phá tam giác"), Post("Chan", 2, t, "btc")])
        assert [p["post_id"] for p in store.unanalyzed(["Chan"], t - pd.Timedelta(days=1))] == [1, 2]
    good = {"channel": "Chan", "post_id": 1, "channel_view": "SELL", "my_view": "đồng ý", "stance": "agree",
            "proposal": {"block": "BUY", "release_above": 3975.0, "hours": 168, "note": "x"}, "levels": [], "lessons": []}
    path = tmp_path / "a.json"
    path.write_text(json.dumps([good]), encoding="utf-8")
    assert import_file(str(db), path) == 1
    path.write_text(json.dumps([{**good, "proposal": {"block": "LONG", "hours": 1}}]), encoding="utf-8")
    with pytest.raises(ValueError):
        import_file(str(db), path)                                     # đề xuất sai → không nạp
    with FeedStore(db) as store:
        assert [p["post_id"] for p in store.unanalyzed(["Chan"], t - pd.Timedelta(days=1))] == [2]
        a = store.analyses([("Chan", 1)])[("Chan", 1)]
        assert a["status"] == "pending" and a["proposal"]["release_above"] == 3975.0
