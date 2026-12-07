"""Test muc 96 (v64) — quickstart step-6 dry-run crash tren Windows.

Bug: _write_config dung text.replace("provider: simulated", ..., 1) —
occurrence dau tien trong config.example.yaml la dong COMMENT
"# provider: simulated | mt5" o muc data:, nen replace ghi vao comment
va dong that "  provider: simulated" con nguyen -> config.yaml sinh ra
giu provider 'simulated'. Step 6 chay mt5-dry-run: build_feed tra
SimulatedFeed, _mt5_context goi feed.account_info() vo dieu kien ->
AttributeError (khong nam trong tuple exception duoc catch) -> ca 4
desk dry-run chet, quickstart exit 1 truoc khi start live/web UI.

Test (a) phai FAIL tren code truoc fix va PASS sau fix; test (b) kiem
tra _mt5_context bao ValueError ro rang thay vi AttributeError.
"""

import importlib.util
import shutil
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_quickstart():
    spec = importlib.util.spec_from_file_location(
        "quickstart_rule96", REPO_ROOT / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qs = load_quickstart()


def _generate_config(tmp_path, monkeypatch):
    shutil.copy(REPO_ROOT / "config.example.yaml",
                tmp_path / "config.example.yaml")
    monkeypatch.setattr(qs, "ROOT", tmp_path)
    qs._write_config("Exness-MT5Trial6", 987654321)
    return (tmp_path / "config.yaml").read_text(encoding="utf-8")


def test_write_config_sets_provider_mt5(tmp_path, monkeypatch):
    """(a) config.yaml sinh ra phai co data.provider == 'mt5' khi parse
    YAML — truoc fix no la 'simulated' vi replace trung dong comment."""
    text = _generate_config(tmp_path, monkeypatch)
    cfg = yaml.safe_load(text)
    assert cfg["data"]["provider"] == "mt5"


def test_write_config_keeps_comment_and_login_server(tmp_path,
                                                      monkeypatch):
    """Dong comment mo ta provider van la comment; login/server ghi vao
    dung khoi mt5 top-level (khong lech sang profiles)."""
    text = _generate_config(tmp_path, monkeypatch)
    assert "# provider: simulated | mt5" in text
    cfg = yaml.safe_load(text)
    assert cfg["mt5"]["login"] == 987654321
    assert cfg["mt5"]["server"] == "Exness-MT5Trial6"


def test_mt5_context_simulated_provider_raises_value_error():
    """(b) _mt5_context voi provider 'simulated' phai bao ValueError ro
    rang (duoc catch trong vong dry-run) thay vi AttributeError."""
    from diamondx10.__main__ import _mt5_context

    cfg = {"data": {"provider": "simulated",
                    "symbols": {"forex": ["EURUSD"]}},
           "mt5": {"server": "Exness-MT5Trial6"}}
    with pytest.raises(ValueError, match="provider"):
        _mt5_context(cfg, "forex", mt5_module=object())
