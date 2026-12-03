"""Meta-model stacking cho lenh quy tac (ai/stacking.py).

Stacking = mo hinh logistic nho (8 feature) du doan P(lenh quy tac
thang) tu: huong quy tac, P(tp) trung binh cua base linear/MLP
(3 seed moi loai), gio UTC (sin/cos), ADX H1, trend H1, range_pos50.
Train tren fold VAL, danh gia tren fold TEST — khong leakage:
feature chi dung thong tin co o bar t.

Lich su (Dukascopy XAUUSD, 2 nam, xem docs/stacking-strategy.md):
nguong 0.60 thang quy tac ca 2 nam (Y1 52,8% vs 40,3%; Y2 50,0%
vs 42,3%; gop 51,6% vs 41,3%); nguong 0.70 dat WR gop cao nhat
thoa rao chan (64,6%, n=359). Base model doc lap THUA quy tac
(linear ~30%, MLP ~36%) nen gate ai-train KHONG BAO GIO luu file
.pt cua chung — gia tri cua chung chi co khi lam input stacking.
Vi vay stacking-fit train base model TRONG BO NHO, chi ghi bao cao
JSON + sidecar meta JSON, KHONG ghi .pt live. Duong live (neu co)
se can quyet dinh rieng ve viec luu base model.
"""
import gc
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

from .dataset import InsufficientHistoryError
from .features import FEATURE_NAMES
from .model import predict_proba, require_torch, resolve_models_dir
from .params import resolve_strategy_params, strategy_with_params
from .train import (
    CLASSES,
    DEFAULT_EPOCHS,
    DEFAULT_SEED,
    N_FEATURES,
    SL_INDEX,
    TIMEOUT_INDEX,
    TP_INDEX,
    _class_weights,
    _fit_temperature,
    _train_one_fold,
    apply_scaler,
    chronological_split,
    classification_metrics,
    fit_scaler,
    rule_baseline_oos,
)
from .tune import (
    LIVE_WINDOW_BARS,
    _desk_for_symbol,
    build_tuning_dataset,
    event_sequences,
    fallback_dataset,
    load_history_bars,
    load_peer_bars,
)

# 8 feature cua meta-model (thu tu co dinh — giong round2-combine.py).
STACK_FEATURE_NAMES = [
    "rule_direction(+1 BUY/-1 SELL)",
    "P(tp) linear_avg_3seeds",
    "P(tp) mlp_avg_3seeds",
    "hour_sin",
    "hour_cos",
    "adx_h1_div100",
    "h1_trend(-1/0/+1)",
    "range_pos50",
]
# Nguong quet mac dinh cho stacking (khac sweep chan AI 0.20-0.50
# cua train.py: stacking chon lenh nen nguong bat dau tu 0.50).
STACKING_SWEEP_THRESHOLDS = (0.50, 0.55, 0.60, 0.65, 0.70, 0.75)
STACKING_DEFAULT_SEEDS = (42, 1, 2)
STACKING_BASE_KINDS = ("linear", "mlp")
IDX_RANGE50 = FEATURE_NAMES.index("range_pos_50")
IDX_HTF_DIR = FEATURE_NAMES.index("htf_direction")
IDX_HTF_ADX = FEATURE_NAMES.index("htf_adx_scaled")


def expectancy_r(win_rate, reward_risk=1.5):
    """Ky vong/lenh theo R (thang: +reward_risk R, thua: -1 R;
    timeout khong tinh). None khi khong co lenh dong."""
    if win_rate is None:
        return None
    return round(win_rate * reward_risk - (1.0 - win_rate), 4)


def summarize_trades(codes, reward_risk=1.5):
    """Thong ke tu list ma ket qua (TP/SL/TIMEOUT) cua cac lenh
    da vao — giong trade_score nhung nhan truc tiep ma lenh."""
    wins = sum(1 for c in codes if c == TP_INDEX)
    losses = sum(1 for c in codes if c == SL_INDEX)
    timeouts = sum(1 for c in codes if c == TIMEOUT_INDEX)
    closed = wins + losses
    wr = wins / closed if closed else None
    return {"n_trades": wins + losses + timeouts, "wins": wins,
            "losses": losses, "timeouts": timeouts, "win_rate": wr,
            "expectancy_r": expectancy_r(wr, reward_risk)}


def rule_outcomes_per_window(cfg, symbol, bars, all_meta, all_y,
                             oos_meta):
    """Ket qua lenh-quy-tac tung cua so: {entered, code, direction}
    — tai hien vong lap cua rule_baseline_oos nhung tra tung cua so
    de dung cho stacking. code: TP/SL/TIMEOUT; entered=False neu
    HOLD hoac khong co ket qua."""
    desk = _desk_for_symbol(cfg, symbol)
    ordered = sorted(bars or [], key=lambda b: b.get("time", 0))
    time_to_idx = {}
    for i, b in enumerate(ordered):
        time_to_idx.setdefault(b.get("time"), i)
    lookup = {}
    for m, code in zip(all_meta, all_y):
        key = (m.get("time"), m.get("direction"))
        if m.get("param_key") == ("current",) or key not in lookup:
            lookup[key] = int(code)
    strat, _merged = strategy_with_params(cfg, desk, symbol, {})
    rows = []
    for m in oos_meta:
        t = m.get("time")
        idx = time_to_idx.get(t)
        if idx is None:
            rows.append({"entered": False, "code": None,
                         "direction": None})
            continue
        win = ordered[max(0, idx - LIVE_WINDOW_BARS + 1):idx + 1]
        try:
            action, _r, _l = strat.signal(win)
        except Exception:  # noqa: BLE001 — signal loi thi coi nhu HOLD
            action = "HOLD"
        if action not in ("BUY", "SELL"):
            rows.append({"entered": False, "code": None,
                         "direction": None})
            continue
        code = lookup.get((t, action))
        if code is None:
            rows.append({"entered": False, "code": None,
                         "direction": None})
            continue
        rows.append({"entered": True, "code": int(code),
                     "direction": action})
    return rows


def stack_features(rule_rows, probs_lin, probs_mlp, raw_last, metas):
    """Feature stacking cho tung cua so: [dir, Ptp_lin, Ptp_mlp,
    hour_sin, hour_cos, adx_h1, h1_trend, range_pos50].
    raw_last: vector 61 feature CHUA chuan hoa o buoc cuoi cua so.
    Tra (features, hours_utc) — features la list list float."""
    feats, hours = [], []
    for i, r in enumerate(rule_rows):
        t = metas[i].get("time")
        h = datetime.fromtimestamp(t, tz=timezone.utc).hour
        hours.append(h)
        row = raw_last[i]
        feats.append([
            1.0 if r["direction"] == "BUY" else -1.0,
            probs_lin[i][TP_INDEX],
            probs_mlp[i][TP_INDEX],
            math.sin(2 * math.pi * h / 24.0),
            math.cos(2 * math.pi * h / 24.0),
            float(row[IDX_HTF_ADX]),
            float(row[IDX_HTF_DIR]),
            float(row[IDX_RANGE50]),
        ])
    return feats, hours


def _require_numpy():
    """numpy (di kem torch — chay ai-setup neu thieu)."""
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "stacking can numpy (di kem torch) — chay "
            "python -m diamondx10 ai-setup truoc") from exc
    return np


def fit_logreg(X, y, l2=1.0, iters=3000, lr=0.1):
    """Logistic regression (numpy): chuan hoa tren tap train,
    gradient descent + L2 (khong phat intercept). Tra dict
    {mean, std, w, b, l2, iters, lr} — JSON-hoa duoc."""
    np = _require_numpy()
    X = np.array(X, dtype=float)
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std = np.where(std < 1e-8, 1.0, std)
    Xs = (X - mean) / std
    n, d = Xs.shape
    rng = np.random.default_rng(0)
    w = rng.normal(0, 0.01, size=d)
    b = 0.0
    yf = np.array(y, dtype=float)
    for _ in range(int(iters)):
        z = Xs @ w + b
        p = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
        g = (p - yf) / n
        gw = Xs.T @ g + (l2 / n) * w
        gb = float(g.sum())
        w -= lr * gw
        b -= lr * gb
    return {"mean": mean.tolist(), "std": std.tolist(),
            "w": w.tolist(), "b": float(b), "l2": float(l2),
            "iters": int(iters), "lr": float(lr)}


def predict_logreg(model, X):
    """P(thang) cua meta-model tren cac hang feature (list float)."""
    np = _require_numpy()
    mean = np.array(model["mean"])
    std = np.array(model["std"])
    w = np.array(model["w"])
    Xs = (np.array(X, dtype=float) - mean) / std
    z = Xs @ w + model["b"]
    return [float(v) for v in
            1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))]


def _avg_probs(prob_list):
    n = len(prob_list[0])
    k = len(prob_list)
    return [[sum(prob_list[j][i][c] for j in range(k)) / k
             for c in range(3)] for i in range(n)]


def _validate_feature_idx(idx):
    """Chuan hoa + kiem tra chi so cot meta (0-7, khong rong,
    khong trung) — goi SOM de loi input khong train vo ich."""
    idx = tuple(int(i) for i in idx)
    if not idx:
        raise ValueError("meta_feature_idx rong — can it nhat 1 cot")
    for i in idx:
        if i < 0 or i >= len(STACK_FEATURE_NAMES):
            raise ValueError(
                f"meta_feature_idx {i} ngoai [0, "
                f"{len(STACK_FEATURE_NAMES) - 1}]")
    if len(set(idx)) != len(idx):
        raise ValueError("meta_feature_idx trung lap")
    return idx


def _subset_features(feats, idx):
    """Chon cot feature theo chi so (giữ thứ tự idx) — dung cho
    meta siet chat (it feature hon 8 cot mac dinh)."""
    idx = _validate_feature_idx(idx)
    return [[row[i] for i in idx] for row in feats]


def _parse_meta_features(spec):
    """Parse --meta-features: '0,1,2,4' (chi so) hoac ten cot
    (cach nhau boi dau phay). None -> tat ca 8 cot. Tra tuple
    chi so (None neu spec rong)."""
    if spec is None or not str(spec).strip():
        return None
    parts = [p.strip() for p in str(spec).split(",") if p.strip()]
    if not parts:
        return None
    if all(p.lstrip("-").isdigit() for p in parts):
        return tuple(int(p) for p in parts)
    names = {n: i for i, n in enumerate(STACK_FEATURE_NAMES)}
    idx = []
    for p in parts:
        if p not in names:
            raise ValueError(f"ten feature khong biet: {p!r}")
        idx.append(names[p])
    return tuple(idx)


def fit_stacking(cfg, symbol, bars=None, *, days=365, stride=2,
                 seeds=STACKING_DEFAULT_SEEDS,
                 epochs=DEFAULT_EPOCHS,
                 thresholds=STACKING_SWEEP_THRESHOLDS,
                 source="history", peer_bars=None, models_dir=None,
                 seq_len=32, meta_l2=1.0, meta_feature_idx=None,
                 save_probs_dir=None):
    """Fit meta-model stacking cho 1 symbol. Tra report dict.

    Pipeline: build dataset (stride) -> event_sequences (32 bar)
    -> tach 70/15/15 -> train base linear/MLP x seed (trong bo
    nho) -> P(tp) hieu chuan tren VAL -> feature stacking ->
    fit meta tren lenh quy tac VAL -> quet nguong tren TEST.
    Chi ghi bao cao JSON + sidecar meta JSON vao models_dir;
    KHONG ghi .pt (base model khong qua gate doc lap).
    meta_l2: he so L2 cua fit_logreg (mac dinh 1.0 — tang de
    siet chat meta khi VAL-fit overfit). meta_feature_idx: tuple
    chi so cot (0-7) de fit meta it feature hon (None = ca 8).
    save_probs_dir: neu co, ghi them file probs JSON (p_win,
    feature stacking, code lenh quy tac VAL/TEST) de fit lai
    meta offline ma khong can train lai base model.
    Raise TorchNotAvailable neu chua cai torch; ValueError neu
    khong du cua so / khong co lenh quy tac VAL de fit meta.
    """
    require_torch()
    # Kiem tra tham so meta SOM (truoc khi train base model ton
    # ~25 phut): chi so cot phai hop le, L2 phai > 0.
    feat_idx = (tuple(range(len(STACK_FEATURE_NAMES)))
                if meta_feature_idx is None
                else _validate_feature_idx(meta_feature_idx))
    meta_names = [STACK_FEATURE_NAMES[i] for i in feat_idx]
    if float(meta_l2) <= 0:
        raise ValueError("meta_l2 phai > 0")
    started = time.perf_counter()
    if bars is None:
        bars = load_history_bars(cfg, symbol, days=days, source=source)
    bars = sorted(bars or [], key=lambda b: b.get("time", 0))
    if peer_bars is None:
        peer_bars = load_peer_bars(cfg, symbol, days=days,
                                   source=source)
    try:
        dataset = build_tuning_dataset(
            cfg, symbol, bars, candidates=None, stride=stride,
            include_outcomes=True, peer_bars=peer_bars)
        used_fallback = False
        if dataset["n_samples"] == 0:
            dataset = fallback_dataset(cfg, symbol, bars,
                                       peer_bars=peer_bars)
            used_fallback = True
    except InsufficientHistoryError:
        raise
    if dataset["n_samples"] == 0:
        raise ValueError(
            f"Khong xay duoc mau huan luyen nao cho {symbol} "
            f"({len(bars)} bar) — quy tac khong kich hoat lan nao.")
    Xseq, yseq, mseq = event_sequences(
        cfg, symbol, bars, dataset["meta"], dataset["y"],
        seq_len=seq_len, peer_bars=peer_bars)
    if len(Xseq) < 10:
        raise ValueError(
            f"Khong du cua so huan luyen cho {symbol}: can it nhat "
            f"10, chi co {len(Xseq)}.")
    tr_idx, va_idx, te_idx = chronological_split(len(Xseq))
    if not tr_idx or not va_idx or not te_idx:
        raise ValueError(
            f"Khong du cua so de tach train/val/test cho {symbol} "
            f"({len(Xseq)} cua so).")
    mean, std = fit_scaler([Xseq[i] for i in tr_idx])
    Xtr = apply_scaler([Xseq[i] for i in tr_idx], mean, std)
    Xva = apply_scaler([Xseq[i] for i in va_idx], mean, std)
    Xte = apply_scaler([Xseq[i] for i in te_idx], mean, std)
    ytr = [yseq[i] for i in tr_idx]
    yva = [yseq[i] for i in va_idx]
    yte = [yseq[i] for i in te_idx]
    mva = [mseq[i] for i in va_idx]
    mte = [mseq[i] for i in te_idx]
    raw_last_va = [list(Xseq[i][-1]) for i in va_idx]
    raw_last_te = [list(Xseq[i][-1]) for i in te_idx]
    weights, _counts = _class_weights(ytr)
    desk = _desk_for_symbol(cfg, symbol)
    params = resolve_strategy_params(cfg, desk, symbol)
    try:
        reward_risk = float(params.get("tp_mult") or 2.0)
    except (TypeError, ValueError):
        reward_risk = 2.0

    # --- Train base linear/MLP x seed (trong bo nho) --------------
    val_probs, test_probs, base_info = {}, {}, {}
    for kind in STACKING_BASE_KINDS:
        for s in seeds:
            model, info = _train_one_fold(
                Xtr, ytr, Xva, yva, N_FEATURES, CLASSES, epochs,
                int(s), weights, model_kind=kind)
            temp = _fit_temperature(model, Xva, yva)
            val_probs[f"{kind}_seed{s}"] = predict_proba(
                model, Xva, temperature=temp)
            test_probs[f"{kind}_seed{s}"] = predict_proba(
                model, Xte, temperature=temp)
            pred_va = [max(range(3), key=lambda c: r[c])
                       for r in val_probs[f"{kind}_seed{s}"]]
            base_info[f"{kind}_seed{s}"] = {
                "epochs_run": info["epochs_run"],
                "best_val_loss": info["best_val_loss"],
                "temperature": temp,
                "val_accuracy": classification_metrics(
                    yva, pred_va)["accuracy"]}
            del model
            gc.collect()

    # --- Stacking: fit meta tren VAL, quet nguong tren TEST -------
    lin_va = _avg_probs([val_probs[f"linear_seed{s}"] for s in seeds])
    mlp_va = _avg_probs([val_probs[f"mlp_seed{s}"] for s in seeds])
    lin_te = _avg_probs([test_probs[f"linear_seed{s}"] for s in seeds])
    mlp_te = _avg_probs([test_probs[f"mlp_seed{s}"] for s in seeds])
    rule_va = rule_outcomes_per_window(cfg, symbol, bars,
                                       dataset["meta"], dataset["y"],
                                       mva)
    rule_te = rule_outcomes_per_window(cfg, symbol, bars,
                                       dataset["meta"], dataset["y"],
                                       mte)
    Xf_va, _hva = stack_features(rule_va, lin_va, mlp_va,
                                 raw_last_va, mva)
    Xf_te, _hte = stack_features(rule_te, lin_te, mlp_te,
                                 raw_last_te, mte)
    Xf_va_sub = _subset_features(Xf_va, feat_idx)
    Xf_te_sub = _subset_features(Xf_te, feat_idx)
    tr_mask = [r["entered"] and r["code"] in (TP_INDEX, SL_INDEX)
               for r in rule_va]
    if sum(tr_mask) < 10:
        raise ValueError(
            f"Khong du lenh quy tac VAL de fit meta cho {symbol} "
            f"(chi co {sum(tr_mask)} lenh dong) — backfill them "
            "lich su hoac giam nguong gate.")
    y_meta_tr = [1 if rule_va[i]["code"] == TP_INDEX else 0
                 for i in range(len(rule_va)) if tr_mask[i]]
    X_meta_tr = [Xf_va_sub[i] for i in range(len(Xf_va_sub))
                 if tr_mask[i]]
    meta_model = fit_logreg(X_meta_tr, y_meta_tr, l2=meta_l2)
    p_win_va = predict_logreg(meta_model, Xf_va_sub)
    p_win_te = predict_logreg(meta_model, Xf_te_sub)
    val_sel = [rule_va[i]["code"] for i in range(len(rule_va))
               if rule_va[i]["entered"] and p_win_va[i] >= 0.50]
    rule_ts = rule_baseline_oos(cfg, symbol, bars, dataset["meta"],
                                dataset["y"], mte)
    rule_summary = summarize_trades(
        [r["code"] for r in rule_te if r["entered"]], reward_risk)
    assert rule_summary["n_trades"] == rule_ts["n_trades"] and abs(
        rule_summary["win_rate"] - rule_ts["win_rate"]) < 1e-9
    entered_n = sum(1 for r in rule_te if r["entered"])
    sweep = {}
    for th in thresholds:
        sel = [rule_te[i]["code"] for i in range(len(rule_te))
               if rule_te[i]["entered"] and p_win_te[i] >= th]
        s = summarize_trades(sel, reward_risk)
        s["selection_rate_of_rule_trades"] = (
            round(len(sel) / entered_n, 4) if entered_n else None)
        sweep[f"{th:.2f}"] = s

    models_base = resolve_models_dir(cfg, models_dir)
    models_base.mkdir(parents=True, exist_ok=True)
    report_path = models_base / f"{symbol}.stacking-report.json"
    sidecar_path = models_base / f"{symbol}.stacking.json"
    report = {
        "symbol": symbol, "kind": "stacking",
        "feature_names": list(STACK_FEATURE_NAMES),
        "n_windows": len(Xseq),
        "split": {"train": len(tr_idx), "val": len(va_idx),
                  "test": len(te_idx)},
        "bars_used": len(bars),
        "outcome_window_bars": dataset["outcome_window_bars"],
        "used_fallback_dataset": used_fallback,
        "stride": int(stride), "seeds": [int(s) for s in seeds],
        "epochs_requested": int(epochs),
        "reward_risk": reward_risk,
        "base_models": base_info,
        "rule_baseline_oos": {**rule_ts,
                              "expectancy_r": expectancy_r(
                                  rule_ts["win_rate"], reward_risk)},
        "meta": {
            "train_n": len(y_meta_tr),
            "train_base_win_rate": round(
                sum(y_meta_tr) / len(y_meta_tr), 4) if y_meta_tr else None,
            "l2": float(meta_model["l2"]),
            "features": list(meta_names),
            "feature_idx": [int(i) for i in feat_idx],
            "weights": {"w": [round(v, 4) for v in meta_model["w"]],
                        "b": round(meta_model["b"], 4)},
            "val_fit_check_at_0.50": summarize_trades(
                val_sel, reward_risk),
        },
        "thresholds": sweep,
        "train_seconds": round(time.perf_counter() - started, 2),
        "sidecar_path": str(sidecar_path),
        "report_path": str(report_path),
    }
    sidecar = {
        "symbol": symbol, "kind": "stacking",
        "feature_names": list(meta_names),
        "feature_idx": [int(i) for i in feat_idx],
        "mean": meta_model["mean"], "std": meta_model["std"],
        "w": meta_model["w"], "b": meta_model["b"],
        "l2": meta_model["l2"],
        "base_models": [
            {"kind": kind, "seed": int(s),
             "temperature": base_info[f"{kind}_seed{s}"]["temperature"]}
            for kind in STACKING_BASE_KINDS for s in seeds],
        "thresholds": sweep,
        "bars_used": len(bars),
        "outcome_window_bars": dataset["outcome_window_bars"],
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    probs_path = None
    if save_probs_dir is not None:
        probs_base = Path(save_probs_dir)
        probs_base.mkdir(parents=True, exist_ok=True)
        probs_path = probs_base / f"{symbol}.stacking-probs.json"
        probs = {
            "symbol": symbol, "kind": "stacking-probs",
            "feature_names": list(STACK_FEATURE_NAMES),
            "meta_feature_idx": [int(i) for i in feat_idx],
            "meta_l2": float(meta_model["l2"]),
            "p_win_va": [float(v) for v in p_win_va],
            "p_win_te": [float(v) for v in p_win_te],
            "Xf_va": [[float(v) for v in row] for row in Xf_va],
            "Xf_te": [[float(v) for v in row] for row in Xf_te],
            "rule_entered_va": [bool(r["entered"]) for r in rule_va],
            "rule_codes_va": [r["code"] for r in rule_va],
            "rule_entered_te": [bool(r["entered"]) for r in rule_te],
            "rule_codes_te": [r["code"] for r in rule_te],
        }
        with open(probs_path, "w", encoding="utf-8") as f:
            json.dump(probs, f, ensure_ascii=False)
    if probs_path is not None:
        report["probs_path"] = str(probs_path)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(sidecar_path, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, ensure_ascii=False, indent=2)
    return report


def format_stacking_report(report):
    """Tom tat bao cao stacking de in ra terminal (tieng Viet
    khong dau — theo quy uoc CLI)."""
    lines = [f"Stacking {report['symbol']}: "
             f"{report['n_windows']} cua so "
             f"(train/val/test {report['split']['train']}/"
             f"{report['split']['val']}/{report['split']['test']})",
             f"Quy tac OOS: "
             f"{report['rule_baseline_oos']['win_rate']:.1%} "
             f"(n={report['rule_baseline_oos']['n_trades']})"]
    for th, s in report["thresholds"].items():
        wr = s["win_rate"]
        wr_txt = f"{wr:.1%}" if wr is not None else "—"
        lines.append(f"  nguong {th}: WR {wr_txt} "
                     f"(n={s['n_trades']}, ky vong "
                     f"{s['expectancy_r']}R, giu "
                     f"{s['selection_rate_of_rule_trades']:.0%} lenh)")
    lines.append(f"Bao cao: {report['report_path']}")
    lines.append(f"Sidecar meta: {report['sidecar_path']} "
                 "(KHONG ghi file .pt)")
    return "\n".join(lines)
