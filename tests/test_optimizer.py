"""Test optimizer — phan bo von toi uu (quy tac 71).

Viet theo hop dong cua optimizer.py (chi dung stdlib, khong scipy):
  validate_optimization_config, optimize_weights, project_weights,
  risk_contributions, portfolio_stats, turnover,
  apply_turnover_limit, demo_returns, build_optimization_report,
  format_optimization_report + CLI cmd_portfolio_optimize.

Quy uoc: trong so la dict {symbol: float}, tong = 1, long-only;
cov la dict long nhau {s: {t: float}} THEO NGAY; mu la dict
{s: loi nhuan ky vong/ngay}; risk_free_daily la lai suat phi rui ro
/ngay. Test dung symbol that (desk map trong portfolio_risk chi
biet 8 symbol quen).
"""
import json
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import optimizer as opt
from diamondx10.__main__ import cmd_portfolio_optimize
from diamondx10.data.history import HistoryStore

BASE_EPOCH = 1_700_000_000

SYMBOLS_8 = ["EURUSD", "XAUUSD", "BTCUSD", "ETHUSD", "BNBUSD",
             "AMD", "INTC", "NVDA"]
DATA_SYMBOLS = {
    "forex": ["EURUSD"], "xauusd": ["XAUUSD"],
    "crypto": ["BTCUSD", "ETHUSD", "BNBUSD"],
    "us_securities": ["AMD", "INTC", "NVDA"],
}
# Bien dong M15 moi symbol (cho seed lich su gia).
AMP = {"EURUSD": 0.005, "XAUUSD": 0.010, "BTCUSD": 0.040,
       "ETHUSD": 0.045, "BNBUSD": 0.040, "AMD": 0.025,
       "INTC": 0.020, "NVDA": 0.035}
BASE_PRICE = {"EURUSD": 1.09, "XAUUSD": 4000.0, "BTCUSD": 60000.0,
              "ETHUSD": 3000.0, "BNBUSD": 600.0, "AMD": 200.0,
              "INTC": 55.0, "NVDA": 180.0}


def _cfg(**opt_overrides):
    cfg = {
        "fund": {"total_capital_usd": 10000,
                 "desks": {d: {"manager": "M", "capital_usd": 2500}
                           for d in DATA_SYMBOLS}},
        "data": {"symbols": DATA_SYMBOLS},
        "optimization": {},
        "history": {"db_path": "data/history.db"},
    }
    cfg["optimization"].update(opt_overrides)
    return cfg


def _constraints(**overrides):
    base = dict(opt.DEFAULT_OPTIMIZATION)
    base.update(overrides)
    return base


def _cov2(a_var, b_var, cov_ab=0.0):
    return {"EURUSD": {"EURUSD": a_var, "BTCUSD": cov_ab},
            "BTCUSD": {"EURUSD": cov_ab, "BTCUSD": b_var}}


def _seed_store(tmp_path, n_bars=121, seed=1234):
    """Kho lich su gia voi log return doc lap moi symbol (Random co
    hat giong) — tuong quan gan 0, bien dong theo AMP."""
    store = HistoryStore(str(tmp_path / "history.db"))
    rng = random.Random(seed)
    for symbol in SYMBOLS_8:
        closes, price = [], BASE_PRICE[symbol]
        for i in range(n_bars):
            closes.append(price)
            price *= math.exp(rng.gauss(0.0, AMP[symbol]))
        bars = [{"time": BASE_EPOCH + i * 900, "open": c, "high": c,
                 "low": c, "close": c, "volume": 0.0}
                for i, c in enumerate(closes)]
        store.upsert_bars(symbol, "M15", bars)
    return store


# --- 1. Chieu len tap rang buoc ----------------------------------------

def test_project_box_simplex_known():
    # Tam [0.8, 0.8] -> [0.5, 0.5]; [0.9, 0.1] giu nguyen.
    assert opt._project_box_simplex([0.8, 0.8], [0.0, 0.0], [1.0, 1.0]) == pytest.approx([0.5, 0.5])
    assert opt._project_box_simplex([0.9, 0.1], [0.0, 0.0], [1.0, 1.0]) == pytest.approx([0.9, 0.1])
    # Tran tren dinh: [2.0, 0.0] voi hi=[0.6, 1.0] -> [0.6, 0.4].
    assert opt._project_box_simplex([2.0, 0.0], [0.0, 0.0], [0.6, 1.0]) == pytest.approx([0.6, 0.4])


def test_project_weights_desk_cap():
    # 4 symbol, 2 desk; x don het ve desk forex -> tran desk 0.5 dinh.
    x = [0.7, 0.2, 0.05, 0.05]
    lo = [0.0] * 4
    hi = [1.0] * 4
    desk_of = ["forex", "forex", "crypto", "crypto"]
    w = opt.project_weights(x, lo, hi, desk_of, 0.5)
    assert sum(w) == pytest.approx(1.0)
    assert w[0] + w[1] == pytest.approx(0.5, abs=1e-9)
    assert w[2] + w[3] == pytest.approx(0.5, abs=1e-9)
    assert all(0.0 <= v <= 1.0 for v in w)


def test_project_weights_infeasible():
    with pytest.raises(ValueError):
        opt._project_box_simplex([0.5, 0.5], [0.6, 0.6], [1.0, 1.0])


def test_project_weights_idempotent():
    x = [0.7, 0.2, 0.05, 0.05]
    w1 = opt.project_weights(x, [0.0] * 4, [1.0] * 4,
                             ["forex", "forex", "crypto", "crypto"], 0.5)
    w2 = opt.project_weights(w1, [0.0] * 4, [1.0] * 4,
                             ["forex", "forex", "crypto", "crypto"], 0.5)
    assert w2 == pytest.approx(w1)


# --- 2. Min-variance ----------------------------------------------------

def test_min_variance_two_asset_closed_form():
    # w_EUR = (var_BTC - cov) / (var_EUR + var_BTC - 2cov) = 0.01/0.05.
    cov = _cov2(0.04, 0.01)
    w, _ = opt.optimize_weights(
        cov, {"EURUSD": 0.001, "BTCUSD": 0.001}, method="min_variance",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0))
    assert w["EURUSD"] == pytest.approx(0.2, abs=1e-3)
    assert w["BTCUSD"] == pytest.approx(0.8, abs=1e-3)


def test_min_variance_equal_var_equal_weights():
    cov = _cov2(0.01, 0.01)
    w, _ = opt.optimize_weights(
        cov, None, method="min_variance",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0))
    assert w["EURUSD"] == pytest.approx(0.5, abs=1e-3)
    assert w["BTCUSD"] == pytest.approx(0.5, abs=1e-3)


def test_min_variance_beats_equal_weight():
    cov = {"EURUSD": {"EURUSD": 0.04, "BTCUSD": 0.002, "XAUUSD": 0.0},
           "BTCUSD": {"EURUSD": 0.002, "BTCUSD": 0.01, "XAUUSD": 0.0},
           "XAUUSD": {"EURUSD": 0.0, "BTCUSD": 0.0, "XAUUSD": 0.0025}}
    w, info = opt.optimize_weights(
        cov, None, method="min_variance",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0))
    eq_var = opt._quad(opt._cov_to_matrix(cov, list(cov)),
                       [1 / 3] * 3)
    assert info["variance_daily"] <= eq_var + 1e-12
    assert sum(w.values()) == pytest.approx(1.0)


def test_min_variance_respects_symbol_cap():
    # Bien dong lech lon + tran 0.6: EURUSD (sigma 0.005) muon 0.985
    # nhung bi tran dinh o 0.6, phan con lai ve BTCUSD.
    cov = _cov2(0.000025, 0.0016)  # EURUSD sigma 0.005, BTC 0.04
    w, _ = opt.optimize_weights(
        cov, None, method="min_variance",
        constraints=_constraints(max_weight_symbol=0.6,
                                 max_weight_desk=1.0))
    assert w["EURUSD"] == pytest.approx(0.6, abs=1e-3)
    assert w["BTCUSD"] == pytest.approx(0.4, abs=1e-3)
    assert max(w.values()) <= 0.6 + 1e-9
    assert sum(w.values()) == pytest.approx(1.0)


# --- 3. Max-Sharpe ------------------------------------------------------

def test_max_sharpe_two_asset_tangency():
    # w ti le voi S^-1 a: (0.002/0.04, 0.001/0.01) = (0.05, 0.1) -> 1/3, 2/3.
    cov = _cov2(0.04, 0.01)
    w, info = opt.optimize_weights(
        cov, {"EURUSD": 0.002, "BTCUSD": 0.001}, method="max_sharpe",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0),
        risk_free_daily=0.0)
    assert w["EURUSD"] == pytest.approx(1 / 3, abs=1e-3)
    assert w["BTCUSD"] == pytest.approx(2 / 3, abs=1e-3)
    assert info["sharpe_daily"] > 0


def test_max_sharpe_beats_equal_weight():
    cov = _cov2(0.04, 0.01)
    mu = {"EURUSD": 0.002, "BTCUSD": 0.001}
    loose = _constraints(max_weight_symbol=1.0, max_weight_desk=1.0)
    w, info = opt.optimize_weights(cov, mu, method="max_sharpe",
                                   constraints=loose, risk_free_daily=0.0)
    eq_sharpe = opt._sharpe_and_grad(
        [0.5, 0.5], opt._cov_to_matrix(cov, ["EURUSD", "BTCUSD"]),
        [0.002, 0.001])[0]
    assert info["sharpe_daily"] >= eq_sharpe - 1e-9


def test_max_sharpe_falls_back_when_no_excess_return():
    cov = _cov2(0.04, 0.01)
    loose = _constraints(max_weight_symbol=1.0, max_weight_desk=1.0)
    w_ms, info = opt.optimize_weights(
        cov, {"EURUSD": 0.0, "BTCUSD": 0.0}, method="max_sharpe",
        constraints=loose, risk_free_daily=0.001)
    w_mv, _ = opt.optimize_weights(cov, None, method="min_variance",
                                   constraints=loose)
    assert info["fallback"] is not None
    assert w_ms == pytest.approx(w_mv, abs=1e-6)


# --- 4. Risk-parity ------------------------------------------------------

def test_risk_parity_diagonal_inverse_vol():
    # w ti le 1/sigma: (1/0.2, 1/0.1) -> 1/3, 2/3; RC bang nhau.
    cov = _cov2(0.04, 0.01)
    w, info = opt.optimize_weights(
        cov, None, method="risk_parity",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0))
    assert w["EURUSD"] == pytest.approx(1 / 3, abs=1e-3)
    assert w["BTCUSD"] == pytest.approx(2 / 3, abs=1e-3)
    assert info["converged"] is True
    rc = opt.risk_contributions(w, cov)
    assert rc["EURUSD"] == pytest.approx(0.5, abs=1e-3)
    assert rc["BTCUSD"] == pytest.approx(0.5, abs=1e-3)


def test_risk_parity_equal_var_equal_weights():
    cov = _cov2(0.01, 0.01)
    w, info = opt.optimize_weights(
        cov, None, method="risk_parity",
        constraints=_constraints(max_weight_symbol=1.0,
                                 max_weight_desk=1.0))
    assert w["EURUSD"] == pytest.approx(0.5, abs=1e-3)
    assert info["converged"] is True


# --- 5. Turnover --------------------------------------------------------

def test_turnover_limit_scales_move():
    cur = {"EURUSD": 1.0, "BTCUSD": 0.0}
    tgt = {"EURUSD": 0.0, "BTCUSD": 1.0}
    assert opt.turnover(cur, tgt) == pytest.approx(1.0)
    out, t, scaled = opt.apply_turnover_limit(cur, tgt, 0.25)
    assert scaled is True
    assert t <= 0.25 + 1e-9
    assert sum(out.values()) == pytest.approx(1.0)
    # Buoc di giu huong: EURUSD giam, BTCUSD tang.
    assert out["EURUSD"] < 1.0 and out["BTCUSD"] > 0.0


def test_turnover_no_scaling_under_limit():
    cur = {"EURUSD": 0.5, "BTCUSD": 0.5}
    tgt = {"EURUSD": 0.6, "BTCUSD": 0.4}
    out, t, scaled = opt.apply_turnover_limit(cur, tgt, 0.5)
    assert scaled is False
    assert out == pytest.approx(tgt)


# --- 6. Cau hinh ----------------------------------------------------------

def test_config_validation_rejects_bad_values():
    with pytest.raises(ValueError):
        opt.validate_optimization_config(_cfg(max_weight_symbol=0.0))
    with pytest.raises(ValueError):
        opt.validate_optimization_config(_cfg(max_weight_symbol=1.5))
    with pytest.raises(ValueError):
        opt.validate_optimization_config(_cfg(methods=["unknown"]))
    with pytest.raises(ValueError):
        # Tran desk nho hon tran symbol thi khong kha thi.
        opt.validate_optimization_config(
            _cfg(max_weight_symbol=0.5, max_weight_desk=0.4))
    with pytest.raises(ValueError):
        opt.validate_optimization_config(_cfg(max_turnover=0.0))
    with pytest.raises(ValueError):
        # 8 symbol x tran 0.1 khong du 100% von.
        opt.validate_optimization_config(_cfg(max_weight_symbol=0.1))
    with pytest.raises(ValueError):
        # 3 symbol crypto x min 0.25 vuot tran desk 0.6.
        opt.validate_optimization_config(
            _cfg(min_weight_symbol=0.25))


def test_config_validation_defaults():
    clean = opt.validate_optimization_config(_cfg())
    assert clean["methods"] == ["min_variance", "max_sharpe",
                                "risk_parity"]
    assert clean["max_weight_symbol"] == pytest.approx(0.35)
    assert clean["max_weight_desk"] == pytest.approx(0.60)
    assert clean["min_history_bars"] == 100


# --- 7. Bao cao -----------------------------------------------------------

def test_report_from_real_history_store(tmp_path):
    store = _seed_store(tmp_path)
    rep = opt.build_optimization_report(
        _cfg(), store=store, positions=[])
    try:
        assert rep["n_obs"] == 120
        assert set(rep["methods"]) == {"min_variance", "max_sharpe",
                                       "risk_parity"}
        for method, m in rep["methods"].items():
            assert sum(m["weights"].values()) == pytest.approx(1.0)
            assert max(m["weights"].values()) <= 0.35 + 1e-9
            assert m["vol_annual"] > 0
            assert m["var_95_daily_usd"] >= 0
            # Tong delta USD ~ 0 (tu tien mat len phan bo day du).
            assert sum(t["delta_usd"] for t in m["trades"]) == pytest.approx(
                10000.0, abs=1.0)
        mv = rep["methods"]["min_variance"]["weights"]
        # Bien dong thap nhat (EURUSD) len tran, BTCUSD thap nhat.
        assert mv["EURUSD"] == pytest.approx(0.35, abs=0.02)
        assert mv["BTCUSD"] < mv["EURUSD"]
        assert mv["BTCUSD"] < mv["AMD"]
    finally:
        store.close()


def test_report_no_history_raises(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        with pytest.raises(ValueError, match="khong du lich su"):
            opt.build_optimization_report(_cfg(), store=store,
                                          positions=[])
    finally:
        store.close()


def test_report_demo_without_store():
    rep = opt.build_optimization_report(_cfg(), demo=True, positions=[])
    assert rep["demo"] is True
    assert rep["n_obs"] == 1440
    for m in rep["methods"].values():
        assert sum(m["weights"].values()) == pytest.approx(1.0)
    text = opt.format_optimization_report(rep)
    assert "PORTFOLIO OPTIMIZATION REPORT" in text
    assert "PROPOSED ORDERS" in text
    assert "nothing was placed" in text


def test_report_single_method(tmp_path):
    store = _seed_store(tmp_path)
    try:
        rep = opt.build_optimization_report(
            _cfg(), methods=["risk_parity"], store=store, positions=[])
        assert list(rep["methods"]) == ["risk_parity"]
    finally:
        store.close()


# --- 8. CLI ---------------------------------------------------------------

def test_cli_demo_returns_zero(tmp_path, capsys):
    cfg = _cfg()
    cfg["history"]["db_path"] = str(tmp_path / "history.db")
    rc = cmd_portfolio_optimize(cfg, demo=True)
    assert rc == 0
    out = capsys.readouterr().out
    assert "PORTFOLIO OPTIMIZATION REPORT" in out
    assert "min_variance" in out


def test_cli_no_history_returns_one(tmp_path, capsys):
    cfg = _cfg()
    cfg["history"]["db_path"] = str(tmp_path / "history.db")
    rc = cmd_portfolio_optimize(cfg)
    assert rc == 1
    assert "khong du lich su" in capsys.readouterr().out


def test_cli_demo_saves_json(tmp_path, capsys):
    cfg = _cfg()
    cfg["history"]["db_path"] = str(tmp_path / "history.db")
    out_path = tmp_path / "opt.json"
    rc = cmd_portfolio_optimize(cfg, demo=True, out=str(out_path))
    assert rc == 0
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["demo"] is True
    assert set(data["methods"]) == {"min_variance", "max_sharpe",
                                    "risk_parity"}
