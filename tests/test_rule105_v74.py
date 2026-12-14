"""Test muc 105 (v74) — tin TA tho M15 gui thang tu may Windows len
Telegram, Format B (giai thich tieng Viet).

Phu lenh 2026-12-11: moi chu ky M15, live gui 1 tin TA tho len kenh
DiamondX10 Insights (Format B, may tu sinh theo mau co dinh) qua
cung duong gui nhu tin khuyen nghi lenh. Day GitHub (muc 83) giu
nguyen. Khong goi Telegram that, khong dong vao decisions/ that.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, killswitch, audit
from diamondx10 import ta_raw_post, ta_sync, telegram as telegram_mod
from diamondx10.live import run_live_cycle
from diamondx10.ta_raw_post import (
    compute_trend_score,
    format_raw_ta_post,
    post_raw_ta,
)
from test_demo_balance import _capture, _cfg, _patch_all
from test_live import FakeLiveFeed, FakeMT5Live, flat_bars


def _record(**overrides):
    """Ban ghi TA-sync mau — chu ky 09:45 SGT 2026-12-11 (HOLD)."""
    rec = {
        "desk": "xauusd",
        "symbol": "XAUUSD",
        "updated_utc": "2026-12-11T01:45:30+00:00",
        "cycle_time_utc": "2026-12-11T01:45:00.004356+00:00",
        "stamp": "20261211-0145",
        "indicators": {
            "sma10": 3667.129,
            "sma30": 3696.9114705882353,
            "rsi": 34.51836361259977,
            "adx": 44.45324387918509,
            "atr_pct": 0.0028438982109989038,
            "h1_trend": "down",
            "d1_trend": "down",
            "d1_adx": 29.0515778235196,
        },
        "ta_signal": "HOLD",
        "ta_reason": ("SMA10 (3667.13) < SMA34 (3696.91), RSI (34.5) "
                      "in 30-50 [soft rule 'xauusd-d1-persist-gate': "
                      "block — condition d1_persist_min met, "
                      "no SELL order]"),
        "reason": ("SMA10 (3667.13) < SMA34 (3696.91), RSI (34.5) "
                   "in 30-50 [soft rule 'xauusd-d1-persist-gate': "
                   "block — condition d1_persist_min met, "
                   "no SELL order]"),
        "price": None,
        "sl": None,
        "tp": None,
        "volume": None,
        "risk_usd": None,
        "pending_order_id": None,
    }
    rec.update(overrides)
    return rec


def _cfg_on(**overrides):
    """Config toi thieu: telegram bat (khong dung chat that)."""
    cfg = _cfg()
    cfg.setdefault("telegram", {})["enabled"] = True
    cfg["telegram"]["chat_id"] = "1234567890"
    cfg.update(overrides)
    return cfg


# ---------------- vi du chuan 09:45 (Format B) ----------------
def test_reference_example_0945():
    assert format_raw_ta_post(_record()) == (
        "<b>XAUUSD · TA M15 — 09:45 SGT</b>\n"
        "Tín hiệu: HOLD (chờ — chưa có lệnh mới)\n"
        "\n"
        "• SMA10 3,667.1 &lt; SMA30 3,696.9 → "
        "giá ngắn hạn dưới trung bình → đang giảm\n"
        "• RSI 34.5 → trên vùng quá bán (30) nhưng vẫn trong vùng "
        "chặn bán 30–50\n"
        "• ADX 44.5 → xu hướng đang mạnh (trên 35)\n"
        "• H1: giảm · D1: giảm\n"
        "• Điểm xu hướng TA: 0.000 (0.0%)\n"
        "\n"
        "Vì sao HOLD: RSI 34.5 trong vùng 30–50, "
        "luật mềm chặn lệnh SELL.\n"
        "Không phải lời khuyên đầu tư. — TA hệ thống (raw)")


def _assert_telegram_html_safe(text):
    """Khong co < > & tho ngoai the HTML — Telegram bao 400 neu co.

    Hoi quy loi that ngay 2026-12-11: dau < tho o dong SMA lam
    sendMessage tra 400 "can't parse entities" o 2 chu ky 12:00/12:15.
    """
    import re
    bare = re.sub(r"</?[a-z]+>", "", text)
    assert "<" not in bare, bare
    assert ">" not in bare, bare
    assert re.search(r"&(?!lt;|gt;|amp;)", bare) is None, bare


def test_sma_sign_escaped_downtrend():
    """Dau < o dong SMA phai la &lt; (hien thi tren Telegram van la <)."""
    text = format_raw_ta_post(_record())
    assert "SMA10 3,667.1 &lt; SMA30 3,696.9" in text
    _assert_telegram_html_safe(text)


def test_sma_sign_escaped_uptrend():
    rec = _record(ta_signal="BUY")
    rec["indicators"] = dict(rec["indicators"], sma10=3700.0, sma30=3690.0)
    text = format_raw_ta_post(rec)
    assert "SMA10 3,700.0 &gt; SMA30 3,690.0" in text
    _assert_telegram_html_safe(text)


def test_trend_text_escaped():
    rec = _record()
    rec["indicators"] = dict(
        rec["indicators"], h1_trend="up<script>", d1_trend="down")
    text = format_raw_ta_post(rec)
    assert "<script>" not in text
    _assert_telegram_html_safe(text)


# ---------------- tin hieu ----------------
@pytest.mark.parametrize("signal,gloss", [
    ("HOLD", "Tín hiệu: HOLD (chờ — chưa có lệnh mới)"),
    ("BUY", "Tín hiệu: BUY (mua)"),
    ("SELL", "Tín hiệu: SELL (bán)"),
])
def test_signal_gloss(signal, gloss):
    text = format_raw_ta_post(_record(ta_signal=signal))
    assert gloss in text
    assert f"Vì sao {signal}:" in text


def test_signal_missing():
    rec = _record(ta_signal=None, reason="", ta_reason="")
    text = format_raw_ta_post(rec)
    assert "Tín hiệu: —" in text
    assert "Vì sao" not in text


# ---------------- RSI ----------------
@pytest.mark.parametrize("rsi,expected", [
    (17.2, "• RSI 17.2 → quá bán (≤30) — chưa đủ điều kiện bán"),
    (30.0, "• RSI 30.0 → quá bán (≤30) — chưa đủ điều kiện bán"),
    (34.5, "• RSI 34.5 → trên vùng quá bán (30) nhưng vẫn trong vùng "
           "chặn bán 30–50"),
    (45.0, "• RSI 45.0 → trên vùng quá bán (30) nhưng vẫn trong vùng "
           "chặn bán 30–50"),
    (50.0, "• RSI 50.0 → trên vùng quá bán (30) nhưng vẫn trong vùng "
           "chặn bán 30–50"),
    (60.0, "• RSI 60.0 → trong vùng mua (50–70)"),
    (70.0, "• RSI 70.0 → quá mua (≥70) — chưa đủ điều kiện mua"),
    (80.0, "• RSI 80.0 → quá mua (≥70) — chưa đủ điều kiện mua"),
])
def test_rsi_bands(rsi, expected):
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], rsi=rsi)
    assert expected in format_raw_ta_post(rec)


# ---------------- ADX ----------------
@pytest.mark.parametrize("adx,expected", [
    (44.5, "• ADX 44.5 → xu hướng đang mạnh (trên 35)"),
    (35.0, "• ADX 35.0 → xu hướng đang mạnh (trên 35)"),
    (25.8, "• ADX 25.8 → xu hướng chưa đủ mạnh (dưới 35)"),
])
def test_adx_bands(adx, expected):
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], adx=adx)
    assert expected in format_raw_ta_post(rec)


# ---------------- SMA ----------------
@pytest.mark.parametrize("sma10,sma30,expected", [
    (3700.0, 3696.9, "• SMA10 3,700.0 &gt; SMA30 3,696.9 → "
                     "giá ngắn hạn trên trung bình → đang tăng"),
    (3667.1, 3696.9, "• SMA10 3,667.1 &lt; SMA30 3,696.9 → "
                     "giá ngắn hạn dưới trung bình → đang giảm"),
    (3696.9, 3696.9, "• SMA10 3,696.9 = SMA30 3,696.9 → đi ngang"),
    (3697.5, 3696.9, "• SMA10 3,697.5 = SMA30 3,696.9 → đi ngang"),
])
def test_sma_direction(sma10, sma30, expected):
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], sma10=sma10, sma30=sma30)
    assert expected in format_raw_ta_post(rec)


def test_sma_missing_no_gloss():
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], sma10=None)
    text = format_raw_ta_post(rec)
    assert "• SMA10 — · SMA30 3,696.9" in text
    assert "đang giảm" not in text and "đang tăng" not in text


# ---------------- thieu chi so ----------------
def test_missing_indicators_dashes_no_crash():
    text = format_raw_ta_post(_record(indicators={}))
    assert "• SMA10 — · SMA30 —" in text
    assert "• RSI —" in text
    assert "• ADX —" in text
    assert "• H1: — · D1: —" in text


def test_empty_record_no_crash():
    text = format_raw_ta_post({})
    assert "XAUUSD · TA M15" in text
    assert "Tín hiệu: —" in text
    assert "Không phải lời khuyên đầu tư" in text


# ---------------- diem xu huong TA v2 ----------------
def test_trend_score_all_down_is_zero():
    assert compute_trend_score(_record())["score"] == 0.0


def test_trend_score_all_up_is_one():
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], sma10=3700.0,
                             sma30=3696.9, h1_trend="up",
                             d1_trend="up")
    assert compute_trend_score(rec)["score"] == 1.0


def test_trend_score_dead_band_flat_m15():
    rec = _record()
    rec["indicators"] = dict(rec["indicators"], sma10=3697.5,
                             sma30=3696.9, h1_trend="up",
                             d1_trend="up")
    out = compute_trend_score(rec)
    assert out["components"]["m15"] == 0
    assert out["score"] == 0.875  # 0.5 + 0.5*(0.40 + 0.35)


def test_trend_score_fallback_to_signal_when_sma_missing():
    rec = _record(ta_signal="BUY")
    rec["indicators"] = dict(rec["indicators"], sma10=None, sma30=None)
    out = compute_trend_score(rec)
    assert out["components"]["m15"] == 1


def test_trend_score_value_handles_dict_and_float(monkeypatch):
    assert ta_raw_post._trend_score_value(_record()) == 0.0
    monkeypatch.setattr(ta_raw_post, "compute_trend_score",
                        lambda rec: 0.4)
    assert ta_raw_post._trend_score_value(_record()) == 0.4
    monkeypatch.setattr(ta_raw_post, "compute_trend_score",
                        lambda rec: (_ for _ in ()).throw(
                            RuntimeError("boom")))
    assert ta_raw_post._trend_score_value(_record()) is None
    assert "Điểm xu hướng TA" not in format_raw_ta_post(_record())


# ---------------- Entry / lenh cho ----------------
def test_entry_sl_tp_risk_volume_lines():
    rec = _record(ta_signal="BUY", price=3680.5, sl=3670.2, tp=3701.1,
                  risk_usd=150, volume=0.01,
                  reason="SMA12 > SMA34, RSI 60 in 50-70",
                  ta_reason="SMA12 > SMA34, RSI 60 in 50-70")
    text = format_raw_ta_post(rec)
    assert ("Entry 3,680.5 · SL 3,670.2 · TP 3,701.1 · Risk $150"
            " · Vol 0.01") in text


def test_no_entry_line_when_incomplete():
    rec = _record(price=3680.5, sl=None, tp=3701.1)
    assert "Entry" not in format_raw_ta_post(rec)


def test_pending_order_line():
    rec = _record(pending_order_id="ord-123")
    assert ("Order recommendation sent to owner (pending ord-123)"
            in format_raw_ta_post(rec))


# ---------------- escape HTML + anh xa Vi-sao ----------------
def test_reason_html_escaped_in_fallback():
    rec = _record(reason="Choppy & flat < 5 > 2 — test <b>bold</b>",
                  ta_reason="Choppy & flat < 5 > 2 — test <b>bold</b>")
    text = format_raw_ta_post(rec)
    assert "Choppy &amp; flat &lt; 5 &gt; 2 — test &lt;b&gt;bold&lt;/b&gt;" in text
    assert "<b>bold</b>" not in text
    assert text.startswith("<b>XAUUSD")


def test_why_oversold():
    rec = _record(
        reason="SMA10 (3680.43) < SMA34 (3712.17) but RSI (17.2) <= 30"
               " — oversold, no SELL",
        ta_reason="SMA10 (3680.43) < SMA34 (3712.17) but RSI (17.2) "
                  "<= 30 — oversold, no SELL")
    assert ("Vì sao HOLD: RSI quá bán (≤30), chưa đủ điều kiện bán."
            in format_raw_ta_post(rec))


def test_why_adx_below_min():
    rec = _record(
        reason="ADX(14) (25.8) < adx_min 35 — not enough trend, "
               "no new orders",
        ta_reason="ADX(14) (25.8) < adx_min 35 — not enough trend, "
                  "no new orders")
    assert ("Vì sao HOLD: ADX dưới 35, xu hướng chưa đủ mạnh, "
            "không có lệnh mới." in format_raw_ta_post(rec))


def test_why_verbatim_fallback():
    rec = _record(reason="Market closed — no fresh bars",
                  ta_reason="Market closed — no fresh bars")
    assert ("Vì sao HOLD: Market closed — no fresh bars"
            in format_raw_ta_post(rec))


def test_why_empty_reason_omitted():
    rec = _record(reason="", ta_reason="")
    assert "Vì sao" not in format_raw_ta_post(rec)


def test_cycle_time_from_stamp_fallback():
    rec = _record(cycle_time_utc=None)
    assert "09:45 SGT" in format_raw_ta_post(rec)
    rec = _record(cycle_time_utc="not-a-date", stamp="20261211-0145")
    assert "09:45 SGT" in format_raw_ta_post(rec)


# ---------------- post_raw_ta: chong trung + cong ----------------
def _result(rec):
    return {"ta_sync": rec}


def test_post_once_then_dedup(tmp_path):
    sent = []
    cfg = _cfg_on()
    state = tmp_path / "ta-raw-post-state.json"
    out1 = post_raw_ta(cfg, "xauusd", _result(_record()),
                       telegram=_capture(sent), state_path=state)
    out2 = post_raw_ta(cfg, "xauusd", _result(_record()),
                       telegram=_capture(sent), state_path=state)
    assert out1["posted"] is True and out1["stamp"] == "20261211-0145"
    assert out2["posted"] is False and out2["note"] == "already posted"
    assert len(sent) == 1
    assert "09:45 SGT" in sent[0]["text"]


def test_post_new_stamp_posts_again(tmp_path):
    sent = []
    cfg = _cfg_on()
    state = tmp_path / "ta-raw-post-state.json"
    post_raw_ta(cfg, "xauusd", _result(_record()),
                telegram=_capture(sent), state_path=state)
    rec2 = _record(stamp="20261211-0200",
                   cycle_time_utc="2026-12-11T02:00:00+00:00")
    out = post_raw_ta(cfg, "xauusd", _result(rec2),
                      telegram=_capture(sent), state_path=state)
    assert out["posted"] is True
    assert len(sent) == 2
    assert "10:00 SGT" in sent[1]["text"]


def test_post_non_xauusd_skipped(tmp_path):
    sent = []
    cfg = _cfg_on()
    rec = _record(symbol="EURUSD", desk="forex")
    out = post_raw_ta(cfg, "forex", _result(rec),
                      telegram=_capture(sent),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False and out["note"] == "not xauusd"
    assert sent == []


def test_post_telegram_disabled_skipped(tmp_path):
    sent = []
    cfg = _cfg_on()
    cfg["telegram"]["enabled"] = False
    out = post_raw_ta(cfg, "xauusd", _result(_record()),
                      telegram=_capture(sent),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False and out["note"] == "telegram disabled"
    assert sent == []


def test_post_feature_disabled_skipped(tmp_path):
    sent = []
    cfg = _cfg_on(ta_raw_post={"enabled": False})
    out = post_raw_ta(cfg, "xauusd", _result(_record()),
                      telegram=_capture(sent),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False
    assert out["note"] == "ta_raw_post disabled"
    assert sent == []


def test_post_send_failure_not_marked_no_raise(tmp_path):
    sent = []
    cfg = _cfg_on()
    state = tmp_path / "state.json"

    def failing(text, reply_markup=None):
        return False

    out = post_raw_ta(cfg, "xauusd", _result(_record()),
                      telegram=failing, state_path=state)
    assert out["posted"] is False and out["note"] == "send failed"
    assert not state.exists()  # that bai thi khong danh dau stamp
    out2 = post_raw_ta(cfg, "xauusd", _result(_record()),
                       telegram=_capture(sent), state_path=state)
    assert out2["posted"] is True  # chu ky sau gui lai duoc
    assert len(sent) == 1


def test_post_send_raises_no_crash(tmp_path):
    cfg = _cfg_on()

    def raising(text, reply_markup=None):
        raise RuntimeError("mang hong")

    out = post_raw_ta(cfg, "xauusd", _result(_record()),
                      telegram=raising,
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False


def test_post_no_record_no_stamp(tmp_path):
    cfg = _cfg_on()
    out = post_raw_ta(cfg, "xauusd", {},
                      telegram=_capture([]),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False and out["note"] == "no ta_sync record"
    out = post_raw_ta(cfg, "xauusd", _result(_record(stamp="")),
                      telegram=_capture([]),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is False and out["note"] == "no stamp"


def test_post_uses_insights_chat_and_html(monkeypatch, tmp_path):
    """Gui qua send_message that: dung chat kenh Insights + HTML."""
    seen = {}

    def fake_send(text, *, token=None, chat_id=None, cfg=None,
                  reply_markup=None, parse_mode=None):
        seen.update({"text": text, "chat_id": chat_id,
                     "parse_mode": parse_mode})
        return True

    monkeypatch.setattr(telegram_mod, "send_message", fake_send)
    out = post_raw_ta(_cfg_on(), "xauusd", _result(_record()),
                      state_path=tmp_path / "state.json")
    assert out["posted"] is True
    assert seen["chat_id"] == "-1005620880013"
    assert seen["parse_mode"] == "HTML"
    assert seen["text"].startswith("<b>XAUUSD")


def test_shipped_config_enables_raw_post():
    """Config ship bat ta_raw_post + tro ve kenh Insights."""
    from diamondx10.config import load_config
    cfg = load_config(str(Path(__file__).resolve().parents[1]
                          / "config.example.yaml"))
    block = cfg.get("ta_raw_post") or {}
    assert block.get("enabled") is True
    assert block.get("insights_chat_id") == "-1005620880013"


# ---------------- diem dan live ----------------
def test_live_cycle_posts_raw_ta(monkeypatch, tmp_path):
    """run_live_cycle: chu ky HOLD van gui 1 tin tho Format B."""
    _patch_all(monkeypatch, tmp_path)
    monkeypatch.setattr(ta_sync, "local_mirror_dir",
                        lambda: tmp_path / "ta-sync")
    cfg = _cfg_on()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    sent = []
    now = datetime(2026, 12, 11, 1, 45, tzinfo=timezone.utc)
    summary = run_live_cycle(
        cfg, "xauusd", symbols=["XAUUSD"],
        feed_factory=lambda symbol: feed,
        telegram=_capture(sent), now=now,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    assert summary["errors"] == []
    assert len(sent) == 1
    text = sent[0]["text"]
    assert text.startswith("<b>XAUUSD · TA M15 — 09:45 SGT</b>")
    assert "Tín hiệu: HOLD (chờ — chưa có lệnh mới)" in text
    assert "Không phải lời khuyên đầu tư" in text
    state = (tmp_path / "ta-raw-post-state.json").read_text(
        encoding="utf-8")
    assert "20261211-0145" in state
