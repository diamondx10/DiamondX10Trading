"""Test mo hinh outcome phuong sai thap: linear + MLP (ai/model.py).

- Cac test thuan (config roundtrip) chay LUON, khong can torch.
- Cac test train that skip ro rang neu torch chua cai
  (pytest.importorskip / skipif, huong ve ai-setup) — khong lam
  do suite tren may chua cai torch.
- Khong mang, khong MT5 that, khong file repo that: moi test dung
  bar gia + tmp_path, CPU only, epoch nho.

Quy uoc: chuoi tieng Viet KHONG dau; file that chi dung tmp_path.
"""
import copy
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.ai import train as train_mod
from diamondx10.ai.model import (
    ModelConfig,
    build_model,
    is_torch_ready,
    load_model,
    save_model,
)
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
    """Config toi thieu (doc lap config.yaml local): strategy mac
    dinh + symbols + learning."""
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


# --- Config: model_kind ---------------------------------------------------

def test_model_kind_default_is_gru():
    """Mac dinh khong chi model_kind thi GRU (tuong thich cu)."""
    cfg = ModelConfig(n_features=61)
    assert cfg.model_kind == "gru"


def test_model_kind_roundtrip():
    """to_dict/from_dict giu nguyen model_kind (linear/mlp)."""
    for kind in ("linear", "mlp"):
        cfg = ModelConfig(n_features=61, model_kind=kind)
        back = ModelConfig.from_dict(cfg.to_dict())
        assert back.model_kind == kind
        assert back.n_features == 61
    # Sidecar cu khong co khoa -> mac dinh gru.
    assert ModelConfig.from_dict({"n_features": 61}).model_kind == "gru"


# --- Build / forward (can torch) -----------------------------------------

@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_build_model_unknown_kind_raises():
    """model_kind la thi ValueError ghi ro cac lua chon."""
    with pytest.raises(ValueError, match="linear"):
        build_model(ModelConfig(n_features=61, model_kind="bogus"))


@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
@pytest.mark.parametrize("kind", ["gru", "linear", "mlp"])
def test_forward_shapes_and_probs_sum_to_one(kind):
    """Ca 3 loai: forward (batch, 32, 61) -> logits (batch, 3);
    softmax tung hang tong = 1."""
    import torch
    from diamondx10.ai.model import predict_proba
    model = build_model(ModelConfig(n_features=61, model_kind=kind))
    x = torch.randn(4, 32, 61)
    logits = model(x)
    assert tuple(logits.shape) == (4, 3)
    probs = predict_proba(model, x.tolist())
    assert len(probs) == 4
    for row in probs:
        assert len(row) == 3
        assert abs(sum(row) - 1.0) < 1e-5
        assert all(0.0 <= p <= 1.0 for p in row)


@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
def test_linear_and_mlp_use_last_step_only():
    """Linear/MLP chi doc buoc cuoi: doi cac buoc truoc thi
    logits khong doi (GRU thi doi — khong test o day)."""
    import torch
    x1 = torch.randn(2, 32, 61)
    x2 = x1.clone()
    x2[:, :31, :] = torch.randn(2, 31, 61)
    for kind in ("linear", "mlp"):
        model = build_model(ModelConfig(n_features=61, model_kind=kind))
        model.eval()
        with torch.no_grad():
            out1 = model(x1)
            out2 = model(x2)
        assert torch.allclose(out1, out2, atol=1e-6)


# --- Train 1 fold nho ------------------------------------------------------

@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
@pytest.mark.parametrize("kind", ["linear", "mlp"])
def test_train_one_fold_small(kind):
    """_train_one_fold chay duoc voi linear/mlp tren du lieu nho:
    epoch chay, best_val_loss huu han."""
    from diamondx10.ai.train import (
        N_FEATURES, _train_one_fold, apply_scaler, fit_scaler,
    )
    from diamondx10.ai.tune import build_tuning_dataset, event_sequences
    cfg = make_cfg()
    bars = make_bars(400)
    ds = build_tuning_dataset(cfg, "EURUSD", bars,
                              include_outcomes=False,
                              peer_bars=_peer_bars())
    Xseq, yseq, _m = event_sequences(
        cfg, "EURUSD", bars, ds["meta"], ds["y"], seq_len=32,
        peer_bars=_peer_bars())
    mean, std = fit_scaler(Xseq[:70])
    _model, info = _train_one_fold(
        apply_scaler(Xseq[:70], mean, std), yseq[:70],
        apply_scaler(Xseq[70:85], mean, std), yseq[70:85],
        N_FEATURES, ["sl_first", "timeout", "tp_first"], 3, 42,
        [1.0, 1.0, 1.0], model_kind=kind)
    assert info["epochs_run"] >= 1
    assert info["best_val_loss"] is not None
    assert info["best_val_loss"] == info["best_val_loss"]  # finite


# --- Save / load ------------------------------------------------------------

@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
@pytest.mark.parametrize("kind", ["linear", "mlp"])
def test_save_load_roundtrip_preserves_kind(tmp_path, kind):
    """Save -> load giu dung loai mo hinh + model_kind sidecar."""
    from diamondx10.ai.features import FEATURE_NAMES, FEATURE_VERSION
    from diamondx10.ai.model import LinearOutcome, MLPOutcome
    from diamondx10.ai.params import PARAM_FEATURE_NAMES
    model = build_model(ModelConfig(n_features=61, model_kind=kind))
    sidecar = {"symbol": "EURUSD", "feature_version": FEATURE_VERSION,
               "feature_names": list(FEATURE_NAMES),
               "param_feature_names": list(PARAM_FEATURE_NAMES),
               "mean": [0.0] * 61, "std": [1.0] * 61}
    pt = tmp_path / f"EURUSD-{kind}.pt"
    js = tmp_path / f"EURUSD-{kind}.json"
    save_model(model, model.config, sidecar, pt, js)
    loaded, sidecar2 = load_model(pt, js)
    assert sidecar2["model_kind"] == kind
    expected = LinearOutcome if kind == "linear" else MLPOutcome
    assert isinstance(loaded, expected)
    assert loaded.config.model_kind == kind


# --- Train end-to-end nho ---------------------------------------------------

@pytest.mark.skipif(not is_torch_ready(), reason=TORCH_REASON)
@pytest.mark.parametrize("kind", ["linear", "mlp"])
def test_train_end_to_end_tiny(tmp_path, kind):
    """train(model_kind=...) tren bar gia: bao cao day du, ghi
    model_kind, sweep 4 nguong chay duoc; promote=False thi
    khong ghi file mo hinh."""
    cfg = make_cfg()
    bars = make_bars(400)
    report = train_mod.train(cfg, "EURUSD", bars, epochs=2,
                             models_dir=tmp_path, promote=False,
                             peer_bars=_peer_bars(), model_kind=kind)
    assert report["symbol"] == "EURUSD"
    assert report["model_kind"] == kind
    assert report["n_windows"] > 0
    assert report["oos"]["n"] > 0
    assert report["oos"]["trade_score"]["win_rate"] is None or 0.0 <= \
        report["oos"]["trade_score"]["win_rate"] <= 1.0
    assert report["promotion"]["promoted"] is False
    assert report["model_path"] is None
    assert Path(report["report_path"]).exists()
    assert 0.5 <= report["temperature"] <= 5.0
    sweep = report["oos"]["baselines"]["rule_based_blocked_sweep"]
    assert sorted(sweep) == ["0.20", "0.30", "0.40", "0.50"]
    counts = [sweep[t]["trade_score"]["n_trades"] for t in sorted(sweep)]
    assert counts == sorted(counts, reverse=True)
