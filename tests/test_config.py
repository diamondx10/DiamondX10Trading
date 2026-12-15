"""load_config: tra ve ban sao doc lap cua DEFAULT.

Hoi quy v50: load_config dung dict(DEFAULT) (shallow) nen cfg tra ve
chia se dict "strategy" voi DEFAULT. Test _cfg_d1_only() trong
test_d1_regime.py gan cfg["strategy"]["soft_rules"] = [rule A3] lam
nhiem DEFAULT cho ca process — 20 test chay sau do (multitimeframe,
newsfeed, param_sweep, soft_rules_integration, strategy_comparison,
walkforward) fail vi rule A3 scope XAUUSD khong nam trong data.symbols
chi co EURUSD cua cfg rieng cua chung.
"""
from pathlib import Path

from diamondx10.config import DEFAULT, load_config

REPO_ROOT = Path(__file__).resolve().parent.parent

D1_RULE = {"name": "xauusd-d1-regime-filter",
           "scope": {"symbol": "XAUUSD"},
           "effect": "block",
           "condition": {"type": "d1_countertrend", "sma_period": 20}}


def test_load_config_deep_copies_default(tmp_path):
    # File config toi thieu KHONG co khoa strategy (giong config.yaml
    # stale tren VM) — dung truong hop kich hoat bug shallow copy.
    minimal = tmp_path / "config.yaml"
    minimal.write_text("language: en\n", encoding="utf-8")

    cfg = load_config(str(minimal))
    assert cfg["strategy"] is not DEFAULT["strategy"]

    cfg["strategy"]["soft_rules"] = [dict(D1_RULE)]
    cfg["strategy"]["per_symbol"] = {"XAUUSD": {"sma_fast": 5}}

    cfg2 = load_config(str(minimal))
    assert cfg2["strategy"].get("soft_rules") is None
    assert "XAUUSD" not in cfg2["strategy"].get("per_symbol", {})
    # DEFAULT goc khong bi nhiem.
    assert DEFAULT["strategy"].get("soft_rules") is None


def test_load_config_with_strategy_section_is_independent(tmp_path):
    # File co strategy: sua cfg tra ve cung khong duoc anh huong lan
    # load sau (data YAML moi duoc doc lai moi lan goi).
    with_strategy = tmp_path / "config.yaml"
    with_strategy.write_text(
        "strategy:\n  soft_rules: []\n", encoding="utf-8")

    cfg = load_config(str(with_strategy))
    cfg["strategy"]["soft_rules"] = [dict(D1_RULE)]
    cfg2 = load_config(str(with_strategy))
    assert cfg2["strategy"]["soft_rules"] == []


def test_shipped_config_has_no_session_gate():  # muc 88, v52; thay o muc 94, v60; thay o muc 98, v66
    # Ban goc (v52): config.example.yaml da go xauusd-session-gate,
    # khong con rule hour_window nao. Tu v60 (muc 94) cong phien
    # QUAY LAI o dang neo mui gio cho ca 2 symbol live — rule cu
    # xauusd-session-gate (gio UTC co dinh) van vang mat; 2 rule
    # morning-gate moi dung hour_window + tz America/New_York.
    # Tu v66 (muc 98): cong sang XAUUSD GO (FTMO1 moi gio) — chi
    # con eurusd-morning-gate. Tu v77 (muc 108): XAUUSD co cong
    # khung gio thuc XA-AW1 (2 rule hour_window neo mui gio).
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    rules = cfg.get("strategy", {}).get("soft_rules") or []
    assert not any(r.get("name") == "xauusd-session-gate" for r in rules)
    assert not any(r.get("name") == "xauusd-morning-gate" for r in rules)
    gates = {r.get("name"): r for r in rules
             if (r.get("condition") or {}).get("type") == "hour_window"}
    assert set(gates) == {"eurusd-awake-window-sgt",
                          "eurusd-awake-window-et",
                          "audusd-awake-window-sgt",
                          "audusd-awake-window-et",
                          "xauusd-awake-window-sgt",
                          "xauusd-awake-window-et"}
    for gate in gates.values():
        assert gate.get("effect") == "require"
    assert gates["eurusd-awake-window-sgt"].get("condition") == {
        "type": "hour_window",
        "hours": [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 0],
        "tz": "Asia/Singapore"}
    assert gates["eurusd-awake-window-et"].get("condition") == {
        "type": "hour_window",
        "hours": [23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
        "tz": "America/New_York"}
    assert gates["xauusd-awake-window-sgt"].get("condition") == {
        "type": "hour_window",
        "hours": [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 0],
        "tz": "Asia/Singapore"}
    assert gates["xauusd-awake-window-et"].get("condition") == {
        "type": "hour_window",
        "hours": [23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
        "tz": "America/New_York"}
    # Loc D1 cua A3 van con.
    assert any(r.get("name") == "xauusd-d1-regime-filter" for r in rules)


def test_shipped_config_has_r2_persist_gate():  # muc 89, v54
    # config.example.yaml co rule R2: A3 KHONG DOI + persist-gate
    # (chan khi trang thai D1 moi doi chua du 3 ngay). Rule phai
    # load + validate LOUD qua load_config (sai thi bao loi).
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    rules = cfg.get("strategy", {}).get("soft_rules") or []
    persist = [r for r in rules
               if r.get("name") == "xauusd-d1-persist-gate"]
    assert len(persist) == 1
    rule = persist[0]
    assert rule.get("scope") == {"symbol": "XAUUSD"}
    assert rule.get("effect") == "block"
    assert rule.get("condition") == {"type": "d1_persist_min",
                                     "days": 3}
    # Rule A3 van con, thu tu giu nguyen (regime-filter truoc).
    names = [r.get("name") for r in rules]
    assert names.index("xauusd-d1-regime-filter") < \
        names.index("xauusd-d1-persist-gate")
