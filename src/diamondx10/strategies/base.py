"""Lop co so cho moi chien luoc (Phase 2 — quy tac da chot o
docs/phase0-desk-rules.md, dung chung cho ca 4 desk).

Tin hieu: giao cat SMA5/SMA20 + loc RSI(14), stop/take-profit theo ATR(14):
- BUY neu SMA5 > SMA20 va 50 < RSI(14) < 70.
- SELL neu SMA5 < SMA20 va 30 < RSI(14) < 50.
- RSI(14) > 80 hoac < 20 (cuc doan) -> khong mo lenh moi (HOLD).
- Chua du du lieu cho SMA20/RSI/ATR -> HOLD.

signal(bars) tra ve 3-tuple (action, reason, levels); levels la None khi
HOLD, con BUY/SELL thi la {"entry", "sl", "tp", "atr"} voi entry la
gia dong cua cua nen cuoi cung — them "size_scale" (<= 1.0) khi co
soft rule scale tac dong (xem strategies/soft_rules.py).

Gate cung theo tham so (ap truoc khi tra BUY/SELL, cho ca 4 desk):
- adx_min > 0: ADX(14) < adx_min -> HOLD (khong du xu huong).
- min_atr_pct > 0: ATR(14)/gia < min_atr_pct -> HOLD (bien dong qua thap).
Mac dinh adx_min = 0 (tat) va khong co min_atr_pct (tat) nen hanh vi
cu giu nguyen; gia tri rieng theo symbol nam o strategy.per_symbol.
"""
from ..models.quant import adx, atr, rsi, sma
from .soft_rules import apply_soft_rules, evaluate_condition  # noqa: F401
from .soft_rules import hour_utc_from_bar_time, validate_soft_rules

# Gia tri mac dinh cung (fallback) khi khong co config nao truyen vao.
# Thu tu uu tien khi khoi tao (desk thang shared, shared thang cung):
#   SHARED_DEFAULTS < params (tham so chung) < DESK_OVERRIDES cua lop con
#   < desk_params (ghi de rieng desk trong config).
# adx_min = 0 nghia la gate ADX TAT (hanh vi cu). min_atr_pct KHONG co
# trong SHARED_DEFAULTS mot cach co y: DonchianBreakout setdefault
# 0.003 cua no chi chay khi khoa nay vang mat; neu de 0.0 vao day thi
# setdefault do chet va Donchian mat loc bien dong thap.
SHARED_DEFAULTS = {
    "sma_fast": 5,
    "sma_slow": 20,
    "rsi_period": 14,
    "rsi_buy_low": 50,
    "rsi_buy_high": 70,
    "rsi_sell_low": 30,
    "rsi_sell_high": 50,
    "rsi_extreme_high": 80,
    "rsi_extreme_low": 20,
    "atr_period": 14,
    "atr_sl_mult": 1.5,
    "tp_mult": 2.0,
    "trail_mult": 1.5,
    "trailing_enabled": 1,
    # 0 = tat (giu nguyen hanh vi cu: khong gioi han thoi gian giu lenh).
    "max_hold_bars": 0,
    "adx_min": 0,
    # Che do tin hieu (muc 110, v127 — tang tham do PROBE-MR):
    # "trend" = quy tac chung SMA/RSI nhu cu; "mean_reversion" =
    # hoi quy ve duong trung binh (RSI cuc tri + lech SMA theo ATR
    # + loc ADX thap), TP ve SMA (tp_mode "mean"). Mac dinh trend
    # de moi symbol cu giu nguyen hanh vi.
    "signal_mode": "trend",
    "tp_mode": "mult",
    "mr_rsi_thr": 30,
    "mr_dev_k": 0.8,
    "mr_adx_max": 0,
    "mr_sma_period": 20,
}


class Strategy:
    name = "base"
    desk = ""
    # Ghi de theo desk o lop con, vd crypto: atr_sl_mult 2.0, trail_mult 2.0.
    DESK_OVERRIDES = {}

    def __init__(self, params=None, desk_params=None, soft_rules=None):
        merged = dict(SHARED_DEFAULTS)
        merged.update(params or {})
        merged.update(self.DESK_OVERRIDES or {})
        merged.update(desk_params or {})
        self.params = merged
        # Quy tac mem da loc theo scope (build_strategy_for_symbol /
        # build_strategies truyen vao); khoi tao truc tiep thi validate
        # o day de rule go sai khong bao gio lang le khong lam gi.
        self.soft_rules = validate_soft_rules(soft_rules)
        # Context chi bao (RSI/SMA/ADX/ATR%) cua lan signal() gan nhat —
        # generate_signals/outcomes doc tu day, khong tinh lai. None
        # khi signal() chua chay hoac dung som truoc khi co context.
        self.last_context = None

    def _p(self, key):
        return self.params[key]

    def _soft_context(self, bars, atr_val=None, entry=None,
                      d1_regimes=None, d1_adx=None, d1_persist=None):
        """Context chi bao cho soft rule + gate ADX/ATR%: dict {rsi,
        sma_fast, sma_slow, adx, atr_pct, patterns, hour_utc, bar_time,
        d1_regimes, d1_adx, d1_persist}.

        patterns chi tinh khi co rule can condition pattern (lazy,
        tranh ton chi phi detect_patterns moi bar trong backtest).
        adx tinh theo chu ky 14 (chuan Wilder); gia tri None = chua
        du du lieu -> condition ve chi bao do = False.
        hour_utc: gio UTC cua bar cuoi (tu bar `time` epoch); None
        khi `time` khong phai epoch (du lieu mo phong dung chi so).
        bar_time: gia tri `time` tho cua bar cuoi — condition
        hour_window co khoa `tz` (v5, muc 94) tinh gio theo mui gio
        neo tu gia tri nay; cac condition khac khong dung.
        d1_regimes: dict {sma_period: 'up'|'down'|'flat'} do caller
        truyen vao (live lay bar D1 tu MT5, backtest gop H1 -> D1);
        None = khong co regime D1 -> condition d1_countertrend =
        False (khong chan — fail-open).
        d1_adx: ADX14 D1 cua ngay dong gan nhat (float hoac None) do
        caller truyen vao — condition d1_adx_min dung; None = khong
        tinh duoc -> condition = False (fail-open).
        d1_persist: so ngay lien tiep trang thai D1 giu nguyen
        (int >= 0 hoac None) do caller truyen vao — condition
        d1_persist_min dung; None = khong co du lieu -> False.
        """
        closes = [b["close"] for b in bars]
        highs = [b["high"] for b in bars]
        lows = [b["low"] for b in bars]
        if atr_val is None:
            atr_val = atr(highs, lows, closes, self._p("atr_period"))
        if entry is None:
            entry = closes[-1] if closes else None
        ctx = {
            "rsi": rsi(closes, self._p("rsi_period")),
            "sma_fast": sma(closes, self._p("sma_fast")),
            "sma_slow": sma(closes, self._p("sma_slow")),
            "adx": adx(highs, lows, closes, 14),
            "atr_pct": (atr_val / entry
                        if atr_val is not None and entry else None),
            "patterns": None,
            "hour_utc": hour_utc_from_bar_time(
                bars[-1].get("time") if bars else None),
            "bar_time": bars[-1].get("time") if bars else None,
            "d1_regimes": d1_regimes,
            "d1_adx": d1_adx,
            "d1_persist": d1_persist,
        }
        if any(r["condition"]["type"] == "pattern"
               for r in self.soft_rules):
            from ..patterns import detect_patterns
            ctx["patterns"] = detect_patterns(bars)
        # Luu lai cho generate_signals/outcomes: dung chinh cac gia tri
        # cua lan tinh nay (kem ATR tuyet doi), khong dung gia tri cu.
        self.last_context = dict(ctx)
        self.last_context["atr"] = atr_val
        return ctx

    def _param_gate_hold(self, ctx):
        """Gate cung theo tham so adx_min / min_atr_pct.

        Tra ly do HOLD (str) neu bi chan, None neu vuot qua. ADX
        khong tinh duoc (None, chua du du lieu) thi cho qua — gate
        khong duoc doan mo tren du lieu thieu.
        """
        adx_min = self.params.get("adx_min", 0) or 0
        if adx_min > 0 and ctx.get("adx") is not None \
                and ctx["adx"] < adx_min:
            return (f"ADX(14) ({ctx['adx']:.1f}) < adx_min {adx_min} — "
                    "not enough trend, no new orders")
        min_atr_pct = self.params.get("min_atr_pct", 0) or 0
        if min_atr_pct > 0 and ctx.get("atr_pct") is not None \
                and ctx["atr_pct"] < min_atr_pct:
            return (f"ATR/gia ({ctx['atr_pct']:.4f}) < min_atr_pct "
                    f"{min_atr_pct} — volatility too low, no new orders")
        return None

    def _apply_soft_rules(self, action, reason, levels, ctx,
                          apply=True):
        """Diem danh gia soft rule DUY NHAT trong duong signal.

        Tra (action, reason, levels): block/require bien BUY/SELL
        thanh HOLD (ly do neu ten rule); scale thi gan
        levels["size_scale"] (<= 1.0) va ghi ten rule vao reason.
        HOLD truyen vao thi tra nguyen.
        apply=False: bo qua soft rule, tra nguyen tin hieu tho —
        dung cho reversal_exit(): soft rule chi anh huong lenh MOI,
        khong bao gio chan dong lenh dang mo.
        """
        if action not in ("BUY", "SELL"):
            return action, reason, levels
        if not apply:
            return action, reason, levels
        new_action, size_scale, applied, block_reason = apply_soft_rules(
            self.soft_rules, action, ctx)
        if block_reason is not None:
            return "HOLD", f"{reason} [{block_reason}]", None
        if size_scale < 1.0:
            levels = dict(levels or {})
            levels["size_scale"] = round(size_scale, 4)
            reason = (f"{reason} [soft rule {', '.join(applied)}: "
                      f"scale x{size_scale:.2f}]")
        return new_action, reason, levels

    def signal(self, bars, apply_soft_rules=True, d1_regimes=None,
               d1_adx=None, d1_persist=None):
        """Tra (action, reason, levels) cho bar cuoi.

        apply_soft_rules=False: tra tin hieu THO, khong ap soft rule
        (chi reversal_exit() dung — soft rule chi anh huong lenh MOI).
        Mac dinh True: duong tin hieu binh thuong (live / backtest /
        generate_signals).
        d1_regimes: dict {sma_period: 'up'|'down'|'flat'} do caller
        truyen vao (live / backtest tinh tu bar D1); None = khong co
        regime D1 -> rule d1_countertrend khong chan (fail-open).
        d1_adx: ADX14 D1 cua ngay dong gan nhat (float hoac None) —
        rule d1_adx_min dung; None = khong tinh duoc -> khong chan.
        d1_persist: so ngay lien tiep trang thai D1 giu nguyen
        (int >= 0 hoac None) — rule d1_persist_min dung; None =
        khong co du lieu -> khong chan."""
        # Reset truoc: HOLD dung som (chua du du lieu / RSI cuc doan)
        # khong duoc mang context cua lan tinh truoc.
        self.last_context = None
        self._mr_mean = None
        if str(self.params.get("signal_mode") or "trend") == "mean_reversion":
            return self._signal_mr(bars, apply_soft_rules=apply_soft_rules,
                                   d1_regimes=d1_regimes, d1_adx=d1_adx,
                                   d1_persist=d1_persist)
        closes = [b["close"] for b in bars]
        highs = [b["high"] for b in bars]
        lows = [b["low"] for b in bars]
        sma_fast_p = self._p("sma_fast")
        sma_slow_p = self._p("sma_slow")
        rsi_p = self._p("rsi_period")
        atr_p = self._p("atr_period")
        need = max(sma_slow_p, rsi_p + 1, atr_p + 1)
        if len(closes) < need:
            return ("HOLD",
                    f"not enough data: need {need} bars, have {len(closes)}",
                    None)
        fast = sma(closes, sma_fast_p)
        slow = sma(closes, sma_slow_p)
        rsi_val = rsi(closes, rsi_p)
        atr_val = atr(highs, lows, closes, atr_p)
        if fast is None or slow is None or rsi_val is None or atr_val is None:
            return ("HOLD",
                    "not enough data: could not compute SMA/RSI/ATR",
                    None)
        if rsi_val > self._p("rsi_extreme_high") or rsi_val < self._p("rsi_extreme_low"):
            return ("HOLD",
                    f"RSI extreme ({rsi_val:.1f}) — no new orders",
                    None)
        entry = closes[-1]
        ctx = self._soft_context(bars, atr_val, entry, d1_regimes,
                                 d1_adx, d1_persist)
        gate_reason = self._param_gate_hold(ctx)
        if gate_reason is not None:
            return "HOLD", gate_reason, None
        if fast > slow:
            if rsi_val <= self._p("rsi_buy_low"):
                return ("HOLD",
                        f"SMA{sma_fast_p} ({fast:.2f}) > SMA{sma_slow_p} ({slow:.2f}) "
                        f"but RSI ({rsi_val:.1f}) <= {self._p('rsi_buy_low')} "
                        f"— bullish momentum lost, no BUY",
                        None)
            if rsi_val >= self._p("rsi_buy_high"):
                return ("HOLD",
                        f"SMA{sma_fast_p} ({fast:.2f}) > SMA{sma_slow_p} ({slow:.2f}) "
                        f"but RSI ({rsi_val:.1f}) >= {self._p('rsi_buy_high')} "
                        f"— overbought, no BUY",
                        None)
            reason = (f"SMA{sma_fast_p} ({fast:.2f}) > SMA{sma_slow_p} ({slow:.2f}), "
                      f"RSI ({rsi_val:.1f}) in {self._p('rsi_buy_low')}-"
                      f"{self._p('rsi_buy_high')}")
            return self._apply_soft_rules(
                "BUY", reason,
                self.levels_for_entry("BUY", entry, atr_val), ctx,
                apply=apply_soft_rules)
        if fast < slow:
            if rsi_val >= self._p("rsi_sell_high"):
                return ("HOLD",
                        f"SMA{sma_fast_p} ({fast:.2f}) < SMA{sma_slow_p} ({slow:.2f}) "
                        f"but RSI ({rsi_val:.1f}) >= {self._p('rsi_sell_high')} "
                        f"— bearish momentum lost, no SELL",
                        None)
            if rsi_val <= self._p("rsi_sell_low"):
                return ("HOLD",
                        f"SMA{sma_fast_p} ({fast:.2f}) < SMA{sma_slow_p} ({slow:.2f}) "
                        f"but RSI ({rsi_val:.1f}) <= {self._p('rsi_sell_low')} "
                        f"— oversold, no SELL",
                        None)
            reason = (f"SMA{sma_fast_p} ({fast:.2f}) < SMA{sma_slow_p} ({slow:.2f}), "
                      f"RSI ({rsi_val:.1f}) in {self._p('rsi_sell_low')}-"
                      f"{self._p('rsi_sell_high')}")
            return self._apply_soft_rules(
                "SELL", reason,
                self.levels_for_entry("SELL", entry, atr_val), ctx,
                apply=apply_soft_rules)
        return "HOLD", f"SMA{sma_fast_p} == SMA{sma_slow_p}", None

    def _signal_mr(self, bars, apply_soft_rules=True, d1_regimes=None,
                   d1_adx=None, d1_persist=None):
        """Tin hieu hoi quy ve duong trung binh (muc 110, PROBE-MR).

        BUY khi RSI <= mr_rsi_thr VA gia lech duoi SMA(mr_sma_period)
        it nhat mr_dev_k x ATR; SELL doi xung (RSI >= 100-thr, lech
        tren). Loc thi truong di ngang: ADX <= mr_adx_max (0 = tat).
        TP ve duong trung binh (tp_mode "mean"): levels_for_entry
        dung SMA cua lan tinh nay (self._mr_mean). Khong ap gate
        RSI cuc doan cua che do trend — RSI cuc tri CHINH LA dieu
        kien vao cua hoi quy. Soft rule van ap dung nhu thuong.
        """
        closes = [b["close"] for b in bars]
        highs = [b["high"] for b in bars]
        lows = [b["low"] for b in bars]
        sma_p = int(self._p("mr_sma_period"))
        rsi_p = self._p("rsi_period")
        atr_p = self._p("atr_period")
        need = max(sma_p, rsi_p + 1, atr_p + 1)
        if len(closes) < need:
            return ("HOLD",
                    f"not enough data: need {need} bars, have {len(closes)}",
                    None)
        mean = sma(closes, sma_p)
        rsi_val = rsi(closes, rsi_p)
        atr_val = atr(highs, lows, closes, atr_p)
        if mean is None or rsi_val is None or atr_val is None or atr_val <= 0:
            return ("HOLD",
                    "not enough data: could not compute SMA/RSI/ATR",
                    None)
        entry = closes[-1]
        self._mr_mean = float(mean)
        ctx = self._soft_context(bars, atr_val, entry, d1_regimes,
                                 d1_adx, d1_persist)
        adx_max = self.params.get("mr_adx_max", 0) or 0
        if adx_max > 0 and ctx.get("adx") is not None \
                and ctx["adx"] > adx_max:
            return ("HOLD",
                    f"ADX(14) ({ctx['adx']:.1f}) > mr_adx_max {adx_max} — "
                    "trending market, mean reversion stands aside",
                    None)
        thr = float(self._p("mr_rsi_thr"))
        dev_k = float(self._p("mr_dev_k"))
        dev = (entry - mean) / atr_val
        if rsi_val <= thr and dev <= -dev_k:
            reason = (f"MR BUY: RSI ({rsi_val:.1f}) <= {thr:g}, deviation "
                      f"{dev:+.2f} ATR below SMA{sma_p} ({mean:.5f})")
            return self._apply_soft_rules(
                "BUY", reason,
                self.levels_for_entry("BUY", entry, atr_val), ctx,
                apply=apply_soft_rules)
        if rsi_val >= 100.0 - thr and dev >= dev_k:
            reason = (f"MR SELL: RSI ({rsi_val:.1f}) >= {100.0 - thr:g}, "
                      f"deviation {dev:+.2f} ATR above SMA{sma_p} "
                      f"({mean:.5f})")
            return self._apply_soft_rules(
                "SELL", reason,
                self.levels_for_entry("SELL", entry, atr_val), ctx,
                apply=apply_soft_rules)
        return ("HOLD",
                f"MR: RSI ({rsi_val:.1f}), deviation {dev:+.2f} ATR — "
                "no extreme to fade",
                None)

    def levels_for_entry(self, action, entry, atr_value):
        """Tinh SL/TP theo ATR tu mot gia vao bat ky (vd gia live luc dat
        lenh). BUY: SL duoi gia, TP tren gia; SELL: nguoc lai.
        SL cach entry atr_sl_mult x ATR; TP cach entry tp_mult x
        khoang cach SL (ti le 2:1). tp_mode "mean" (muc 110): TP =
        SMA cua lan signal() gan nhat (self._mr_mean); TP khong con
        o phia loi so voi gia vao live thi tra None (khong vao lenh
        voi muc tieu da troi qua). Tra None neu khong tinh duoc."""
        if action not in ("BUY", "SELL"):
            return None
        if atr_value is None or atr_value <= 0:
            return None
        sl_dist = self._p("atr_sl_mult") * atr_value
        if str(self.params.get("tp_mode") or "mult") == "mean":
            mean = getattr(self, "_mr_mean", None)
            if mean is None:
                return None
            if action == "BUY":
                if mean <= entry:
                    return None
                sl, tp = entry - sl_dist, float(mean)
            else:
                if mean >= entry:
                    return None
                sl, tp = entry + sl_dist, float(mean)
            return {"entry": float(entry), "sl": float(sl),
                    "tp": float(tp), "atr": float(atr_value)}
        if action == "BUY":
            sl = entry - sl_dist
            tp = entry + self._p("tp_mult") * sl_dist
        else:
            sl = entry + sl_dist
            tp = entry - self._p("tp_mult") * sl_dist
        return {"entry": float(entry), "sl": float(sl),
                "tp": float(tp), "atr": float(atr_value)}

    def trailing_stop(self, entry, sl, direction, price, atr_value,
                      sl_initial=None):
        """Dời SL theo gia (pure — khong giu trang thai).
        Khi gia chay co loi duoc 1 x khoang cach SL goc thi dời SL ve
        gia hoa von (entry); sau do trailing SL cach gia hien tai
        trail_mult x ATR. Khong bao gio dời SL nguoc lai chong lai
        vi the. Tra SL moi (bang SL cu neu chua du dieu kien doi).
        trailing_enabled = 0 (tham so so 0/1): TAT hoan toan — SL
        giu nguyen gia tri ban dau, lenh chi thoat o SL/TP co dinh
        (dung de test trailing-off trong backtest so sanh).

        sl_initial (Phase D): khoang cach kich hoat tinh tu SL GOC,
        khong phai SL hien tai — neu tinh tu SL hien tai thi sau khi
        SL ve hoa von (sl == entry) khoang cach bang 0 va trailing
        dung han, trai voi mo ta tren. Caller (backtest + live
        reconcile) truyen sl_initial de hai duong giong nhau; khong
        truyen thi giu hanh vi cu (khoang cach tu `sl`)."""
        if not self.params.get("trailing_enabled", 1):
            return sl
        if direction not in ("BUY", "SELL"):
            return sl
        if atr_value is None or atr_value <= 0:
            return sl
        sl_dist = abs(entry - (sl if sl_initial is None else sl_initial))
        if sl_dist <= 0:
            return sl
        if direction == "BUY":
            if price - entry < sl_dist:
                return sl
            candidate = max(entry, price - self._p("trail_mult") * atr_value)
            return max(sl, candidate)
        if entry - price < sl_dist:
            return sl
        candidate = min(entry, price + self._p("trail_mult") * atr_value)
        return min(sl, candidate)

    def reversal_exit(self, open_direction, bars):
        """True neu nen hien tai cho tin hieu day du nguoc huong vi the
        dang mo (SMA cat nguoc + RSI xac nhan) -> dong lenh o gia thi
        truong. Vi du: dang BUY ma signal() ra SELL thi dong BUY.
        HOLD hoac cung huong thi False.
        Danh gia tin hieu THO (khong qua soft rule): soft rule chi
        anh huong lenh MOI — cong phien hay bat ky rule mem nao cung
        khong duoc ngan dong lenh dang mo."""
        if open_direction not in ("BUY", "SELL"):
            return False
        action, _reason, _levels = self.signal(
            bars, apply_soft_rules=False)
        opposite = "SELL" if open_direction == "BUY" else "BUY"
        return action == opposite
