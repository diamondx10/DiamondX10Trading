"""On-demand deterministic FA verdict scorer — desk xauusd only.

Port of the scoring core of ~/workspace/dx10-gold-analysis/gen-verdict.py
(the VM cron generator, v41): same phrases, tiers, caps, bands,
hysteresis (rule 86) and price nudge, so a Fetch-now run produces
exactly the verdict a 30-min cron slot would produce from the same
news + price. The VM-only parts (cron slot gate, GitHub push, run
log) stay in gen-verdict.py and are NOT duplicated here.

Pipeline (generate_verdict): fetch fresh gold news via the repo news
module (run_news, desk=xauusd, include_seen=True) + live spot price
(gold-api.com; failure -> news-only preview, nudge 0) -> score ->
hysteresis against the stored latest verdict -> validate_verdict.
PREVIEW ONLY (rule 100, v68): the /api/fetch-now endpoint returns
the scored verdict as a labelled preview and NEVER stores it — the
official FA verdict in the store comes only from the analyst
pipeline (VM cron / verdict-watch pull, or a manual verdict file).
Before rule 100, Fetch-now stored its scored verdict via
synthesis.save_verdict and live could read it as the verdict in
force — a backdoor around the analyst flow, now closed. No Telegram
anywhere in this path — only the live recommendation flow sends
Telegram.

Price nudge state (last observed spot price) lives in
decisions/verdict-scorer-state.json (runtime file, gitignored) —
same shape as the generator's verdict-auto/state.json, but local to
this machine: the VM cron and Fetch-now each keep their own last
price, and each nudge compares against the last price THAT source
saw. The nudge is at most +/-2 against a +/-10 band, so the split
state cannot flip a verdict on its own.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from .data.news import run_news
from .synthesis import load_verdict_for_symbol, validate_verdict

PRICE_URL = "https://api.gold-api.com/price/XAU"

DESK = "xauusd"
ANALYST = "Yumi"  # gold-desk analyst; generator acts on her behalf

STATE_PATH = (Path(__file__).resolve().parents[2] / "decisions"
              / "verdict-scorer-state.json")

# ---------------------------------------------------------------- scorer
TIER_WEIGHT = {1: 2.0, 2: 1.0, 3: 0.5}
PER_ARTICLE_CAP = 3.5
NEUTRAL_BAND = 10.0
CONF_SCALE = 20.0
# Hysteresis exit (rule 86, 2026-12-04): a held direction only leaves
# when the adjusted score crosses +/-HYSTERESIS_EXIT back toward
# neutral (buy holds while S' > 5, sell holds while S' < -5).
HYSTERESIS_EXIT = 5.0
PRICE_NUDGE_PCT = 0.5
PRICE_NUDGE_POINTS = 2.0

BULL_PHRASES = [
    ("soft us jobs", 2.0), ("softer us jobs", 2.0), ("soft jobs", 2.0),
    ("weak jobs", 2.0), ("slightly weak", 1.0),
    ("rate cut", 2.0), ("rate cuts", 2.0), ("rate-cut", 2.0),
    ("dollar slip", 2.0), ("dollar weak", 2.0), ("dollar falls", 1.5),
    ("yields ease", 2.0), ("yields eased", 2.0), ("yields fall", 1.5),
    ("safe-haven", 1.5), ("safe haven", 1.5),
    ("gold surges", 2.0), ("gold soars", 2.0), ("soared", 1.5),
    ("gold gains", 1.0), ("extends gains", 1.0), ("edges higher", 1.0),
    ("catch a bid", 1.5), ("buyers defend", 1.5), ("bottoming", 1.5),
    ("dip buying", 1.5), ("reload gold", 1.5),
    ("central bank gold buying", 2.0), ("central bank buying", 2.0),
    ("middle east tensions", 1.5), ("support level", 1.0),
    ("major reversal", 1.0),
    # Widened 2026-12-07 (Phu's order): common gold-headline forms the
    # original calibrated set missed — real directional headlines were
    # scoring 0.0 all day (falls/retreat/rebound/lowered forecasts).
    ("gold rebounds", 1.5), ("gold rallies", 1.5), ("gold jumps", 1.5),
    ("gold rises", 1.0), ("gold climbs", 1.0), ("gold advances", 1.0),
    ("gold edges up", 1.0), ("gold hits record", 1.5),
    ("bullish", 2.0),
    ("raises gold price forecast", 2.0), ("raises gold forecast", 2.0),
    ("raises gold price target", 1.5), ("raises gold target", 1.5),
    ("lifts gold price forecast", 1.5),
    ("dollar eases", 1.5), ("dollar retreats", 1.5),
    ("dollar weakness", 1.5), ("weak dollar", 1.5),
    ("dollar drops", 1.0), ("dollar declines", 1.0),
    ("dovish", 1.5), ("fed easing", 1.5),
    ("rate cut expectations", 1.5), ("easing expectations", 1.0),
    ("safe-haven demand", 1.5),
]
BEAR_PHRASES = [
    ("hawkish fed", 2.0), ("hawkish", 1.5),
    ("dollar rally", 2.0), ("dollar breakout", 1.5),
    ("yields climb", 1.5), ("yields top 5%", 2.0),
    ("yields above 5%", 2.0), ("treasury yields top 5%", 2.0),
    ("rate hike", 2.0), ("rate hikes", 2.0), ("rate-hike", 2.0),
    ("higher-for-longer", 1.5), ("bearish", 2.0),
    ("cuts gold price forecasts", 2.0), ("cuts end-2026", 1.5),
    ("disappointing year", 1.0),
    ("slumps", 1.5), ("tumbles", 1.5), ("buckles", 1.5),
    ("selling pressure", 1.5), ("low $3,000", 2.0),
    ("falling into the low", 2.0), ("tightening liquidity", 1.5),
    ("high real yields", 2.0), ("gold pain", 1.0), ("price slump", 1.0),
    ("cut longs", 1.0), ("fall further", 1.0), ("slips after gains", 1.0),
    # Widened 2026-12-07 (Phu's order) — see BULL_PHRASES note above.
    ("gold falls", 1.5), ("gold drops", 1.5), ("gold declines", 1.5),
    ("gold retreats", 1.5), ("gold prices retreat", 1.5),
    ("gold slips", 1.5), ("gold dips", 1.0), ("gold edges lower", 1.5),
    ("gold pulls back", 1.0), ("gold price drop", 1.5),
    ("gold sell-off", 1.5), ("gold selloff", 1.5), ("sell-off", 1.0),
    ("lowers gold price forecast", 2.0), ("lowers gold forecast", 2.0),
    ("lowered gold price forecast", 2.0),
    ("cuts gold price forecast", 2.0),
    ("lowers gold price target", 1.5), ("cuts gold price target", 1.5),
    ("fed tightening", 2.0), ("tightening outlook", 1.5),
    ("monetary tightening", 1.5), ("fed hike", 1.5),
    ("firm dollar", 1.5), ("strong dollar", 1.5),
    ("dollar strength", 1.5), ("dollar rises", 1.5),
    ("dollar firms", 1.5), ("dollar gains", 1.0), ("dollar climbs", 1.0),
    ("yields rise", 1.5), ("rising yields", 1.5),
    ("yields surge", 1.5), ("yields jump", 1.5),
    ("profit-taking", 1.0), ("profit taking", 1.0),
]

# Longest phrase first so an overlapping longer phrase consumes the
# span before any shorter phrase inside it can match.
_SCORED_PHRASES = sorted(
    [(kw, +w) for kw, w in BULL_PHRASES]
    + [(kw, -w) for kw, w in BEAR_PHRASES],
    key=lambda kv: -len(kv[0]),
)


def _field(article, name, default=""):
    """Read title/summary/source/trust_tier from a NewsArticle object
    or a plain dict (tests + fixtures use dicts)."""
    if isinstance(article, dict):
        return article.get(name, default)
    return getattr(article, name, default)


def score_article(article):
    """Score one headline. Returns (score, hits) where hits is a list
    of (phrase, signed weight) in match order. Each phrase counts at
    most once; overlapping phrases resolve longest-first; the result
    is tier-weighted and clamped to +/-PER_ARTICLE_CAP."""
    text = ((_field(article, "title") or "") + " "
            + (_field(article, "summary") or "")).lower()
    try:
        tier = int(_field(article, "trust_tier", 2) or 2)
    except (TypeError, ValueError):
        tier = 2
    spans = []
    raw = 0.0
    hits = []
    for phrase, weight in _SCORED_PHRASES:
        i = text.find(phrase)
        if i < 0:
            continue
        j = i + len(phrase)
        if any(i < end and start < j for start, end in spans):
            continue  # overlapped by a longer phrase already counted
        spans.append((i, j))
        raw += weight
        hits.append((phrase, weight))
    capped = max(-PER_ARTICLE_CAP, min(PER_ARTICLE_CAP, raw))
    return capped * TIER_WEIGHT.get(tier, 1.0), hits


def _article_id(article):
    """Stable id for a news article: explicit id/news_id when present,
    else the NewsArticle.article_hash() (MD5 of title|link), else a
    slug of the title. Used as news_id in verdict news_impacts.
    Ported verbatim from the VM generator (rule 100 alignment)."""
    for name in ("id", "news_id"):
        v = _field(article, name)
        if isinstance(v, str) and v.strip():
            return v.strip()
    h = getattr(article, "article_hash", None)
    if callable(h):
        try:
            return str(h())
        except Exception:
            pass
    title = str(_field(article, "title") or "untitled")
    return "auto-" + title.lower().replace(" ", "-")[:60]


def score_articles(articles):
    """Score a list of articles. Returns a dict with the total, the
    bull/bear subtotals, and the per-article breakdown (news_id,
    title, source, tier, score, hits) sorted by score, most
    positive first."""
    per_article = []
    total = 0.0
    bull = 0.0
    bear = 0.0
    for article in articles:
        score, hits = score_article(article)
        total += score
        if score > 0:
            bull += score
        elif score < 0:
            bear += -score
        per_article.append({
            "news_id": _article_id(article),
            "title": _field(article, "title"),
            "source": _field(article, "source"),
            "trust_tier": _field(article, "trust_tier", 2),
            "score": round(score, 2),
            "hits": [[p, w] for p, w in hits],
        })
    per_article.sort(key=lambda a: -a["score"])
    return {"total": round(total, 2), "bull": round(bull, 2),
            "bear": round(bear, 2), "per_article": per_article,
            "n": len(articles)}


def apply_hysteresis(adjusted, prev_direction):
    """Hysteresis on the price-adjusted score S' (rule 86).

    Entry from neutral is UNCHANGED (|S'| <= 10 -> neutral).
    A held direction only leaves via the exit threshold (+/-5):
    buy holds while S' > 5 (neutral at S' <= 5, sell at S' < -10);
    sell is symmetric (holds while S' < -5, neutral at S' >= -5,
    buy at S' > 10). Returns (direction, held): held is True only
    when hysteresis itself kept the previous direction against the
    plain band (S' inside the band but outside the exit threshold).
    prev None/neutral -> plain band, held False."""
    if abs(adjusted) <= NEUTRAL_BAND:
        plain = "neutral"
    else:
        plain = "buy" if adjusted > 0 else "sell"
    if prev_direction == "buy":
        if adjusted < -NEUTRAL_BAND:
            return "sell", False
        if adjusted <= HYSTERESIS_EXIT:
            return "neutral", False
        if adjusted > NEUTRAL_BAND:
            return "buy", False
        return "buy", True
    if prev_direction == "sell":
        if adjusted > NEUTRAL_BAND:
            return "buy", False
        if adjusted >= -HYSTERESIS_EXIT:
            return "neutral", False
        if adjusted < -NEUTRAL_BAND:
            return "sell", False
        return "sell", True
    return plain, False


def decide(total, price_nudge=0.0, prev_direction=None):
    """Map an (adjusted) total score to (direction, confidence).

    Confidence is computed from |adjusted| EXACTLY as before
    (neutral branch 0.50-0.60, directional branch 0.60-0.90, cap
    0.9) — hysteresis holds the DIRECTION only (rule 86)."""
    adjusted = total + price_nudge
    if abs(adjusted) <= NEUTRAL_BAND:
        conf = 0.5 + 0.1 * abs(adjusted) / NEUTRAL_BAND
    else:
        conf = 0.6 + 0.3 * min((abs(adjusted) - NEUTRAL_BAND) / CONF_SCALE, 1.0)
    direction, _held = apply_hysteresis(adjusted, prev_direction)
    return direction, round(conf, 3), round(adjusted, 2)


def pick_side_lines(scored, side, limit=4):
    """Top `limit` scored headlines on one side as short strings
    with source names. side: +1 bullish (drivers), -1 bearish (risks)."""
    items = [a for a in scored["per_article"]
             if (a["score"] > 0 if side > 0 else a["score"] < 0)]
    items.sort(key=lambda a: -abs(a["score"]))
    lines = []
    for a in items[:limit]:
        src = a["source"] or "?"
        lines.append(f"{a['title']} ({src})")
    return lines


# ---------------------------------------------------------------- price
def fetch_spot_price():
    """Live spot gold (USD/oz) from gold-api.com. Returns (price, err):
    price is a float or None; err is None on success. NEVER raises —
    on any failure the run continues news-only."""
    try:
        import requests
        resp = requests.get(PRICE_URL, timeout=10)
        resp.raise_for_status()
        price = float(resp.json()["price"])
        if price <= 0:
            raise ValueError(f"non-positive price: {price!r}")
        return price, None
    except Exception as exc:  # noqa: BLE001 — price must never fail a run
        return None, f"{type(exc).__name__}: {exc}"


def load_prev_direction(store_path=None):
    """Previous direction from the stored latest verdict (the repo
    verdict store — latest OFFICIAL verdict: cron pull or manual
    Muse verdict file; Fetch-now previews are never stored since
    rule 100). Returns (direction_or_None, note): direction
    is 'buy'/'sell'/'neutral' when the store reads cleanly, else
    None (plain band, no hysteresis) with a note saying why.
    Missing/corrupt/unreadable store -> (None, fallback note);
    NEVER raises — a bad store must never fail scoring (storing
    itself may still fail loudly at the caller)."""
    try:
        verdict = load_verdict_for_symbol(store_path, "XAUUSD", DESK)
    except Exception as exc:  # noqa: BLE001
        return None, (f"no prev verdict ({type(exc).__name__}: {exc}) "
                      "— plain band")
    verdict = verdict or {}
    prev = verdict.get("direction")
    if prev not in ("buy", "sell", "neutral"):
        return None, f"prev direction unreadable ({prev!r}) — plain band"
    return prev, f"prev={prev} from verdict store"


def _load_price_state(state_path=None):
    path = Path(state_path) if state_path is not None else STATE_PATH
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def _save_price_state(price, state_path=None):
    path = Path(state_path) if state_path is not None else STATE_PATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "last_price": price,
            "last_price_utc": datetime.now(timezone.utc).isoformat(),
        }, indent=2), encoding="utf-8")
    except Exception:
        pass  # state is advisory only


def price_nudge(price, state):
    """+PRICE_NUDGE_POINTS if spot rose >0.5% vs the previous run's
    price, -PRICE_NUDGE_POINTS if it fell >0.5%, else 0. No stored
    price (first run) -> 0."""
    prev = state.get("last_price")
    if price is None or not isinstance(prev, (int, float)) or prev <= 0:
        return 0.0, None
    pct = (price - prev) / prev * 100.0
    if pct > PRICE_NUDGE_PCT:
        return PRICE_NUDGE_POINTS, round(pct, 2)
    if pct < -PRICE_NUDGE_PCT:
        return -PRICE_NUDGE_POINTS, round(pct, 2)
    return 0.0, round(pct, 2)


# ---------------------------------------------------------------- verdict
def build_verdict(scored, direction, confidence, price, price_err,
                  nudge, nudge_pct, now):
    """Assemble the verdict dict (same shape as the cron generator's,
    only the note names this path)."""
    drivers = pick_side_lines(scored, +1)
    risks = pick_side_lines(scored, -1)
    if not drivers:
        drivers = ["No clearly gold-positive headline in this window — "
                   "no bullish driver from news."]
    if not risks:
        risks = ["No clearly gold-negative headline in this window — "
                 "no bearish risk from news."]
    price_txt = (f"${price:,.2f}" if price is not None
                 else f"unavailable ({price_err})")
    note = (
        f"On-demand PREVIEW (Fetch now, verdict_scorer — same scoring "
        f"pipeline as the 30-min auto slot; NOT an official FA "
        f"verdict and never stored — rule 100) for desk xauusd: "
        f"{direction} "
        f"conf {confidence:.2f} from {scored['n']} gold headlines "
        f"(news score {scored['total']:+.1f}, bull +{scored['bull']:.1f} / "
        f"bear -{scored['bear']:.1f}, price nudge {nudge:+.1f}"
        + (f" on {nudge_pct:+.2f}% move" if nudge_pct is not None else "")
        + f"). Spot gold {price_txt}. "
        f"Deterministic tier-weighted keyword scorer (tier1 x2 / tier2 x1 / "
        f"tier3 x0.5, per-article cap +/-{PER_ARTICLE_CAP}, neutral band "
        f"+/-{NEUTRAL_BAND:.0f}). FA direction only — entry prices still "
        f"come from MT5."
    )
    return {
        "desk": DESK,
        "symbol": "XAUUSD",
        "analyst": ANALYST,
        "direction": direction,
        "confidence": confidence,
        "drivers": drivers,
        "risks": risks,
        "note": note,
        "created_utc": now.isoformat(),
    }


def generate_verdict(cfg=None, *, state_path=None, now=None):
    """Run one on-demand slot: fetch news + price, score, decide,
    validate. Returns (verdict, info) where info carries the scored
    breakdown (score/score_adj/bull/bear), prev_direction, held,
    articles, price, nudge and news_errors.

    Raises ValueError when news sources are not configured (same
    message as _fetch_news_once) or when the verdict fails
    validate_verdict — the caller must store nothing in that case.
    A news fetch failure raises (no verdict from no news); a price
    failure never raises (news-only verdict, nudge 0)."""
    now = now or datetime.now(timezone.utc)
    news_cfg = (cfg or {}).get("news") or {}
    if not (news_cfg.get("sources") or []):
        raise ValueError(
            "Chua cau hinh nguon tin (muc 'news' trong config.yaml) — "
            "xem config.example.yaml")
    res = run_news(news_cfg, desk=DESK, max_age_days=2,
                   include_seen=True)
    articles = res.get("articles") or []

    price, price_err = fetch_spot_price()
    state = _load_price_state(state_path)
    nudge, nudge_pct = price_nudge(price, state)
    if price is not None:
        _save_price_state(price, state_path)

    prev_direction, prev_note = load_prev_direction()
    scored = score_articles(articles)
    direction, confidence, adjusted = decide(
        scored["total"], nudge, prev_direction)
    _held_dir, held = apply_hysteresis(adjusted, prev_direction)

    verdict = build_verdict(scored, direction, confidence, price,
                            price_err, nudge, nudge_pct, now)
    verdict = validate_verdict(verdict)  # raises ValueError if invalid
    info = {
        "score": scored["total"],
        "score_adj": adjusted,
        "bull": scored["bull"],
        "bear": scored["bear"],
        "prev_direction": prev_direction,
        "prev_note": prev_note,
        "held": held,
        "articles": len(articles),
        "price": price,
        "price_err": price_err,
        "nudge": nudge,
        "nudge_pct": nudge_pct,
        "news_errors": list(res.get("errors") or []),
    }
    return verdict, info
