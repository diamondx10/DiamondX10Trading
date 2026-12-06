#!/usr/bin/env python3
"""DiamondX10 test_run.py — chay kiem tra toan bo tool tren may that
(Windows + MT5 demo) va dump log de gui ve debug.

Mac dinh CHI DOC + KIEM TRA, KHONG dat lenh:
  0. Moi truong (Python, goi pip)
  1. Cau hinh (config.yaml, Telegram, kill switch, gioi han quy)
  2. Ket noi MT5 (terminal, tai khoan DEMO, so du)
  3. Symbol (cac symbol trong config co tren server demo khong)
  4. Nen + tin hieu (60 nen M15/symbol, tin hieu SMA/RSI/ATR — chi
     tinh, khong dat lenh)
  5. Kho lich su (so nen da co trong data/history.db)
  6. Telegram (trang thai cau hinh; neu du thi gui 1 tin thu)
  7. Bao cao ngay (lenh report, chi doc)

Tuy chon:
  --live-once   chay them 1 chu ky live M15 cho ca 4 desk (CO THE dat
                lenh DEMO — phai go ro "chay live" moi chay)
  --with-tests  chay them pytest (can pytest, mat vai giay)
  --out DIR     thu muc ghi log (mac dinh logs/ trong goc repo)

Log ghi ra logs/test-run-YYYYMMDD-HHMMSS.log (da gitignore qua *.log).
Log KHONG BAO GIO chua token Telegram hay mat khau MT5 (tu dong che
truoc khi ghi). Gui file log nay cho Muse de debug.

Chay:  python test_run.py
       python test_run.py --live-once
       python test_run.py --with-tests
       python test_run.py --live-once --with-tests

       quickstart.py tu chay bo test nay o buoc 7 (sau khi setup xong,
       truoc khi dat lenh/chay live); dung --skip-tests de bo qua.
"""

import argparse
import os
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from diamondx10.i18n import (ensure_utf8_output, get_language,  # noqa: E402
                            normalize_language, t)

DESKS = ["forex", "xauusd", "crypto", "us_securities"]
TOKEN_ENV = "DIAMONDX10_TELEGRAM_TOKEN"


# ------------------------------------------------------------------ log
class DiagLogger:
    """Ghi log ra ca man hinh va file; moi dong deu qua redact()."""

    def __init__(self, path, lang="en"):
        self.path = path
        self.lang = normalize_language(lang)
        self._f = open(path, "w", encoding="utf-8")
        self.results = []  # (ten, trang thai, chi tiet ngan)

    def _redact(self, text):
        for name in (TOKEN_ENV, "MT5_PASSWORD"):
            secret = os.environ.get(name) or ""
            if len(secret) >= 4:
                text = text.replace(secret, "***")
        return text

    def log(self, msg=""):
        line = self._redact(str(msg))
        print(line, flush=True)
        self._f.write(line + "\n")
        self._f.flush()

    def section(self, title):
        self.log("")
        self.log("=" * 68)
        self.log(title)
        self.log("=" * 68)

    def check(self, name, fn):
        """Chay 1 buoc kiem tra; loi thi ghi FAIL + traceback, khong dung."""
        self.log(f"[CHECK] {name} ...")
        try:
            detail = fn() or ""
        except Exception:  # noqa: BLE001 — muc dich la ghi loi vao log
            tb = traceback.format_exc(limit=5)
            last = tb.strip().splitlines()[-1]
            self.results.append((name, "FAIL", last))
            self.log(f"  FAIL: {last}")
            self.log(t("term.testrun.error_details", self.lang))
            for line in tb.strip().splitlines():
                self.log(f"    {line}")
            return False
        self.results.append((name, "PASS", str(detail)))
        self.log(f"  PASS: {detail}" if detail else "  PASS")
        return True

    def skip(self, name, reason):
        self.log(f"[CHECK] {name} ...")
        self.log(f"  SKIP: {reason}")
        self.results.append((name, "SKIP", reason))

    def close(self):
        self._f.close()


def _subprocess_env():
    """Env cho tien trinh con: them src/ vao PYTHONPATH de
    `python -m diamondx10` tim duoc package (khong phu thuoc vao
    PYTHONPATH san cua may). Dat PYTHONUNBUFFERED=1 de stdout cua
    tien trinh con khong bi block-buffer khi ghi ra pipe (~8KB) —
    log chay thang ra man hinh / log viewer trong luc tien trinh con
    van dang chay, thay vi don den khi ket thuc."""
    env = dict(os.environ)
    src = str(ROOT / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = src + (os.pathsep + existing if existing else "")
    env["PYTHONUNBUFFERED"] = "1"
    return env


def redact_for_test(text):
    """Ham thuan de test: che token/mat khau neu xuat hien trong text."""
    for name in (TOKEN_ENV, "MT5_PASSWORD"):
        secret = os.environ.get(name) or ""
        if len(secret) >= 4:
            text = text.replace(secret, "***")
    return text


def _mt5_symbol_suffix(cfg):
    """Hau to symbol MT5 truyen cho MT5Feed / build_symbol_map.

    Doc tu cfg mt5.symbol_suffix (mac dinh "auto"): "auto" (hoac
    thieu) -> None, de ham ben mt5_feed tu nhan theo ten server
    (Trial -> "m", Real -> ""); "m" hoac "" thi ep buoc theo gia tri
    do. Ten symbol chuan trong config KHONG doi.
    """
    raw = ((cfg or {}).get("mt5") or {}).get("symbol_suffix", "auto")
    if raw is None:
        return None
    value = str(raw).strip()
    if value.lower() == "auto":
        return None
    return value


def check_demo_symbol_map(mt5_mod, symbols_cfg, server, suffix=None, log=None,
                          lang="en"):
    """Map ten symbol chuan -> ten broker tren server MT5.

    Dung build_symbol_map trong mt5_feed (khong tu doan hau to o day):
    Trial chi co *m, Real chi co ten goc. Tra (mapping, missing):
    mapping {ten chuan: ten broker | None}, missing [(ten chuan, desk,
    [ten da thu]), ...]. Ghi 1 dong log moi symbol neu co log, vd
    "EURUSD -> EURUSDm (desk forex)".
    """
    from diamondx10.data.mt5_feed import build_symbol_map, resolve_mt5_symbol
    all_symbols = [(desk, sym)
                   for desk in DESKS
                   for sym in (symbols_cfg or {}).get(desk) or []]
    mapping = build_symbol_map(mt5_mod, [s for _, s in all_symbols],
                               server, suffix)
    missing = []
    for desk, sym in all_symbols:
        broker = mapping.get(sym)
        if broker is None:
            suffixed = resolve_mt5_symbol(sym, server, suffix)
            tried = [suffixed] if suffixed == sym else [suffixed, sym]
            missing.append((sym, desk, tried))
            if log is not None:
                log.log(t("term.testrun.symbol_missing_log", lang,
                          symbol=sym, desk=desk,
                          tried=", ".join(tried), server=server))
        elif log is not None:
            log.log(f"  {sym} -> {broker} (desk {desk})")
    return mapping, missing


def _missing_symbols_detail(missing, server, lang="en"):
    """Chuoi mo ta symbol thieu: ten + desk + ca 2 ten da thu + server."""
    return "; ".join(
        t("term.testrun.symbol_missing_detail", lang, symbol=sym,
          desk=desk, tried=", ".join(tried), server=server)
        for sym, desk, tried in missing)


def _missing_symbols_fatal(mapping, missing):
    """Thieu symbol co lam FAIL buoc [3] khong: chi FAIL khi KHONG tim
    thay symbol nao (sai server/tai khoan). Thieu mot vai symbol thi
    buoc [3] tra ve ban tin partial, khong FAIL."""
    return bool(missing) and not any((mapping or {}).values())


def _mt5_feed_for_symbol(sym, cfg, terminal_path):
    """Tao MT5Feed cho 1 symbol, truyen symbol_suffix tu cfg.

    symbol_suffix "auto" (mac dinh) -> None, de MT5Feed tu nhan theo
    ten server (Trial -> "m", Real -> ""); "m"/"" thi ep buoc.
    """
    from diamondx10.data.mt5_feed import MT5Feed
    mt5_cfg = (cfg or {}).get("mt5") or {}
    return MT5Feed(sym, login=mt5_cfg.get("login"),
                   server=mt5_cfg.get("server"), path=terminal_path,
                   symbol_suffix=_mt5_symbol_suffix(cfg))


# ------------------------------------------------------------------ main
def main(argv=None):
    # Windows: stdout la pipe thi locale mac dinh cp1252 — xem
    # i18n.ensure_utf8_output (loi 2026-11-29: buoc [7] report crash).
    ensure_utf8_output()
    p = argparse.ArgumentParser(description="DiamondX10 test run (MT5 DEMO)")
    p.add_argument("--live-once", action="store_true",
                   help="chay them 1 chu ky live M15 cho ca 4 desk "
                        "(co the dat lenh DEMO — can go ro 'chay live')")
    p.add_argument("--with-tests", action="store_true",
                   help="chay them pytest")
    p.add_argument("--out", default=None,
                   help="thu muc ghi log (mac dinh logs/ trong goc repo)")
    args = p.parse_args(argv)

    out_dir = Path(args.out) if args.out else ROOT / "logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = out_dir / f"test-run-{stamp}.log"
    # Ngon ngu cho toan bo log: doc som tu config (chi de dich),
    # Quy tac 68: test_run la cong cu terminal — output LUON tieng
    # Anh, khong doc `language:` cua config (chi danh cho web UI).
    _lang = "en"
    log = DiagLogger(log_path, lang=_lang)
    ctx = {"lang": _lang}  # cfg, mt5, account, server — dung chung giua cac buoc

    def L(key, **kwargs):
        return t(key, ctx["lang"], **kwargs)

    try:
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        log.log(L("term.testrun.header"))
        log.log(L("term.testrun.time", value=now_utc))
        log.log(L("term.testrun.log_path", path=log_path))
        log.log(L("term.testrun.default_mode"))
        if args.live_once:
            log.log(L("term.testrun.live_once_note"))

        # --- 0. Moi truong -------------------------------------------
        log.section(L("term.testrun.section_env"))

        def _python():
            v = sys.version_info
            if (v.major, v.minor) < (3, 10):
                raise RuntimeError(f"Python {v.major}.{v.minor} < 3.10")
            return L("term.testrun.python_ok",
                     version=f"{v.major}.{v.minor}.{v.micro}",
                     platform=sys.platform)

        log.check("Python >= 3.10", _python)

        def _packages():
            import importlib.util
            missing = [m for m in ("yaml", "MetaTrader5")
                       if importlib.util.find_spec(m) is None]
            if missing:
                raise RuntimeError(L("term.testrun.packages_missing",
                                     missing=", ".join(missing)))
            return L("term.testrun.packages_ok")

        log.check(L("term.testrun.check_packages_name"), _packages)

        # --- 1. Cau hinh ----------------------------------------------
        log.section(L("term.testrun.section_config"))

        def _config():
            from diamondx10.config import load_config
            cfg = load_config()
            # Quy tac 68: ep ve en — tin Telegram thu + output cua
            # test_run LUON tieng Anh (config `language:` chi cho web UI).
            cfg = dict(cfg)
            cfg["language"] = "en"
            ctx["cfg"] = cfg
            ctx["lang"] = "en"
            desks = cfg.get("fund", {}).get("desks", {})
            symbols = cfg.get("data", {}).get("symbols", {})
            total = sum(len(v or []) for v in symbols.values())
            return L("term.testrun.config_summary",
                     provider=cfg.get("data", {}).get("provider"),
                     capital=cfg.get("fund", {}).get("total_capital_usd"),
                     desks=len(desks), symbols=total)

        log.check(L("term.testrun.check_config_name"), _config)

        def _telegram_status():
            from diamondx10 import telegram as tg
            cfg = ctx.get("cfg") or {}
            st = tg.setup_status(cfg)
            if st["ready"]:
                return L("term.testrun.telegram_ready")
            raise RuntimeError(L("term.testrun.telegram_not_ready",
                                 missing="; ".join(st["missing"])))

        log.check(L("term.testrun.check_telegram_name"), _telegram_status)

        def _kill_switch():
            from diamondx10.killswitch import is_engaged
            if is_engaged():
                raise RuntimeError(L("term.testrun.killswitch_on"))
            return L("term.testrun.killswitch_off")

        log.check("Kill switch", _kill_switch)

        def _fund_limits():
            cfg = ctx.get("cfg") or {}
            risk = cfg.get("risk", {})
            return L("term.testrun.fund_limits",
                     pct=risk.get("fund_daily_loss_pct"),
                     fund=risk.get("max_open_positions_fund"),
                     desk=risk.get("max_open_positions_desk"))

        log.check(L("term.testrun.check_fund_limits_name"), _fund_limits)

        # --- 2. Ket noi MT5 --------------------------------------------
        log.section(L("term.testrun.section_mt5"))

        def _terminal():
            from diamondx10.data.mt5_feed import (
                load_mt5, resolve_mt5_terminal_path)
            mt5_mod = load_mt5()
            ctx["mt5"] = mt5_mod
            cfg = ctx.get("cfg") or {}
            terminal = resolve_mt5_terminal_path(cfg=cfg)
            ctx["terminal_path"] = terminal
            if terminal is not None:
                log.log(L("term.testrun.terminal_found", path=terminal))
                ok = mt5_mod.initialize(path=str(terminal))
            else:
                log.log(L("term.testrun.terminal_not_found"))
                ok = mt5_mod.initialize()
            if not ok:
                raise ConnectionError(
                    L("term.testrun.terminal_connect_failed",
                      detail=mt5_mod.last_error()))
            info = mt5_mod.terminal_info()
            detail = ""
            if info is not None:
                detail = (f"terminal {getattr(info, 'name', '')} "
                          f"{getattr(info, 'version', '')} "
                          f"build {getattr(info, 'build', '')}")
            return L("term.testrun.terminal_ok",
                     detail=f" ({detail})" if detail else "")

        mt5_ok = log.check("MT5 terminal", _terminal)

        def _account():
            from diamondx10.execution import (
                account_gate, warn_non_demo_accepted)
            mt5_mod = ctx["mt5"]
            account = mt5_mod.account_info()
            ctx["account"] = account
            server = getattr(account, "server", "") if account else ""
            ctx["server"] = server
            if account is None:
                raise RuntimeError(L("term.testrun.account_no_info"))
            allowed, via_flag = account_gate(
                ctx.get("cfg") or {}, mt5_mod, account, server)
            if not allowed:
                raise RuntimeError(
                    L("term.testrun.account_not_demo",
                      login=getattr(account, "login", "?"),
                      server=repr(server)))
            if via_flag:
                # Muc 95: tai khoan that chap nhan qua allow_non_demo
                # cua ho so broker dang dung — canh bao LOUD + log.
                warn_non_demo_accepted(ctx.get("cfg") or {}, account,
                                       server)
                return L("term.testrun.account_non_demo_accepted",
                         login=getattr(account, "login", "?"),
                         server=repr(server),
                         balance=getattr(account, "balance", "?"),
                         currency=getattr(account, "currency", ""))
            return L("term.testrun.account_demo",
                     login=getattr(account, "login", "?"),
                     server=repr(server),
                     balance=getattr(account, "balance", "?"),
                     currency=getattr(account, "currency", ""))

        if mt5_ok:
            log.check(L("term.testrun.check_account_name"), _account)
        else:
            log.skip(L("term.testrun.check_account_name"),
                     L("term.testrun.skip_no_terminal"))

        if mt5_ok and not os.environ.get("MT5_PASSWORD"):
            log.log(L("term.testrun.password_note"))

        # --- 3. Symbol ---------------------------------------------
        log.section(L("term.testrun.section_symbols"))

        def _symbols():
            cfg = ctx["cfg"]
            mt5_mod = ctx["mt5"]
            server = (ctx.get("server")
                      or (cfg.get("mt5") or {}).get("server") or "")
            suffix = _mt5_symbol_suffix(cfg)
            mapping, missing = check_demo_symbol_map(
                mt5_mod, cfg.get("data", {}).get("symbols", {}), server,
                suffix, log=log, lang=ctx["lang"])
            if missing:
                if _missing_symbols_fatal(mapping, missing):
                    raise RuntimeError(
                        L("term.testrun.symbols_missing",
                          detail=_missing_symbols_detail(missing, server,
                                                         lang=ctx["lang"])))
                found = [b for b in mapping.values() if b]
                return L("term.testrun.symbols_partial",
                         found=len(found), missing=len(missing),
                         detail=_missing_symbols_detail(missing, server,
                                                        lang=ctx["lang"]))
            total = len(mapping)
            return L("term.testrun.symbols_ok", count=total)

        _sym_cfg = ((ctx.get("cfg") or {}).get("data", {}).get("symbols", {})
                    or {})
        _all_syms = [s for desk in DESKS for s in _sym_cfg.get(desk) or []]
        _sym_label = (f"{len(_all_syms)} symbol "
                      f"({'/'.join(_all_syms)})")
        if mt5_ok:
            log.check(_sym_label,
                      _symbols)
        else:
            log.skip(_sym_label,
                     L("term.testrun.skip_no_terminal"))

        # --- 4. Nen + tin hieu --------------------------------------
        log.section(L("term.testrun.section_bars"))

        def _bars_and_signals():
            from diamondx10.signals import generate_signals
            from diamondx10.strategies import build_strategies
            cfg = ctx["cfg"]
            strategies = build_strategies(cfg.get("strategy"))
            lines = []
            actions = []
            for desk in DESKS:
                for sym in (cfg.get("data", {}).get("symbols", {})
                            .get(desk) or []):
                    feed = _mt5_feed_for_symbol(sym, cfg,
                                                ctx.get("terminal_path"))
                    try:
                        bars = feed.bars(60)
                        latest = feed.latest_price(sym)
                        sig = generate_signals(
                            desk, bars, symbol=sym, cfg=cfg,
                            strategies=strategies)
                        action = sig.get("action", "?")
                        lv = sig.get("levels") or {}
                        lv_txt = ""
                        if lv:
                            lv_txt = (f" entry={lv.get('entry'):.4f} "
                                      f"SL={lv.get('sl'):.4f} "
                                      f"TP={lv.get('tp'):.4f}")
                        note = (L("term.testrun.signal_ok_note")
                                if action in ("BUY", "SELL") else "")
                        actions.append(action)
                        lines.append(
                            L("term.testrun.bar_line", symbol=sym,
                              count=len(bars), price=latest, action=action,
                              levels=lv_txt, note=note))
                    finally:
                        feed.close()
            for line in lines:
                log.log(f"  {line}")
            n_signal = sum(1 for a in actions if a in ("BUY", "SELL"))
            return L("term.testrun.bars_summary", count=len(lines),
                     signals=n_signal)

        if mt5_ok:
            log.check(L("term.testrun.check_bars_name"), _bars_and_signals)
        else:
            log.skip(L("term.testrun.check_bars_name"),
                     L("term.testrun.skip_no_terminal"))
        try:
            if ctx.get("mt5") is not None:
                ctx["mt5"].shutdown()
        except Exception:
            pass

        # --- 5. Kho lich su --------------------------------------------
        log.section(L("term.testrun.section_history"))

        def _history():
            from diamondx10.data.history import HistoryStore
            cfg = ctx.get("cfg") or {}
            db_path = ((cfg.get("history") or {}).get("db_path")
                       or "data/history.db")
            full = ROOT / db_path
            if not full.exists():
                raise RuntimeError(
                    L("term.testrun.history_missing", path=db_path))
            store = HistoryStore(str(full))
            counts = {}
            for desk in DESKS:
                for sym in (cfg.get("data", {}).get("symbols", {})
                            .get(desk) or []):
                    counts[sym] = store.count(sym, "M15")
            total = sum(counts.values())
            detail = ", ".join(f"{s}:{n}" for s, n in counts.items())
            return L("term.testrun.history_ok", count=total, detail=detail)

        log.check(L("term.testrun.check_history_name"), _history)

        # --- 6. Telegram -------------------------------------------------
        log.section(L("term.testrun.section_telegram"))

        def _telegram_test():
            from diamondx10 import telegram as tg
            cfg = ctx.get("cfg") or {}
            st = tg.setup_status(cfg)
            if not st["ready"]:
                raise RuntimeError(L("term.testrun.telegram_test_missing",
                                     missing="; ".join(st["missing"])))
            ok = tg.send_message(tg.format_test_message(), cfg=cfg)
            if not ok:
                raise RuntimeError(L("term.testrun.telegram_test_failed"))
            return L("term.testrun.telegram_test_ok")

        log.check(L("term.testrun.check_telegram_test_name"), _telegram_test)

        # --- 7. Bao cao ngay ----------------------------------------------
        log.section(L("term.testrun.section_report"))

        def _report():
            r = subprocess.run(
                [sys.executable, "-m", "diamondx10", "report"],
                cwd=ROOT, env=_subprocess_env(),
                capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=120)
            out = (r.stdout or "") + (r.stderr or "")
            for line in out.strip().splitlines()[:60]:
                log.log(f"  {line}")
            if r.returncode != 0:
                raise RuntimeError(
                    L("term.testrun.report_failed", code=r.returncode))
            return L("term.testrun.report_ok")

        log.check(L("term.testrun.check_report_name"), _report)

        # --- 8. Pytest (tuy chon) ------------------------------------------
        if args.with_tests:
            log.section(L("term.testrun.section_pytest"))

            def _pytest():
                r = subprocess.run(
                    [sys.executable, "-m", "pytest", "tests/", "-q"],
                    cwd=ROOT, env=_subprocess_env(),
                    capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=600)
                out = (r.stdout or "") + (r.stderr or "")
                for line in out.strip().splitlines()[-25:]:
                    log.log(f"  {line}")
                if r.returncode != 0:
                    raise RuntimeError(
                        L("term.testrun.pytest_failed", code=r.returncode))
                return "pytest pass"

            log.check(L("term.testrun.check_pytest_name"), _pytest)

        # --- 9. Live once (tuy chon, can xac nhan) ---------------------------
        if args.live_once:
            log.section(L("term.testrun.section_live"))
            try:
                confirm = input("Chay LIVE (co the dat lenh DEMO)? "
                                "Go ro 'chay live' de xac nhan: ").strip().lower()
            except EOFError:
                confirm = ""
            if confirm != "chay live":
                log.skip(L("term.testrun.check_live_name"),
                         L("term.testrun.live_not_confirmed"))
            else:
                for desk in DESKS:
                    def _live_cycle(desk=desk):
                        r = subprocess.run(
                            [sys.executable, "-m", "diamondx10", "live",
                             "--once", "--desk", desk],
                            cwd=ROOT, env=_subprocess_env(),
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                            timeout=600)
                        out = (r.stdout or "") + (r.stderr or "")
                        for line in out.strip().splitlines()[-40:]:
                            log.log(f"  [{desk}] {line}")
                        if r.returncode != 0:
                            raise RuntimeError(
                                L("term.testrun.live_cycle_failed",
                                  desk=desk, code=r.returncode))
                        return L("term.testrun.live_cycle_done", desk=desk)

                    log.check(f"Live --once desk {desk}", _live_cycle)
    finally:
        # --- Tong ket ------------------------------------------------------
        log.section(t("term.testrun.section_summary", ctx["lang"]))
        passed = sum(1 for _, s, _ in log.results if s == "PASS")
        failed = [(n, d) for n, s, d in log.results if s == "FAIL"]
        skipped = sum(1 for _, s, _ in log.results if s == "SKIP")
        log.log(f"PASS: {passed} | FAIL: {len(failed)} | SKIP: {skipped}")
        if failed:
            log.log(t("term.testrun.summary_failed_header", ctx["lang"]))
            for name, detail in failed:
                log.log(f"  - {name}: {detail}")
        else:
            log.log(t("term.testrun.summary_no_failures", ctx["lang"]))
        log.log(t("term.testrun.summary_log", ctx["lang"], path=log_path))
        log.log(t("term.testrun.summary_send_log", ctx["lang"]))
        log.close()

    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
