"""Guard tài khoản (account.require_demo) với MT5 giả lập."""
from types import SimpleNamespace

import pytest

from core.types import Direction
from execution.mt5_broker import DemoAccountRequired, MT5Broker


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL = 0, 2
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2

    def __init__(self, trade_mode):
        self.trade_mode = trade_mode
        self.sent = []

    def account_info(self):
        return SimpleNamespace(trade_mode=self.trade_mode, margin_mode=2, equity=1000.0)

    def order_send(self, request):
        self.sent.append(request)


def test_real_account_blocks_everything_when_demo_required():
    mt5 = FakeMT5(FakeMT5.ACCOUNT_TRADE_MODE_REAL)
    broker = MT5Broker(mt5, "XAUUSD", 1, 10, 0, require_demo=True)
    with pytest.raises(DemoAccountRequired):
        broker.ensure_allowed()
    with pytest.raises(DemoAccountRequired):
        broker._send({"action": 1})
    assert mt5.sent == []


def test_demo_account_passes_guard():
    MT5Broker(FakeMT5(FakeMT5.ACCOUNT_TRADE_MODE_DEMO), "XAUUSD", 1, 10, 0).ensure_allowed()


def test_real_account_allowed_when_demo_not_required():
    mt5 = FakeMT5(FakeMT5.ACCOUNT_TRADE_MODE_REAL)
    mt5.TRADE_RETCODE_DONE = 10009
    mt5.order_send = lambda request: mt5.sent.append(request) or SimpleNamespace(retcode=10009)
    broker = MT5Broker(mt5, "XAUUSD", 1, 10, 0, require_demo=False)
    broker.ensure_allowed()
    broker._send({"action": 1})
    assert mt5.sent == [{"action": 1}] and not broker.is_demo()
