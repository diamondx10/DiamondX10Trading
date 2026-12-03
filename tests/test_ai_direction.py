"""Test mo hinh HUONG GIA 24h cho XAUUSD (round 2 — buoc 2).

- Nhan huong trong counterfactual / log_samples / build_tuning_dataset
  (ai/tune.py, label_mode="direction"): nhan = dau cua
  close[t+horizon] - close[t], nguong 0,2% mac dinh; cung tap
  mau/meta nhu che do tp_sl, chi y khac nhau.
- Bo loc huong (train.direction_filter_oos): chi vao lenh quy tac
  khi huong mo hinh trung huong quy tac.
- Train 1 fold nho linear/mlp tren nhan huong (can torch, skip ro
  neu chua cai).

Quy uoc: chuoi tieng Viet KHONG dau; bar gia + tmp_path; khong
mang, khong MT5 that, khong file repo that.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.ai import tune as tune_mod
from diamondx10.ai.dataset import label_direction
from diamondx10.ai.model import is_torch_ready
from diamondx10.ai.train import (
    CLASSES_DIRECTION,
    N_FEATURES,
    _train_one_fold,
    apply_scaler,
    classification_metrics,
    direction_filter_oos,
    fit_scaler,
    predict_proba,
    rule_baseline_oos,
)
from diamondx10.ai.tune import build_tuning_dataset, event_sequences
from test_ai_model import make_bars, make_cfg

TORCH_REASON = "torch chua cai — chay python -m diamondx10 ai-setup"


def _peer_bars(n=400):
    """Dict {peer: [bar]} cho EURUSD (peer XAUUSD + BTCUSD)."""
    return {"XAUUSD": make_bars(n, seed=11),
            "BTCUSD": make_bars(n, seed=23)}


def _record_at(bars, idx, outcome="win", action="BUY"):
    """1 ban ghi log outcome tai bar idx (giong test_ai_tune)."""
    return {"id": "dir-%d" % idx, "symbol": "EURUSD",
            "action": action, "outcome": outcome,
            "entry": bars[idx]["close"],
            "sl": bars[idx]["close"] * 0.99,
            "tp": bars[idx]["close"] * 1.01,
            "time": bars[idx]["time"],
            "context": {"resolved_params": {
                "sma_fast": 5, "sma_slow": 20, "rsi_period": 14,
                "rsi_buy_low": 50, "rsi_buy_high": 70,
                "rsi_sell_low": 30, "rsi_sell_high": 50,
                "rsi_extreme_high": 80, "rsi_extreme_low": 20,
                "atr_period": 14, "atr_sl_mult": 1.5, "tp_mult": 2.0,
                "trail_mult": 1.5, "adx_min": 0}}}


# --- Nhan huong trong counterfactual --------------------------------------

def test_counterfactual_direction_labels_match_label_function():
    """Nhan huong = label_direction(entry, bar sau, horizon, 0,002):
    kiem lai tung mau bang ham nhan goc; label_name thuoc
    down/flat/up; meta ghi dung label_mode."""
    cfg = make_cfg()
    bars = make_bars(400)
    X, y, meta, stats = tune_mod.counterfactual_samples(
        cfg, "EURUSD", bars, peer_bars=_peer_bars(),
        label_mode="direction")
    assert stats["fired"] > 0
    assert len(X) == len(y) == len(meta) == stats["fired"]
    assert all(len(row) == 61 for row in X)
    assert set(y) <= {0, 1, 2}
    time_to_idx = {b["time"]: i for i, b in enumerate(bars)}
    for m, code in zip(meta, y):
        assert m["label_mode"] == "direction"
        assert m["label_name"] in ("down", "flat", "up")
        idx = time_to_idx[m["time"]]
        future = bars[idx + 1:idx + 1 + 20]
        expect, _held = label_direction(m["entry"], future, 20, 0.002)
        assert code == expect
        assert m["label_name"] == ("down", "flat", "up")[code]


def test_counterfactual_direction_same_samples_as_tp_sl():
    """Cung diem kich hoat: 2 che do co cung tap (time, direction,
    candidate) va cung so mau — chi nhan khac nhau."""
    cfg = make_cfg()
    bars = make_bars(400)
    _x1, y1, meta1, _s1 = tune_mod.counterfactual_samples(
        cfg, "EURUSD", bars, peer_bars=_peer_bars(),
        label_mode="tp_sl")
    _x2, y2, meta2, _s2 = tune_mod.counterfactual_samples(
        cfg, "EURUSD", bars, peer_bars=_peer_bars(),
        label_mode="direction")
    assert len(meta1) == len(meta2)
    keys1 = [(m["time"], m["direction"], m["candidate"])
             for m in meta1]
    keys2 = [(m["time"], m["direction"], m["candidate"])
             for m in meta2]
    assert keys1 == keys2
    # Nhãn huong khac bai toan tp_sl: 2 list nhan khong dong nhat.
    assert y2 != y1


def test_counterfactual_direction_rejects_bad_label_mode():
    """label_mode la thi raise ValueError ro rang."""
    cfg = make_cfg()
    bars = make_bars(400)
    with pytest.raises(ValueError, match="label_mode"):
        tune_mod.counterfactual_samples(
            cfg, "EURUSD", bars, peer_bars=_peer_bars(),
            label_mode="bogus")


def test_build_tuning_dataset_direction_shape():
    """Dataset tune huong: label_names down/flat/up, class_counts
    khop, n_samples bang che do tp_sl (cung tap mau)."""
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars(),
                              label_mode="direction")
    assert ds["label_mode"] == "direction"
    assert ds["label_names"] == ["down", "flat", "up"]
    assert set(ds["class_counts"]) == {"down", "flat", "up"}
    assert sum(ds["class_counts"].values()) == ds["n_samples"]
    ds_tp = build_tuning_dataset(cfg, "EURUSD", bars,
                                 include_outcomes=False,
                                 peer_bars=_peer_bars(),
                                 label_mode="tp_sl")
    assert ds["n_samples"] == ds_tp["n_samples"]


# --- Nhan huong trong log_samples ------------------------------------------

def test_log_samples_direction_labels_from_bars():
    """Mau log che do huong: nhan cham LAI tu bar sau tin hieu
    (khong lay outcome win/loss cua evaluator); ban ghi gan cuoi
    lich su khong du bar tuong lai thi bo qua."""
    cfg = make_cfg()
    bars = make_bars(400)
    # Bar 100: 20 bar sau gia tang (nua dau trend len) -> up (2);
    # bar 300: 20 bar sau gia giam (nua sau trend xuong) -> down (0).
    rec_up = _record_at(bars, 100, outcome="loss", action="BUY")
    rec_down = _record_at(bars, 300, outcome="win", action="SELL")
    # Bar cuoi cung: khong con bar tuong lai nao -> bo qua.
    rec_late = _record_at(bars, 399, outcome="win", action="BUY")
    X, y, meta, stats = tune_mod.log_samples(
        cfg, "EURUSD", bars,
        outcomes_records=[rec_up, rec_down, rec_late],
        peer_bars=_peer_bars(), label_mode="direction")
    assert stats["included"] == 2
    assert stats["skipped_no_bars"] == 1
    assert y[0] == 2 and meta[0]["label_name"] == "up"
    assert y[1] == 0 and meta[1]["label_name"] == "down"
    assert all(m["label_mode"] == "direction" for m in meta)
    assert len(X) == 2


# --- Bo loc huong ------------------------------------------------------------

def test_direction_filter_oos_threshold_zero_keeps_rule():
    """min_conf=0.0 giu het lenh quy tac (P(huong trung) >= 0 luon
    dung) -> n_trades / win_rate bang baseline quy tac."""
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars())
    Xseq, _yseq, mseq = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    assert len(Xseq) > 0
    rule = rule_baseline_oos(cfg, "EURUSD", bars, ds["meta"], ds["y"],
                             mseq)
    probs = [[0.2, 0.3, 0.5] for _ in mseq]
    kept = direction_filter_oos(cfg, "EURUSD", bars, ds["meta"],
                                ds["y"], mseq, probs, min_conf=0.0)
    assert kept["n_trades"] == rule["n_trades"]
    assert kept["win_rate"] == rule["win_rate"]
    assert kept["min_conf"] == 0.0


def test_direction_filter_oos_threshold_one_keeps_nothing():
    """min_conf=1.0 voi P < 1 thi khong giu lenh nao."""
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars())
    Xseq, _yseq, mseq = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    probs = [[0.2, 0.3, 0.5] for _ in mseq]
    kept = direction_filter_oos(cfg, "EURUSD", bars, ds["meta"],
                                ds["y"], mseq, probs, min_conf=1.0)
    assert kept["n_trades"] == 0
    assert kept["win_rate"] is None


def test_direction_filter_oos_argmax_keeps_only_agreeing():
    """Che do argmax (min_conf=None): P(up) cao nhat chi giu lenh
    BUY, P(down) cao nhat chi giu lenh SELL — dem so lenh BUY/SELL
    cua quy tac de doi chieu."""
    from diamondx10.ai.params import strategy_with_params
    from diamondx10.ai.tune import LIVE_WINDOW_BARS

    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars())
    Xseq, _yseq, mseq = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    strat, _merged = strategy_with_params(cfg, "forex", "EURUSD", {})
    ordered = sorted(bars, key=lambda b: b.get("time", 0))
    time_to_idx = {b.get("time"): i for i, b in enumerate(ordered)}
    n_buy = n_sell = 0
    for m in mseq:
        idx = time_to_idx.get(m.get("time"))
        if idx is None:
            continue
        win = ordered[max(0, idx - LIVE_WINDOW_BARS + 1):idx + 1]
        action, _r, _l = strat.signal(win)
        if action == "BUY":
            n_buy += 1
        elif action == "SELL":
            n_sell += 1
    probs_up = [[0.05, 0.05, 0.90] for _ in mseq]
    kept_up = direction_filter_oos(cfg, "EURUSD", bars, ds["meta"],
                                   ds["y"], mseq, probs_up,
                                   min_conf=None)
    # Lookup (time, direction) co the thieu 1-2 lenh (mau current
    # khong co tai t do) nen dung <=, khong dung ==.
    assert 0 < kept_up["n_trades"] <= n_buy
    probs_down = [[0.90, 0.05, 0.05] for _ in mseq]
    kept_down = direction_filter_oos(cfg, "EURUSD", bars, ds["meta"],
                                     ds["y"], mseq, probs_down,
                                     min_conf=None)
    assert 0 < kept_down["n_trades"] <= n_sell
    assert (kept_up["n_trades"] + kept_down["n_trades"]
            <= n_buy + n_sell)


def test_direction_filter_oos_requires_probs():
    """Thieu direction_probs thi raise ValueError ro rang."""
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars())
    Xseq, _yseq, mseq = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    with pytest.raises(ValueError, match="direction_probs"):
        direction_filter_oos(cfg, "EURUSD", bars, ds["meta"],
                             ds["y"], mseq, None)


# --- Train 1 fold nho tren nhan huong ---------------------------------------

@pytest.mark.parametrize("kind", ["linear", "mlp"])
@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_train_one_fold_direction_small(kind):
    """_train_one_fold chay duoc tren nhan huong (3 lop
    down/flat/up): probs du 3 cot, accuracy la so."""
    from diamondx10.ai.train import (
        _class_weights,
        _fit_temperature,
        _predict,
        chronological_split,
    )
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars(),
                              label_mode="direction")
    Xseq, yseq, _m = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    assert len(Xseq) >= 30
    tr_idx, va_idx, te_idx = chronological_split(len(Xseq))
    mean, std = fit_scaler([Xseq[i] for i in tr_idx])
    Xtr = apply_scaler([Xseq[i] for i in tr_idx], mean, std)
    Xva = apply_scaler([Xseq[i] for i in va_idx], mean, std)
    Xte = apply_scaler([Xseq[i] for i in te_idx], mean, std)
    ytr = [yseq[i] for i in tr_idx]
    yva = [yseq[i] for i in va_idx]
    yte = [yseq[i] for i in te_idx]
    weights, _counts = _class_weights(ytr)
    model, info = _train_one_fold(
        Xtr, ytr, Xva, yva, N_FEATURES, CLASSES_DIRECTION, 3, 42,
        weights, model_kind=kind)
    assert info["epochs_run"] >= 1
    temp = _fit_temperature(model, Xva, yva)
    probs = predict_proba(model, Xte, temperature=temp)
    assert len(probs) == len(yte)
    assert all(len(row) == 3 for row in probs)
    assert all(abs(sum(row) - 1.0) < 1e-6 for row in probs)
    pred = _predict(model, Xte)
    metrics = classification_metrics(yte, pred,
                                     classes=CLASSES_DIRECTION)
    assert metrics["accuracy"] is not None
    assert set(metrics["per_class"]) == {"down", "flat", "up"}
