"""Test verdict_scorer (repo port of the VM gen-verdict.py scorer).

Parity with the VM generator is the point: same phrases, tiers,
caps, bands, hysteresis (rule 86) and price nudge, so a Fetch-now
run produces exactly the verdict a 30-min cron slot would produce
from the same news + price. Two layers pin it:

1. Ported expectations — the VM tests' exact assertions, re-run
   against the repo scorer (incl. the calibration fixture:
   tonight 2026-12-03, 36 articles -> neutral 0.55, the Muse
   verdict that evening).
2. Cross-check — when the VM generator file exists (this VM), load
   it and compare both implementations function-by-function on the
   same inputs; skipped on Windows where the VM path is absent.

Run: PYTHONPATH=src python -m pytest tests/test_verdict_scorer.py -q
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import verdict_scorer as vs  # noqa: E402
from diamondx10.synthesis import save_verdict  # noqa: E402

FIXTURE = (Path(__file__).resolve().parent / "fixtures"
           / "verdict-tonight-2026-12-03.json")
VM_GENERATOR = (Path.home() / "workspace" / "dx10-gold-analysis"
                / "gen-verdict.py")


def _load_vm_generator():
    """Load gen-verdict.py by path, or skip when absent (Windows)."""
    if not VM_GENERATOR.is_file():
        pytest.skip("VM generator not present on this machine")
    spec = importlib.util.spec_from_file_location(
        "gen_verdict_vm", VM_GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gen_verdict_vm"] = mod
    spec.loader.exec_module(mod)
    return mod


def art(title, summary="", tier=2, source="Test"):
    return {"title": title, "summary": summary,
            "source": source, "trust_tier": tier}


BULLISH = [
    art("Gold surges as soft US jobs data fuels rate cut bets"),
    art("Dollar slips as yields eased, gold extends gains"),
    art("Central bank buying marches on as safe-haven demand jumps"),
    art("Gold prices catch a bid as buyers defend support level"),
    art("Private investors reload gold holdings as prices crash, "
        "dip buying returns"),
]

BEARISH = [
    art("Gold risks falling as hawkish Fed fuels dollar rally"),
    art("Gold price buckles as 10-year Treasury yields top 5%"),
    art("UBS cuts gold price forecasts after a disappointing year"),
    art("Gold slumps amid increasing Fed rate hike bets"),
    art("High real yields keep outlook bearish as tightening "
        "liquidity bites"),
]


# --- Ported expectations (same assertions as the VM tests) -----------

def test_clearly_bullish_is_buy_conf_ge_06():
    scored = vs.score_articles(BULLISH)
    direction, conf, _ = vs.decide(scored["total"])
    assert direction == "buy", scored
    assert conf >= 0.6, scored
    assert scored["total"] > vs.NEUTRAL_BAND


def test_clearly_bearish_is_sell_conf_ge_06():
    scored = vs.score_articles(BEARISH)
    direction, conf, _ = vs.decide(scored["total"])
    assert direction == "sell", scored
    assert conf >= 0.6, scored
    assert scored["total"] < -vs.NEUTRAL_BAND


def test_balanced_set_is_neutral():
    mixed = [BULLISH[0], BULLISH[4], BEARISH[0], BEARISH[2]]
    scored = vs.score_articles(mixed)
    direction, conf, _ = vs.decide(scored["total"])
    assert direction == "neutral", scored
    assert 0.5 <= conf <= 0.6, scored


def test_calibration_tonight_neutral():
    """Tonight 2026-12-03, live re-fetch (36 articles): the scorer
    must reproduce the Muse verdict — neutral, confidence 0.55.
    Fixture copied from the VM generator's
    verdict-auto/fixture-tonight-2026-12-03.json."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scored = vs.score_articles(data["articles"])
    direction, conf, _ = vs.decide(scored["total"])
    assert len(data["articles"]) == 36
    assert direction == "neutral", scored
    assert 0.5 <= conf <= 0.6, scored
    assert abs(conf - 0.55) < 0.01, scored  # exact match with Muse 0.55


def test_phrase_counts_once_per_article():
    a = art("Gold gains as soft US jobs data eases higher-for-longer "
            "rates outlook",
            "Gold gains as soft US jobs data eases higher-for-longer "
            "rates outlook")
    score, hits = vs.score_article(a)
    phrases = [p for p, _ in hits]
    assert phrases.count("soft us jobs") == 1
    assert phrases.count("gold gains") == 1
    assert "hawkish" not in phrases
    # soft us jobs +2, gold gains +1, higher-for-longer -1.5 = +1.5
    assert score == 1.5, (score, hits)
    b = art("Gold risks falling as hawkish Fed fuels dollar rally")
    score_b, hits_b = vs.score_article(b)
    assert "hawkish" not in [p for p, _ in hits_b]
    assert "hawkish fed" in [p for p, _ in hits_b]


def test_per_article_cap():
    a = art("Hawkish Fed rate hike bets as dollar rally, yields top 5%, "
            "gold slumps, bearish outlook, high real yields, tightening "
            "liquidity, selling pressure, gold pain")
    score, _ = vs.score_article(a)
    assert score == -vs.PER_ARTICLE_CAP, score


def test_tier_weighting():
    a1 = art("Gold surges as soft US jobs data fuels rate cut bets", tier=1)
    a2 = art("Gold surges as soft US jobs data fuels rate cut bets", tier=2)
    a3 = art("Gold surges as soft US jobs data fuels rate cut bets", tier=3)
    s1, _ = vs.score_article(a1)
    s2, _ = vs.score_article(a2)
    s3, _ = vs.score_article(a3)
    assert s1 == 2.0 * s2, (s1, s2)
    assert s3 == 0.5 * s2, (s3, s2)


def test_decide_boundaries():
    assert vs.decide(0.0)[0:2] == ("neutral", 0.5)
    assert vs.decide(10.0)[0] == "neutral"          # at the band edge
    assert vs.decide(10.01)[0] == "buy"
    assert vs.decide(-10.01)[0] == "sell"
    assert vs.decide(30.0)[1] == 0.9                # confidence caps at 0.9
    assert vs.decide(-30.0)[1] == 0.9


def test_price_nudge_threshold():
    assert vs.price_nudge(1010.0, {"last_price": 1000.0})[0] == 2.0
    assert vs.price_nudge(990.0, {"last_price": 1000.0})[0] == -2.0
    assert vs.price_nudge(1004.0, {"last_price": 1000.0})[0] == 0.0
    assert vs.price_nudge(1010.0, {})[0] == 0.0      # first run: no nudge
    assert vs.price_nudge(None, {"last_price": 1000.0})[0] == 0.0


def test_pick_side_lines_uses_top_headlines():
    scored = vs.score_articles(BULLISH + BEARISH)
    drivers = vs.pick_side_lines(scored, +1)
    risks = vs.pick_side_lines(scored, -1)
    assert 3 <= len(drivers) <= 4
    assert 3 <= len(risks) <= 4
    assert all("Gold" in d or "Central" in d or "Dollar" in d or
               "Private" in d for d in drivers)
    assert all("(" in r and ")" in r for r in risks)  # source appended


# --- hysteresis (rule 86) --------------------------------------------

def test_hysteresis_buy_held_in_band():
    assert vs.decide(10.0, prev_direction="buy")[0] == "buy"
    assert vs.decide(7.0, prev_direction="buy")[0] == "buy"
    # Confidence is UNCHANGED (from |S'|, neutral branch): 0.60 / 0.57.
    assert vs.decide(10.0, prev_direction="buy")[1] == 0.6
    assert vs.decide(7.0, prev_direction="buy")[1] == 0.57


def test_hysteresis_buy_exits_to_neutral():
    assert vs.decide(5.0, prev_direction="buy")[0] == "neutral"
    assert vs.decide(4.0, prev_direction="buy")[0] == "neutral"


def test_hysteresis_buy_flips_to_sell():
    assert vs.decide(-11.0, prev_direction="buy")[0] == "sell"
    assert vs.decide(-10.01, prev_direction="buy")[0] == "sell"


def test_hysteresis_neutral_entry_unchanged():
    assert vs.decide(11.0)[0] == "buy"                       # no prev
    assert vs.decide(11.0, prev_direction="neutral")[0] == "buy"
    assert vs.decide(-11.0, prev_direction="neutral")[0] == "sell"
    assert vs.decide(10.0, prev_direction="neutral")[0] == "neutral"
    assert vs.decide(10.0, prev_direction=None)[0] == "neutral"


def test_hysteresis_sell_symmetric():
    assert vs.decide(-10.0, prev_direction="sell")[0] == "sell"
    assert vs.decide(-7.0, prev_direction="sell")[0] == "sell"
    assert vs.decide(-5.0, prev_direction="sell")[0] == "neutral"
    assert vs.decide(-4.0, prev_direction="sell")[0] == "neutral"
    assert vs.decide(11.0, prev_direction="sell")[0] == "buy"


def test_apply_hysteresis_held_flag():
    assert vs.apply_hysteresis(10.0, "buy") == ("buy", True)
    assert vs.apply_hysteresis(7.0, "buy") == ("buy", True)
    assert vs.apply_hysteresis(11.0, "buy") == ("buy", False)
    assert vs.apply_hysteresis(5.0, "buy") == ("neutral", False)
    assert vs.apply_hysteresis(-10.0, "sell") == ("sell", True)
    assert vs.apply_hysteresis(-11.0, "sell") == ("sell", False)
    assert vs.apply_hysteresis(10.0, None) == ("neutral", False)
    assert vs.apply_hysteresis(11.0, "neutral") == ("buy", False)


# --- prev direction from the repo verdict store -----------------------

def _store_with(store_path, verdict):
    store_path.write_text(
        json.dumps({"xauusd": verdict}, ensure_ascii=False),
        encoding="utf-8")


def _buy_verdict():
    return {"desk": "xauusd", "analyst": "Yumi", "direction": "buy",
            "confidence": 0.615, "drivers": ["d"], "risks": ["r"],
            "note": "", "created_utc": "2026-12-04T10:25:00+00:00"}


def test_load_prev_direction_missing_store_returns_none(tmp_path):
    prev, note = vs.load_prev_direction(tmp_path / "nope.json")
    assert prev is None
    assert "plain band" in note


def test_load_prev_direction_reads_store(tmp_path):
    path = tmp_path / "verdicts.json"
    _store_with(path, _buy_verdict())
    assert vs.load_prev_direction(path)[0] == "buy"


def test_load_prev_direction_corrupt_store_returns_none(tmp_path):
    path = tmp_path / "verdicts.json"
    path.write_text("{not json", encoding="utf-8")
    prev, note = vs.load_prev_direction(path)
    assert prev is None
    assert "plain band" in note


def test_load_prev_direction_bad_direction_returns_none(tmp_path):
    path = tmp_path / "verdicts.json"
    _store_with(path, {**_buy_verdict(), "direction": "sideways"})
    assert vs.load_prev_direction(path)[0] is None


# --- cross-check vs the VM generator (same inputs, same outputs) -----

def _cross_check_sets():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {
        "bullish": BULLISH,
        "bearish": BEARISH,
        "mixed": [BULLISH[0], BULLISH[4], BEARISH[0], BEARISH[2]],
        "all": BULLISH + BEARISH,
        "fixture": fixture["articles"],
    }


def test_cross_check_score_articles_matches_vm_generator():
    gv = _load_vm_generator()
    for name, articles in _cross_check_sets().items():
        mine = vs.score_articles(articles)
        theirs = gv.score_articles(articles)
        assert mine == theirs, name


def test_cross_check_decide_and_hysteresis_match_vm_generator():
    gv = _load_vm_generator()
    for total in (-30.0, -11.0, -10.01, -10.0, -7.0, -5.0, 0.0, 5.0,
                  7.0, 10.0, 10.01, 11.0, 30.0):
        for prev in (None, "neutral", "buy", "sell"):
            assert vs.decide(total, prev_direction=prev) == \
                gv.decide(total, prev_direction=prev), (total, prev)
            assert vs.apply_hysteresis(total, prev) == \
                gv.apply_hysteresis(total, prev), (total, prev)


def test_cross_check_price_nudge_matches_vm_generator():
    gv = _load_vm_generator()
    for price, state in ((1010.0, {"last_price": 1000.0}),
                         (990.0, {"last_price": 1000.0}),
                         (1004.0, {"last_price": 1000.0}),
                         (1010.0, {}),
                         (None, {"last_price": 1000.0})):
        assert vs.price_nudge(price, state) == \
            gv.price_nudge(price, state), (price, state)


def test_cross_check_pick_side_lines_matches_vm_generator():
    gv = _load_vm_generator()
    scored = vs.score_articles(BULLISH + BEARISH)
    assert vs.pick_side_lines(scored, +1) == \
        gv.pick_side_lines(scored, +1)
    assert vs.pick_side_lines(scored, -1) == \
        gv.pick_side_lines(scored, -1)


# --- generate_verdict (orchestration, mocked news + price) -----------

CFG = {"news": {"sources": [{"name": "test", "enabled": True,
                             "desks": ["xauusd"]}]}}


def _fake_news(articles):
    def _run(news_cfg, desk=None, max_age_days=2, fetcher=None,
             store=None, include_seen=False, now=None):
        assert desk == "xauusd" and include_seen is True
        return {"fetched": len(articles), "matched": len(articles),
                "new": len(articles), "errors": [],
                "articles": articles}
    return _run


def test_generate_verdict_bullish_news_is_buy(monkeypatch, tmp_path):
    monkeypatch.setattr(vs, "run_news", _fake_news(BULLISH))
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: (None, "no prev"))
    verdict, info = vs.generate_verdict(
        CFG, state_path=tmp_path / "state.json")
    assert verdict["direction"] == "buy"
    assert verdict["confidence"] >= 0.6
    assert verdict["desk"] == "xauusd"
    assert verdict["analyst"] == "Yumi"
    assert info["articles"] == len(BULLISH)
    assert info["price"] == 3650.0
    assert info["nudge"] == 0.0  # first run: no stored price
    assert info["prev_direction"] is None
    # Price state saved for the next run's nudge.
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["last_price"] == 3650.0


def test_generate_verdict_price_failure_is_news_only(monkeypatch, tmp_path):
    monkeypatch.setattr(vs, "run_news", _fake_news(BULLISH))
    monkeypatch.setattr(vs, "fetch_spot_price",
                        lambda: (None, "ConnectionError: down"))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: (None, "no prev"))
    verdict, info = vs.generate_verdict(
        CFG, state_path=tmp_path / "state.json")
    assert verdict["direction"] == "buy"  # news alone still decides
    assert info["price"] is None
    assert info["nudge"] == 0.0
    assert "unavailable" in verdict["note"]


def test_generate_verdict_second_run_nudges_on_price_move(
        monkeypatch, tmp_path):
    state_path = tmp_path / "state.json"
    monkeypatch.setattr(vs, "run_news", _fake_news(BULLISH))
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: (None, "no prev"))
    vs.generate_verdict(CFG, state_path=state_path)
    # Spot +1% vs the first run -> +2 nudge.
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3686.5, None))
    _verdict, info = vs.generate_verdict(CFG, state_path=state_path)
    assert info["nudge"] == 2.0
    assert info["nudge_pct"] == pytest.approx(1.0)


def test_generate_verdict_hysteresis_holds_buy(monkeypatch, tmp_path):
    # Two strong bullish headlines score S'=7.0 (in band): plain band
    # says neutral, hysteresis holds the stored buy.
    held_set = [BULLISH[0], BULLISH[1]]
    assert vs.score_articles(held_set)["total"] == 7.0
    monkeypatch.setattr(vs, "run_news", _fake_news(held_set))
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: ("buy", "prev=buy"))
    verdict, info = vs.generate_verdict(
        CFG, state_path=tmp_path / "state.json")
    assert verdict["direction"] == "buy"
    assert info["held"] is True
    assert info["prev_direction"] == "buy"


def test_generate_verdict_missing_news_config_raises():
    with pytest.raises(ValueError, match="Chua cau hinh nguon tin"):
        vs.generate_verdict({})


def test_generate_verdict_news_failure_raises(monkeypatch, tmp_path):
    def _boom(*args, **kwargs):
        raise RuntimeError("feed down")
    monkeypatch.setattr(vs, "run_news", _boom)
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    with pytest.raises(RuntimeError, match="feed down"):
        vs.generate_verdict(CFG, state_path=tmp_path / "state.json")


def test_generate_verdict_invalid_verdict_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(vs, "run_news", _fake_news(BULLISH))
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: (None, "no prev"))
    monkeypatch.setattr(
        vs, "build_verdict",
        lambda *a, **k: {"desk": "xauusd", "analyst": "Yumi",
                         "direction": "sideways", "confidence": 0.5,
                         "drivers": [], "risks": [], "note": "",
                         "created_utc": "2026-12-04T12:00:00+00:00"})
    with pytest.raises(ValueError):
        vs.generate_verdict(CFG, state_path=tmp_path / "state.json")


def test_generate_verdict_stores_nothing_itself(monkeypatch, tmp_path):
    """generate_verdict validates but never writes the verdict store
    — storing is the endpoint's job, only after validation passes."""
    monkeypatch.setattr(vs, "run_news", _fake_news(BULLISH))
    monkeypatch.setattr(vs, "fetch_spot_price", lambda: (3650.0, None))
    monkeypatch.setattr(vs, "load_prev_direction",
                        lambda store_path=None: (None, "no prev"))
    store_path = tmp_path / "verdicts.json"
    monkeypatch.setattr(vs, "STATE_PATH", tmp_path / "state.json")
    import diamondx10.synthesis as syn
    monkeypatch.setattr(syn, "VERDICT_STORE", store_path)
    vs.generate_verdict(CFG, state_path=tmp_path / "state.json")
    assert not store_path.exists()
    # The endpoint path stores it:
    verdict, _info = vs.generate_verdict(
        CFG, state_path=tmp_path / "state.json")
    save_verdict(verdict, store_path)
    assert store_path.exists()
