"""Quy tac cung (hard rules) + quy tac mem (soft rules) cho TA dx10.

QUY TAC CUNG — KHONG BAO GIO ghi de duoc tu muc `strategy:` trong YAML:
cac khoa trong HARD_RULE_KEYS (rui ro / von / drawdown / kill switch /
demo-only / gioi han lenh / no-trade window / PTCB / lenh cho Telegram)
song o ngoai muc strategy (risk:, synthesis:, telegram:, mt5:,
no_trade_events: ...) va chi doi duoc o do, co Phu duyet. Neu bat ky
khoa nao xuat hien o bat ky cho nao duoi `strategy:` thi
check_hard_rule_keys() raise ValueError neu ro khoa do — khong bao gio
lang le bo qua hay lang le ap dung.

QUY TAC MEM — danh sach `soft_rules:` duoi `strategy:` (xem
validate_soft_rules / resolve_soft_rules). Mot quy tac mem chi duoc:
  * block   — dieu kien dung thi BUY/SELL -> HOLD;
  * require — dieu kien SAI thi BUY/SELL -> HOLD;
  * scale   — dieu kien dung thi nhan size voi factor trong (0, 1]
              (CHI GIAM, khong bao gio tang size / risk).
Quy tac mem khong bao gio tang size vuot size cung da tinh, khong doi
risk %, khong bo qua bat ky gate cung nao. Quy tac bi go sai phai bao
loi LOUD o luc load config (ValueError), khong bao gio lang le khong
lam gi.

Dieu kien v1 (chi nhung thu tinh duoc tu chi bao trong duong signal):
  rsi_range  {low, high}        RSI(14) trong [low, high]
  sma_cross  {direction}        "bullish": SMAfast > SMA slow;
                                "bearish": SMAfast < SMA slow
  adx_min    {value}            ADX(14) >= value
  adx_max    {value}            ADX(14) <= value
  atr_pct_min {value}           ATR(14)/gia >= value
  atr_pct_max {value}           ATR(14)/gia <= value
  pattern    {name}             mau hinh `name` xuat hien trong bars
                                (xem diamondx10.patterns.detect_patterns)
Dieu kien v2 (them 2026-12-03, cho C1-TIME72-SL3):
  hour_window {hours}           gio UTC cua bar cuoi nam trong danh sach
                                `hours` (vd [7, 8, 9, 10, 11, 17, 18, 19,
                                20] = chi trade 7-11h + 17-20h UTC).
                                Thuong dung voi effect `require` (gio
                                ngoai danh sach -> khong mo lenh moi).
                                Gio lay tu bar `time` epoch UTC (MT5 /
                                history.db); du lieu mo phong co `time`
                                la chi so 0..N thi gio KHONG biet ->
                                condition = False (khong bao gio doan
                                mo), nen rule `require` hour_window se
                                chan mo lenh moi (fail closed). Phien /
                                earnings blackout van dung co che cung
                                san co: no_trade_events (xem
                                config.example.yaml).
Dieu kien v5 (them 2026-12-06, cho muc 94 — cong sang My neo ET):
  hour_window {hours, tz}       nhu v2 nhung gio cua bar cuoi tinh
                                theo mui gio IANA `tz` (vd
                                "America/New_York": hours [8, 9, 10,
                                11] = chi mo lenh moi 08:00-12:00 gio
                                New York, tu dong theo DST nho
                                zoneinfo). Khong co khoa `tz` thi
                                hanh vi v2 nguyen ven (gio UTC —
                                tuong thich nguoc). Gio theo tz tinh
                                tu ctx `bar_time` (epoch cua bar
                                cuoi); thieu / khong phai epoch ->
                                condition = False (fail closed nhu
                                v2). `tz` khong phai ten mui gio hop
                                le thi bao loi LOUD khi validate.
Dieu kien v3 (them 2026-12-04, cho A3 — muc 87):
  d1_countertrend {sma_period}  chan lenh NGUOC trend D1: SELL bi chan
                                khi regime D1 = up, BUY bi chan khi
                                regime D1 = down (regime = close ngay
                                D-1 so voi SMA(sma_period) cac close
                                ngay, xem multitimeframe.d1_regime_state
                                / D1RegimeIndex; thieu du lieu -> flat
                                -> khong chan). Condition nay CAN BIET
                                huong lenh (action) nen evaluate_condition
                                nhan them tham so action; regime D1
                                di vao ctx qua khoa `d1_regimes`
                                ({sma_period: 'up'|'down'|'flat'}) do
                                caller (live / backtest) truyen vao
                                Strategy.signal(d1_regimes=...) — ai
                                khong truyen thi condition = False
                                (fail-open).
Dieu kien v4 (them 2026-12-05, cho loc regime D1 — follow-up hunt
no-gate; chi dung voi effect `block`, xem evaluate_condition):
  d1_adx_min {value}            CHAN khi ADX14 D1 (ngay dong gan nhat)
                                THAP HON `value` — xu huong ngay yeu /
                                khong co xu huong, khong giao dich.
                                NGUOC chieu voi adx_min M15 (adx_min
                                True khi ADX >= value; d1_adx_min True
                                khi ADX D1 < value — vi no viet cho
                                effect `block`). ADX D1 khong tinh
                                duoc (None) -> False (khong chan —
                                fail-open, giong d1_countertrend).
                                Gia tri vao ctx qua khoa `d1_adx`
                                (float hoac None).
  d1_persist_min {days}         CHAN khi trang thai D1 (close ngay vs
                                SMA20) giu nguyen CHUA DU `days` ngay
                                lien tiep tinh den ngay dong gan nhat
                                — trang thai moi doi, chua chung minh
                                duoc. persist khong co (None) -> False
                                (khong chan — fail-open). Gia tri vao
                                ctx qua khoa `d1_persist` (int >= 0
                                hoac None; ngay dau tien = 0).

Danh gia o 1 diem duy nhat: Strategy.signal() (strategies/base.py)
qua Strategy._apply_soft_rules(); DonchianBreakout.signal() dung
chung helper do. Moi duong (live, backtest, compare/sweep, signals)
deu di qua build_strategy/build_strategy_for_symbol nen deu thay
quy tac mem. Size sau scale duoc mang trong levels["size_scale"]
(1.0 = khong doi); live.py va backtest.py nhan size_scale do de
nhan volume/units (lam tron xuong buoc 0.01 lot o live).
Soft rule CHI anh huong lenh MOI: Strategy.reversal_exit() danh gia
tin hieu THO, khong qua soft rule — cong phien hay bat ky rule mem
nao cung khong duoc ngan dong lenh dang mo.
"""
import copy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# --- Quy tac cung -------------------------------------------------------
# Ten khoa (o bat ky cap nao duoi strategy:) bi cam tuyet doi. Danh
# sach nay lay theo ten khoa THAT trong config.example.yaml / code:
#   risk.per_symbol_pct / max_risk_per_trade_pct / max_drawdown_pct /
#   desk_warning_pct / fund_daily_loss_pct / max_open_positions_* /
#   default_stop_loss_pct / default_take_profit_pct (risk:)
#   mt5.demo_only, kill switch (decisions/kill-switch.json, khong co
#   khoa config — cam ca ten goi),
#   no_trade_events, synthesis.require_fa / verdict_max_age_hours /
#   fa_high_confidence, telegram.pending_order_ttl_min /
#   max_entry_deviation_pct, trading.require_confirmation.
# Them ten cac muc cap cao (risk/fund/live/mt5/synthesis/telegram/...)
# de 1 muc lac cho duoi strategy: cung bi chan voi thong bao quy tac
# cung thay vi bao "tham so khong biet".
HARD_RULE_KEYS = {
    # Rui ro / von / drawdown (risk:)
    "risk", "risk_per_symbol_pct", "per_symbol_pct",
    "max_risk_per_trade_pct", "max_drawdown_pct", "desk_warning_pct",
    "fund_daily_loss_pct", "max_open_positions_fund",
    "max_open_positions_desk", "default_stop_loss_pct",
    "default_take_profit_pct",
    # Kill switch / demo-only
    "kill_switch", "kill-switch", "demo_only", "demo-only",
    # Cua so cam giao dich
    "no_trade_events",
    # PTCB / tong hop Yuling (synthesis:)
    "synthesis", "require_fa", "verdict_max_age_hours",
    "fa_high_confidence",
    # Lenh cho Telegram (telegram: / trading:)
    "telegram", "pending_order_ttl_min", "max_entry_deviation_pct",
    "require_confirmation", "chat_id", "bot_token_env",
    # Cac muc cap cao khac — khong bao gio la tham so strategy
    "fund", "live", "mt5", "news", "backtest", "history", "muse",
    "data",
}

_HARD_MSG = ("la quy tac cung (hard rule) — khong the ghi de tu YAML "
             "(muc strategy:); doi o muc goc cua no (risk:/synthesis:/"
             "telegram:/mt5:/no_trade_events:...) va chi khi Phu duyet")


def check_hard_rule_keys(obj, _path="strategy"):
    """Quet de quy 1 muc strategy: (dict/list) — gap bat ky khoa nao
    trong HARD_RULE_KEYS thi raise ValueError neu ro khoa do.

    Goi o dau resolve (resolve_strategy_params / resolve_soft_rules),
    build_strategies, get_strategy va load_config — moi duong nap
    config deu bi chan, khong co duong vong.
    """
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in HARD_RULE_KEYS:
                raise ValueError(
                    f"Khoa {key!r} trong {_path} {_HARD_MSG}")
            check_hard_rule_keys(value, f"{_path}.{key}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            check_hard_rule_keys(item, f"{_path}[{i}]")


# --- Quy tac mem --------------------------------------------------------
KNOWN_DESKS = ("forex", "xauusd", "crypto", "us_securities", "oil")
# Universe hien tai: 9 symbol live/data (muc 91, v56 — them
# UKOIL/USOIL, bo BNBUSD khoi live) + BNBUSD research-only (muc 92,
# v57: chi data + backtest, params placeholder, KHONG live). Day
# chi la MAC DINH khi caller khong truyen known_symbols;
# resolve_soft_rules luon lay symbol tu config data.symbols. TRUOC
# v56 danh sach nay thieu dau -> Strategy.__init__ validate lai
# bang danh sach nay lam sup engine voi moi soft rule scope
# UKOIL/USOIL (bug muc 91).
KNOWN_SYMBOLS = ("EURUSD", "AUDUSD", "XAUUSD", "BTCUSD", "ETHUSD", "BNBUSD",
                 "AMD", "INTC", "NVDA", "UKOIL", "USOIL")

CONDITION_TYPES = ("rsi_range", "sma_cross", "adx_min", "adx_max",
                   "atr_pct_min", "atr_pct_max", "pattern", "hour_window",
                   "d1_countertrend", "d1_adx_min", "d1_persist_min")

# Epoch giay nho nhat duoc coi la moc thoi gian that (2001-09-09 UTC).
# Bar `time` nho hon muc nay la chi so 0..N cua du lieu mo phong,
# khong phai epoch — gio UTC khong xac dinh duoc.
EPOCH_SECONDS_MIN = 1_000_000_000


def hour_utc_from_bar_time(value):
    """Gio UTC (0-23) cua 1 gia tri bar `time`, hoac None neu khong
    xac dinh duoc (None / khong phai so / nho hon moc epoch / ngoai
    khoang datetime). Khong bao gio doan mo."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < EPOCH_SECONDS_MIN:
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc).hour
    except (ValueError, OverflowError, OSError):
        return None


def hour_in_zone_from_bar_time(value, tz_name):
    """Gio (0-23) cua 1 gia tri bar `time` theo mui gio IANA
    `tz_name` (vd 'America/New_York' — tu dong theo DST nho
    zoneinfo), hoac None neu khong xac dinh duoc (khong phai epoch /
    mui gio khong biet). Khong bao gio doan mo."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < EPOCH_SECONDS_MIN:
        return None
    try:
        zone = ZoneInfo(tz_name)
    except (KeyError, ValueError, TypeError):
        return None
    try:
        return datetime.fromtimestamp(value, tz=zone).hour
    except (ValueError, OverflowError, OSError):
        return None

# Ten mau hinh detect_patterns() co the tra (diamondx10.patterns).
KNOWN_PATTERN_NAMES = ("doji", "bullish_engulfing", "bearish_engulfing",
                       "hammer", "shooting_star", "morning_star",
                       "evening_star", "resistance", "support",
                       "double_top", "double_bottom", "breakout_up",
                       "breakout_down")

_RULE_KEYS = {"name", "scope", "condition", "effect"}
_SCOPE_KEYS = {"desk", "symbol"}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_range(value, lo, hi, what):
    if not _is_number(value):
        raise ValueError(f"{what} phai la so, nhan {value!r}")
    if not lo <= value <= hi:
        raise ValueError(f"{what} = {value} vuot khoang hop ly [{lo}, {hi}]")


def validate_condition(condition, rule_name):
    """Kiem tra 1 dict condition: type biet, dung khoa, gia tri trong
    khoang. Raise ValueError neu ro ten rule + khoa loi."""
    if not isinstance(condition, dict):
        raise ValueError(
            f"Soft rule {rule_name!r}: condition phai la dict, "
            f"nhan {type(condition).__name__}")
    ctype = condition.get("type")
    if ctype not in CONDITION_TYPES:
        raise ValueError(
            f"Soft rule {rule_name!r}: loai condition khong biet: "
            f"{ctype!r} (co: {', '.join(CONDITION_TYPES)})")
    allowed = {"type"}
    if ctype == "rsi_range":
        allowed |= {"low", "high"}
        for k in ("low", "high"):
            if k not in condition:
                raise ValueError(
                    f"Soft rule {rule_name!r}: condition rsi_range "
                    f"thieu {k!r}")
            _check_range(condition[k], 0, 100,
                         f"Soft rule {rule_name!r}: rsi_range {k}")
        if condition["low"] >= condition["high"]:
            raise ValueError(
                f"Soft rule {rule_name!r}: rsi_range low "
                f"({condition['low']}) phai nho hon high "
                f"({condition['high']})")
    elif ctype == "sma_cross":
        allowed |= {"direction"}
        if condition.get("direction") not in ("bullish", "bearish"):
            raise ValueError(
                f"Soft rule {rule_name!r}: sma_cross direction phai la "
                f"'bullish' hoac 'bearish', nhan "
                f"{condition.get('direction')!r}")
    elif ctype in ("adx_min", "adx_max"):
        allowed |= {"value"}
        if "value" not in condition:
            raise ValueError(
                f"Soft rule {rule_name!r}: condition {ctype} thieu 'value'")
        _check_range(condition["value"], 0, 100,
                     f"Soft rule {rule_name!r}: {ctype} value")
    elif ctype in ("atr_pct_min", "atr_pct_max"):
        allowed |= {"value"}
        if "value" not in condition:
            raise ValueError(
                f"Soft rule {rule_name!r}: condition {ctype} thieu 'value'")
        _check_range(condition["value"], 0, 0.05,
                     f"Soft rule {rule_name!r}: {ctype} value")
        if condition["value"] <= 0:
            raise ValueError(
                f"Soft rule {rule_name!r}: {ctype} value phai > 0, "
                f"nhan {condition['value']!r}")
    elif ctype == "pattern":
        allowed |= {"name"}
        if condition.get("name") not in KNOWN_PATTERN_NAMES:
            raise ValueError(
                f"Soft rule {rule_name!r}: pattern khong biet: "
                f"{condition.get('name')!r} "
                f"(co: {', '.join(KNOWN_PATTERN_NAMES)})")
    elif ctype == "hour_window":
        allowed |= {"hours", "tz"}
        hours = condition.get("hours")
        if not isinstance(hours, list) or not hours:
            raise ValueError(
                f"Soft rule {rule_name!r}: hour_window 'hours' phai la "
                f"list gio UTC duoc phep (vd [7, 8, 9, 10, 11, 17, 18, "
                f"19, 20]), nhan {hours!r}")
        for h in hours:
            if isinstance(h, bool) or not isinstance(h, int) \
                    or not 0 <= h <= 23:
                raise ValueError(
                    f"Soft rule {rule_name!r}: hour_window gio phai la "
                    f"so nguyen 0-23, nhan {h!r}")
        if len(set(hours)) != len(hours):
            raise ValueError(
                f"Soft rule {rule_name!r}: hour_window 'hours' trung gio: "
                f"{hours!r}")
        if "tz" in condition:
            # v5 (muc 94): neo cua so theo mui gio IANA — hours doc
            # la gio cua mui gio do thay vi UTC. Ten mui gio sai
            # bao loi LOUD ngay khi load, khong lang le roi ve UTC.
            tz_name = condition["tz"]
            if not isinstance(tz_name, str) or not tz_name.strip():
                raise ValueError(
                    f"Soft rule {rule_name!r}: hour_window 'tz' phai "
                    f"la ten mui gio IANA (vd 'America/New_York'), "
                    f"nhan {tz_name!r}")
            try:
                ZoneInfo(tz_name)
            except (KeyError, ValueError, TypeError):
                raise ValueError(
                    f"Soft rule {rule_name!r}: hour_window 'tz' khong "
                    f"phai mui gio IANA hop le: {tz_name!r}")
    elif ctype == "d1_countertrend":
        allowed |= {"sma_period"}
        if "sma_period" not in condition:
            raise ValueError(
                f"Soft rule {rule_name!r}: condition d1_countertrend "
                f"thieu 'sma_period'")
        period = condition["sma_period"]
        if isinstance(period, bool) or not isinstance(period, int) \
                or not 2 <= period <= 250:
            raise ValueError(
                f"Soft rule {rule_name!r}: d1_countertrend sma_period "
                f"phai la so nguyen 2-250, nhan {period!r}")
    elif ctype == "d1_adx_min":
        allowed |= {"value"}
        if "value" not in condition:
            raise ValueError(
                f"Soft rule {rule_name!r}: condition d1_adx_min "
                f"thieu 'value'")
        _check_range(condition["value"], 0, 100,
                     f"Soft rule {rule_name!r}: d1_adx_min value")
    elif ctype == "d1_persist_min":
        allowed |= {"days"}
        if "days" not in condition:
            raise ValueError(
                f"Soft rule {rule_name!r}: condition d1_persist_min "
                f"thieu 'days'")
        days = condition["days"]
        if isinstance(days, bool) or not isinstance(days, int) \
                or not 1 <= days <= 60:
            raise ValueError(
                f"Soft rule {rule_name!r}: d1_persist_min days phai la "
                f"so nguyen 1-60, nhan {days!r}")
    extra = set(condition) - allowed
    if extra:
        raise ValueError(
            f"Soft rule {rule_name!r}: khoa khong biet trong condition "
            f"{ctype}: {', '.join(sorted(extra))}")


def _validate_effect(effect, rule_name):
    """Chuan hoa effect ve dang: 'block' | 'require' |
    {'type': 'scale', 'factor': float}. Raise ValueError neu sai."""
    if isinstance(effect, str):
        if effect in ("block", "require"):
            return effect
        raise ValueError(
            f"Soft rule {rule_name!r}: effect khong biet: {effect!r} "
            f"(co: 'block', 'require', {{'type': 'scale', 'factor': x}}); "
            f"'scale' can factor nen phai viet dang dict")
    if isinstance(effect, dict):
        if set(effect) - {"type", "factor"}:
            raise ValueError(
                f"Soft rule {rule_name!r}: khoa khong biet trong effect: "
                f"{', '.join(sorted(set(effect) - {'type', 'factor'}))}")
        if effect.get("type") != "scale":
            raise ValueError(
                f"Soft rule {rule_name!r}: effect dang dict chi ho tro "
                f"type 'scale', nhan {effect.get('type')!r}")
        factor = effect.get("factor")
        if not _is_number(factor) or not 0 < factor <= 1:
            raise ValueError(
                f"Soft rule {rule_name!r}: scale factor phai trong "
                f"(0, 1], nhan {factor!r} (scale chi duoc GIAM size, "
                f"khong bao gio tang)")
        return {"type": "scale", "factor": float(factor)}
    raise ValueError(
        f"Soft rule {rule_name!r}: effect phai la 'block' / 'require' / "
        f"{{'type': 'scale', 'factor': x}}, nhan {effect!r}")


def validate_soft_rules(rules, known_symbols=None):
    """Kiem tra + chuan hoa danh sach soft rule (fail LOUD).

    known_symbols: symbol hop le trong scope (lay tu config
    data.symbols neu co; mac dinh 9 symbol cua dx10). Tra ve ban
    sao da chuan hoa (effect scale ve dict, cac dict con duoc copy)
    — sua ket qua khong anh huong config goc.
    Raise ValueError neu: khong phai list, rule khong phai dict,
    khoa khong biet, thieu name/condition/effect, trung ten, scope
    sai (ca desk + symbol, desk/symbol khong biet), condition /
    effect sai (xem validate_condition / _validate_effect).
    """
    if rules is None:
        return []
    if not isinstance(rules, list):
        raise ValueError(
            f"Soft rules phai la list, nhan {type(rules).__name__}")
    symbols = set(known_symbols) if known_symbols else set(KNOWN_SYMBOLS)
    seen = set()
    out = []
    for i, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(
                f"Soft rule thu {i}: phai la dict, "
                f"nhan {type(rule).__name__}")
        extra = set(rule) - _RULE_KEYS
        if extra:
            raise ValueError(
                f"Soft rule thu {i}: khoa khong biet: "
                f"{', '.join(sorted(extra))} "
                f"(chi co: {', '.join(sorted(_RULE_KEYS))})")
        name = rule.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Soft rule thu {i}: thieu 'name' (ten duy nhat, bat buoc)")
        if name in seen:
            raise ValueError(
                f"Soft rule trung ten: {name!r} (ten rule phai duy nhat)")
        seen.add(name)
        scope = rule.get("scope")
        norm_scope = None
        if scope is not None:
            if not isinstance(scope, dict):
                raise ValueError(
                    f"Soft rule {name!r}: scope phai la dict "
                    f"{{desk: ...}} hoac {{symbol: ...}}, "
                    f"nhan {type(scope).__name__}")
            if set(scope) - _SCOPE_KEYS:
                raise ValueError(
                    f"Soft rule {name!r}: scope chi co 'desk' hoac "
                    f"'symbol', nhan {', '.join(sorted(scope))}")
            if len(scope) != 1:
                raise ValueError(
                    f"Soft rule {name!r}: scope chi duoc 1 trong 2: "
                    f"desk hoac symbol, nhan {scope!r}")
            if "desk" in scope:
                if scope["desk"] not in KNOWN_DESKS:
                    raise ValueError(
                        f"Soft rule {name!r}: desk khong biet trong scope: "
                        f"{scope['desk']!r} "
                        f"(co: {', '.join(KNOWN_DESKS)})")
                norm_scope = {"desk": scope["desk"]}
            else:
                if scope["symbol"] not in symbols:
                    raise ValueError(
                        f"Soft rule {name!r}: symbol khong biet trong "
                        f"scope: {scope['symbol']!r} "
                        f"(co: {', '.join(sorted(symbols))})")
                norm_scope = {"symbol": scope["symbol"]}
        if "condition" not in rule:
            raise ValueError(f"Soft rule {name!r}: thieu 'condition'")
        validate_condition(rule["condition"], name)
        if "effect" not in rule:
            raise ValueError(f"Soft rule {name!r}: thieu 'effect'")
        effect = _validate_effect(rule["effect"], name)
        norm = {"name": name,
                "condition": copy.deepcopy(rule["condition"]),
                "effect": effect}
        if norm_scope is not None:
            norm["scope"] = norm_scope
        out.append(norm)
    return out


def resolve_soft_rules(cfg, desk, symbol=None):
    """Lay soft rule ap dung cho 1 (desk, symbol) tu config day du
    (hoac muc 'strategy' rieng). Tra ve list rule da validate +
    chuan hoa, da loc theo scope (khong scope = moi symbol; scope
    desk phai khop desk; scope symbol phai khop symbol — khong co
    symbol thi rule scope-symbol bi loai). Cung kiem tra quy tac cung
    trong muc strategy: truoc khi validate.
    """
    cfg = cfg or {}
    section = cfg.get("strategy")
    if not isinstance(section, dict):
        if any(k in ("soft_rules", "desks", "per_symbol") for k in cfg):
            section = cfg
        else:
            section = {}
    check_hard_rule_keys(section)
    raw = section.get("soft_rules") or []
    symbols_cfg = (cfg.get("data") or {}).get("symbols") or {}
    known = []
    if isinstance(symbols_cfg, dict):
        for desk_symbols in symbols_cfg.values():
            known.extend(desk_symbols or [])
    validated = validate_soft_rules(raw, known_symbols=known or None)
    out = []
    for rule in validated:
        scope = rule.get("scope")
        if scope is None:
            out.append(rule)
        elif "desk" in scope:
            if scope["desk"] == desk:
                out.append(rule)
        elif "symbol" in scope:
            if symbol is not None and scope["symbol"] == symbol:
                out.append(rule)
    return out


def evaluate_condition(condition, ctx, action=None):
    """Danh gia 1 condition tren context chi bao (ctx). Tra True/False.

    ctx: dict {rsi, sma_fast, sma_slow, adx, atr_pct, patterns, hour_utc,
    bar_time, d1_regimes, d1_adx, d1_persist} (gia tri None = khong
    tinh duoc -> condition ve chi bao do = False, khong bao gio doan
    mo). patterns: list dict tu detect_patterns() (hoac None — chi
    tinh khi condition pattern can, keo lazy o
    Strategy._soft_context). hour_utc: gio UTC (0-23) cua bar cuoi,
    hoac None khi bar `time` khong phai epoch UTC. bar_time: gia tri
    `time` tho cua bar cuoi — chi condition hour_window co khoa `tz`
    (v5, muc 94) dung de tinh gio theo mui gio neo; thieu / khong
    phai epoch thi condition do = False (fail closed nhu hour_utc).
    d1_regimes: dict {sma_period: 'up'|'down'|'flat'} (hoac None) —
    chi condition d1_countertrend dung; action: huong lenh dang xet
    ('BUY'/'SELL') — chi condition d1_countertrend dung (chan lenh
    NGUOC trend D1 nen can biet huong). Thieu action hoac thieu
    regime -> d1_countertrend = False (khong chan — fail-open).
    d1_adx: ADX14 D1 (float, hoac None) — chi condition d1_adx_min
    dung. d1_persist: so ngay lien tiep trang thai D1 giu nguyen
    (int >= 0, hoac None) — chi condition d1_persist_min dung.
    CA HAI condition v4 viet cho effect `block` va co ngu nghia
    NGUOC voi ten goi: True = DANG YEU / CHUA DU NGAY (nen chan),
    False = du manh / du ngay (cho giao dich) hoac thieu du lieu
    (fail-open, khong chan). Dung `require` voi chung se dao nguoc
    y nghia — khong dung require cho d1_adx_min / d1_persist_min.
    """
    ctype = condition["type"]
    if ctype == "rsi_range":
        v = ctx.get("rsi")
        return v is not None and condition["low"] <= v <= condition["high"]
    if ctype == "sma_cross":
        fast, slow = ctx.get("sma_fast"), ctx.get("sma_slow")
        if fast is None or slow is None:
            return False
        if condition["direction"] == "bullish":
            return fast > slow
        return fast < slow
    if ctype == "adx_min":
        v = ctx.get("adx")
        return v is not None and v >= condition["value"]
    if ctype == "adx_max":
        v = ctx.get("adx")
        return v is not None and v <= condition["value"]
    if ctype == "atr_pct_min":
        v = ctx.get("atr_pct")
        return v is not None and v >= condition["value"]
    if ctype == "atr_pct_max":
        v = ctx.get("atr_pct")
        return v is not None and v <= condition["value"]
    if ctype == "pattern":
        patterns = ctx.get("patterns") or []
        return any(p.get("name") == condition["name"] for p in patterns)
    if ctype == "hour_window":
        tz_name = condition.get("tz")
        if tz_name:
            # v5 (muc 94): gio theo mui gio neo, tinh tu epoch tho
            # cua bar cuoi (ctx bar_time) — tu dong theo DST.
            hour = hour_in_zone_from_bar_time(ctx.get("bar_time"),
                                              tz_name)
        else:
            hour = ctx.get("hour_utc")
        return hour is not None and hour in condition["hours"]
    if ctype == "d1_countertrend":
        # Chan lenh NGUOC trend D1 (muc 87 — A3): SELL bi chan khi
        # regime up, BUY bi chan khi regime down. Thieu regime /
        # thieu action -> False (khong chan — fail-open, khong doan mo).
        regimes = ctx.get("d1_regimes") or {}
        state = regimes.get(condition["sma_period"])
        if state == "up":
            return action == "SELL"
        if state == "down":
            return action == "BUY"
        return False
    if ctype == "d1_adx_min":
        # Chan khi ADX14 D1 THAP HON value (xu huong ngay yeu —
        # khong co xu huong de giao dich). NGUOC chieu voi adx_min
        # M15: condition nay True = nen chan (dung voi effect
        # 'block'). ADX D1 khong tinh duoc (None) -> False
        # (khong chan — fail-open).
        v = ctx.get("d1_adx")
        return v is not None and v < condition["value"]
    if ctype == "d1_persist_min":
        # Chan khi trang thai D1 giu nguyen CHUA DU `days` ngay
        # (trang thai moi doi, chua chung minh duoc). persist khong
        # co (None) -> False (khong chan — fail-open).
        v = ctx.get("d1_persist")
        return v is not None and v < condition["days"]
    raise ValueError(f"Loai condition khong biet: {ctype!r}")


def apply_soft_rules(rules, action, ctx):
    """Ap dung cac soft rule (da loc scope) len 1 tin hieu BUY/SELL.

    Tra (action, size_scale, applied, block_reason):
      * block + condition dung, hoac require + condition sai
        -> (HOLD, 1.0, [ten rule], ly do) — rule DAU TIEN chan se
        thang, cac rule sau khong danh gia nua.
      * scale + condition dung -> size_scale nhan factor (tich luy
        nhieu rule scale, van <= 1.0), applied ghi ten rule.
      * khong rule nao tac dong -> (action, 1.0, [], None).
    HOLD truyen vao thi tra nguyen (soft rule chi anh huong lenh moi).
    """
    if action not in ("BUY", "SELL"):
        return action, 1.0, [], None
    size_scale = 1.0
    applied = []
    for rule in rules or []:
        name = rule["name"]
        cond = evaluate_condition(rule["condition"], ctx, action)
        effect = rule["effect"]
        if effect == "block":
            if cond:
                return ("HOLD", 1.0, [name],
                        f"soft rule '{name}': block — condition "
                        f"{rule['condition']['type']} met, no {action} "
                        f"order")
        elif effect == "require":
            if not cond:
                return ("HOLD", 1.0, [name],
                        f"soft rule '{name}': require — condition "
                        f"{rule['condition']['type']} not met, no "
                        f"{action} order")
        else:  # scale
            if cond:
                size_scale *= effect["factor"]
                applied.append(name)
    return action, size_scale, applied, None


__all__ = [
    "HARD_RULE_KEYS",
    "KNOWN_DESKS",
    "KNOWN_SYMBOLS",
    "CONDITION_TYPES",
    "KNOWN_PATTERN_NAMES",
    "EPOCH_SECONDS_MIN",
    "hour_utc_from_bar_time",
    "hour_in_zone_from_bar_time",
    "check_hard_rule_keys",
    "validate_condition",
    "validate_soft_rules",
    "resolve_soft_rules",
    "evaluate_condition",
    "apply_soft_rules",
]
