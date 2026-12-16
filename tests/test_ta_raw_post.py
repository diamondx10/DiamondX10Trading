"""Tests tin TA tong hop Aura 3 symbol (Rule 112)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))



def _rec(symbol, stamp="20261216-0600", signal="HOLD"):
    return {"symbol": symbol, "stamp": stamp, "ta_signal": signal,
            "cycle_time_utc": "2026-12-16T06:00:00Z",
            "indicators": {"sma10": 100.0, "sma30": 99.0, "rsi": 59.0,
                           "adx": 22.0, "h1_trend": "down",
                           "d1_trend": "down"},
            "ta_reason": "test reason"}


def test_combined_post_xauusd_visible_fx_expandable():
    from diamondx10 import ta_raw_post as t
    text = t.format_combined_ta_post(
        {"XAUUSD": _rec("XAUUSD"), "EURUSD": _rec("EURUSD"),
         "AUDUSD": _rec("AUDUSD")})
    head, _, rest = text.partition("<blockquote expandable>")
    assert "XAUUSD" in head and "Tín hiệu" in head
    assert rest.count("<blockquote expandable>") == 1  # +1 in rest
    assert text.count("<blockquote expandable>") == 2
    assert "EURUSD" in rest and "AUDUSD" in rest
    # MR bullets cho symbol tham do
    assert "hồi quy" in rest


def test_combined_post_dedup_by_stamp(tmp_path):
    from diamondx10 import ta_raw_post as t
    sent = []
    cfg = {"telegram": {"enabled": True}}
    state = tmp_path / "state.json"
    records = {"XAUUSD": _rec("XAUUSD"), "EURUSD": _rec("EURUSD")}
    out1 = t.post_combined_ta(cfg, records,
                              telegram=lambda tx: sent.append(tx) or True,
                              state_path=state)
    out2 = t.post_combined_ta(cfg, records,
                              telegram=lambda tx: sent.append(tx) or True,
                              state_path=state)
    assert out1["posted"] is True and out2["posted"] is False
    assert len(sent) == 1


def test_symbol_mirror_roundtrip(tmp_path):
    from diamondx10 import ta_sync
    rec = {"desk": "forex", "symbol": "EURUSD", "stamp": "20261216-0600"}
    ta_sync.write_local_mirror(rec, local_dir=tmp_path)
    got = ta_sync.read_symbol_mirror("EURUSD", local_dir=tmp_path)
    assert got["stamp"] == "20261216-0600"
    assert ta_sync.read_symbol_mirror("AUDUSD", local_dir=tmp_path) is None
