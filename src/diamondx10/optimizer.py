"""Portfolio Optimizer — phan bo von toi uu cho danh muc DiamondX
(buoc Aladdin dau tien: toi uu hoa + tai can bang, quy tac 71).

CHI DE XUAT — khong dat lenh, khong sua vi the, khong chan lenh.
Ket qua la bao cao + lenh DE XUAT (proposed orders); Phu / Yuling
duyet roi moi dat lenh bang tay hoac qua nut Telegram nhu cu.

Chi dung STDLIB (math, random, statistics + portfolio_risk):
khong numpy/scipy. Moi phep tinh ma tran deu viet tay o day.

Phuong phap (tren hiep phuong sai M15 tu portfolio_risk, quy ve
ngay bang x96 — cung xap xi sqrt(96) nhu Monte Carlo: crypto 24/7
gan dung, FX / co phieu My khong giao dich 24/7 nen danh gia cao
bien dong ngay cua chung; ket qua la de xuat bao cao, khong phai
du bao chinh xac):
- min_variance: giam phuong sai danh muc (projected gradient
  descent, hoi tu toi uu toan cuc vi bai toan loi).
- max_sharpe: tang ti le Sharpe (projected gradient ascent + khoi
  dong lai tu 3 diem; neu loi nhuan ky vong <= lai suat phi rui ro
  thi roi ve min_variance kem canh bao).
- risk_parity: dong gop rui ro bang nhau moi symbol (coordinate
  descent nhan — Spinu/Griveau-Billion; neu gioi han tran dinh thi
  chi gan bang, bao cao do lech).

Rang buoc (YAML muc `optimization:`, xem config.example.yaml):
trong so moi symbol [min_weight_symbol, max_weight_symbol], tong
trong so moi desk <= max_weight_desk, tong trong so = 1 (long-only,
khong short o muc phan bo von — chieu BUY/SELL do tin hieu quyet),
doanh so tai can bang (turnover = 1/2 * tong |w_moi - w_hien tai|)
<= max_turnover (vuot thi thu nho buoc di ve phia hien tai).

Loi nhuan ky vong (chi dung cho max_sharpe): trung binh lich su
co co lai (shrinkage ve trung binh chung, tranh uoc luong nhieu);
hiep phuong sai co lai ve duong cheo (shrinkage, on dinh hon khi
lich su ngan). Yuling chua co "views" o ban nay — them sau.
"""
import math
import random
import statistics

from .portfolio_risk import (
    KNOWN_SYMBOLS,
    M15_BARS_PER_DAY,
    _contract_size_for_symbol,
    _desk_for_symbol,
    _latest_close,
    _load_positions_and_equity,
    cholesky,
    covariance_matrix,
    log_returns_from_store,
    parametric_var,
)
from .data.history import DEFAULT_DB_PATH, HistoryStore

METHODS = ("min_variance", "max_sharpe", "risk_parity")

# So ngay giao dich / nam dung de annualize (quy uoc cua quy).
TRADING_DAYS_PER_YEAR = 252

DEFAULT_OPTIMIZATION = {
    "methods": ["min_variance", "max_sharpe", "risk_parity"],
    "max_weight_symbol": 0.35,
    "max_weight_desk": 0.60,
    "min_weight_symbol": 0.0,
    "max_turnover": 0.50,
    "risk_free_rate_annual": 0.04,
    "return_shrinkage": 0.5,
    "cov_shrinkage": 0.10,
    "min_history_bars": 100,
}

# Bien dong ngay + tuong quan CO DINH cho che do --demo (du lieu gia
# lap co hat giong, de chay thu khi chua co backfill). Chi dung de
# minh hoa duong chay — KHONG phai so that.
_DEMO_DAILY_VOL = {
    "EURUSD": 0.005, "XAUUSD": 0.010, "BTCUSD": 0.040,
    "ETHUSD": 0.045, "BNBUSD": 0.040, "AMD": 0.025,
    "INTC": 0.020, "NVDA": 0.035,
}
_DEMO_DAILY_MEAN = {
    "EURUSD": 0.0001, "XAUUSD": 0.0002, "BTCUSD": 0.0010,
    "ETHUSD": 0.0010, "BNBUSD": 0.0008, "AMD": 0.0005,
    "INTC": 0.0003, "NVDA": 0.0008,
}
_DEMO_CORR = {
    # (symbol_a, symbol_b): tuong quan (doi xung, cheo = 1.0).
    ("BTCUSD", "ETHUSD"): 0.85,
    ("BTCUSD", "BNBUSD"): 0.80,
    ("ETHUSD", "BNBUSD"): 0.80,
    ("AMD", "INTC"): 0.60,
    ("AMD", "NVDA"): 0.65,
    ("INTC", "NVDA"): 0.60,
    ("EURUSD", "XAUUSD"): 0.30,
    ("BTCUSD", "AMD"): 0.35,
    ("BTCUSD", "INTC"): 0.35,
    ("BTCUSD", "NVDA"): 0.35,
    ("ETHUSD", "AMD"): 0.35,
    ("ETHUSD", "NVDA"): 0.35,
    ("BNBUSD", "AMD"): 0.30,
    ("XAUUSD", "BTCUSD"): 0.15,
    ("XAUUSD", "ETHUSD"): 0.15,
    ("XAUUSD", "AMD"): 0.10,
    ("XAUUSD", "NVDA"): 0.10,
    ("XAUUSD", "INTC"): 0.10,
    ("EURUSD", "AMD"): 0.10,
    ("EURUSD", "NVDA"): 0.10,
    ("EURUSD", "INTC"): 0.10,
    ("EURUSD", "BTCUSD"): 0.05,
    ("EURUSD", "ETHUSD"): 0.05,
    ("EURUSD", "BNBUSD"): 0.05,
}


# ---------------------------------------------------------------------------
# Cau hinh
# ---------------------------------------------------------------------------

def _opt_cfg(cfg):
    return (cfg or {}).get("optimization") or {}


def _num(value, name):
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"optimization.{name} phai la so, nhan {value!r}")
    if not math.isfinite(out):
        raise ValueError(
            f"optimization.{name} phai huu han, nhan {value!r}")
    return out


def validate_optimization_config(cfg):
    """Bao loi LOUD khi cau hinh toi uu sai — khong lang le dung
    mac dinh thay the gia tri sai. Tra dict cau hinh da chuan hoa
    (day du khoa + kieu dung)."""
    raw = _opt_cfg(cfg)
    if not isinstance(raw, dict):
        raise ValueError("optimization phai la dict")
    methods = raw.get("methods", list(DEFAULT_OPTIMIZATION["methods"]))
    if isinstance(methods, str):
        methods = [methods]
    if (not isinstance(methods, list) or not methods
            or any(m not in METHODS for m in methods)):
        raise ValueError(
            "optimization.methods phai la list con cua "
            f"{list(METHODS)}, nhan {methods!r}")
    max_w = _num(raw.get("max_weight_symbol",
                         DEFAULT_OPTIMIZATION["max_weight_symbol"]),
                 "max_weight_symbol")
    if not 0 < max_w <= 1:
        raise ValueError(
            "optimization.max_weight_symbol phai trong (0, 1], nhan "
            f"{max_w}")
    max_desk = _num(raw.get("max_weight_desk",
                            DEFAULT_OPTIMIZATION["max_weight_desk"]),
                    "max_weight_desk")
    if not 0 < max_desk <= 1:
        raise ValueError(
            "optimization.max_weight_desk phai trong (0, 1], nhan "
            f"{max_desk}")
    if max_desk < max_w:
        raise ValueError(
            "optimization.max_weight_desk phai >= max_weight_symbol "
            f"({max_w}), nhan {max_desk}")
    min_w = _num(raw.get("min_weight_symbol",
                         DEFAULT_OPTIMIZATION["min_weight_symbol"]),
                 "min_weight_symbol")
    if not 0 <= min_w < 1:
        raise ValueError(
            "optimization.min_weight_symbol phai trong [0, 1), nhan "
            f"{min_w}")
    if min_w > max_w:
        raise ValueError(
            "optimization.min_weight_symbol phai <= max_weight_symbol "
            f"({max_w}), nhan {min_w}")
    turnover = _num(raw.get("max_turnover",
                            DEFAULT_OPTIMIZATION["max_turnover"]),
                    "max_turnover")
    if not 0 < turnover <= 1:
        raise ValueError(
            "optimization.max_turnover phai trong (0, 1], nhan "
            f"{turnover}")
    rf = _num(raw.get("risk_free_rate_annual",
                      DEFAULT_OPTIMIZATION["risk_free_rate_annual"]),
              "risk_free_rate_annual")
    if not 0 <= rf <= 0.5:
        raise ValueError(
            "optimization.risk_free_rate_annual phai trong [0, 0.5], "
            f"nhan {rf}")
    ret_shrink = _num(raw.get("return_shrinkage",
                              DEFAULT_OPTIMIZATION["return_shrinkage"]),
                      "return_shrinkage")
    if not 0 <= ret_shrink < 1:
        raise ValueError(
            "optimization.return_shrinkage phai trong [0, 1), nhan "
            f"{ret_shrink}")
    cov_shrink = _num(raw.get("cov_shrinkage",
                              DEFAULT_OPTIMIZATION["cov_shrinkage"]),
                      "cov_shrinkage")
    if not 0 <= cov_shrink < 1:
        raise ValueError(
            "optimization.cov_shrinkage phai trong [0, 1), nhan "
            f"{cov_shrink}")
    min_bars = raw.get("min_history_bars",
                       DEFAULT_OPTIMIZATION["min_history_bars"])
    if isinstance(min_bars, bool) or not isinstance(min_bars, int):
        try:
            min_bars = int(min_bars)
        except (TypeError, ValueError):
            raise ValueError(
                "optimization.min_history_bars phai la so nguyen, nhan "
                f"{min_bars!r}")
    if min_bars < 30:
        raise ValueError(
            "optimization.min_history_bars phai >= 30, nhan "
            f"{min_bars}")
    # Kha thi: tong tran tren phai du 100% von, tong tran duoi khong
    # vuot 100%, moi desk chua duoc trong so toi thieu cua no.
    symbols, _skipped = _symbols_from_config(cfg)
    n = len(symbols)
    if n * max_w < 1.0 - 1e-12:
        raise ValueError(
            "optimization.max_weight_symbol qua nho: "
            f"{n} symbol x {max_w} < 1.0 — khong the phan bo du 100% von")
    if n * min_w > 1.0 + 1e-12:
        raise ValueError(
            "optimization.min_weight_symbol qua lon: "
            f"{n} symbol x {min_w} > 1.0 — vuot 100% von")
    desks = sorted({_desk_for_symbol(s) for s in symbols})
    if len(desks) * max_desk < 1.0 - 1e-12:
        raise ValueError(
            "optimization.max_weight_desk qua nho: "
            f"{len(desks)} desk x {max_desk} < 1.0")
    for desk in desks:
        n_desk = sum(1 for s in symbols
                     if _desk_for_symbol(s) == desk)
        if n_desk * min_w > max_desk + 1e-12:
            raise ValueError(
                "optimization.min_weight_symbol qua lon cho desk "
                f"{desk}: {n_desk} symbol x {min_w} > max_weight_desk "
                f"{max_desk}")
    return {
        "methods": list(methods),
        "max_weight_symbol": max_w,
        "max_weight_desk": max_desk,
        "min_weight_symbol": min_w,
        "max_turnover": turnover,
        "risk_free_rate_annual": rf,
        "return_shrinkage": ret_shrink,
        "cov_shrinkage": cov_shrink,
        "min_history_bars": min_bars,
    }


# ---------------------------------------------------------------------------
# Dai so tuyen tinh thuan (n <= 8)
# ---------------------------------------------------------------------------

def _solve_linear(mat, vec):
    """Giai he A x = b (Gaussian elimination + chon tru rieng phan).
    mat: list 2 chieu vuong; vec: list. Tra list x. Raise ValueError
    neu ma tran suy bien."""
    n = len(mat)
    a = [[float(mat[i][j]) for j in range(n)] + [float(vec[i])]
         for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-14:
            raise ValueError("ma tran suy bien")
        a[col], a[piv] = a[piv], a[col]
        for row in range(col + 1, n):
            factor = a[row][col] / a[col][col]
            for k in range(col, n + 1):
                a[row][k] -= factor * a[col][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = a[i][n] - sum(a[i][j] * x[j] for j in range(i + 1, n))
        x[i] = s / a[i][i]
    return x


def _matvec(mat, vec):
    return [sum(row[j] * vec[j] for j in range(len(vec)))
            for row in mat]


def _quad(mat, vec):
    mv = _matvec(mat, vec)
    return sum(v * m for v, m in zip(vec, mv))


def _cov_to_matrix(cov, symbols):
    return [[float(cov[s][t]) for t in symbols] for s in symbols]


def _shrink_cov(mat, alpha):
    """Co hiep phuong sai ve duong cheo: (1-a)*S + a*diag(S).
    Giu phuong sai, giam tuong quan — on dinh hon khi lich su ngan."""
    n = len(mat)
    out = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            out[i][j] = ((1.0 - alpha) * mat[i][j] if i != j
                         else mat[i][j])
    return out


def _shrink_mu(mu, beta):
    """Co loi nhuan ky vong ve trung binh chung (James-Stein don
    gian): (1-b)*mu + b*mean(mu)."""
    if not mu:
        return list(mu)
    mean_mu = statistics.fmean(mu)
    return [(1.0 - beta) * m + beta * mean_mu for m in mu]


# ---------------------------------------------------------------------------
# Chieu len tap rang buoc: tong = 1, box, tran desk
# ---------------------------------------------------------------------------

def _project_box_simplex(x, lo, hi, total=1.0):
    """Chieu Euclid len {lo <= w <= hi, sum w = total} bang chia doi
    tren nhan tu Lagrange: w_i(lam) = clip(x_i - lam, lo_i, hi_i),
    tong giam don dieu theo lam. Raise ValueError neu khong kha thi
    (sum lo > total hoac sum hi < total)."""
    n = len(x)
    if sum(lo) > total + 1e-12 or sum(hi) < total - 1e-12:
        raise ValueError("rang buoc trong so khong kha thi")
    low = min(x[i] - hi[i] for i in range(n))
    high = max(x[i] - lo[i] for i in range(n))
    for _ in range(100):
        lam = 0.5 * (low + high)
        s = sum(min(max(x[i] - lam, lo[i]), hi[i]) for i in range(n))
        if s > total:
            low = lam
        else:
            high = lam
    lam = 0.5 * (low + high)
    return [min(max(x[i] - lam, lo[i]), hi[i]) for i in range(n)]


def project_weights(x, lo, hi, desk_of, desk_cap):
    """Chieu Euclid len giao cua: box + tong = 1 + tran tong tung
    desk (cac desk roi nhau). Giai bang co dinh lan luot cac desk
    vuot tran o muc tran roi chieu lai phan tu do — chinh xac cho
    cac nhom roi nhau (KKT tach theo nhom khi biet tap desk dinh).
    Raise ValueError neu khong kha thi."""
    n = len(x)
    desks = []
    for d in desk_of:
        if d not in desks:
            desks.append(d)
    fixed = {}
    free = list(range(n))
    budget = 1.0
    for _ in range(len(desks) + 1):
        if not free:
            break
        sub_x = [x[i] for i in free]
        sub_lo = [lo[i] for i in free]
        sub_hi = [hi[i] for i in free]
        w_free = _project_box_simplex(sub_x, sub_lo, sub_hi, budget)
        over = []
        for d in desks:
            members = [k for k, i in enumerate(free)
                       if desk_of[i] == d]
            if not members:
                continue
            s = sum(w_free[k] for k in members)
            if s > desk_cap + 1e-9:
                min_sum = sum(sub_lo[k] for k in members)
                if min_sum > desk_cap + 1e-12:
                    raise ValueError(
                        f"tran desk {d} ({desk_cap}) nho hon tong "
                        "trong so toi thieu cua desk")
                over.append((d, members, s))
        if not over:
            for k, i in enumerate(free):
                fixed[i] = w_free[k]
            break
        for d, members, s in over:
            for k in members:
                fixed[free[k]] = w_free[k] * desk_cap / s
            budget -= desk_cap
            free = [i for i in free if desk_of[i] != d]
    else:
        raise ValueError("khong chieu duoc trong so (qua nhieu desk dinh)")
    out = [fixed.get(i, 0.0) for i in range(n)]
    # Sua sai so lam tron cuoi: dua tong ve dung 1.0 bang symbol lon
    # nhat (khong pha rang buoc vi sai so ~1e-12).
    diff = 1.0 - sum(out)
    if abs(diff) > 1e-12:
        j = max(range(n), key=lambda i: out[i])
        out[j] += diff
    return out


# ---------------------------------------------------------------------------
# Bo giai (deu tra list trong so theo thu tu symbols)
# ---------------------------------------------------------------------------

def _min_variance_qp(mat, lo, hi, desk_of, desk_cap):
    """Giam 1/2 w'Σw bang projected gradient descent + Armijo.
    Bai toan loi nen hoi tu toi uu toan cuc. Tra (w, variance)."""
    n = len(mat)
    start = [1.0 / n] * n
    w = project_weights(start, lo, hi, desk_of, desk_cap)
    scale = max((abs(mat[i][i]) for i in range(n)), default=0.0) or 1.0
    alpha = 1.0 / scale
    for _ in range(2000):
        grad = _matvec(mat, w)
        f_cur = 0.5 * _quad(mat, w)
        step = alpha
        for _ in range(50):
            cand = project_weights(
                [w[i] - step * grad[i] for i in range(n)],
                lo, hi, desk_of, desk_cap)
            diff = [cand[i] - w[i] for i in range(n)]
            lhs = 0.5 * _quad(mat, cand)
            rhs = (f_cur + sum(grad[i] * diff[i] for i in range(n))
                   + sum(d * d for d in diff) / (2.0 * step))
            if lhs <= rhs + 1e-15:
                break
            step *= 0.5
        else:
            cand = project_weights(
                [w[i] - step * grad[i] for i in range(n)],
                lo, hi, desk_of, desk_cap)
        move = max(abs(cand[i] - w[i]) for i in range(n))
        w = cand
        if move < 1e-10:
            break
    return w, _quad(mat, w)


def _sharpe_and_grad(w, mat, excess):
    """Sharpe + gradient: S = (a'w)/sqrt(w'Σw),
    ∇S = (a*V - (a'w)*Σw) / V^1.5."""
    var = _quad(mat, w)
    if var <= 0:
        return 0.0, [0.0] * len(w)
    num = sum(a * wi for a, wi in zip(excess, w))
    sig_w = _matvec(mat, w)
    denom = var ** 1.5
    grad = [(excess[i] * var - num * sig_w[i]) / denom
            for i in range(len(w))]
    return num / math.sqrt(var), grad


def _max_sharpe_qp(mat, excess, lo, hi, desk_of, desk_cap):
    """Tang Sharpe bang projected gradient ascent + khoi dong lai.
    Tra (w, sharpe_tot_nhat). Sharpe chi la quasi-lom nen lay tot
    nhat trong 3 diem xuat phat (deu, min-variance, tiep tuyen vo
    rang buoc chieu lai)."""
    n = len(mat)
    starts = [[1.0 / n] * n]
    mv_w, _ = _min_variance_qp(mat, lo, hi, desk_of, desk_cap)
    starts.append(mv_w)
    try:
        inv_a = _solve_linear(mat, excess)
        s = sum(inv_a)
        if s > 0:
            starts.append([v / s for v in inv_a])
    except ValueError:
        pass
    best_w, best_s = None, None
    for start in starts:
        try:
            w = project_weights(start, lo, hi, desk_of, desk_cap)
        except ValueError:
            continue
        cur_s, grad = _sharpe_and_grad(w, mat, excess)
        scale = max((abs(mat[i][i]) for i in range(n)), default=0.0) or 1.0
        alpha = 1.0 / scale
        for _ in range(500):
            step = alpha
            for _ in range(50):
                cand = project_weights(
                    [w[i] + step * grad[i] for i in range(n)],
                    lo, hi, desk_of, desk_cap)
                cand_s, _ = _sharpe_and_grad(cand, mat, excess)
                diff = [cand[i] - w[i] for i in range(n)]
                if cand_s >= (cur_s + 1e-4 * sum(
                        grad[i] * diff[i] for i in range(n)) - 1e-15):
                    break
                step *= 0.5
            else:
                cand = project_weights(
                    [w[i] + step * grad[i] for i in range(n)],
                    lo, hi, desk_of, desk_cap)
                cand_s, _ = _sharpe_and_grad(cand, mat, excess)
            move = max(abs(cand[i] - w[i]) for i in range(n))
            w, cur_s = cand, cand_s
            _, grad = _sharpe_and_grad(w, mat, excess)
            if move < 1e-10:
                break
        if best_s is None or cur_s > best_s:
            best_w, best_s = list(w), cur_s
    if best_w is None:
        raise ValueError("khong toi uu duoc max_sharpe")
    return best_w, best_s


def _risk_parity_ccd(mat, lo, hi, desk_of, desk_cap, tol=1e-4,
                     max_sweeps=500):
    """Dong gop rui ro bang nhau: lap w_i <- w_i * sqrt(target/RC_i)
    (Spinu/Griveau-Billion) + chieu lai rang buoc moi vong. Tra
    (w, do_lech_RC_lon_nhat, hoi_tu). Neu tran dinh thi RC khong the
    bang nhau hoan toan — tra do lech de bao cao."""
    n = len(mat)
    w = project_weights([1.0 / n] * n, lo, hi, desk_of, desk_cap)
    target = 1.0 / n
    best_w, best_dev = list(w), None
    for _ in range(max_sweeps):
        sig_w = _matvec(mat, w)
        var = sum(w[i] * sig_w[i] for i in range(n))
        if var <= 0:
            break
        rc = [w[i] * sig_w[i] / var for i in range(n)]
        dev = max(abs(r - target) for r in rc)
        if best_dev is None or dev < best_dev:
            best_w, best_dev = list(w), dev
        if dev < tol:
            return w, dev, True
        new_w = [w[i] * math.sqrt(target / rc[i]) if rc[i] > 0 else w[i]
                 for i in range(n)]
        w = project_weights(new_w, lo, hi, desk_of, desk_cap)
    return best_w, best_dev, False


def optimize_weights(cov, mu=None, *, method, constraints,
                     risk_free_daily=0.0):
    """Toi uu 1 phuong phap. cov: dict long nhau {s: {t: float}}
    (theo ngay); mu: dict {s: loi nhuan ky vong/ngay} (chi can cho
    max_sharpe). constraints: dict da chuan hoa tu
    validate_optimization_config. Tra ({symbol: weight}, info) voi
    info = {variance_daily, sharpe_daily, fallback, rc_max_dev,
    converged} (fallback/chi tiet chi co o phuong phap tuong ung)."""
    symbols = list(cov.keys())
    if method not in METHODS:
        raise ValueError(f"method khong biet: {method!r}")
    if not symbols:
        raise ValueError("khong co symbol nao de toi uu")
    mat = _cov_to_matrix(cov, symbols)
    mat = _shrink_cov(mat, float(constraints.get("cov_shrinkage", 0.0)))
    n = len(symbols)
    lo = [float(constraints.get("min_weight_symbol", 0.0))] * n
    hi = [float(constraints.get("max_weight_symbol", 1.0))] * n
    desk_of = [_desk_for_symbol(s) for s in symbols]
    desk_cap = float(constraints.get("max_weight_desk", 1.0))
    info = {"variance_daily": None, "sharpe_daily": None,
            "fallback": None, "rc_max_dev": None, "converged": True}
    if method == "min_variance":
        w, var = _min_variance_qp(mat, lo, hi, desk_of, desk_cap)
        info["variance_daily"] = float(var)
    elif method == "max_sharpe":
        if mu is None:
            raise ValueError("max_sharpe can loi nhuan ky vong (mu)")
        excess = [float(mu.get(s, 0.0)) - float(risk_free_daily)
                  for s in symbols]
        if max(excess) <= 0:
            w, var = _min_variance_qp(mat, lo, hi, desk_of, desk_cap)
            info["variance_daily"] = float(var)
            info["fallback"] = (
                "loi nhuan ky vong <= lai suat phi rui ro — "
                "max_sharpe roi ve min_variance")
        else:
            w, sharpe = _max_sharpe_qp(mat, excess, lo, hi, desk_of,
                                       desk_cap)
            info["sharpe_daily"] = float(sharpe)
            info["variance_daily"] = float(_quad(mat, w))
    else:  # risk_parity
        w, dev, converged = _risk_parity_ccd(mat, lo, hi, desk_of,
                                             desk_cap)
        info["rc_max_dev"] = float(dev) if dev is not None else None
        info["converged"] = bool(converged)
        info["variance_daily"] = float(_quad(mat, w))
    weights = {s: float(w[i]) for i, s in enumerate(symbols)}
    if info["sharpe_daily"] is None and mu is not None:
        excess = [float(mu.get(s, 0.0)) - float(risk_free_daily)
                  for s in symbols]
        info["sharpe_daily"] = float(
            _sharpe_and_grad(w, mat, excess)[0])
    return weights, info


def risk_contributions(weights, cov):
    """Dong gop rui ro (Euler, ti le): RC_i = w_i (Σw)_i / (w'Σw).
    Tra {symbol: ti le 0..1} (tong = 1)."""
    symbols = list(weights.keys())
    w = [float(weights[s]) for s in symbols]
    mat = _cov_to_matrix(cov, symbols)
    sig_w = _matvec(mat, w)
    var = sum(w[i] * sig_w[i] for i in range(len(w)))
    if var <= 0:
        return {s: 0.0 for s in symbols}
    return {s: float(w[i] * sig_w[i] / var)
            for i, s in enumerate(symbols)}


def portfolio_stats(weights, cov, mu=None, risk_free_daily=0.0):
    """Thong ke danh muc theo ngay + nam: phuong sai, do lech chuan,
    loi nhuan ky vong, Sharpe. Tra dict so thuc."""
    symbols = list(weights.keys())
    w = [float(weights[s]) for s in symbols]
    mat = _cov_to_matrix(cov, symbols)
    var_d = _quad(mat, w)
    vol_d = math.sqrt(max(var_d, 0.0))
    ret_d = None
    if mu is not None:
        ret_d = sum(w[i] * float(mu.get(s, 0.0))
                    for i, s in enumerate(symbols))
    rf_d = float(risk_free_daily)
    sharpe_d = ((ret_d - rf_d) / vol_d) if (ret_d is not None
                                            and vol_d > 0) else None
    return {
        "variance_daily": float(var_d),
        "vol_daily": float(vol_d),
        "vol_annual": float(vol_d * math.sqrt(TRADING_DAYS_PER_YEAR)),
        "ret_daily": (float(ret_d) if ret_d is not None else None),
        "ret_annual": (float(ret_d * TRADING_DAYS_PER_YEAR)
                       if ret_d is not None else None),
        "sharpe_daily": (float(sharpe_d) if sharpe_d is not None
                         else None),
        "sharpe_annual": (float(sharpe_d * math.sqrt(
            TRADING_DAYS_PER_YEAR)) if sharpe_d is not None else None),
    }


def turnover(current, target):
    """Doanh so tai can bang: 1/2 * tong |w_moi - w_hien tai|.
    0 = khong doi, 1 = thay toan bo."""
    symbols = set(current) | set(target)
    return 0.5 * sum(abs(float(target.get(s, 0.0))
                         - float(current.get(s, 0.0))) for s in symbols)


def apply_turnover_limit(current, target, max_turnover):
    """Gioi han turnover: thu nho buoc di tu current ve target theo
    ti le, roi chieu lai rang buoc (tong = 1, box, tran desk).
    Tra (weights, turnover_thuc, da_thu_nho)."""
    symbols = sorted(set(current) | set(target))
    cur = {s: float(current.get(s, 0.0)) for s in symbols}
    tgt = {s: float(target.get(s, 0.0)) for s in symbols}
    t = turnover(cur, tgt)
    if t <= float(max_turnover) + 1e-12:
        return dict(tgt), float(t), False
    lam = float(max_turnover) / t if t > 0 else 0.0
    blended = {s: cur[s] + lam * (tgt[s] - cur[s]) for s in symbols}
    lo = [0.0] * len(symbols)
    hi = [1.0] * len(symbols)
    desk_of = [_desk_for_symbol(s) for s in symbols]
    proj = project_weights([blended[s] for s in symbols], lo, hi,
                           desk_of, 1.0)
    out = {s: float(proj[i]) for i, s in enumerate(symbols)}
    return out, float(turnover(cur, out)), True


# ---------------------------------------------------------------------------
# Du lieu demo (gia lap co hat giong — chi de chay thu)
# ---------------------------------------------------------------------------

def demo_returns(symbols, n_bars=1440, seed=42):
    """Log return M15 gia lap: bien dong + tuong quan co dinh theo
    bang _DEMO_*, tuong quan qua Cholesky. Tra {symbol: [returns]}.
    CHI DUNG CHO --demo; bao cao ghi ro DEMO."""
    symbols = list(symbols or [])
    if not symbols:
        raise ValueError("demo can it nhat 1 symbol")
    n = len(symbols)
    corr = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for (a, b), v in _DEMO_CORR.items():
        if a in symbols and b in symbols:
            i, j = symbols.index(a), symbols.index(b)
            corr[i][j] = corr[j][i] = float(v)
    L = cholesky(corr)
    rng = random.Random(seed)
    out = {s: [] for s in symbols}
    for _ in range(int(n_bars)):
        z = [rng.gauss(0.0, 1.0) for _ in range(n)]
        correlated = [sum(L[i][k] * z[k] for k in range(i + 1))
                      for i in range(n)]
        for i, s in enumerate(symbols):
            vol_d = _DEMO_DAILY_VOL.get(s, 0.02)
            mean_d = _DEMO_DAILY_MEAN.get(s, 0.0)
            out[s].append(mean_d / M15_BARS_PER_DAY
                          + correlated[i] * vol_d
                          / math.sqrt(M15_BARS_PER_DAY))
    return out


# ---------------------------------------------------------------------------
# Bao cao tong hop
# ---------------------------------------------------------------------------

def _symbols_from_config(cfg):
    """Symbol trong danh muc theo config (chi symbol QUEN — desk
    map trong portfolio_risk chi biet 8 symbol). Symbol la (vd
    CDNS/SNPS trong config cu, da roi khoi Exness-MT5Trial6) thi
    BO QUA kem danh sach skipped de bao cao canh bao, khong crash
    ca lenh. Tra (symbols, skipped)."""
    data_cfg = (cfg or {}).get("data") or {}
    syms_cfg = data_cfg.get("symbols") or {}
    out, skipped = [], []
    for desk_syms in syms_cfg.values():
        for s in (desk_syms or []):
            if s in KNOWN_SYMBOLS:
                if s not in out:
                    out.append(s)
            elif s not in skipped:
                skipped.append(s)
    return (out or list(KNOWN_SYMBOLS)), skipped


def _current_weights(cfg, positions, store, prices):
    """Trong so hien tai (ti le notional GROSS) tu vi the mo + gia.
    Tra ({symbol: weight}, equity, warnings). Khong co vi the thi
    trong so rong (toan bo tien mat)."""
    warnings = []
    raw_positions, equity, _ = _load_positions_and_equity(cfg, positions)
    gross = {}
    for pos in raw_positions or []:
        symbol = pos.get("symbol")
        if symbol not in KNOWN_SYMBOLS:
            continue
        if prices is not None and symbol in prices:
            price = float(prices[symbol])
        else:
            price = _latest_close(store, symbol)
        if price is None or price <= 0:
            warnings.append(
                f"bo qua vi the {symbol}: khong co gia hien tai")
            continue
        contract = float(pos.get("contract_size")
                         or _contract_size_for_symbol(symbol, cfg))
        volume = float(pos.get("volume") or 0.0)
        gross[symbol] = gross.get(symbol, 0.0) + abs(
            volume * contract * price)
    total = sum(gross.values())
    if total <= 0:
        return {}, float(equity), warnings
    return ({s: v / total for s, v in gross.items()},
            float(equity), warnings)


def build_optimization_report(cfg, *, methods=None, days=None,
                              demo=False, store=None, positions=None,
                              prices=None, seed=42):
    """Xay bao cao toi uu hoa (dict JSON-serializable).

    Lich su: store that (mo data/history.db neu ton tai) hoac store
    truyen vao; demo=True thi dung du lieu gia lap (khong can store).
    Thieu lich su (< min_history_bars ky chung) thi ValueError LOUD
    (keu goi backfill / --demo), khong lang le tra trong so deu.
    Len moi phuong phap: trong so toi uu (da gioi han turnover),
    thong ke, VaR 95% ngay, lenh DE XUAT (chua dat).
    """
    cfg = cfg or {}
    opt = validate_optimization_config(cfg)
    methods = list(methods or opt["methods"])
    for m in methods:
        if m not in METHODS:
            raise ValueError(f"method khong biet: {m!r}")
    equity = float((cfg or {}).get("fund", {}).get(
        "total_capital_usd") or 0.0)
    if equity <= 0:
        raise ValueError("fund.total_capital_usd phai > 0")
    symbols, skipped = _symbols_from_config(cfg)
    warnings = []
    notes = []
    if skipped:
        warnings.append(
            "bo qua symbol khong biet desk trong config: "
            + ", ".join(skipped) + " (khong co tren Exness-MT5Trial6 — "
            "cap nhat data.symbols trong config.example.yaml)")
    if demo:
        notes.append("DEMO: loi nhuan gia lap co hat giong (seed "
                     f"{seed}), khong phai du lieu that — chi de chay thu")
        returns_dict = demo_returns(symbols, seed=seed)
        n_obs = len(next(iter(returns_dict.values())))
        timestamps = None
    else:
        store_opened_here = False
        if store is None and DEFAULT_DB_PATH.exists():
            try:
                store = HistoryStore()
                store_opened_here = True
            except Exception:
                store = None
                warnings.append(
                    "khong mo duoc history.db — bo qua lich su gia")
        try:
            limit = int(days) * M15_BARS_PER_DAY if days else None
            _ts, returns_dict = log_returns_from_store(
                store, symbols, limit=limit)
            timestamps = _ts
        finally:
            if store_opened_here and store is not None:
                try:
                    store.close()
                except Exception:
                    pass
                store = None
        n_obs = len(timestamps or [])
        if n_obs < opt["min_history_bars"]:
            raise ValueError(
                f"khong du lich su gia chung de toi uu: chi co {n_obs} "
                f"ky, can toi thieu {opt['min_history_bars']} — chay "
                "backfill truoc (python -m diamondx10 backfill "
                "--all-timeframes) hoac dung --demo de chay thu")
    symbols = [s for s in symbols if returns_dict.get(s)]
    if len(symbols) < 2:
        raise ValueError(
            "can it nhat 2 symbol co lich su gia de toi uu, nhan "
            f"{len(symbols)}")
    # Hiep phuong sai + loi nhuan ky vong theo NGAY (M15 x96).
    cov_m15 = covariance_matrix(returns_dict)
    cov = {s: {t: cov_m15[s][t] * M15_BARS_PER_DAY for t in symbols}
           for s in symbols}
    mu_m15 = {s: statistics.fmean(returns_dict[s]) for s in symbols}
    mu_raw = [mu_m15[s] * M15_BARS_PER_DAY for s in symbols]
    mu_shrunk = _shrink_mu(mu_raw, opt["return_shrinkage"])
    mu = {s: mu_shrunk[i] for i, s in enumerate(symbols)}
    rf_daily = (opt["risk_free_rate_annual"]
                / TRADING_DAYS_PER_YEAR)
    # Vi the hien tai (de tinh turnover + lenh de xuat).
    cur_weights, _eq, cur_warnings = _current_weights(
        cfg, positions, store, prices)
    warnings.extend(cur_warnings)
    cur_weights = {s: cur_weights.get(s, 0.0) for s in symbols}
    cash_weight = max(0.0, 1.0 - sum(cur_weights.values()))
    # Gia hien tai (de doi delta USD ra lot de xuat).
    prices_now = {}
    for s in symbols:
        if prices is not None and s in prices:
            prices_now[s] = float(prices[s])
        else:
            p = _latest_close(store, s)
            if p is not None and p > 0:
                prices_now[s] = float(p)
    out_methods = {}
    for method in methods:
        try:
            weights, info = optimize_weights(
                cov, mu, method=method, constraints=opt,
                risk_free_daily=rf_daily)
        except ValueError as exc:
            warnings.append(f"{method}: {exc}")
            continue
        final_w, t_over, scaled = apply_turnover_limit(
            cur_weights, weights, opt["max_turnover"])
        stats = portfolio_stats(final_w, cov, mu, rf_daily)
        w_usd = {s: final_w[s] * equity for s in symbols}
        var_d, _cvar = parametric_var(w_usd, cov, 0.95)
        rc = risk_contributions(final_w, cov)
        binding = []
        for s in symbols:
            if abs(final_w[s] - opt["max_weight_symbol"]) < 1e-9:
                binding.append(f"{s} cham tran symbol "
                               f"{opt['max_weight_symbol']:g}")
        for desk in sorted({_desk_for_symbol(s) for s in symbols}):
            desk_sum = sum(final_w[s] for s in symbols
                           if _desk_for_symbol(s) == desk)
            if abs(desk_sum - opt["max_weight_desk"]) < 1e-9:
                binding.append(f"desk {desk} cham tran "
                               f"{opt['max_weight_desk']:g}")
        trades = []
        for s in symbols:
            delta_w = final_w[s] - cur_weights.get(s, 0.0)
            delta_usd = delta_w * equity
            if abs(delta_usd) < 1.0:
                continue
            price = prices_now.get(s)
            contract = _contract_size_for_symbol(s, cfg)
            volume = (delta_usd / (price * contract)
                      if price and price * contract > 0 else None)
            trades.append({
                "symbol": s,
                "desk": _desk_for_symbol(s, cfg),
                "action": "BUY" if delta_usd > 0 else "SELL",
                "current_weight": float(cur_weights.get(s, 0.0)),
                "target_weight": float(final_w[s]),
                "delta_usd": float(delta_usd),
                "price": price,
                "volume_lots": (float(volume) if volume is not None
                                else None),
                "note": "PROPOSED — not placed",
            })
        method_warnings = []
        if info.get("fallback"):
            method_warnings.append(info["fallback"])
        if method == "risk_parity" and not info.get("converged"):
            method_warnings.append(
                "risk_parity chua hoi tu hoan toan (tran dinh) — "
                "dong gop rui ro chi gan bang, do lech lon nhat "
                f"{(info.get('rc_max_dev') or 0.0) * 100:.1f}%")
        out_methods[method] = {
            "weights": {s: float(final_w[s]) for s in symbols},
            "vol_daily": stats["vol_daily"],
            "vol_annual": stats["vol_annual"],
            "ret_annual": stats["ret_annual"],
            "sharpe_annual": stats["sharpe_annual"],
            "var_95_daily_usd": float(var_d),
            "risk_contributions": rc,
            "turnover": float(t_over),
            "turnover_scaled": bool(scaled),
            "binding_constraints": binding,
            "trades": trades,
            "warnings": method_warnings,
        }
    if not out_methods:
        raise ValueError("khong toi uu duoc phuong phap nao — xem warnings")
    notes.append(
        f"covariance shrink {opt['cov_shrinkage']:g} ve duong cheo; "
        f"return shrink {opt['return_shrinkage']:g} ve trung binh chung; "
        f"VaR 95% ngay (tham so); annualize x252 ngay")
    return {
        "demo": bool(demo),
        "equity_usd": float(equity),
        "symbols": symbols,
        "n_obs": int(n_obs),
        "current_weights": {s: float(cur_weights[s]) for s in symbols},
        "cash_weight": float(cash_weight),
        "constraints": opt,
        "methods": out_methods,
        "warnings": warnings,
        "notes": notes,
    }


def format_optimization_report(rep):
    """In bao cao toi uu hoa thanh text tieng Anh (theo quy tac 68:
    output terminal luon tieng Anh)."""
    lines = ["DiamondX10 — PORTFOLIO OPTIMIZATION REPORT"]
    if rep.get("demo"):
        lines.append("(DEMO — synthetic returns with fixed seed, "
                     "not real data)")
    lines.append(f"Equity: {rep['equity_usd']:.2f} USD | "
                 f"History: {rep['n_obs']} M15 periods in common")
    lines.append("Current allocation (gross notional shares):")
    for s in rep["symbols"]:
        lines.append(f"  - {s}: "
                     f"{rep['current_weights'].get(s, 0.0) * 100:.1f}%")
    if rep.get("cash_weight", 0.0) > 0.001:
        lines.append(f"  - CASH: {rep['cash_weight'] * 100:.1f}%")
    c = rep["constraints"]
    lines.append(
        "Constraints: max symbol "
        f"{c['max_weight_symbol'] * 100:.0f}%, max desk "
        f"{c['max_weight_desk'] * 100:.0f}%, min symbol "
        f"{c['min_weight_symbol'] * 100:.0f}%, max turnover "
        f"{c['max_turnover'] * 100:.0f}%, risk-free "
        f"{c['risk_free_rate_annual'] * 100:.1f}%/yr")
    for method, m in rep["methods"].items():
        lines.append("")
        lines.append(f"== {method} ==")
        lines.append("Target weights:")
        for s in rep["symbols"]:
            lines.append(f"  - {s}: {m['weights'].get(s, 0.0) * 100:.1f}% "
                         f"(risk contrib "
                         f"{m['risk_contributions'].get(s, 0.0) * 100:.1f}%)")
        vol = m["vol_annual"]
        ret = m["ret_annual"]
        sharpe = m["sharpe_annual"]
        lines.append(
            f"Vol (annual): {vol * 100:.2f}% | Expected return (annual): "
            f"{ret * 100:.2f}% | Sharpe (annual): "
            f"{sharpe:.2f}" if sharpe is not None else
            f"Vol (annual): {vol * 100:.2f}% | Expected return (annual): "
            f"{ret * 100:.2f}% | Sharpe (annual): n/a")
        lines.append(f"VaR 95% (1 day, parametric): "
                     f"{m['var_95_daily_usd']:.2f} USD")
        lines.append(
            f"Turnover vs current: {m['turnover'] * 100:.1f}%"
            + (" (scaled down to the turnover limit)"
               if m["turnover_scaled"] else ""))
        if m.get("binding_constraints"):
            lines.append("Binding constraints: "
                         + "; ".join(m["binding_constraints"]))
        if m.get("warnings"):
            for w in m["warnings"]:
                lines.append(f"Warning: {w}")
        if m["trades"]:
            lines.append("PROPOSED ORDERS (not placed):")
            for t in m["trades"]:
                lots = (f", ~{t['volume_lots']:.2f} lots"
                        if t.get("volume_lots") is not None else "")
                lines.append(
                    f"  - {t['action']} {t['symbol']} "
                    f"{t['delta_usd']:+.2f} USD "
                    f"({t['current_weight'] * 100:.1f}% -> "
                    f"{t['target_weight'] * 100:.1f}%){lots}")
        else:
            lines.append("PROPOSED ORDERS: none (already at target)")
    if rep.get("warnings"):
        lines.append("")
        lines.append("Warnings:")
        for w in rep["warnings"]:
            lines.append(f"  - {w}")
    if rep.get("notes"):
        lines.append("Notes:")
        for n in rep["notes"]:
            lines.append(f"  - {n}")
    lines.append("NOTE: proposed orders only — nothing was placed. "
                 "Review with Yuling, then place manually or via the "
                 "Telegram button flow.")
    return "\n".join(lines)
