import yaml

from core.config import load_config, local_path, save_local
from tests.conftest import ROOT


def _copy_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text((ROOT / "config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    return path


def test_local_file_overrides_only_given_keys(tmp_path):
    path = _copy_config(tmp_path)
    local_path(path).write_text("mt5: { symbol: GOLD }\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg["mt5"]["symbol"] == "GOLD"
    assert cfg["mt5"]["magic"] == load_config(path, local=False)["mt5"]["magic"]
    assert load_config(path, local=False)["mt5"]["symbol"] is None


def test_save_local_keeps_other_machine_settings(tmp_path):
    path = _copy_config(tmp_path)
    local_path(path).write_text("mt5: { path: C:/MT5/terminal64.exe }\n", encoding="utf-8")
    save_local(path, {"mt5": {"symbol": "GOLD"}})
    saved = yaml.safe_load(local_path(path).read_text(encoding="utf-8"))
    assert saved == {"mt5": {"path": "C:/MT5/terminal64.exe", "symbol": "GOLD"}}
    assert load_config(path)["mt5"]["path"] == "C:/MT5/terminal64.exe"
