"""Test meta-model stacking (ai/stacking.py).

- Cac test thuan (summarize, stack_features, fit_logreg) chay
  LUON, khong can torch (numpy di kem torch — fit_logreg skip
  ro rang neu thieu numpy).
- Cac test train that skip ro rang neu torch chua cai
  (is_torch_ready, huong ve ai-setup) — khong lam do suite
  tren may chua cai torch.
- Khong mang, khong MT5 that, khong file repo that: moi test
  dung bar gia + tmp_path, CPU only, epoch nho.

Quy uoc: chuoi tieng Viet KHONG dau; file that chi dung tmp_path.
"""
import copy
import json
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.ai import stacking as stack_mod
from diamondx10.ai.model import is_torch_ready
from diamondx10.config import DEFAULT as DEFAULT_CONFIG

TORCH_REASON = "torch chua cai — chay python -m diamondx10 ai-setup"


def make_bars(n=400, seed=7):
    """Bar gia xac dinh: 200 bar trend len + 200 bar trend xuong
    (quy tac SMA/RSI kich hoat duoc o ca 2 chieu)."""
    rng = random.Random(seed)
    bars = []
    price = 100.0
    for i in range(n):
        drift = 0.0012 if i < n // 2 else -0.0012
        open_price = price
        price *= 1 + drift + rng.gauss(0, 0.0015)
        close = round(price, 4)
        half = (abs(close - open_price)
                + abs(rng.gauss(0, 0.001)) * open_price) / 2
        bars.append({"time": i * 900,
                     "open": round(open_price, 4),
                     "high": round(max(open_price, close) + half, 4),
                     "low": round(min(open_price, close) - half, 4),
                     "close": close, "volume": 1000.0})
    return bars


def _peer_bars(n=400):
    """Dict {peer: [bar]} cho EURUSD (peer XAUUSD + BTCUSD)."""
    return {"XAUUSD": make_bars(n, seed=11),
            "BTCUSD": make_bars(n, seed=23)}


def make_cfg():
    """Config toi thieu (doc lap config.yaml local)."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["data"] = {"provider": "simulated",
                   "symbols": {"forex": ["EURUSD"],
                               "xauusd": ["XAUUSD"],
                               "crypto": ["BTCUSD", "ETHUSD", "BNBUSD"],
                               "us_securities": ["AMD", "CDNS", "SNPS",
                                                "INTC", "NVDA"]}}
    cfg["learning"] = {"outcome_window_bars": 20,
                       "min_sample_for_proposal": 5}
    cfg["history"] = {"db_path": "data/history.db",
                      "default_timeframe": "M15", "backfill_days": 90}
    cfg["ai"] = {"models_dir": "data/ai-models", "seq_len": 32,
                 "rank_bars": 2000}
    return cfg


# --- Ham thuan ------------------------------------------------------------

def test_expectancy_r_uses_reward_risk():
    """Ky vong = WR x R:R - (1 - WR); None khi khong co lenh dong."""
    assert stack_mod.expectancy_r(0.6, 1.5) == round(0.6 * 1.5 - 0.4, 4)
    assert stack_mod.expectancy_r(0.5, 2.0) == 0.5
    assert stack_mod.expectancy_r(None) is None


def test_summarize_trades_counts():
    """Dem thang/thua/timeout + WR + ky vong (R:R mac dinh 1.5)."""
    from diamondx10.ai.train import SL_INDEX, TIMEOUT_INDEX, TP_INDEX
    s = stack_mod.summarize_trades(
        [TP_INDEX, TP_INDEX, SL_INDEX, TIMEOUT_INDEX])
    assert s == {"n_trades": 4, "wins": 2, "losses": 1, "timeouts": 1,
                 "win_rate": 2 / 3,
                 "expectancy_r": round(2 / 3 * 1.5 - 1 / 3, 4)}
    empty = stack_mod.summarize_trades([])
    assert empty["n_trades"] == 0 and empty["win_rate"] is None


def test_stack_feature_names_eight_columns():
    """Meta-model co dung 8 feature, dung thu tu da cong bo."""
    assert stack_mod.STACK_FEATURE_NAMES == [
        "rule_direction(+1 BUY/-1 SELL)",
        "P(tp) linear_avg_3seeds",
        "P(tp) mlp_avg_3seeds",
        "hour_sin", "hour_cos", "adx_h1_div100",
        "h1_trend(-1/0/+1)", "range_pos50"]
    assert stack_mod.STACKING_SWEEP_THRESHOLDS == (
        0.50, 0.55, 0.60, 0.65, 0.70, 0.75)


def test_stack_features_values():
    """Gia tri tung cot: huong +-1, P(tp), gio sin/cos, ADX H1,
    trend H1, range_pos50 — dung vi tri cot trong FEATURE_NAMES."""
    from diamondx10.ai.train import TP_INDEX
    n_feat = len(stack_mod.FEATURE_NAMES)
    row = [0.0] * n_feat
    row[stack_mod.IDX_HTF_ADX] = 0.15
    row[stack_mod.IDX_HTF_DIR] = 1.0
    row[stack_mod.IDX_RANGE50] = 0.8
    # time = 2026-01-01 07:00 UTC -> hour 7.
    t = 1767250800
    feats, hours = stack_mod.stack_features(
        [{"direction": "BUY"}, {"direction": "SELL"}],
        [[0.1, 0.2, 0.7], [0.3, 0.3, 0.4]],
        [[0.2, 0.2, 0.6], [0.1, 0.4, 0.5]],
        [row, row],
        [{"time": t}, {"time": t + 3600}])
    assert hours == [7, 8]
    assert len(feats) == 2 and all(len(r) == 8 for r in feats)
    assert feats[0][0] == 1.0 and feats[1][0] == -1.0
    assert feats[0][1] == 0.7 and feats[0][2] == 0.6
    assert feats[1][1] == 0.4 and feats[1][2] == 0.5
    assert feats[0][3] == pytest.approx(math.sin(2 * math.pi * 7 / 24))
    assert feats[0][4] == pytest.approx(math.cos(2 * math.pi * 7 / 24))
    assert feats[0][5] == 0.15 and feats[0][6] == 1.0
    assert feats[0][7] == 0.8


# --- Logistic regression (can numpy) ---------------------------------------

def test_fit_logreg_predict_sane():
    """fit_logreg tra dict day du khoa; predict tra xac suat
    trong [0, 1]; du lieu tach duoc thi do chinh xac cao."""
    np = pytest.importorskip(
        "numpy", reason="numpy chua cai — chay ai-setup")
    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, size=(200, 3))
    y = (X[:, 0] + X[:, 1] > 0).astype(int)
    model = stack_mod.fit_logreg(X, y)
    assert set(model) >= {"mean", "std", "w", "b", "l2", "iters", "lr"}
    assert len(model["w"]) == 3
    probs = stack_mod.predict_logreg(model, X)
    assert len(probs) == 200
    assert all(0.0 <= p <= 1.0 for p in probs)
    acc = sum(int(p >= 0.5) == int(v) for p, v in zip(probs, y)) / 200
    assert acc > 0.9


# --- Ket qua quy tac tung cua so (khong can torch) -------------------------

def test_rule_outcomes_per_window_matches_baseline():
    """Per-window rule table gop lai phai khop rule_baseline_oos
    (cung fold, cung bar gia)."""
    from diamondx10.ai.train import (
        chronological_split, rule_baseline_oos)
    from diamondx10.ai.tune import build_tuning_dataset, event_sequences
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=True,
                              peer_bars=_peer_bars())
    Xseq, _yseq, mseq = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    _tr, _va, te_idx = chronological_split(len(Xseq))
    mte = [mseq[i] for i in te_idx]
    rows = stack_mod.rule_outcomes_per_window(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], mte)
    assert len(rows) == len(mte)
    assert all(set(r) == {"entered", "code", "direction"} for r in rows)
    got = stack_mod.summarize_trades(
        [r["code"] for r in rows if r["entered"]], reward_risk=2.0)
    base = rule_baseline_oos(cfg, "EURUSD", bars, ds["meta"],
                             ds["y"], mte)
    assert got["n_trades"] == base["n_trades"]
    assert got["win_rate"] == base["win_rate"]


# --- Fit stacking end-to-end nho (can torch) -------------------------------

@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_fit_stacking_end_to_end_tiny(tmp_path):
    """fit_stacking tren bar gia: bao cao day du (sweep 6 nguong,
    baseline quy tac, trong so meta 8 chieu); chi ghi JSON,
    KHONG ghi file .pt."""
    cfg = make_cfg()
    bars = make_bars(400)
    report = stack_mod.fit_stacking(
        cfg, "EURUSD", bars, epochs=2, seeds=(42,), stride=2,
        peer_bars=_peer_bars(), models_dir=tmp_path)
    assert report["symbol"] == "EURUSD"
    assert report["kind"] == "stacking"
    assert report["n_windows"] > 0
    assert set(report["thresholds"]) == {
        "0.50", "0.55", "0.60", "0.65", "0.70", "0.75"}
    assert report["rule_baseline_oos"]["n_trades"] > 0
    assert len(report["meta"]["weights"]["w"]) == 8
    assert report["meta"]["train_n"] > 0
    assert "linear_seed42" in report["base_models"]
    assert "mlp_seed42" in report["base_models"]
    assert Path(report["report_path"]).exists()
    assert Path(report["sidecar_path"]).exists()
    sidecar = json.loads(
        Path(report["sidecar_path"]).read_text(encoding="utf-8"))
    assert len(sidecar["w"]) == 8 and len(sidecar["mean"]) == 8
    assert not list(tmp_path.glob("*.pt")), \
        "stacking-fit khong duoc ghi file .pt"


@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_fit_stacking_format_report(tmp_path):
    """format_stacking_report in tom tat doc duoc, ghi ro
    KHONG ghi .pt."""
    cfg = make_cfg()
    bars = make_bars(400)
    report = stack_mod.fit_stacking(
        cfg, "EURUSD", bars, epochs=1, seeds=(42,), stride=2,
        peer_bars=_peer_bars(), models_dir=tmp_path)
    text = stack_mod.format_stacking_report(report)
    assert "Stacking EURUSD" in text
    assert "Quy tac OOS" in text
    assert "nguong 0.60" in text
    assert "KHONG ghi file .pt" in text


# --- CLI --------------------------------------------------------------------

def test_cmd_stacking_fit_bad_seeds_returns_1(tmp_path):
    """--seeds sai dinh dang thi tra 1, khong traceback."""
    from diamondx10.__main__ import cmd_stacking_fit
    cfg = make_cfg()
    assert cmd_stacking_fit(cfg, symbol="EURUSD", seeds="a,b",
                            models_dir=tmp_path) == 1


# --- Meta siet chat: L2 + subset feature + save probs ------------------------


def test_subset_features_selects_columns():
    """_subset_features chi lay dung cot theo chi so, giu thu tu."""
    feats = [[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0],
             [8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0]]
    assert stack_mod._subset_features(feats, (0, 1, 2, 4)) == [
        [1.0, 2.0, 3.0, 5.0], [8.0, 7.0, 6.0, 4.0]]
    with pytest.raises(ValueError):
        stack_mod._subset_features(feats, ())
    with pytest.raises(ValueError):
        stack_mod._subset_features(feats, (0, 8))
    with pytest.raises(ValueError):
        stack_mod._subset_features(feats, (1, 1))


def test_parse_meta_features_indices_and_names():
    """_parse_meta_features nhan chi so '0,1,2,4', ten cot, None."""
    assert stack_mod._parse_meta_features(None) is None
    assert stack_mod._parse_meta_features("") is None
    assert stack_mod._parse_meta_features("0,1,2,4") == (0, 1, 2, 4)
    assert stack_mod._parse_meta_features(
        "P(tp) linear_avg_3seeds,P(tp) mlp_avg_3seeds") == (1, 2)
    with pytest.raises(ValueError):
        stack_mod._parse_meta_features("khong-co-cot")


@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_fit_stacking_meta_subset_and_l2(tmp_path):
    """fit_stacking voi meta 4 cot + L2=10: bao cao ghi dung so cot,
    L2, ten feature; sweep van du 6 nguong; khong ghi .pt."""
    cfg = make_cfg()
    bars = make_bars(400)
    report = stack_mod.fit_stacking(
        cfg, "EURUSD", bars, epochs=2, seeds=(42,), stride=2,
        peer_bars=_peer_bars(), models_dir=tmp_path,
        meta_l2=10.0, meta_feature_idx=(0, 1, 2, 4))
    assert report["meta"]["l2"] == 10.0
    assert report["meta"]["feature_idx"] == [0, 1, 2, 4]
    assert report["meta"]["features"] == [
        "rule_direction(+1 BUY/-1 SELL)",
        "P(tp) linear_avg_3seeds", "P(tp) mlp_avg_3seeds", "hour_cos"]
    assert len(report["meta"]["weights"]["w"]) == 4
    assert set(report["thresholds"]) == {
        "0.50", "0.55", "0.60", "0.65", "0.70", "0.75"}
    assert not list(tmp_path.glob("*.pt"))


@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_fit_stacking_save_probs_roundtrip(tmp_path):
    """--save-probs: file probs du lieu de fit lai meta offline;
    fit lai tu file phai tai hien dung WR nguong 0.50 cua bao cao."""
    from diamondx10.ai.train import SL_INDEX, TP_INDEX
    cfg = make_cfg()
    bars = make_bars(400)
    probs_dir = tmp_path / "probs"
    report = stack_mod.fit_stacking(
        cfg, "EURUSD", bars, epochs=2, seeds=(42,), stride=2,
        peer_bars=_peer_bars(), models_dir=tmp_path,
        save_probs_dir=probs_dir)
    probs_path = probs_dir / "EURUSD.stacking-probs.json"
    assert probs_path.exists()
    probs = json.loads(probs_path.read_text(encoding="utf-8"))
    assert probs["feature_names"] == stack_mod.STACK_FEATURE_NAMES
    assert len(probs["p_win_te"]) == len(probs["Xf_te"])
    assert len(probs["p_win_va"]) == len(probs["Xf_va"])
    # Fit lai meta tu file (l2 mac dinh 1.0, ca 8 cot).
    xf_va = probs["Xf_va"]
    mask = [e and c in (TP_INDEX, SL_INDEX) for e, c in zip(
        probs["rule_entered_va"], probs["rule_codes_va"])]
    y_tr = [1 if probs["rule_codes_va"][i] == TP_INDEX else 0
            for i in range(len(xf_va)) if mask[i]]
    x_tr = [xf_va[i] for i in range(len(xf_va)) if mask[i]]
    model = stack_mod.fit_logreg(x_tr, y_tr, l2=1.0)
    p_te = stack_mod.predict_logreg(model, probs["Xf_te"])
    sel = [probs["rule_codes_te"][i] for i in range(len(p_te))
           if probs["rule_entered_te"][i] and p_te[i] >= 0.50]
    s = stack_mod.summarize_trades(sel)
    assert s["win_rate"] == pytest.approx(
        report["thresholds"]["0.50"]["win_rate"])
    assert s["n_trades"] == report["thresholds"]["0.50"]["n_trades"]


def test_cmd_stacking_fit_bad_meta_features_returns_1(tmp_path):
    """--meta-features sai (chi so ngoai 0-7 / ten la) thi tra 1."""
    from diamondx10.__main__ import cmd_stacking_fit
    cfg = make_cfg()
    assert cmd_stacking_fit(cfg, symbol="EURUSD", meta_features="0,9",
                            models_dir=tmp_path) == 1
    assert cmd_stacking_fit(cfg, symbol="EURUSD",
                            meta_features="khong-co-cot",
                            models_dir=tmp_path) == 1
    assert cmd_stacking_fit(cfg, symbol="EURUSD", meta_l2=0,
                            models_dir=tmp_path) == 1
