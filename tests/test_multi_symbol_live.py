"""Test muc 90 — live da symbol: lich lech pha theo symbol, verdict
PTCB rieng tung symbol (kho + FA gate + verdict-watch pull-all).

Khong can MT5/terminal that: lich + kho verdict + gate deu la ham
thuan / doc file tam.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import verdict_auto
from diamondx10.live import (
    _aligned_start_epoch,
    _apply_fa_gate,
    _seconds_until_next_boundary,
    desk_start_offset,
    symbol_schedule,
)
from diamondx10.synthesis import (
    load_verdict,
    load_verdict_for_symbol,
    load_verdicts,
    save_verdict,
    validate_verdict,
)

ACTIVE = ["xauusd", "forex", "crypto", "us_securities", "oil"]
SYMBOLS = {
    "xauusd": ["XAUUSD"],
    "forex": ["EURUSD"],
    "crypto": ["BTCUSD", "BNBUSD", "ETHUSD"],
    "us_securities": ["AMD", "INTC", "NVDA"],
    "oil": ["UKOIL", "USOIL"],
}
EXPECTED = {"XAUUSD": 0, "EURUSD": 60, "BTCUSD": 120, "BNBUSD": 180,
            "ETHUSD": 240, "AMD": 300, "INTC": 360, "NVDA": 420,
            "UKOIL": 480, "USOIL": 540}


def _cfg(**live_over):
    live = {"stagger_step_seconds": 60, "interval_min": 15}
    live.update(live_over)
    return {"capital": {"active_desks": list(ACTIVE)},
            "data": {"symbols": dict(SYMBOLS)}, "live": live}


# ------------------------------------------------------------ lich
def test_symbol_schedule_matches_documented_table():
    assert symbol_schedule(_cfg()) == EXPECTED


def test_symbol_schedule_offsets_distinct_and_inside_cycle():
    schedule = symbol_schedule(_cfg())
    assert len(schedule) == 10
    assert len(set(schedule.values())) == 10  # khong 2 symbol trung moc
    assert all(0 <= off < 900 for off in schedule.values())


def test_symbol_schedule_stable_across_calls():
    cfg = _cfg()
    assert symbol_schedule(cfg) == symbol_schedule(cfg)


def test_symbol_schedule_override_and_validation():
    cfg = _cfg(symbol_offsets_seconds={"XAUUSD": 30})
    schedule = symbol_schedule(cfg)
    assert schedule["XAUUSD"] == 30
    assert schedule["EURUSD"] == 60  # cac symbol khac giu nguyen
    bad = _cfg(symbol_offsets_seconds={"XAUUSD": 900})
    with pytest.raises(ValueError):
        symbol_schedule(bad)
    bad2 = _cfg(symbol_offsets_seconds={"NVDA": -5})
    with pytest.raises(ValueError):
        symbol_schedule(bad2)


def test_desk_start_offsets():
    cfg = _cfg()
    schedule = symbol_schedule(cfg)
    assert desk_start_offset(cfg, "xauusd", schedule) == 0
    assert desk_start_offset(cfg, "forex", schedule) == 60
    assert desk_start_offset(cfg, "crypto", schedule) == 120
    assert desk_start_offset(cfg, "us_securities", schedule) == 300
    assert desk_start_offset(cfg, "oil", schedule) == 480


def test_seconds_until_next_boundary_with_offset():
    boundary = 1700000000 - (1700000000 % 900)
    now = datetime.fromtimestamp(boundary + 30)
    assert _seconds_until_next_boundary(15, now=now) == 870
    # Offset +60: moc chay tiep theo la boundary+60 -> con 30 giay.
    assert _seconds_until_next_boundary(
        15, now=now, offset_seconds=60) == 30


def test_aligned_start_epoch_no_drift():
    boundary = 1700000000 - (1700000000 % 900)
    # Dang o boundary+30, offset 60 -> moc ke tiep la boundary+60.
    assert _aligned_start_epoch(15, 60, boundary + 30) == boundary + 60
    # Dung ngay tren moc -> bat dau ngay (khong cho them 1 chu ky).
    assert _aligned_start_epoch(15, 60, boundary + 60) == boundary + 60
    # Moc sau tinh tu dong ho tuong: boundary+60+900, khong truot.
    assert _aligned_start_epoch(
        15, 60, boundary + 61) == boundary + 60 + 900


# ------------------------------------------------- kho verdict
def _verdict(desk, direction="buy", confidence=0.8, symbol=None,
             age_hours=0, analyst="Rich"):
    created = (datetime.now(timezone.utc)
               - timedelta(hours=age_hours)).isoformat()
    v = {"desk": desk, "analyst": analyst, "direction": direction,
         "confidence": confidence, "drivers": ["d"], "risks": ["r"],
         "note": "test", "created_utc": created}
    if symbol:
        v["symbol"] = symbol
    return v


def test_validate_verdict_keeps_symbol_and_oil_desk():
    v = validate_verdict(_verdict("oil", symbol="UKOIL"))
    assert v["symbol"] == "UKOIL" and v["desk"] == "oil"
    legacy = validate_verdict(_verdict("crypto"))
    assert "symbol" not in legacy  # khong symbol -> dict y het cu


def test_two_symbols_of_one_desk_do_not_clobber(tmp_path):
    store = tmp_path / "verdicts.json"
    save_verdict(_verdict("crypto", "buy", 0.8, symbol="BTCUSD"), store)
    save_verdict(_verdict("crypto", "sell", 0.7, symbol="ETHUSD"), store)
    verdicts = load_verdicts(store)
    assert verdicts["BTCUSD"]["direction"] == "buy"
    assert verdicts["ETHUSD"]["direction"] == "sell"


def test_load_verdict_for_symbol_prefers_symbol_then_desk(tmp_path):
    store = tmp_path / "verdicts.json"
    save_verdict(_verdict("crypto", "buy", 0.8), store)  # cap desk
    save_verdict(_verdict("crypto", "sell", 0.9, symbol="BTCUSD",
                          age_hours=-1), store)  # rieng BTC, moi hon
    got = load_verdict_for_symbol(store, "BTCUSD", "crypto")
    assert got["direction"] == "sell"  # verdict rieng thang cap desk
    got_eth = load_verdict_for_symbol(store, "ETHUSD", "crypto")
    assert got_eth["direction"] == "buy"  # khong co rieng -> cap desk
    assert load_verdict_for_symbol(store, "XAUUSD", "xauusd") is None


def test_legacy_desk_only_store_still_loads(tmp_path):
    store = tmp_path / "verdicts.json"
    store.write_text(json.dumps(
        {"xauusd": _verdict("xauusd", "buy", 0.7, analyst="Yumi")}),
        encoding="utf-8")
    assert load_verdict(store, "xauusd")["direction"] == "buy"
    got = load_verdict_for_symbol(store, "XAUUSD", "xauusd")
    assert got["direction"] == "buy"


# ------------------------------------------------------- FA gate
def test_fa_gate_uses_symbol_verdict_over_desk(tmp_path):
    store = tmp_path / "verdicts.json"
    # Desk crypto: buy (hoa voi TA BUY); rieng BTCUSD: sell manh ->
    # chi BTCUSD bi chan, ETHUSD dung verdict desk.
    save_verdict(_verdict("crypto", "buy", 0.8), store)
    save_verdict(_verdict("crypto", "sell", 0.9, symbol="BTCUSD"), store)
    cfg = {}
    synth, note, verdict = _apply_fa_gate(
        cfg, "crypto", "BUY", verdict_store=store, symbol="BTCUSD")
    assert verdict["symbol"] == "BTCUSD"
    assert synth["blocked"] is True  # mau thuan manh -> chan rieng BTC
    synth2, _note2, verdict2 = _apply_fa_gate(
        cfg, "crypto", "BUY", verdict_store=store, symbol="ETHUSD")
    assert verdict2.get("symbol") is None  # ve verdict cap desk
    assert synth2["blocked"] is False


def test_fa_gate_missing_symbol_verdict_is_factor_half(tmp_path):
    store = tmp_path / "verdicts.json"  # chua ton tai
    synth, note, verdict = _apply_fa_gate(
        {}, "oil", "BUY", verdict_store=store, symbol="UKOIL")
    assert verdict is None and note == "FA: chua co"
    assert synth["blocked"] is False and synth["size"] == 0.5


# ------------------------------------------- verdict-watch pull-all
def _cfg_all_symbols():
    return {"fund": {"desks": {d: {} for d in
                               ["forex", "xauusd", "crypto",
                                "us_securities", "oil"]}},
            "data": {"symbols": dict(SYMBOLS)}}


def test_configured_symbols_covers_all_ten():
    pairs = verdict_auto.configured_symbols(_cfg_all_symbols())
    assert [s for _d, s in pairs] == [
        "EURUSD", "XAUUSD", "BTCUSD", "BNBUSD", "ETHUSD",
        "AMD", "INTC", "NVDA", "UKOIL", "USOIL"]


def test_pull_all_stores_each_symbol(tmp_path):
    repo = tmp_path / "repo"
    vdir = repo / "verdicts"
    vdir.mkdir(parents=True)
    now = datetime.now(timezone.utc)
    for symbol, direction in (("BTCUSD", "buy"), ("UKOIL", "sell")):
        v = _verdict("crypto" if symbol == "BTCUSD" else "oil",
                     direction, 0.8, symbol=symbol)
        (vdir / f"{symbol.lower()}-latest.json").write_text(
            json.dumps(v), encoding="utf-8")
    store = tmp_path / "store.json"
    rc = verdict_auto.cmd_verdict_pull_all(
        _cfg_all_symbols(), repo=repo, no_git=True, store_path=store,
        now=now)
    assert rc == 0  # it nhat 1 symbol nap duoc
    verdicts = load_verdicts(store)
    assert verdicts["BTCUSD"]["direction"] == "buy"
    assert verdicts["UKOIL"]["direction"] == "sell"
    assert load_verdict_for_symbol(store, "UKOIL", "oil")["direction"] \
        == "sell"


def test_pick_symbol_verdict_file_prefers_latest(tmp_path):
    vdir = tmp_path / "verdicts"
    vdir.mkdir(parents=True)
    (vdir / "bnbusd-latest.json").write_text("{}", encoding="utf-8")
    picked = verdict_auto.pick_symbol_verdict_file(tmp_path, "BNBUSD")
    assert picked.name == "bnbusd-latest.json"
    assert verdict_auto.pick_symbol_verdict_file(tmp_path, "NVDA") is None
