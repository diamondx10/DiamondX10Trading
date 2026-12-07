"""Test POST /api/fetch-now — 1 moc cham diem theo yeu cau.

Endpoint chay pipeline cham diem (lay tin vang + gia spot, cham
diem + hysteresis theo verdict CHINH THUC da luu + validate) +
dang the tin — nhung tu muc 100 (v68) chi la PREVIEW: verdict cham
duoc tra ve UI, KHONG BAO GIO luu vao kho verdict (cua hau cu:
fetch-now luu verdict tu khoa va live doc no nhu verdict hieu
luc, vuot qua pipeline phan tich FA). Chay server that trong
thread (nhu test_webapi_ta_live.py) roi goi bang urllib stdlib.
News + gia mock qua monkeypatch (khong goi mang that); kho verdict
va kho the tin tro toi thu muc tam. Khong goi MT5 that, khong gui
Telegram that.
"""
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import uvicorn

from diamondx10 import verdict_scorer, webapi
from diamondx10.data.news import NewsArticle
from diamondx10.newsfeed import NewsCardStore
from diamondx10.synthesis import load_verdict, load_verdicts, save_verdict
from diamondx10.webapi import create_app


# --- HTTP helper (stdlib) + cookie xu ly auth neu co (nhu test_webapi_ta_live) ---

_AUTH = {"cookie": None, "tried": False}
_APP = {"app": None}


def _raw_req(base, method, path, payload=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path, data=data,
                                     headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type") or ""
            if "application/json" in ctype:
                return resp.status, json.loads(body), resp.headers
            return resp.status, body, resp.headers
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(body), exc.headers
        except ValueError:
            return exc.code, body, exc.headers


def _peek_code():
    application = _APP.get("app")
    if application is None:
        return None
    manager = getattr(application.state, "otp_manager", None)
    if manager is None:
        return None
    try:
        return manager.peek_otp()
    except Exception:  # noqa: BLE001 — khong doc duoc ma thi thoi
        return None


def _obtain_session_cookie(base):
    code = None
    for _ in range(4):
        code = _peek_code()
        if code:
            break
        status, body, _hdrs = _raw_req(
            base, "POST", "/api/auth/request-otp", {})
        if status == 404:
            return None
        if status == 429:
            wait = 1
            if isinstance(body, dict):
                try:
                    wait = float(body.get("retry_after") or 1)
                except (TypeError, ValueError):
                    wait = 1
            time.sleep(min(wait, 20) + 0.5)
            continue
        if status != 200:
            return None
        code = _peek_code()
        break
    if not code:
        return None
    status, _body, hdrs = _raw_req(
        base, "POST", "/api/auth/verify-otp", {"code": code})
    if status == 200 and hdrs.get("Set-Cookie"):
        return hdrs["Set-Cookie"].split(";", 1)[0]
    return None


def _ensure_auth(base):
    if _AUTH["tried"]:
        return _AUTH["cookie"]
    _AUTH["tried"] = True
    _AUTH["cookie"] = _obtain_session_cookie(base)
    return _AUTH["cookie"]


def _req(base, method, path, payload=None):
    headers = {}
    if _AUTH["cookie"]:
        headers["Cookie"] = _AUTH["cookie"]
    status, body, _hdrs = _raw_req(base, method, path, payload, headers)
    if status == 401:
        cookie = _ensure_auth(base)
        if cookie:
            headers["Cookie"] = cookie
            status, body, _hdrs = _raw_req(base, method, path, payload,
                                           headers)
    return status, body


def _post(base, path, payload=None):
    return _req(base, "POST", path, payload if payload is not None else {})


def _free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _run_server(application):
    port = _free_port()
    config = uvicorn.Config(application, host="127.0.0.1", port=port,
                            log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            status, _, _ = _raw_req(base, "GET", "/api/auth/status")
            if status == 200:
                break
        except Exception:  # noqa: BLE001 — cho server len
            pass
        time.sleep(0.1)
    else:
        raise RuntimeError("server webapi khong len trong 15 giay")

    def _stop():
        server.should_exit = True
        thread.join(timeout=10)

    return base, _stop


@pytest.fixture(scope="module")
def base():
    application = create_app()
    _APP["app"] = application
    url, stop = _run_server(application)
    yield url
    stop()


# --- Mock news / gia / kho ---

CFG = {"news": {"sources": [{"name": "test", "enabled": True,
                             "desks": ["xauusd", "forex"]}],
                "max_age_days": 2}}


def _na(title, tier=2, desks=("xauusd",)):
    return NewsArticle(
        title=title, link=f"https://example.test/{abs(hash(title)) % 99999}",
        summary=title, source="Test", desk_tags=list(desks),
        trust_tier=tier)


BULLISH = [
    _na("Gold surges as soft US jobs data fuels rate cut bets"),
    _na("Dollar slips as yields eased, gold extends gains"),
    _na("Central bank buying marches on as safe-haven demand jumps"),
    _na("Gold prices catch a bid as buyers defend support level"),
    _na("Private investors reload gold holdings as prices crash, "
        "dip buying returns"),
]

CARD_ARTICLES = [
    _na("Gold surges as soft US jobs data fuels rate cut bets"),
    _na("Dollar slips as yields eased, gold extends gains"),
]


def _fake_run(articles):
    def _run(news_cfg, desk=None, max_age_days=2, fetcher=None,
             store=None, include_seen=False, now=None):
        return {"fetched": len(articles), "matched": len(articles),
                "new": len(articles), "errors": [],
                "articles": list(articles)}
    return _run


@pytest.fixture()
def stores(monkeypatch, tmp_path):
    """Kho verdict + kho the + state gia tro toi thu muc tam; cfg co
    nguon tin; news + gia mock. Tra (store_path, cards_path)."""
    import diamondx10.newsfeed as newsfeed_mod
    import diamondx10.synthesis as syn
    store_path = tmp_path / "verdicts.json"
    cards_path = tmp_path / "news-cards.json"
    monkeypatch.setattr(syn, "VERDICT_STORE", store_path)
    monkeypatch.setattr(newsfeed_mod, "NEWS_CARD_STORE", cards_path)
    monkeypatch.setattr(verdict_scorer, "STATE_PATH",
                        tmp_path / "scorer-state.json")
    monkeypatch.setattr(webapi, "_load_cfg", lambda: dict(CFG))
    monkeypatch.setattr(verdict_scorer, "run_news", _fake_run(BULLISH))
    monkeypatch.setattr(webapi, "run_news", _fake_run(CARD_ARTICLES))
    monkeypatch.setattr(verdict_scorer, "fetch_spot_price",
                        lambda: (3650.0, None))
    return store_path, cards_path


def test_fetch_now_requires_auth(base):
    status, _body, _hdrs = _raw_req(base, "POST", "/api/fetch-now", {})
    assert status == 401


def test_fetch_now_happy_path(base, stores):
    store_path, cards_path = stores
    seen_before = webapi._verdict_news_last_seen()
    status, body = _post(base, "/api/fetch-now")
    assert status == 200, body
    assert body["direction"] == "buy"
    assert body["confidence"] >= 0.6
    # Muc 100: preview only — tra verdict cham nhung KHONG luu.
    assert body["verdict_stored"] is False
    assert body["preview"] is True
    assert body["articles"] == len(BULLISH)
    assert body["price"] == 3650.0
    assert body["cards_created"] == len(CARD_ARTICLES)
    assert body["errors"] == []
    # Kho verdict KHONG bi cham vao: khong co verdict chinh thuc nao
    # trong kho tam -> file khong duoc tao.
    assert not store_path.exists()
    assert load_verdict(store_path, "xauusd") is None
    # The tin van dang len feed nhu cu.
    assert cards_path.is_file()
    cards = NewsCardStore(cards_path).list_cards(limit=None)
    assert len(cards) == len(CARD_ARTICLES)
    assert all(c["impact"] is None for c in cards)  # cho phan tich
    # last_seen cua vong rule 84 KHONG nhay toi timestamp cua
    # preview (kho tam rong -> handler khong set; giu nguyen).
    assert webapi._verdict_news_last_seen() == seen_before


def test_fetch_now_price_failure_is_news_only(base, stores, monkeypatch):
    store_path, _cards = stores
    monkeypatch.setattr(verdict_scorer, "fetch_spot_price",
                        lambda: (None, "ConnectionError: down"))
    status, body = _post(base, "/api/fetch-now")
    assert status == 200, body
    assert body["direction"] == "buy"  # chi tin van quyet dinh duoc
    assert body["price"] is None
    # Muc 100: preview only — khong luu gi ke ca khi gia loi.
    assert body["verdict_stored"] is False
    assert body["preview"] is True
    assert not store_path.exists()
    assert load_verdict(store_path, "xauusd") is None


def test_fetch_now_invalid_verdict_500_nothing_stored(
        base, stores, monkeypatch):
    store_path, _cards = stores
    monkeypatch.setattr(
        verdict_scorer, "build_verdict",
        lambda *a, **k: {"desk": "xauusd", "analyst": "Yumi",
                         "direction": "sideways", "confidence": 0.5,
                         "drivers": [], "risks": [], "note": "",
                         "created_utc": "2026-12-04T12:00:00+00:00"})
    status, body = _post(base, "/api/fetch-now")
    assert status == 500, body
    assert "direction" in str(body.get("detail", body))
    assert not store_path.exists()  # khong luu gi


def test_fetch_now_missing_news_config_400(base, stores, monkeypatch):
    monkeypatch.setattr(webapi, "_load_cfg", lambda: {})
    status, body = _post(base, "/api/fetch-now")
    assert status == 400, body
    assert "Chua cau hinh nguon tin" in str(body.get("detail", body))


def test_fetch_now_news_failure_500_nothing_stored(
        base, stores, monkeypatch):
    store_path, _cards = stores

    def _boom(*args, **kwargs):
        raise RuntimeError("feed down")

    monkeypatch.setattr(verdict_scorer, "run_news", _boom)
    status, body = _post(base, "/api/fetch-now")
    assert status == 500, body
    assert not store_path.exists()


def test_fetch_now_hysteresis_holds_buy(base, stores, monkeypatch):
    # 2 tin tang manh cham S'=7.0 (trong band): band thuong noi
    # neutral, hysteresis giu buy da luu truoc.
    store_path, _cards = stores
    save_verdict({"desk": "xauusd", "analyst": "Yumi", "direction": "buy",
                  "confidence": 0.615, "drivers": ["d"], "risks": ["r"],
                  "note": "",
                  "created_utc": "2026-12-04T10:25:00+00:00"},
                 store_path)
    held_set = BULLISH[:2]
    assert verdict_scorer.score_articles(held_set)["total"] == 7.0
    monkeypatch.setattr(verdict_scorer, "run_news", _fake_run(held_set))
    status, body = _post(base, "/api/fetch-now")
    assert status == 200, body
    assert body["direction"] == "buy"
    assert body["score"] == 7.0
    assert body["score_adj"] == 7.0
    # Muc 100: preview theo hysteresis cua verdict CHINH THUC, va
    # verdict chinh thuc trong kho KHONG doi mot chut nao sau
    # fetch-now (khong bi preview ghi de).
    assert body["verdict_stored"] is False
    assert body["preview"] is True
    stored = load_verdict(store_path, "xauusd")
    assert stored["direction"] == "buy"
    assert stored["confidence"] == 0.615
    assert stored["created_utc"] == "2026-12-04T10:25:00+00:00"
    # last_seen tro vao verdict chinh thuc (khong phai preview).
    assert (webapi._verdict_news_last_seen()
            == "2026-12-04T10:25:00+00:00")


def test_news_fetch_unchanged(base, stores):
    """POST /api/news-fetch van hoat dong nhu cu (lay tin + dang the,
    khong verdict)."""
    _store_path, cards_path = stores
    status, body = _post(base, "/api/news-fetch")
    assert status == 200, body
    assert body["fetched"] == len(CARD_ARTICLES)
    assert body["cards_created"] == len(CARD_ARTICLES)
    assert NewsCardStore(cards_path).list_cards(limit=None)
