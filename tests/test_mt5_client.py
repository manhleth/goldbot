from types import SimpleNamespace

import pytest

from core import mt5_client
from core.mt5_client import broker_symbol, connect, find_symbol

ALIASES = ["XAUUSD", "GOLD"]


def test_find_symbol_prefers_exact_alias_in_alias_order():
    assert find_symbol(["GOLD", "XAUUSD", "EURUSD"], ALIASES) == "XAUUSD"
    assert find_symbol(["EURUSD", "GOLD", "GOLDEUR"], ALIASES) == "GOLD"


def test_find_symbol_accepts_account_suffix_but_not_other_instruments():
    assert find_symbol(["EURUSDm", "XAUUSDm", "XAUEURm"], ALIASES) == "XAUUSDm"
    assert find_symbol(["GOLDm#", "SILVERm#"], ALIASES) == "GOLDm#"
    assert find_symbol(["EURUSDmicro", "GOLDmicro"], ALIASES) == "GOLDmicro"
    assert find_symbol(["GOLDEUR", "XAUEUR", "EURUSD"], ALIASES) is None


def test_broker_symbol_defaults_to_canonical_symbol(cfg):
    assert broker_symbol(cfg) == cfg["symbol"]
    cfg["mt5"]["symbol"] = "GOLD"
    assert broker_symbol(cfg) == "GOLD"


class FakeMT5:
    SYMBOL_TRADE_MODE_FULL = 4

    def __init__(self, names):
        self.names, self.selected = names, None

    def symbols_get(self):
        return [SimpleNamespace(name=n, trade_mode=self.SYMBOL_TRADE_MODE_FULL) for n in self.names]

    def symbol_select(self, name, _enable):
        self.selected = name
        return name in self.names

    def last_error(self):
        return (-1, "not found")

    def shutdown(self):
        pass


def test_connect_selects_broker_symbol_and_hints_when_missing(cfg, monkeypatch):
    fake = FakeMT5(["EURUSD", "GOLD"])
    monkeypatch.setattr(mt5_client, "initialize", lambda _cfg: fake)
    with pytest.raises(ConnectionError, match="broker có GOLD"):
        connect(cfg)
    cfg["mt5"]["symbol"] = "GOLD"
    assert connect(cfg) is fake and fake.selected == "GOLD"
