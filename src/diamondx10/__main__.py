"""CLI entry: python3 -m diamondx10 demo | backtest | signals | compare
| sweep | import-bars | mt5-dry-run | mt5-trade | mt5-symbols
| backfill | export-bars | live | telegram-listen | telegram-test
| briefing | verdict | synthesize | publish-post | muse-setup | muse-send | muse-auto
| evaluate-signals | live | ai-setup | ai-train | ai-tune | stacking-fit
| portfolio-risk | portfolio-optimize | backfill | validate-history.

Lenh mt5-* va live CHI dung voi tai khoan DEMO (Exness demo + MT5 terminal).
Xem docs/mt5-demo.md va docs/live-loop.md truoc khi chay.
Lenh backfill / export-bars lay nen OHLC tu MT5 vao kho SQLite local
(xem docs/history-store.md); tren may khong co MT5 thi bao loi sach.
"""
import argparse
import csv
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .backtest import (
    compare_strategies,
    format_backtest_report,
    format_strategy_comparison,
    format_sweep_report,
    format_walk_forward_report,
    run_backtest,
    run_backtest_from_history,
    run_walk_forward,
    run_walk_forward_from_history,
    sweep_params,
)
from . import audit as audit_mod
from .briefing import DESKS as BRIEFING_DESKS
from .briefing import (
    DESK_ANALYSTS,
    _article_dict,
    _news_card,
    build_briefing,
    cmd_briefing,
)
from .newsfeed import NewsCardStore
from . import evaluator as evaluator_mod
from . import killswitch
from . import telegram as telegram_mod
from .data.csv_import import import_csv_bars
from .config import load_config
from .i18n import ensure_utf8_output, term, tprint
from .data.feeds import SimulatedFeed
from .data.history import HistoryStore
from .data.multitimeframe import configured_stack, parse_timeframes
from .data.news import format_news_report, run_news
from .data.providers import build_feed
from .decisions import log_decision
from .execution import (
    account_gate,
    account_is_demo,
    check_symbols_available,
    warn_non_demo_accepted,
)
from .muse_browser import (
    DEFAULT_WAIT_MIN,
    MuseBrowserError,
    install_playwright,
    send_briefing,
    wait_for_verdict,
)
from .muse_auto import cmd_muse_auto
from .live import (
    _filter_live_symbols,
    _maybe_send_alert,
    load_guard_and_positions,
    process_symbol,
    reconcile_symbol_positions,
    resolve_live_capital,
    risk_pct_for_symbol,
    run_live_cycle,
    run_live_loop,
    save_guard_and_positions,
    split_desk_capital,
    symbol_schedule,
    desk_start_offset,
    test_mode_enabled,
    use_demo_balance,
)
from .portfolio import Portfolio
from .posts import cmd_publish_post
from .report import build_report, format_report
from .signals import format_signal_line, generate_signals
from .strategies import STRATEGIES, build_strategies, build_strategy
from .synthesis import cmd_synthesize, cmd_verdict
from .dpapi import cmd_forget_github_token, cmd_forget_password
from .verdict_auto import (
    cmd_verdict_pull,
    cmd_verdict_pull_all,
    cmd_verdict_watch,
)


def _mt5_context(cfg, desk, symbol=None, mt5_module=None):
    """Tao MT5Feed + thong tin tai khoan; tra (feed, account_info, server)."""
    from .data.mt5_feed import load_mt5

    mt5 = load_mt5(mt5_module)
    feed = build_feed(cfg, desk, symbol=symbol, mt5_module=mt5_module)
    if not hasattr(feed, "account_info"):
        # Provider 'simulated' (SimulatedFeed) khong co tai khoan MT5 —
        # bao ValueError ro rang (vong dry-run catch ValueError) thay vi
        # AttributeError traceback (muc 96).
        raise ValueError(
            "data.provider is 'simulated' — mt5-dry-run/mt5-trade need a "
            "real MT5 feed; set data.provider: mt5 in config.yaml."
        )
    account = feed.account_info()
    server = (cfg.get("mt5") or {}).get("server") or ""
    return feed, mt5, account, server


def cmd_telegram_test(cfg):
    """Gui 1 tin nhan thu qua Telegram. Tra 0 neu gui duoc, 1 neu khong.

    Kiem tra tung muc truoc khi gui de bao ro thieu cai gi (chua bat
    enabled / thieu token / thieu chat_id) thay vi bao loi chung chung.
    """
    status = telegram_mod.setup_status(cfg)
    if not status["ready"]:
        tprint("term.cli.tg_not_ready", cfg)
        for item in status["missing"]:
            print(f"  - {item}")
        tprint("term.cli.tg_guide", cfg)
        return 1
    ok = telegram_mod.send_message(
        telegram_mod.format_test_message(cfg=cfg, lang="en"), cfg=cfg)
    if ok:
        tprint("term.cli.tg_test_ok", cfg)
        return 0
    tprint("term.cli.tg_test_fail", cfg)
    return 1


def _pr_float(value, default=0.0):
    """float(value) an toan cho bao cao rui ro danh muc (None / chuoi
    loi thi ve default — bao cao khong bao gio crash vi 1 con so)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def format_portfolio_risk_alert(rep):
    """Tin canh bao Telegram khi rui ro danh muc vuot gioi han (v1:
    chi bao cao — KHONG chan lenh).

    English (rule 68 — Telegram is always English), gom: VaR 95%
    (3 cach tinh) so voi gioi han, stress te nhat + P&L cua no,
    component VaR lon nhat. Chi goi khi da xac dinh co vuot gioi han
    (cmd_portfolio_risk kiem tra truoc).
    """
    var = rep.get("var") or {}
    stress = rep.get("stress") or []
    comp = rep.get("component_var") or []
    worst = (min(stress, key=lambda s: _pr_float(s.get("pnl_usd")))
             if stress else None)
    top = (max(comp, key=lambda c: _pr_float(c.get("var_usd")))
           if comp else None)
    lines = ["DiamondX10 PORTFOLIO RISK WARNING"]
    lines.append(
        f"VaR 95%: parametric {_pr_float(var.get('parametric_95')):.2f} "
        f"USD | historical {_pr_float(var.get('historical_95')):.2f} USD | "
        f"Monte Carlo {_pr_float(var.get('mc_95')):.2f} USD")
    lines.append(
        f"VaR limit: {_pr_float(var.get('limit_usd')):.2f} USD "
        f"({_pr_float(var.get('limit_pct')):g}% of fund capital)"
        + (" — LIMIT BREACHED" if var.get("breached") else ""))
    if worst is not None:
        lines.append(
            f"Worst stress: {worst.get('name')} — "
            f"P&L {_pr_float(worst.get('pnl_usd')):+.2f} USD "
            f"({_pr_float(worst.get('pnl_pct')):+.2f}%)"
            + (" — DRAWDOWN BREACHED" if worst.get("breaches_drawdown")
               else ""))
    if top is not None:
        lines.append(
            f"Largest component VaR: {top.get('symbol')} "
            f"({top.get('desk')}) {_pr_float(top.get('var_usd')):.2f} "
            f"USD ({_pr_float(top.get('share_pct')):.1f}%)")
    lines.append(
        f"Equity: {_pr_float(rep.get('equity_usd')):.2f} USD | "
        f"Open positions: {len(rep.get('exposures') or [])}")
    return "\n".join(lines)


def cmd_portfolio_risk(cfg, mc_paths=None, horizon_days=None, demo=False,
                       alert=False, *, store=None):
    """Lenh CLI `portfolio-risk`: bao cao VaR / Monte Carlo / stress
    cua danh muc dang mo (v1: CHI BAO CAO + canh bao — khong chan lenh,
    khong dat lenh).

    Tra 0 tru khi loi cau hinh (tra 1, khong traceback). Khong co vi
    the mo (va khong --demo) thi in trang thai rong, tra 0. Thieu kho
    lich su / vi the thi ha cap ve trang thai rong, khong traceback.
    --alert chi gui 1 tin Telegram khi vuot gioi han (var.breached
    hoac stress vuot drawdown); gui loi thi chi in canh bao, khong
    crash lenh. store: diem tiem kho lich su cho test (mac dinh mo
    theo config).
    """
    try:
        from .portfolio_risk import (
            build_portfolio_risk_report,
            format_portfolio_risk_report,
            validate_portfolio_risk_config,
        )
    except ImportError as exc:
        tprint("term.cli.portrisk_no_module", cfg, exc=exc)
        return 1
    if mc_paths is not None and int(mc_paths) <= 0:
        tprint("term.cli.portrisk_mc_bad", cfg, value=mc_paths)
        return 1
    if horizon_days is not None and int(horizon_days) <= 0:
        tprint("term.cli.portrisk_horizon_bad", cfg, value=horizon_days)
        return 1
    try:
        validate_portfolio_risk_config(cfg)
    except ValueError as exc:
        tprint("term.cli.portrisk_config_error", cfg, exc=exc)
        return 1
    own_store = store is None
    if own_store:
        try:
            store = _history_store(cfg)
        except Exception as exc:  # noqa: BLE001 — khong co kho thi bao cao rong
            tprint("term.cli.portrisk_history_warn", cfg, exc=exc)
            store = None
    try:
        rep = build_portfolio_risk_report(
            cfg, mc_paths=mc_paths, horizon_days=horizon_days,
            demo=demo, store=store)
    except ValueError as exc:
        tprint("term.cli.error", cfg, exc=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
        tprint("term.cli.portrisk_calc_error", cfg, exc=exc)
        return 0
    finally:
        if own_store and store is not None:
            close = getattr(store, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong kho loi thi thoi
                    pass
    print(format_portfolio_risk_report(rep))
    if alert:
        var = rep.get("var") or {}
        stress = rep.get("stress") or []
        breached = bool(var.get("breached")) or any(
            s.get("breaches_drawdown") for s in stress)
        if breached:
            try:
                ok = telegram_mod.send_message(
                    format_portfolio_risk_alert(rep), cfg=cfg)
            except Exception as exc:  # noqa: BLE001 — canh bao khong bao gio crash lenh
                tprint("term.cli.portrisk_alert_send_warn", cfg, exc=exc)
                return 0
            if ok:
                tprint("term.cli.portrisk_alert_sent", cfg)
            else:
                tprint("term.cli.portrisk_alert_failed", cfg)
    return 0


def cmd_portfolio_optimize(cfg, method=None, days=None, demo=False,
                           out=None, *, store=None):
    """Lenh CLI `portfolio-optimize`: toi uu hoa phan bo von
    (min-variance / max-Sharpe / risk-parity, quy tac 71).

    CHI DE XUAT — chi in bao cao + (neu --out) ghi JSON; khong dat
    lenh, khong sua vi the. Tra 0 neu toi uu duoc it nhat 1 phuong
    phap; tra 1 (khong traceback) neu loi cau hinh hoac thieu lich
    su gia (chay `backfill` truoc hoac dung --demo de chay thu).
    store: diem tiem kho lich su cho test (mac dinh mo theo config).
    """
    import json

    try:
        from .optimizer import (
            build_optimization_report,
            format_optimization_report,
            validate_optimization_config,
        )
    except ImportError as exc:
        tprint("term.cli.opt_no_module", cfg, exc=exc)
        return 1
    try:
        validate_optimization_config(cfg)
    except ValueError as exc:
        tprint("term.cli.opt_config_error", cfg, exc=exc)
        return 1
    methods = None
    if method is not None and method != "all":
        methods = [method]
    own_store = store is None and not demo
    if own_store:
        try:
            store = _history_store(cfg)
        except Exception as exc:  # noqa: BLE001 — khong co kho thi bao loi ro
            tprint("term.cli.opt_history_warn", cfg, exc=exc)
            store = None
    try:
        rep = build_optimization_report(
            cfg, methods=methods, days=days, demo=demo, store=store)
    except ValueError as exc:
        tprint("term.cli.opt_no_history", cfg, exc=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
        tprint("term.cli.opt_calc_error", cfg, exc=exc)
        return 1
    finally:
        if own_store and store is not None:
            close = getattr(store, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong kho loi thi thoi
                    pass
    print(format_optimization_report(rep))
    if out is not None:
        try:
            path = Path(out)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(rep, indent=2, ensure_ascii=False),
                            encoding="utf-8")
            tprint("term.cli.opt_saved", cfg, path=path)
        except OSError as exc:
            tprint("term.cli.opt_save_error", cfg, exc=exc)
            return 1
    return 0


def cmd_evaluate_signals(cfg, outcomes=None, evaluated=None, window=None,
                         *, store=None):
    """Lenh CLI `evaluate-signals`: danh gia ket qua tin hieu da ghi.

    Tra 0 neu danh gia duoc it nhat 1 ban ghi moi, hoac neu tat ca ban
    ghi da duoc danh gia truoc do; tra 1 (khong traceback) neu khong co
    gi de danh gia (thieu / rong file ket qua) hoac khong co bar lich su
    nao cho cac tin hieu can danh gia (chay `backfill` truoc). store:
    diem tiem kho lich su cho test (mac dinh mo theo config).
    """
    from .evaluator import DEFAULT_EVALUATED, DEFAULT_OUTCOMES
    outcomes_path = (Path(outcomes) if outcomes is not None
                     else DEFAULT_OUTCOMES)
    evaluated_path = (Path(evaluated) if evaluated is not None
                      else DEFAULT_EVALUATED)
    if (not outcomes_path.exists()
            or outcomes_path.stat().st_size == 0):
        tprint("term.cli.eval_no_file", cfg, path=outcomes_path)
        return 1
    own_store = store is None
    if own_store:
        store = _history_store(cfg)
    try:
        summary = evaluator_mod.evaluate(
            outcomes_path, store, cfg, evaluated_path=evaluated_path,
            window_bars=window)
    finally:
        if own_store:
            close = getattr(store, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong kho loi thi thoi
                    pass
    tprint("term.cli.eval_summary", cfg, evaluated=summary['evaluated'], skipped_already=summary['skipped_already'], skipped_no_bars=summary['skipped_no_bars'], skipped_bad=summary['skipped_bad'], wins=summary['wins'], losses=summary['losses'], timeouts=summary['timeouts'], path=evaluated_path)
    if summary["evaluated"] > 0:
        return 0
    if (summary["skipped_already"] > 0
            and summary["skipped_no_bars"] == 0
            and summary["skipped_bad"] == 0):
        return 0
    if summary["skipped_no_bars"] > 0:
        tprint("term.cli.eval_no_bars", cfg)
    else:
        tprint("term.cli.eval_none", cfg)
    return 1


def cmd_ta_review(cfg, evaluated=None, proposals=None, no_proposals=False,
                  apply_path=None, *, confirm=None):
    """Lenh CLI `ta-review`: bao cao bai hoc + de xuat tinh chinh TA.

    Tra 0 khi in duoc bao cao (va ghi file de xuat neu khong
    --no-proposals); tra 1 (khong traceback) khi file da danh gia
    thieu / rong / khong co ban ghi nao. Che do --apply thi khong
    can file da danh gia: in diff, hoi go chu "APPLY" roi moi doi
    config.yaml LOCAL. confirm: diem tiem cho test — truyen
    "APPLY" de ap ma khong hoi; None thi hoi qua input().
    """
    from .ta_review import (
        DEFAULT_EVALUATED,
        apply_proposals,
        format_report,
        load_evaluated_records,
        propose,
        review,
        write_proposals,
    )
    if apply_path is not None:
        try:
            changed, skipped = apply_proposals(
                apply_path, Path("config.yaml"), confirm=confirm)
        except (ValueError, FileNotFoundError, OSError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        if changed:
            tprint("term.cli.tareview_applied", cfg, n=len(changed))
            return 0
        tprint("term.cli.tareview_no_change", cfg)
        return 1 if not skipped else 0
    evaluated_path = (Path(evaluated) if evaluated is not None
                      else DEFAULT_EVALUATED)
    if (not evaluated_path.exists()
            or evaluated_path.stat().st_size == 0):
        tprint("term.cli.tareview_no_file", cfg, path=evaluated_path)
        return 1
    try:
        records, bad_lines = load_evaluated_records(evaluated_path)
    except OSError as exc:
        tprint("term.cli.tareview_read_error", cfg, exc=exc)
        return 1
    if not records:
        tprint("term.cli.tareview_no_records", cfg)
        return 1
    if bad_lines:
        tprint("term.cli.tareview_bad_lines", cfg, n=bad_lines)
    report = review(records, cfg)
    print(format_report(report))
    if no_proposals:
        return 0
    proposals_list = propose(report, records, cfg)
    if proposals is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
        proposals = (Path("decisions")
                     / f"ta-tuning-proposals-{stamp}.yaml")
    proposals_path = Path(proposals)
    write_proposals(proposals_list, proposals_path)
    tprint("term.cli.tareview_proposals_header", cfg, n=len(proposals_list), path=proposals_path)
    for proposal in proposals_list:
        oos = proposal.get("oos_validation") or {}
        status = (term("term.cli.tareview_oos_ok", cfg)
                  if oos.get("validated")
                  else term("term.cli.tareview_oos_no", cfg))
        tprint("term.cli.tareview_proposal", cfg, symbol=proposal['symbol'], param=proposal['param_or_rule'], current=proposal.get('current_value'), proposed=proposal.get('proposed_value'), status=status)
    return 0


def cmd_muse_setup(cfg=None):
    """Cai Playwright + Chromium cho lenh muse-send. Tra 0 neu xong,
    1 neu cai that (in huong dan, khong traceback).

    Cach cai TAY: chay lenh nay de (re)install. Quickstart cung goi
    helper dung chung (ensure_muse_browser_ready trong muse_browser)
    o buoc 1 de dam bao Playwright + Chromium san sang truoc khi
    chay muse-auto; lenh nay van la cach cai lai bang tay. Cai dat
    thuc te nam o muse_browser.install_playwright (lenh nay chi in
    dong mo dau roi goi no) de CLI va quickstart dung chung 1 ban
    cai dat, output giong het nhu cu.
    """
    tprint("term.cli.muse_setup_start", cfg)
    return 0 if install_playwright(cfg=cfg) else 1


def cmd_ai_setup():
    """Cai torch CPU + numpy + pandas cho mo hinh AI (lenh ai-setup).

    Giong cmd_muse_setup: cai dat that nam o ai/model.py
    (install_torch), lenh nay chi goi no. Tra 0 neu xong, 1 neu
    cai that (khong traceback). Khong nam trong requirements.txt,
    quickstart KHONG tu cai.
    """
    from .ai.model import install_torch
    return 0 if install_torch() else 1


def _ai_symbols(cfg, symbol, all_symbols):
    """Symbol cho ai-train / ai-tune: --symbol > --all > loi sach.

    --all chi chay cac symbol AI tap trung (ai.symbols trong
    config, mac dinh EURUSD + XAUUSD — quyet dinh cua Phu
    2026-11-30); --symbol rieng van train/tune bat ky symbol nao.
    """
    if symbol:
        return [symbol]
    if all_symbols:
        from .ai.model import resolve_ai_symbols
        return resolve_ai_symbols(cfg)
    tprint("term.cli.ai_no_symbol", cfg)
    return None


def cmd_ai_train(cfg, symbol=None, all_symbols=False, days=90, epochs=50,
                 source="history", no_promote=False, models_dir=None,
                 model=None, seed=42):
    """Lenh CLI `ai-train`: train mo hinh outcome GRU cho 1 symbol
    hoac tat ca symbol (mo hinh hoc P(ket qua | context, params)
    de chinh tham so TA — xem docs/ai-ta-model.md).

    Tra 0 neu train xong it nhat 1 symbol, 1 neu torch chua cai
    (huong ve ai-setup, khong traceback), khong co bar, hoac
    symbol nao loi. Moi symbol in bao cao OOS + ket qua gate.
    models_dir: diem tiem cho test (None = config ai.models_dir).
    """
    from .ai.model import TorchNotAvailable
    from .ai.train import format_report, train as train_model
    symbols = _ai_symbols(cfg, symbol, all_symbols)
    if symbols is None:
        return 1
    if all_symbols:
        print("AI chi train cac symbol focus: %s (ai.symbols trong "
              "config)" % ", ".join(symbols))
    failed = 0
    for sym in symbols:
        try:
            report = train_model(cfg, sym, days=days, epochs=epochs,
                                 source=source, promote=not no_promote,
                                 models_dir=models_dir,
                                 model_kind=model or "gru", seed=seed)
        except TorchNotAvailable as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
            tprint("term.cli.ai_symbol_error", cfg, sym=sym, exc=exc)
            failed += 1
            continue
        print(format_report(report))
    if failed:
        tprint("term.cli.ai_train_failed", cfg, failed=failed, total=len(symbols))
        return 1
    return 0


def cmd_stacking_fit(cfg, symbol=None, days=365, stride=2,
                     seeds="42,1,2", epochs=50, source="history",
                     models_dir=None, meta_l2=1.0, meta_features=None,
                     save_probs=None):
    """Lenh CLI `stacking-fit`: fit meta-model stacking cho 1
    symbol — train base linear/MLP trong bo nho + fit meta tren
    VAL + quet nguong tren TEST. Chi ghi bao cao JSON + sidecar
    meta JSON; KHONG ghi file .pt (xem ai/stacking.py).

    Tra 0 neu fit xong, 1 neu torch chua cai, seed sai, hoac
    khong du du lieu. Mac dinh symbol XAUUSD (symbol duy nhat
    stacking thang quy tac).
    """
    from .ai.model import TorchNotAvailable
    from .ai.stacking import (
        _parse_meta_features, fit_stacking, format_stacking_report)
    sym = symbol or "XAUUSD"
    try:
        seed_list = tuple(int(s) for s in str(seeds).split(",")
                          if str(s).strip())
        if not seed_list:
            raise ValueError("danh sach seed rong")
    except ValueError:
        print("Seed khong hop le (vd --seeds 42,1,2): %r" % (seeds,))
        return 1
    try:
        meta_idx = _parse_meta_features(meta_features)
        meta_l2_f = float(meta_l2)
        if meta_l2_f <= 0:
            raise ValueError("meta-l2 phai > 0")
    except ValueError as exc:
        print(f"Tham so meta khong hop le: {exc}")
        return 1
    try:
        report = fit_stacking(cfg, sym, days=days, stride=stride,
                              seeds=seed_list, epochs=epochs,
                              source=source, models_dir=models_dir,
                              meta_l2=meta_l2_f,
                              meta_feature_idx=meta_idx,
                              save_probs_dir=save_probs)
    except TorchNotAvailable as exc:
        tprint("term.cli.error", cfg, exc=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
        tprint("term.cli.ai_symbol_error", cfg, sym=sym, exc=exc)
        return 1
    print(format_stacking_report(report))
    return 0


def cmd_ai_tune(cfg, symbol=None, all_symbols=False, days=90,
                source="history", top_k=3, rank_bars=2000, min_trades=5,
                min_oos_n=None, models_dir=None):
    """Lenh CLI `ai-tune`: xep hang bo tham so ung vien bang mo
    hinh outcome -> kiem chung OOS walk-forward -> ghi de xuat
    (chi ung vien QUA kiem chung) ra file ta-tuning-proposals.

    Can mo hinh da train (chay ai-train truoc); thieu file mo hinh
    thi bao loi sach. KHONG BAO GIO tu doi config — de xuat ap
    bang `ta-review --apply` (go APPLY). Tra 0 neu chay xong it
    nhat 1 symbol (ke ca khi khong co de xuat nao), 1 neu loi.
    models_dir: diem tiem cho test (None = config ai.models_dir).
    """
    from .ai.model import (
        TorchNotAvailable,
        load_model,
        model_paths,
        resolve_models_dir,
    )
    from .ai.tune import load_history_bars, load_peer_bars, tune_symbol
    symbols = _ai_symbols(cfg, symbol, all_symbols)
    if symbols is None:
        return 1
    failed = 0
    models_dir = resolve_models_dir(cfg, models_dir)
    for sym in symbols:
        pt_path, json_path = model_paths(sym, models_dir)
        if not pt_path.exists() or not json_path.exists():
            tprint("term.cli.ai_no_model", cfg, sym=sym)
            failed += 1
            continue
        try:
            model, sidecar = load_model(pt_path, json_path)
            bars = load_history_bars(cfg, sym, days=days, source=source)
            peer_bars = load_peer_bars(cfg, sym, days=days,
                                       source=source)
            report = tune_symbol(
                cfg, sym, bars, model, sidecar, top_k=top_k,
                rank_bars=rank_bars, min_trades=min_trades,
                min_oos_n=min_oos_n, peer_bars=peer_bars)
        except TorchNotAvailable as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
            tprint("term.cli.ai_symbol_error", cfg, sym=sym, exc=exc)
            failed += 1
            continue
        tprint("term.cli.ai_tune_header", cfg, sym=sym)
        for row in report["ranked"]:
            tprint("term.cli.ai_tune_ranked", cfg, candidate=row['candidate'], rate=f"{row['mean_p_tp']:.1%}", n=row['n_windows'])
        for row in report["filtered"]:
            tprint("term.cli.ai_tune_filtered", cfg, candidate=row['candidate'], reason=row.get('filter_reason'))
        for row in report["rejected"]:
            tprint("term.cli.ai_tune_rejected", cfg, candidate=row['candidate'], reason=row.get('reject_reason'))
        if report["proposals"]:
            tprint("term.cli.ai_tune_proposals", cfg, n=len(report['proposals']), path=report['proposals_path'])
        else:
            tprint("term.cli.ai_tune_no_proposals", cfg)
    if failed:
        tprint("term.cli.ai_tune_failed", cfg, failed=failed, total=len(symbols))
        return 1
    return 0


def _cmd_news(cfg, desk=None, days=2, include_seen=False, *, fetcher=None,
              news_card_store=None, store=None):
    """Lenh CLI `news`: lay tin thi truong theo desk, in bao cao.

    Tra 0 neu xong, 1 neu chua cau hinh nguon tin. Tin lay ve duoc
    dang luon len feed tin (NewsCardStore.publish_cards; desk = desk
    da chon, hoac desk dau tien trong desk_tags cua tin neu lay tat
    ca desk; tin da co the roi thi dedupe bo qua). Dang the loi thi
    chi in canh bao, khong lam hong bao cao. fetcher / store /
    news_card_store: diem tiem cho test.
    """
    news_cfg = cfg.get("news") or {}
    if not (news_cfg.get("sources") or []):
        tprint("term.cli.news_no_sources", cfg)
        return 1
    result = run_news(news_cfg, desk=desk, max_age_days=days,
                      fetcher=fetcher, store=store,
                      include_seen=include_seen)
    print(format_news_report(result, desk=desk))
    try:
        store = (news_card_store if news_card_store is not None
                 else NewsCardStore())
        created_utc = datetime.now(timezone.utc).isoformat()
        cards = []
        for article in result.get("articles") or []:
            art_desk = desk
            if art_desk is None:
                tags = list(getattr(article, "desk_tags", []) or [])
                art_desk = tags[0] if tags else "forex"
            analyst = DESK_ANALYSTS.get(art_desk, art_desk)
            cards.append(_news_card(_article_dict(article), art_desk,
                                    analyst, created_utc))
        if cards:
            store.publish_cards(cards)
    except Exception as exc:  # noqa: BLE001 — dang the loi thi bao, khong hong bao cao
        tprint("term.cli.news_publish_warn", cfg, exc=exc)
    return 0


def cmd_muse_send(cfg, file, prompt=None, headless=None, wait_min=None,
                  no_wait=False, *, driver=None):
    """Gui briefing len chat Muse, mac dinh doi verdict roi luu.

    Tra 0 chi khi verdict da luu, hoac --no-wait ma gui thanh cong;
    tra 1 neu gui that / het thoi gian cho verdict (in ly do +
    huong dan fallback tay). driver: diem tiem trinh duyet cho test.
    """
    path = Path(file)
    if not path.exists():
        tprint("term.muse.file_not_found", cfg, file=file)
        return 1
    try:
        result = send_briefing(str(path), cfg, prompt=prompt,
                               headless=headless, driver=driver)
    except MuseBrowserError as exc:
        tprint("term.cli.error", cfg, exc=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
        tprint("term.cli.briefing_build_error", cfg, exc=exc)
        return 1
    if not result.get("sent"):
        tprint("term.cli.error", cfg, exc=result.get('message') or term("term.muse.send_failed_default", cfg))
        return 1
    tprint("term.muse.sent_ok_plain", cfg, message=result.get('message'), url=result.get('url') or '')
    if no_wait:
        tprint("term.muse.no_wait", cfg)
        return 0
    muse_cfg = (cfg or {}).get("muse") or {}
    wait = (int(wait_min) if wait_min is not None
            else int(muse_cfg.get("wait_min") or DEFAULT_WAIT_MIN))
    tprint("term.muse.wait_verdict", cfg, wait=wait)
    verdict = wait_for_verdict(cfg, timeout_min=wait, driver=driver)
    if verdict is None:
        tprint("term.muse.verdict_not_saved", cfg)
        return 1
    # wait_for_verdict da luu verdict; gan nhan dinh tac dong tung
    # tin cua no len the tin (CHI hien thi tren feed tin, KHONG gui
    # Telegram o day — Telegram chi qua duong dang bai
    # `synthesize --publish`).
    if verdict.get("news_impacts"):
        try:
            matched = NewsCardStore().attach_impacts(
                verdict["news_impacts"], verdict["created_utc"])
            if matched:
                tprint("term.muse.impacts_attached", cfg, matched=matched)
        except Exception as exc:  # noqa: BLE001 — gan the loi thi bao, khong hong verdict
            tprint("term.muse.impacts_attach_warn", cfg, exc=exc)
    tprint("term.muse.verdict_saved", cfg, desk=verdict['desk'], direction=verdict['direction'], confidence=f"{verdict['confidence']:g}")
    return 0


def _cmd_briefing_send(cfg, desk="forex", days=3, all_desks=False, *,
                       driver=None):
    """`briefing --send`: tao briefing nhu binh thuong roi gui tung
    file len chat Muse. File briefing da ghi xong truoc khi gui; neu
    gui that thi in ly do, noi ro file da ghi, tra 1."""
    desks = list(BRIEFING_DESKS) if all_desks else [desk]
    try:
        results = [build_briefing(cfg, d, days) for d in desks]
    except (ValueError, ImportError, ConnectionError, OSError) as exc:
        tprint("term.cli.error", cfg, exc=exc)
        return 1
    except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
        tprint("term.cli.briefing_build_error", cfg, exc=exc)
        return 1
    for result in results:
        tprint("term.cli.briefing_ok", cfg, desk=result['desk'], analyst=result['analyst'])
        tprint("term.cli.briefing_md", cfg, path=result['md_path'])
        tprint("term.cli.briefing_json", cfg, path=result['json_path'])
    for result in results:
        try:
            sent = send_briefing(result["md_path"], cfg, driver=driver)
        except MuseBrowserError as exc:
            tprint("term.cli.briefing_send_error", cfg, desk=result['desk'], exc=exc)
            tprint("term.cli.briefing_file_note_cmd", cfg, path=result['md_path'])
            return 1
        except Exception as exc:  # noqa: BLE001 — lenh CLI khong traceback
            tprint("term.cli.briefing_send_error", cfg, desk=result['desk'], exc=exc)
            tprint("term.cli.briefing_file_note", cfg)
            return 1
        if not sent.get("sent"):
            tprint("term.cli.briefing_send_error", cfg, desk=result['desk'], exc=sent.get('message'))
            tprint("term.cli.briefing_file_note_cmd", cfg, path=result['md_path'])
            return 1
        tprint("term.cli.briefing_sent", cfg, desk=result['desk'], url=sent.get('url') or '')
    return 0


def _desk_symbols(cfg, desk, symbol):
    """Tat ca symbol cua desk; --symbol thi chi lay 1 symbol do."""
    if symbol:
        return [symbol]
    symbols = (cfg.get("data", {}).get("symbols", {}) or {}).get(desk) or []
    if not symbols:
        raise ValueError(f"Chua cau hinh symbol cho desk {desk!r} trong config.yaml")
    return list(symbols)


# --- Phase A: kho nen OHLC local (SQLite) + backfill/export ---

# Khung nen backfill/export ho tro (it nhat M15, H1, D1 — Phase A).
SUPPORTED_TIMEFRAMES = {"M1", "M5", "M15", "H1", "D1"}
TIMEFRAME_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "D1": 1440}
DEFAULT_HISTORY = {"db_path": "data/history.db",
                   "default_timeframe": "M15", "backfill_days": 365}
# backfill_days = 365 (1 nam gan nhat — quy tac 72, doi tu 1460
# -> 730 -> 365 ngay 2026-11-30). Xem config.example.yaml
# history.backfill_days.
# Thu muc xuat CSV mac dinh (goc repo, da gitignore).
DEFAULT_EXPORT_DIR = Path(__file__).resolve().parents[2] / "data" / "exports"


def _history_cfg(cfg):
    """Muc `history:` trong config, gop voi mac dinh Phase A."""
    merged = dict(DEFAULT_HISTORY)
    merged.update((cfg or {}).get("history") or {})
    return merged


def _history_store(cfg):
    """Mo kho nen theo config (history.db_path, mac dinh data/history.db)."""
    return HistoryStore(_history_cfg(cfg).get("db_path")
                        or DEFAULT_HISTORY["db_path"])


def _load_bars_by_symbol(cfg, desk, symbols, timeframe):
    """Doc bar that cua cac symbol tu kho lich su (cho --source history)."""
    symbols = symbols or _desk_symbols(cfg, desk, None)
    out = {}
    with _history_store(cfg) as store:
        for symbol in symbols:
            bars = store.get_bars(symbol, timeframe)
            if not bars:
                raise ValueError(
                    f"Kho lich su chua co bar nao cho {symbol} ({timeframe}) — "
                    "chay backfill / import-bars truoc.")
            out[symbol] = bars
    return out


def _load_trend_bars_by_symbol(cfg, desk, symbols):
    """Doc bar trend (vd H1) cho cac symbol tu kho lich su (MTF v1).

    Dung cho compare/sweep --source history. Khong bao gio raise khi
    thieu bar trend: symbol nao thieu thi bo qua (loc HTF khong ap dung
    cho symbol do — backtest chay M15-only kem canh bao). Tra {} khi
    loc tat (thieu muc timeframes: hoac trend_enabled false).
    """
    from .multitimeframe import (
        any_trend_enabled,
        resolve_timeframes,
        trend_enabled_for,
    )

    tf_cfg = resolve_timeframes(cfg)
    symbols = symbols or _desk_symbols(cfg, desk, None)
    if not any_trend_enabled(tf_cfg, symbols):
        return {}
    out = {}
    with _history_store(cfg) as store:
        for symbol in symbols:
            if not trend_enabled_for(tf_cfg, symbol):
                continue  # ghi de tat loc cho symbol nay (muc 91)
            bars = store.get_bars(symbol, tf_cfg["trend"])
            if bars:
                out[symbol] = bars
            else:
                tprint("term.cli.mtf_history_warn", cfg, trend=tf_cfg['trend'], symbol=symbol)
    return out


def _all_symbols(cfg):
    """Tat ca symbol cua ca 4 desk, theo thu tu trong config."""
    symbols = []
    for desk_syms in ((cfg or {}).get("data", {}).get("symbols", {})
                      or {}).values():
        for s in desk_syms or []:
            if s not in symbols:
                symbols.append(s)
    return symbols


def _resolve_history_symbols(cfg, desk, symbol):
    """Symbol cho backfill/export: --symbol > --desk > tat ca desk."""
    if symbol:
        return [symbol]
    if desk:
        return _desk_symbols(cfg, desk, None)
    symbols = _all_symbols(cfg)
    if not symbols:
        raise ValueError("Chua cau hinh symbol nao trong config.yaml "
                         "(data.symbols)")
    return symbols


def _desk_for_symbol(cfg, symbol):
    """Desk chua symbol do (de lay SimulatedFeed theo desk); None neu khong co."""
    for desk, syms in ((cfg or {}).get("data", {}).get("symbols", {})
                       or {}).items():
        if symbol in (syms or []):
            return desk
    return None


def _iso_utc(epoch):
    """Epoch UTC -> ISO UTC, vd 2026-11-27T00:00:00Z (cot time cua CSV)."""
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _mt5_feed_for_symbol(cfg, symbol, mt5_module=None):
    """Tao MT5Feed cho 1 symbol, EP provider thanh 'mt5' (backfill /
    export luon lay tu MT5 that, khong phu thuoc provider trong config).

    Tren may khong co goi MetaTrader5 thi ImportError voi huong dan ro
    rang (khong traceback) — giong lenh mt5-symbols.
    """
    cfg_mt5 = dict(cfg or {})
    data_cfg = dict((cfg or {}).get("data") or {})
    data_cfg["provider"] = "mt5"
    cfg_mt5["data"] = data_cfg
    return build_feed(cfg_mt5, "forex", symbol=symbol,
                      mt5_module=mt5_module)


def _close_feed(feed):
    """Dong feed neu co close() (MT5Feed.shutdown); loi dong thi bo qua."""
    close = getattr(feed, "close", None)
    if callable(close):
        try:
            close()
        except Exception:  # noqa: BLE001 — dong feed khong duoc thi thoi
            pass


def _resolve_backfill_timeframes(cfg, args):
    """Khung nen cho backfill, theo thu tu uu tien:
    --all-timeframes > --timeframes > --timeframe > config
    (history.default_timeframe). Tra list khung (it nhat 1).
    Gia tri xau trong --timeframes thi raise ValueError neu ten no."""
    if args.all_timeframes:
        return configured_stack(cfg)
    if args.timeframes:
        return parse_timeframes(args.timeframes)
    hist = _history_cfg(cfg)
    return [args.timeframe or hist.get("default_timeframe", "M15")]


def _write_validation_log(cfg, symbols, timeframes, days, out=None):
    """Xay + ghi log kiem dinh du lieu (quy tac 72) tu kho lich su.

    Best-effort: loi thi chi in canh bao, khong doi exit code cua
    lenh goi. Tra Path da ghi hoac None neu khong ghi duoc.
    """
    try:
        from .history_validation import (
            build_history_validation_report,
            write_history_validation_report,
        )
    except ImportError as exc:
        tprint("term.cli.backfill_validation_warn", cfg, exc=exc)
        return None
    store = None
    try:
        store = _history_store(cfg)
        rep = build_history_validation_report(
            store, symbols, timeframes, days=days)
        path = write_history_validation_report(rep, path=out)
    except Exception as exc:  # noqa: BLE001 — log kiem dinh khong bao gio crash lenh
        tprint("term.cli.backfill_validation_warn", cfg, exc=exc)
        return None
    finally:
        if store is not None:
            close = getattr(store, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong kho loi thi thoi
                    pass
    tprint("term.cli.backfill_validation_saved", cfg, path=path,
           verdict=rep["overall_verdict"])
    return path


def run_backfill(cfg, symbols, timeframe, days, store=None,
                 feed_factory=None, mt5_module=None, now=None):
    """Backfill nen MT5 vao kho lich su.

    symbols: list symbol; timeframe: 'M15'/'H1'/'D1'...; days: so ngay
    gan nhat tinh den `now` (mac dinh: bay gio, UTC).
    feed_factory: ham (symbol) -> feed co bars_range(timeframe, start,
    end) — chi dung cho test (truyen feed gia); khong truyen thi dung
    MT5Feed that. Tra {"results": [...], "total_bars": int,
    "failed": int}. Loi MT5 chua cai (ImportError) thi raise de main()
    bao loi sach 1 lan; loi rieng 1 symbol (mat ket noi, symbol khong
    co) thi in LOI va chay tiep symbol khac.
    """
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError(
            f"Khung thoi gian khong ho tro: {timeframe!r} "
            f"(chon trong {sorted(SUPPORTED_TIMEFRAMES)})")
    if int(days) <= 0:
        raise ValueError(f"--days phai > 0 (nhan {days!r})")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start = now - timedelta(days=int(days))
    own_store = store is None
    store = store or _history_store(cfg)
    results, failed, total = [], 0, 0
    try:
        for symbol in symbols:
            try:
                feed = (feed_factory(symbol) if feed_factory is not None
                        else _mt5_feed_for_symbol(cfg, symbol, mt5_module))
            except ImportError:
                raise
            except (ConnectionError, ValueError) as exc:
                tprint("term.cli.symbol_error", cfg, symbol=symbol, exc=exc)
                failed += 1
                continue
            try:
                bars = feed.bars_range(timeframe, start, now)
            except (ConnectionError, ValueError) as exc:
                tprint("term.cli.symbol_error", cfg, symbol=symbol, exc=exc)
                failed += 1
                continue
            finally:
                _close_feed(feed)
            saved = store.upsert_bars(symbol, timeframe, bars)
            total += saved
            results.append({"symbol": symbol, "fetched": len(bars),
                            "saved": saved,
                            "start": bars[0]["time"] if bars else None,
                            "end": bars[-1]["time"] if bars else None})
            tprint("term.cli.backfill_symbol_done", cfg, symbol=symbol, n=len(bars), timeframe=timeframe, start=_iso_utc(start.timestamp()), end=_iso_utc(now.timestamp()), saved=saved, path=store.path)
    finally:
        if own_store:
            store.close()
    return {"results": results, "total_bars": total, "failed": failed}


def _retime_simulated_bars(bars, timeframe, end):
    """Gan lai moc thoi gian cho bar mo phong (SimulatedFeed dung
    time 0..499 khong phai epoch): bar cuoi o `end`, cac bar truoc
    cach nhau 1 khung nen. Chi dung cho export --from simulated."""
    step = TIMEFRAME_MINUTES[timeframe] * 60
    end_epoch = int(end.timestamp())
    out = []
    for i, bar in enumerate(bars):
        new_bar = dict(bar)
        new_bar["time"] = end_epoch - (len(bars) - 1 - i) * step
        new_bar.setdefault("volume", 0.0)
        out.append(new_bar)
    return out


def _write_bars_csv(path, bars):
    """Ghi 1 file CSV: cot time,open,high,low,close,volume;
    time la ISO UTC (vd 2026-11-27T00:00:00Z)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time", "open", "high", "low", "close", "volume"])
        for bar in bars:
            writer.writerow([_iso_utc(bar["time"]), bar["open"],
                             bar["high"], bar["low"], bar["close"],
                             bar.get("volume") or 0.0])


def run_export_bars(cfg, symbols, timeframe, days, out_dir, source,
                    store=None, feed_factory=None, mt5_module=None,
                    now=None):
    """Xuat nen ra CSV, 1 file / symbol: {SYMBOL}_{TIMEFRAME}.csv.

    source: 'store' (mac dinh — lay tu kho; symbol nao chua co bar
    trong kho thi thu keo tu MT5 live roi luu vao kho), 'mt5' (luon
    keo tu MT5 live roi luu vao kho), 'simulated' (du lieu mo phong —
    chi khi user truyen ro, de demo/test). Tra {"results": [...],
    "failed": int}; moi ket qua ghi ro nguon du lieu (store / mt5 /
    mt5 (fallback) / simulated). ImportError (MT5 chua cai) thi raise
    khi source='mt5'; o che do store thi chi canh bao tung symbol.
    """
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError(
            f"Khung thoi gian khong ho tro: {timeframe!r} "
            f"(chon trong {sorted(SUPPORTED_TIMEFRAMES)})")
    if source not in ("store", "mt5", "simulated"):
        raise ValueError(f"--from khong hop le: {source!r} "
                         "(chon store | mt5 | simulated)")
    if int(days) <= 0:
        raise ValueError(f"--days phai > 0 (nhan {days!r})")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start = now - timedelta(days=int(days))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Chi mo kho khi can (store/mt5); --from simulated khong dong
    # den file data/history.db.
    own_store = False
    if source in ("store", "mt5") and store is None:
        store = _history_store(cfg)
        own_store = True
    results, failed = [], 0
    try:
        for symbol in symbols:
            bars, actual_source = [], source
            if source == "simulated":
                desk = _desk_for_symbol(cfg, symbol) or "forex"
                raw = SimulatedFeed(desk).bars(500)
                bars = _retime_simulated_bars(raw, timeframe, now)
            else:
                if source == "store":
                    bars = store.get_bars(symbol, timeframe, start=start,
                                          end=now)
                if source == "mt5" or not bars:
                    # 'mt5': luon keo live. 'store': kho trong thi
                    # fallback keo MT5 live 1 lan roi luu vao kho.
                    try:
                        feed = (feed_factory(symbol)
                                if feed_factory is not None
                                else _mt5_feed_for_symbol(cfg, symbol,
                                                          mt5_module))
                    except ImportError:
                        if source == "mt5":
                            raise
                        tprint("term.cli.export_no_mt5_warn", cfg, symbol=symbol)
                        failed += 1
                        continue
                    except (ConnectionError, ValueError) as exc:
                        tprint("term.cli.export_error_warn", cfg, symbol=symbol, exc=exc)
                        failed += 1
                        continue
                    try:
                        bars = feed.bars_range(timeframe, start, now)
                    except (ConnectionError, ValueError) as exc:
                        tprint("term.cli.export_error_warn", cfg, symbol=symbol, exc=exc)
                        failed += 1
                        continue
                    finally:
                        _close_feed(feed)
                    store.upsert_bars(symbol, timeframe, bars)
                    actual_source = ("mt5" if source == "mt5"
                                     else "mt5 (fallback)")
            if not bars:
                tprint("term.cli.export_no_bars_warn", cfg, symbol=symbol)
                failed += 1
                continue
            path = out / f"{symbol}_{timeframe}.csv"
            _write_bars_csv(path, bars)
            results.append({"symbol": symbol, "bars": len(bars),
                            "start": bars[0]["time"], "end": bars[-1]["time"],
                            "source": actual_source, "path": str(path)})
            tprint("term.cli.export_done", cfg, symbol=symbol, n=len(bars), timeframe=timeframe, start=_iso_utc(bars[0]['time']), end=_iso_utc(bars[-1]['time']), source=actual_source, path=path)
    finally:
        if own_store:
            store.close()
    return {"results": results, "failed": failed}


def stop_and_target(entry, action, sl_pct, tp_pct):
    """Tinh stop loss va take profit theo % gia vao.
    BUY: SL duoi gia, TP tren gia. SELL: nguoc lai. Tra (sl, tp)."""
    if action == "BUY":
        return entry * (1 - sl_pct), entry * (1 + tp_pct)
    return entry * (1 + sl_pct), entry * (1 - tp_pct)


# --- Phase 4: risk enforcement (drawdown, margin, no-trade) ---
# Cai dat that nam o live.py (de ca lenh mt5-trade va vong lap live dung
# chung 1 duong xu ly); day chi la ten goi cu giu cho code cu.
# split_desk_capital / risk_pct_for_symbol cung import tu live.py o tren.


def _load_guard_and_positions(cfg, fund_total=None, desk_capitals=None):
    """Doc trang thai von/vi the (xem live.load_guard_and_positions)."""
    return load_guard_and_positions(cfg, fund_total=fund_total,
                                    desk_capitals=desk_capitals)


def _save_guard_and_positions(guard, positions):
    save_guard_and_positions(guard, positions)


def _reconcile_for_symbol(cfg, desk, symbol, bars, strat, guard, positions,
                          mt5, manager):
    """Doi chieu vi the mo (xem live.reconcile_symbol_positions)."""
    return reconcile_symbol_positions(cfg, desk, symbol, bars, strat, guard,
                                      positions, mt5, manager)


def _parse_backtest_date(value, name):
    """Ngay --from/--to (YYYY-MM-DD, hoac ISO datetime) -> epoch UTC.

    Ngay don: --from lay 00:00:00 UTC dau ngay, --to lay 23:59:59 UTC
    cuoi ngay (bao ca bar M15 23:45 cua ngay do). Sai dinh dang thi
    ValueError de main() in ERROR va tra 1.
    """
    text = (value or "").strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(
                f"--{name} khong hop le: {value!r} "
                "(dung YYYY-MM-DD, vd 2026-10-01)") from None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    day = datetime(parsed.year, parsed.month, parsed.day,
                   tzinfo=timezone.utc)
    if name == "from":
        return int(day.timestamp())
    return int((day + timedelta(days=1)).timestamp()) - 1


def main(argv=None):
    # Windows: stdout la pipe thi locale mac dinh cp1252 — in tieng
    # Viet co dau crash UnicodeEncodeError (loi 2026-11-29). Ep UTF-8
    # truoc moi thu, ke ca parse args (xem i18n.ensure_utf8_output).
    ensure_utf8_output()
    p = argparse.ArgumentParser(prog="diamondx10")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="chay demo voi du lieu mo phong")
    b = sub.add_parser("backtest", help="backtest co P&L that (mo phong)")
    b.add_argument("--desk", default="forex")
    b.add_argument("--days", type=int, default=30)
    b.add_argument("--from", dest="from_date", default=None,
                   help="chi backtest tu ngay nay (YYYY-MM-DD, UTC) — chi "
                        "voi --source history; vd --from 2026-10-01")
    b.add_argument("--to", dest="to_date", default=None,
                   help="chi backtest den het ngay nay (YYYY-MM-DD, UTC) — "
                        "chi voi --source history; vd --to 2026-10-31")
    b.add_argument("--split", type=float, default=0.7,
                   help="ty le train cho tach in-sample/out-of-sample (mac dinh 0.7)")
    b.add_argument("--symbol", default=None,
                   help="chi backtest 1 symbol cua desk (mac dinh: tat ca)")
    b.add_argument("--strategy", default="default",
                   help="chien luoc: default (quy tac chung da chot) | "
                        "donchian (breakout Donchian, CHI DE SO SANH)")
    b.add_argument("--walk-forward", action="store_true",
                   help="kiem dinh walk-forward: nhieu cua so train/test "
                        "lan luot thay cho 1 lan tach train/test")
    b.add_argument("--train-bars", type=int, default=30,
                   help="so bar train moi cua so walk-forward (mac dinh 30 "
                        "cho demo; kiem dinh that: --days 120 "
                        "--train-bars 60 --test-bars 20)")
    b.add_argument("--test-bars", type=int, default=10,
                   help="so bar test moi cua so walk-forward (mac dinh 10)")
    b.add_argument("--step-bars", type=int, default=10,
                   help="buoc truot giua cac cua so (mac dinh 10)")
    b.add_argument("--source", default="simulated",
                   choices=["simulated", "history"],
                   help="nguon bar: simulated (mac dinh) | history "
                        "(nen that tu kho lich su Phase A/C)")
    b.add_argument("--timeframe", default="M15",
                   help="khung nen khi --source history (mac dinh M15)")
    b.add_argument("--config", default=None, metavar="PATH",
                   help="doc config tu file nay thay cho config.yaml "
                        "(vd config.ftmo1.yaml de kiem chung rule "
                        "XA-M1.FTMO1 — v63); file khong ton tai thi "
                        "bao loi, KHONG am tham roi ve config mac dinh")
    c = sub.add_parser("compare",
                       help="so sanh chien luoc bang walk-forward, "
                            "chi tinh OOS (mo phong)")
    c.add_argument("--desk", default="forex")
    c.add_argument("--strategies", nargs="+", default=["default", "donchian"],
                   help="ten chien luoc trong registry (mac dinh: "
                        "default donchian)")
    c.add_argument("--days", type=int, default=120)
    c.add_argument("--symbol", default=None)
    c.add_argument("--train-bars", type=int, default=60)
    c.add_argument("--test-bars", type=int, default=20)
    c.add_argument("--step-bars", type=int, default=20)
    c.add_argument("--source", default="simulated",
                   choices=["simulated", "history"],
                   help="nguon bar: simulated (mac dinh) | history "
                        "(nen that tu kho lich su)")
    c.add_argument("--timeframe", default="M15",
                   help="khung nen khi --source history (mac dinh M15)")
    w = sub.add_parser("sweep",
                       help="quet luoi tham so, xep hang CHI theo OOS "
                            "(nghien cuu, mo phong)")
    w.add_argument("--desk", default="forex")
    w.add_argument("--strategy", default="default",
                   help="chien luoc trong registry (mac dinh: default)")
    w.add_argument("--days", type=int, default=120)
    w.add_argument("--symbol", default=None)
    w.add_argument("--train-bars", type=int, default=60)
    w.add_argument("--test-bars", type=int, default=20)
    w.add_argument("--step-bars", type=int, default=20)
    w.add_argument("--source", default="simulated",
                   choices=["simulated", "history"],
                   help="nguon bar: simulated (mac dinh) | history "
                        "(nen that tu kho lich su)")
    w.add_argument("--timeframe", default="M15",
                   help="khung nen khi --source history (mac dinh M15)")
    ib = sub.add_parser("import-bars",
                        help="nhap file CSV do export-bars xuat vao kho "
                             "lich su (de backtest tren du lieu that)")
    ib.add_argument("--file", required=True,
                    help="duong dan file CSV (dinh dang export-bars)")
    ib.add_argument("--symbol", required=True,
                    help="symbol cua file CSV (vd EURUSD)")
    ib.add_argument("--timeframe", default="M15")
    n = sub.add_parser("news",
                       help="lay tin thi truong theo desk (RSS, chi doc, "
                            "khong dat lenh)")
    n.add_argument("--desk", default=None,
                   help="chi lay tin desk nay (mac dinh: tat ca)")
    n.add_argument("--days", type=int, default=2,
                   help="chi lay tin trong N ngay gan nhat (mac dinh 2)")
    n.add_argument("--all", action="store_true",
                   help="hien ca tin da xem truoc do (khong loc dedup)")
    s = sub.add_parser("signals", help="in tin hieu hien tai (mo phong)")
    s.add_argument("--desk", default="forex")
    rep = sub.add_parser("report",
                         help="bao cao hang ngay: von, drawdown, vi the mo, "
                              "lenh hom nay, cac lan bi chan (doc decisions log)")
    rep.add_argument("--save", default=None, metavar="PATH",
                     help="ghi bao cao ra file thay vi in stdout; tao thu "
                          "muc cha neu can (xem docs/fund-risk-ops.md)")
    pr = sub.add_parser("portfolio-risk",
                        help="bao cao rui ro danh muc: VaR, Monte Carlo, "
                             "stress test (chi bao cao + canh bao, khong "
                             "chan lenh, khong dat lenh)")
    pr.add_argument("--mc", type=int, default=None,
                    help="so duong Monte Carlo (mac dinh: risk.mc_paths "
                         "trong config)")
    pr.add_argument("--horizon-days", type=int, default=None,
                    help="so ngay du bao cho Monte Carlo (mac dinh: "
                         "risk.mc_horizon_days trong config)")
    pr.add_argument("--demo", action="store_true",
                    help="dung vi the demo de xem thu bao cao (khi chua "
                         "co vi the mo that)")
    pr.add_argument("--alert", action="store_true",
                    help="gui 1 tin canh bao Telegram CHI khi vuot gioi "
                         "han (VaR hoac stress vuot drawdown)")
    po = sub.add_parser("portfolio-optimize",
                        help="toi uu hoa phan bo von: min-variance / "
                             "max-Sharpe / risk-parity (CHI DE XUAT — "
                             "khong dat lenh, khong sua vi the)")
    po.add_argument("--method",
                    choices=["min_variance", "max_sharpe", "risk_parity",
                             "all"],
                    default="all",
                    help="phuong phap toi uu (mac dinh: all — chay ca 3)")
    po.add_argument("--days", type=int, default=None,
                    help="so ngay lich su gan nhat dung de toi uu "
                         "(mac dinh: toan bo kho)")
    po.add_argument("--demo", action="store_true",
                    help="dung loi nhuan gia lap co hat giong de chay thu "
                         "(khi chua co backfill)")
    po.add_argument("--out", default=None,
                    help="ghi bao cao JSON ra file (vd "
                         "decisions/optimization-2026-11-30.json)")
    k = sub.add_parser("kill-switch",
                       help="nut dung khan cap: on (bat) | off (tat) | "
                            "status (xem trang thai) — xem docs/fund-risk-ops.md")
    k.add_argument("action", choices=["on", "off", "status"],
                   help="on: bat (khong mo lenh moi nua); off: tat; "
                        "status: chi in trang thai")
    k.add_argument("--reason", default="",
                   help="ly do bat kill switch (chi dung voi on)")
    k.add_argument("--by", default="operator",
                   help="ai bat/tat (mac dinh: operator)")
    a = sub.add_parser("audit",
                       help="in N dong audit gan nhat (moi nhat len dau)")
    a.add_argument("--lines", type=int, default=10,
                   help="so dong gan nhat (mac dinh 10)")
    d = sub.add_parser("mt5-dry-run",
                       help="DEMO: lay gia that tu MT5 demo, chi in tin hieu, KHONG dat lenh")
    d.add_argument("--desk", default="forex")
    d.add_argument("--symbol", default=None)
    t = sub.add_parser("mt5-trade",
                       help="DEMO: dat lenh DEMO qua MT5 (chi tai khoan demo, co chan an toan)")
    t.add_argument("--desk", default="forex")
    t.add_argument("--symbol", default=None)
    t.add_argument("--volume", type=float, default=None,
                   help="lot MT5; neu khong truyen thi tinh theo risk config")
    t.add_argument("--recommend-only", action="store_true",
                   help="chi gui khuyen nghi Telegram kem nut Dat lenh, "
                        "KHONG tu dat lenh (xem docs/live-loop.md §6)")
    v = sub.add_parser("live",
                       help="DEMO: vong lap live M15 — tin hieu + lenh DEMO "
                            "+ canh bao Telegram (xem docs/live-loop.md)")
    v.add_argument("--desk", default="forex")
    v.add_argument("--symbol", default=None,
                   help="chi chay 1 symbol cua desk (mac dinh: tat ca)")
    v.add_argument("--timeframe", default=None,
                   help="khung nen: M15, H1, D1... (mac dinh: muc live.timeframe "
                        "trong config, neu khong co thi M15)")
    v.add_argument("--once", action="store_true",
                   help="chi chay 1 chu ky roi thoat (dung cho Task Scheduler / "
                        "cron + test)")
    v.add_argument("--interval-min", type=int, default=None,
                   help="so phut giua 2 chu ky o che do lap (mac dinh: muc "
                        "live.interval_min trong config, neu khong co thi 15)")
    v.add_argument("--max-cycles", type=int, default=None,
                   help="so chu ky toi da o che do lap (de test/dung; "
                        "khong truyen thi chay mai toi khi Ctrl+C)")
    v.add_argument("--recommend-only", action="store_true",
                   help="chi gui khuyen nghi Telegram kem nut Dat lenh, "
                        "KHONG tu dat lenh (xem docs/live-loop.md §6)")
    v.add_argument("--test-mode", action="store_true",
                   help="che do TEST (muc 76): gui ngay 1 khuyen nghi THU "
                        "cho XAUUSD (0,01 lot) du khong co tin hieu dat "
                        "chuan — van qua day du cua an toan")
    tt = sub.add_parser("telegram-test",
                        help="Gui 1 tin nhan thu qua Telegram de kiem tra "
                             "ket noi bot (xem docs/live-loop.md §4)")
    tl = sub.add_parser("telegram-listen",
                        help="Nhan nut bam Dat lenh / Bo qua tren Telegram "
                             "va dat lenh DEMO theo lenh cho (xem "
                             "docs/live-loop.md §6)")
    tl.add_argument("--interval-sec", type=int, default=5,
                    help="so giay cho giua 2 dot long-poll (mac dinh 5)")
    tl.add_argument("--once", action="store_true",
                    help="chi xu ly 1 dot getUpdates roi thoat")
    br = sub.add_parser("briefing",
                        help="tao briefing phan tich truoc phien (md + json) "
                             "cho 1 desk hoac tat ca 4 desk")
    br.add_argument("--desk", default="forex",
                    help="desk: forex | xauusd | crypto | us_securities "
                         "(mac dinh: forex)")
    br.add_argument("--days", type=int, default=3,
                    help="chi lay tin trong N ngay gan nhat (mac dinh 3)")
    br.add_argument("--all", action="store_true",
                    help="tao briefing cho tat ca 4 desk")
    br.add_argument("--send", action="store_true",
                    help="sau khi tao briefing thi gui tung file len chat "
                         "Muse (can Playwright — chay muse-setup truoc)")
    ms = sub.add_parser("muse-setup",
                        help="cai Playwright + Chromium de gui briefing "
                             "len chat Muse (chay 1 lan)")
    md = sub.add_parser("muse-send",
                        help="gui file briefing len chat Muse va doi "
                             "verdict JSON (can Playwright — chay muse-setup "
                             "truoc)")
    md.add_argument("--file", required=True,
                    help="duong dan file briefing .md can gui")
    md.add_argument("--prompt", default=None,
                    help="prompt gui kem file (mac dinh: nho Muse phan "
                         "tich nhu analyst va tra verdict JSON theo mau "
                         "trong briefing)")
    md.add_argument("--headless", action="store_true", default=None,
                    help="chay trinh duyet an (mac dinh: mo cua so de "
                         "user nhin thay / dang nhap)")
    md.add_argument("--wait-min", type=int, default=None,
                    help="so phut doi verdict toi da (mac dinh: muc "
                         "muse.wait_min trong config, neu khong co thi 10)")
    md.add_argument("--no-wait", action="store_true",
                    help="chi gui, khong doi verdict")
    ma = sub.add_parser("muse-auto",
                        help="chu ky PTCB tu dong: tao briefing -> gui "
                             "Muse -> doi verdict cho 1 desk hoac tat ca "
                             "(chay dinh ky bang Task Scheduler, xem "
                             "docs/muse-browser.md §8)")
    ma.add_argument("--desk", default=None,
                    help="desk: forex | xauusd | crypto | us_securities "
                         "(mac dinh: tat ca, nhu --all)")
    ma.add_argument("--all", action="store_true",
                    help="chay cho tat ca 4 desk (mac dinh khi khong "
                         "truyen --desk)")
    ma.add_argument("--wait-min", type=int, default=None,
                    help="so phut doi verdict toi da moi desk (mac dinh: "
                         "muc muse.wait_min trong config, neu khong co "
                         "thi 10)")
    ma.add_argument("--headless", action="store_true", default=True,
                    help="chay trinh duyet an (mac dinh cho chay dinh ky "
                         "— Task Scheduler khong co desktop tuong tac)")
    ma.add_argument("--headed", dest="headless", action="store_false",
                    help="mo cua so trinh duyet that (dung khi dang nhap "
                         "lan dau hoac muon nhin thay)")
    ai_s = sub.add_parser("ai-setup",
                          help="cai torch CPU + numpy + pandas cho mo "
                               "hinh AI (chay 1 lan, ~250MB)")
    ai_t = sub.add_parser("ai-train",
                          help="train mo hinh outcome GRU cho 1 symbol "
                               "hoac tat ca (hoc P(ket qua | context, "
                               "tham so) de chinh tham so TA — xem "
                               "docs/ai-ta-model.md)")
    ai_t.add_argument("--symbol", default=None,
                      help="chi train 1 symbol (vd EURUSD)")
    ai_t.add_argument("--all", action="store_true",
                      help="train tat ca symbol")
    ai_t.add_argument("--days", type=int, default=90,
                      help="so ngay lich su gan nhat (mac dinh 90)")
    ai_t.add_argument("--epochs", type=int, default=50,
                      help="so epoch toi da (mac dinh 50, early "
                           "stopping patience 5)")
    ai_t.add_argument("--model", default="gru",
                      choices=["gru", "linear", "mlp"],
                      help="loai mo hinh: gru (mac dinh) | linear "
                           "(hoi quy logistic, phuong sai thap) | mlp "
                           "(1 hidden layer)")
    ai_t.add_argument("--seed", type=int, default=42,
                      help="seed ngau nhien (mac dinh 42; doi seed de "
                           "kiem tra do on dinh giua cac lan train)")
    ai_t.add_argument("--source", default="history",
                      choices=["history", "simulated"],
                      help="nguon bar: history (mac dinh — kho SQLite, "
                           "can backfill truoc) | simulated (demo/test)")
    ai_t.add_argument("--no-promote", action="store_true",
                      help="chi train, khong ghi file mo hinh du gate "
                           "thang")
    st = sub.add_parser("stacking-fit",
                        help="fit meta-model stacking (logistic 8 "
                             "feature) tren lenh quy tac: train base "
                             "linear/MLP + fit meta tren VAL + quet "
                             "nguong tren TEST — xem "
                             "docs/stacking-strategy.md")
    st.add_argument("--symbol", default="XAUUSD",
                    help="symbol (mac dinh XAUUSD)")
    st.add_argument("--days", type=int, default=365,
                    help="so ngay lich su gan nhat (mac dinh 365)")
    st.add_argument("--stride", type=int, default=2,
                    help="buoc lay mau cua so (mac dinh 2)")
    st.add_argument("--seeds", default="42,1,2",
                    help="seed base model, cach nhau boi dau phay "
                         "(mac dinh 42,1,2)")
    st.add_argument("--epochs", type=int, default=50,
                    help="so epoch toi da moi base model (mac dinh 50)")
    st.add_argument("--source", default="history",
                    choices=["history", "simulated"],
                    help="nguon bar: history (mac dinh) | simulated")
    st.add_argument("--models-dir", default=None,
                    help="thu muc ghi bao cao + sidecar (mac dinh "
                         "ai.models_dir)")
    st.add_argument("--meta-l2", type=float, default=1.0,
                    help="he so L2 cua meta-model (mac dinh 1.0; "
                         "tang de siet chat khi VAL-fit overfit)")
    st.add_argument("--meta-features", default=None,
                    help="cot feature cua meta, cach nhau boi dau "
                         "phay: chi so 0-7 hoac ten cot "
                         "(vd '0,1,2,4'); mac dinh ca 8 cot")
    st.add_argument("--save-probs", default=None,
                    help="thu muc ghi them file probs JSON (p_win, "
                         "feature stacking, code lenh quy tac) de "
                         "fit lai meta offline")
    ai_u = sub.add_parser("ai-tune",
                          help="xep hang bo tham so ung vien bang mo "
                               "hinh outcome -> kiem chung OOS "
                               "walk-forward -> ghi de xuat ta-review "
                               "(KHONG tu ap config)")
    ai_u.add_argument("--symbol", default=None,
                      help="chi tune 1 symbol (vd EURUSD)")
    ai_u.add_argument("--all", action="store_true",
                      help="tune tat ca symbol")
    ai_u.add_argument("--days", type=int, default=90,
                      help="so ngay lich su gan nhat (mac dinh 90)")
    ai_u.add_argument("--source", default="history",
                      choices=["history", "simulated"],
                      help="nguon bar: history (mac dinh) | simulated "
                           "(demo/test)")
    ai_u.add_argument("--top", type=int, default=3,
                      help="so ung vien hang dau dem kiem chung OOS "
                           "(mac dinh 3)")
    ai_u.add_argument("--rank-bars", type=int, default=2000,
                      help="so bar gan nhat dung de xep hang ung vien "
                           "(mac dinh 2000)")
    ai_u.add_argument("--min-trades", type=int, default=5,
                      help="so lenh du doan toi thieu moi xep hang "
                           "(mac dinh 5)")
    ai_u.add_argument("--min-oos-n", type=int, default=None,
                      help="so lenh OOS toi thieu moi duoc de xuat "
                           "(mac dinh: learning.min_sample_for_proposal)")
    vd = sub.add_parser("verdict",
                        help="luu nhan dinh co ban (PTCB) cua 1 desk tu file JSON")
    vd.add_argument("--file", required=True,
                    help="duong dan file JSON chua 1 nhan dinh hoac "
                         '{"verdicts": [...]}')
    vp = sub.add_parser("verdict-pull",
                        help="keo verdict PTCB moi nhat tu kho GitHub "
                             "(verdicts/) ve kho local")
    vp.add_argument("--desk", default=None,
                    help="desk can keo verdict kieu cu (file cap desk); "
                         "khong truyen thi keo verdict cua CA 10 symbol "
                         "(muc 90)")
    vp.add_argument("--symbol", default=None,
                    help="chi keo verdict cua 1 symbol (vd BTCUSD)")
    vp.add_argument("--repo", default=None,
                    help="thu muc repo (mac dinh thu muc repo cua tool)")
    vp.add_argument("--no-git", action="store_true",
                    help="bo qua git pull, chi dung file verdict local")
    vw = sub.add_parser("verdict-watch",
                        help="lap vo han: keo verdict moi 30 phut cho "
                             "ca 10 symbol (muc 90); --desk thi giu "
                             "nhip slot gio thi truong cua desk do")
    vw.add_argument("--desk", default=None,
                    help="chi theo doi 1 desk (nhip slot gio thi "
                         "truong); khong truyen thi theo doi ca 10 "
                         "symbol moi 30 phut")
    vw.add_argument("--repo", default=None,
                    help="thu muc repo (mac dinh thu muc repo cua tool)")
    vw.add_argument("--no-git", action="store_true",
                    help="bo qua git pull, chi dung file verdict local")
    vw.add_argument("--once", action="store_true",
                    help="chi keo 1 lan roi thoat (khong lap)")
    fp = sub.add_parser("forget-password",
                        help="xoa mat khau demo MT5 da luu bang DPAPI "
                             "(Windows, muc 81)")
    fp.add_argument("--broker", default=None,
                    help="xoa mat khau cua broker nay (muc 95); mac "
                         "dinh: broker dang dung trong config "
                         "(mt5.broker)")
    sub.add_parser("forget-github-token",
                   help="xoa token GitHub (TA sync) da luu bang DPAPI "
                        "(Windows, muc 83)")
    sy = sub.add_parser("synthesize",
                        help="tong hop Yuling: PTKT + PTCB moi nhat -> khuyen nghi")
    sy.add_argument("--desk", default="forex")
    sy.add_argument("--symbol", default=None,
                    help="chi tong hop 1 symbol cua desk (mac dinh: tat ca)")
    sy.add_argument("--publish", action="store_true",
                    help="dang them 1 bai phan tich / symbol len feed "
                         "trang chu (BUY/SELL thi gui tom tat Telegram)")
    sy.add_argument("--test-mode", action="store_true",
                    help="che do TEST cho lan dang nay (chi co tac dung "
                         "kem --publish): moi tin co verdict tac dong "
                         "buy/sell deu duoc dang + gui khuyen nghi "
                         "Telegram, bo qua nguong 0.6 / dong thuan tong "
                         "hop / loai tier; bai danh dau [TEST]. Khong "
                         "ghi vao config.")
    pp = sub.add_parser("publish-post",
                        help="dang 1 bai phan tich thu cong len feed "
                             "trang chu (BUY/SELL thi gui tom tat Telegram)")
    pp.add_argument("--desk", required=True,
                    help="desk: forex | xauusd | crypto | us_securities")
    pp.add_argument("--symbol", required=True,
                    help="symbol cua bai dang (vd EURUSD)")
    pp.add_argument("--action", required=True,
                    choices=["BUY", "SELL", "NEUTRAL"],
                    help="ket luan cua bai dang")
    pp.add_argument("--summary", required=True,
                    help="tom tat 1-3 cau ve ket luan")
    pp.add_argument("--confidence", type=float, default=0.0,
                    help="do tin cay 0..1 (mac dinh 0.0)")
    pp.add_argument("--entry", type=float, default=None,
                    help="gia vao (tuy chon)")
    pp.add_argument("--sl", type=float, default=None,
                    help="stop loss (tuy chon)")
    pp.add_argument("--tp", type=float, default=None,
                    help="take profit (tuy chon)")
    pp.add_argument("--drivers", default=None,
                    help="ly do chinh, cach nhau bang ';' (tuy chon)")
    pp.add_argument("--risks", default=None,
                    help="rui ro, cach nhau bang ';' (tuy chon)")
    y = sub.add_parser("mt5-symbols",
                       help="DEMO: kiem tra symbol nao co tren server MT5 demo")
    y.add_argument("--desk", default=None)
    bf = sub.add_parser("backfill",
                        help="DEMO: keo nen OHLC tu MT5 demo vao kho SQLite "
                             "local (data/history.db)")
    bf.add_argument("--desk", default=None,
                    help="chi backfill desk nay (mac dinh: tat ca desk)")
    bf.add_argument("--symbol", default=None,
                    help="chi backfill 1 symbol")
    bf.add_argument("--timeframe", default=None,
                    help="khung nen: M15, H1, D1 (mac dinh: "
                         "history.default_timeframe trong config)")
    bf.add_argument("--timeframes", default=None,
                    help="nhieu khung nen, cach nhau bang dau phay, vd "
                         "M15,H1 (ghi de --timeframe)")
    bf.add_argument("--all-timeframes", action="store_true",
                    help="backfill ca stack da cau hinh: entry + trend "
                         "(neu bat) + timing (neu bat), theo muc "
                         "timeframes trong config (ghi de --timeframe / "
                         "--timeframes)")
    bf.add_argument("--days", type=int, default=None,
                    help="so ngay gan nhat (mac dinh: history.backfill_days "
                         "= 365 — 1 nam gan nhat)")
    vh = sub.add_parser("validate-history",
                        help="kiem dinh du lieu lich su trong kho (khong "
                             "can MT5): ghi log logs/backfill-validation.md "
                             "de gui lai cho Muse dieu chinh mo hinh")
    vh.add_argument("--desk", default=None,
                    help="chi kiem dinh desk nay (mac dinh: tat ca desk)")
    vh.add_argument("--symbol", default=None,
                    help="chi kiem dinh 1 symbol")
    vh.add_argument("--timeframe", default=None,
                    help="khung nen: M15, H1, D1 (mac dinh: "
                         "history.default_timeframe trong config)")
    vh.add_argument("--timeframes", default=None,
                    help="nhieu khung nen, cach nhau bang dau phay, vd "
                         "M15,H1 (ghi de --timeframe)")
    vh.add_argument("--all-timeframes", action="store_true",
                    help="kiem dinh ca stack da cau hinh (ghi de "
                         "--timeframe / --timeframes)")
    vh.add_argument("--days", type=int, default=None,
                    help="so ngay cua so kiem dinh (mac dinh: "
                         "history.backfill_days = 365 — 1 nam gan nhat)")
    vh.add_argument("--out", default=None,
                    help="ghi log ra file khac (mac dinh "
                         "logs/backfill-validation.md)")
    e = sub.add_parser("export-bars",
                       help="xuat nen OHLC ra CSV (1 file / symbol) de "
                            "backtest / gui cho Muse")
    e.add_argument("--desk", default=None)
    e.add_argument("--symbol", default=None)
    e.add_argument("--timeframe", default=None,
                   help="khung nen: M15, H1, D1 (mac dinh: "
                        "history.default_timeframe trong config)")
    e.add_argument("--days", type=int, default=None,
                   help="so ngay gan nhat (mac dinh: history.backfill_days)")
    e.add_argument("--out", default=None,
                   help="thu muc xuat CSV (mac dinh data/exports/)")
    e.add_argument("--from", dest="source",
                   choices=["store", "mt5", "simulated"], default="store",
                   help="nguon du lieu: store (mac dinh — tu kho, thieu "
                        "thi keo MT5), mt5 (luon keo live), simulated "
                        "(mo phong, chi de demo/test)")
    ev = sub.add_parser("evaluate-signals",
                        help="danh gia ket qua tin hieu da ghi "
                             "(thang/thua/het han) tren nen that trong kho "
                             "lich su (can backfill truoc)")
    ev.add_argument("--outcomes", default=None,
                    help="file JSONL ket qua tin hieu (mac dinh "
                         "decisions/signal-outcomes.jsonl)")
    ev.add_argument("--evaluated", default=None,
                    help="file JSONL dich (mac dinh decisions/"
                         "signal-outcomes-evaluated.jsonl)")
    ev.add_argument("--window", type=int, default=None,
                    help="so bar M15 toi da xet moi tin hieu (mac dinh: "
                         "muc learning.outcome_window_bars trong config, "
                         "neu khong co thi 20)")
    tr = sub.add_parser("ta-review",
                        help="xem bai hoc + de xuat tinh chinh TA tu ket "
                             "qua tin hieu da danh gia (khong tu doi "
                             "config — chi de xuat)")
    tr.add_argument("--evaluated", default=None,
                    help="file JSONL da danh gia (mac dinh decisions/"
                         "signal-outcomes-evaluated.jsonl)")
    tr.add_argument("--proposals", default=None,
                    help="file YAML ghi de xuat (mac dinh decisions/"
                         "ta-tuning-proposals-<ngay-gio>.yaml)")
    tr.add_argument("--no-proposals", action="store_true",
                    help="chi in bao cao, khong ghi file de xuat")
    tr.add_argument("--apply", default=None, metavar="PATH",
                    help="ap file de xuat vao config.yaml LOCAL: in diff "
                         "roi hoi go chu APPLY moi doi (khong bao gio ap "
                         "vao config.example.yaml)")
    args = p.parse_args(argv)
    cfg = load_config()
    # Quy tac 68: output cua tool (terminal / Telegram / briefing)
    # LUON tieng Anh. Khoa `language:` trong config chi la ngon ngu
    # cua web UI (mac dinh en, doi bang nut VI | EN) — CLI ep ve en
    # ngay sau khi load de moi duong xuong (term()/tprint()/
    # get_language(cfg)/resolve_language(cfg)) deu ra tieng Anh, ke
    # ca khi web UI dang de tieng Viet. Co --lang da bi bo (xem quy
    # tac 67, sua doi 2026-11-29).
    cfg = dict(cfg)
    cfg["language"] = "en"
    if args.cmd == "demo":
        tprint("term.cli.demo_header", cfg)
        for desk, strat in STRATEGIES.items():
            feed = SimulatedFeed(desk)
            bars = feed.bars(30)
            tprint("term.cli.demo_desk", cfg, desk=desk, name=strat.name, n=len(bars), close=f"{bars[-1]['close']:.2f}")
        pf = Portfolio.from_config(cfg)
        print(pf.summary())
        log_decision("DEMO", "HOLD", "demo run, khong co lenh that")
        tprint("term.cli.demo_done", cfg)
    elif args.cmd == "backtest":
        try:
            if getattr(args, "config", None):
                # --config (v63): nap lai cfg tu file chi dinh (vd
                # config.ftmo1.yaml) de kiem chung 1 rule chua nam
                # trong config live. File thieu -> loi LOUD, khong
                # roi ve config mac dinh (load_config tu roi ve
                # config.example.yaml khi path khong ton tai — o day
                # phai chan truoc de tranh kiem chung nham rule).
                if not Path(args.config).exists():
                    raise ValueError(
                        f"--config: khong tim thay file {args.config!r} "
                        "— kiem tra lai duong dan (khong dung config "
                        "mac dinh, tranh kiem chung nham rule)")
                cfg = dict(load_config(args.config))
                cfg["language"] = "en"
            start = (_parse_backtest_date(args.from_date, "from")
                     if args.from_date else None)
            end = (_parse_backtest_date(args.to_date, "to")
                   if args.to_date else None)
            if start is not None and end is not None and start > end:
                raise ValueError(
                    f"--from ({args.from_date}) phai <= --to ({args.to_date})")
            if args.source != "history" and (start is not None
                                             or end is not None):
                raise ValueError(
                    "--from/--to chi dung voi --source history "
                    "(du lieu mo phong khong co ngay that)")
            if args.source == "history":
                with _history_store(cfg) as store:
                    if args.walk_forward:
                        result = run_walk_forward_from_history(
                            args.desk, cfg,
                            symbols=[args.symbol] if args.symbol else None,
                            timeframe=args.timeframe,
                            start=start, end=end,
                            train_bars=args.train_bars,
                            test_bars=args.test_bars,
                            step_bars=args.step_bars,
                            strategy_name=args.strategy, store=store)
                        print(format_walk_forward_report(result))
                    else:
                        result = run_backtest_from_history(
                            args.desk, cfg,
                            symbols=[args.symbol] if args.symbol else None,
                            timeframe=args.timeframe,
                            start=start, end=end,
                            train_fraction=args.split,
                            strategy_name=args.strategy, store=store)
                        print(format_backtest_report(result))
            elif args.walk_forward:
                result = run_walk_forward(
                    args.desk, args.days, cfg=cfg,
                    symbols=[args.symbol] if args.symbol else None,
                    train_bars=args.train_bars, test_bars=args.test_bars,
                    step_bars=args.step_bars,
                    strategy_name=args.strategy)
                print(format_walk_forward_report(result))
            else:
                result = run_backtest(
                    args.desk, args.days, cfg=cfg,
                    symbols=[args.symbol] if args.symbol else None,
                    train_fraction=args.split,
                    strategy_name=args.strategy)
                print(format_backtest_report(result))
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
    elif args.cmd == "compare":
        try:
            bars_by_symbol = None
            trend_bars_by_symbol = None
            if args.source == "history":
                bars_by_symbol = _load_bars_by_symbol(
                    cfg, args.desk,
                    [args.symbol] if args.symbol else None, args.timeframe)
                trend_bars_by_symbol = _load_trend_bars_by_symbol(
                    cfg, args.desk,
                    [args.symbol] if args.symbol else None)
            comp = compare_strategies(
                args.desk, args.strategies, days=args.days, cfg=cfg,
                symbols=[args.symbol] if args.symbol else None,
                train_bars=args.train_bars, test_bars=args.test_bars,
                step_bars=args.step_bars, bars_by_symbol=bars_by_symbol,
                trend_bars_by_symbol=trend_bars_by_symbol)
            print(format_strategy_comparison(comp))
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
    elif args.cmd == "sweep":
        try:
            if args.source == "history":
                bars_by_symbol = _load_bars_by_symbol(
                    cfg, args.desk,
                    [args.symbol] if args.symbol else None, args.timeframe)
                trend_bars_by_symbol = _load_trend_bars_by_symbol(
                    cfg, args.desk,
                    [args.symbol] if args.symbol else None)
                sw = sweep_params(
                    args.desk, None, args.strategy, cfg=cfg,
                    symbols=[args.symbol] if args.symbol else None,
                    train_bars=args.train_bars, test_bars=args.test_bars,
                    step_bars=args.step_bars,
                    bars_by_symbol=bars_by_symbol,
                    trend_bars_by_symbol=trend_bars_by_symbol)
            else:
                bars = SimulatedFeed(args.desk).bars(args.days)
                sw = sweep_params(
                    args.desk, bars, args.strategy, cfg=cfg,
                    symbols=[args.symbol] if args.symbol else None,
                    train_bars=args.train_bars, test_bars=args.test_bars,
                    step_bars=args.step_bars)
            print(format_sweep_report(sw))
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
    elif args.cmd == "import-bars":
        try:
            with _history_store(cfg) as store:
                result = import_csv_bars(store, args.file, args.symbol,
                                         args.timeframe)
            tprint("term.cli.import_ok", cfg, imported=result['imported'], total=result['total_rows'], skipped=result['skipped'], symbol=args.symbol, timeframe=args.timeframe, file=args.file)
            tprint("term.cli.import_range", cfg, start=result['start'], end=result['end'])
        except (ValueError, FileNotFoundError, OSError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
    elif args.cmd == "news":
        return _cmd_news(cfg, desk=args.desk, days=args.days,
                         include_seen=args.all)
    elif args.cmd == "signals":
        feed = SimulatedFeed(args.desk)
        print(generate_signals(args.desk, feed.bars(60)))
    elif args.cmd == "report":
        rep = build_report(cfg)
        text = format_report(rep)
        if args.save:
            path = Path(args.save)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8")
            audit_mod.log_event(
                "REPORT_GENERATED",
                {"path": str(path), "date": rep["date"]})
            tprint("term.cli.report_saved", cfg, path=path)
        else:
            print(text)
    elif args.cmd == "portfolio-risk":
        return cmd_portfolio_risk(cfg, mc_paths=args.mc,
                                  horizon_days=args.horizon_days,
                                  demo=args.demo, alert=args.alert)
    elif args.cmd == "portfolio-optimize":
        return cmd_portfolio_optimize(cfg, method=args.method,
                                      days=args.days, demo=args.demo,
                                      out=args.out)
    elif args.cmd == "kill-switch":
        if args.action == "on":
            st = killswitch.engage(
                args.reason or "kill switch bat bang tay", by=args.by)
            tprint("term.cli.ks_on", cfg, reason=st['reason'], by=st['by'], at=st['engaged_at'])
        elif args.action == "off":
            killswitch.disengage(by=args.by)
            tprint("term.cli.ks_off", cfg)
        else:
            st = killswitch.status()
            if st["engaged"]:
                tprint("term.cli.ks_status_on", cfg, reason=st['reason'], by=st['by'], at=st['engaged_at'])
            else:
                tprint("term.cli.ks_status_off", cfg)
    elif args.cmd == "audit":
        events = audit_mod.read_events(limit=args.lines)
        if not events:
            tprint("term.cli.audit_empty", cfg)
        for ev in events:
            print(f"{ev.get('ts')} {ev.get('actor')} {ev.get('event')}: "
                  f"{ev.get('details')}")
    elif args.cmd == "mt5-symbols":
        tprint("term.cli.mtsymbols_header", cfg)
        desks = [args.desk] if args.desk else list(STRATEGIES)
        all_symbols = []
        for desk in desks:
            all_symbols += (cfg.get("data", {}).get("symbols", {}) or {}).get(desk) or []
        try:
            feed, mt5, account, server = _mt5_context(cfg, desks[0], all_symbols[0])
        except (ImportError, ConnectionError, ValueError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        try:
            have, missing = check_symbols_available(mt5, all_symbols)
            tprint("term.cli.mtsymbols_server", cfg, server=server or term("term.cli.mtsymbols_server_fallback", cfg))
            tprint("term.cli.mtsymbols_have", cfg, have=', '.join(have) if have else term("term.cli.mtsymbols_have_none", cfg))
            if missing:
                tprint("term.cli.mtsymbols_missing", cfg, missing=', '.join(missing))
                tprint("term.cli.mtsymbols_missing_note", cfg)
        finally:
            feed.close()
    elif args.cmd == "backfill":
        try:
            symbols = _resolve_history_symbols(cfg, args.desk, args.symbol)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        hist = _history_cfg(cfg)
        try:
            timeframes = _resolve_backfill_timeframes(cfg, args)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        days = (args.days if args.days is not None
                else int(hist.get("backfill_days", 365)))
        tprint("term.cli.backfill_header", cfg, symbols=', '.join(symbols), timeframes=', '.join(timeframes), days=days)
        total_bars, failed, ok = 0, 0, 0
        try:
            for timeframe in timeframes:
                result = run_backfill(cfg, symbols, timeframe, days)
                total_bars += result["total_bars"]
                failed += result["failed"]
                ok += len(result["results"])
        except (ImportError, ValueError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        # Log kiem dinh du lieu (quy tac 72): ghi ca khi 1 vai symbol
        # loi — phan du lieu da luu van can kiem dinh.
        _write_validation_log(cfg, symbols, timeframes, days)
        if len(timeframes) == 1:
            tprint("term.cli.backfill_done", cfg, total=total_bars, ok=ok, n=len(symbols))
            if failed:
                tprint("term.cli.backfill_failed", cfg, failed=failed, n=len(symbols))
                return 1
        else:
            tprint("term.cli.backfill_done_multi", cfg, total=total_bars, ok=ok, n=len(symbols) * len(timeframes))
            if failed:
                tprint("term.cli.backfill_failed_multi", cfg, failed=failed, n=len(symbols) * len(timeframes))
                return 1
    elif args.cmd == "validate-history":
        try:
            symbols = _resolve_history_symbols(cfg, args.desk, args.symbol)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        hist = _history_cfg(cfg)
        try:
            timeframes = _resolve_backfill_timeframes(cfg, args)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        days = (args.days if args.days is not None
                else int(hist.get("backfill_days", 365)))
        path = _write_validation_log(cfg, symbols, timeframes, days,
                                     out=args.out)
        return 0 if path is not None else 1
    elif args.cmd == "export-bars":
        try:
            symbols = _resolve_history_symbols(cfg, args.desk, args.symbol)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        hist = _history_cfg(cfg)
        timeframe = args.timeframe or hist.get("default_timeframe", "M15")
        days = (args.days if args.days is not None
                else int(hist.get("backfill_days", 365)))
        out_dir = args.out or DEFAULT_EXPORT_DIR
        tprint("term.cli.export_header", cfg, symbols=', '.join(symbols), timeframe=timeframe, days=days, source=args.source, out=out_dir)
        try:
            result = run_export_bars(cfg, symbols, timeframe, days,
                                     out_dir, args.source)
        except (ImportError, ValueError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        tprint("term.cli.export_done_cmd", cfg, n=len(result['results']), total=len(symbols), out=out_dir)
        if result["failed"]:
            tprint("term.cli.export_failed", cfg, failed=result['failed'], total=len(symbols))
            return 1
    elif args.cmd == "evaluate-signals":
        return cmd_evaluate_signals(cfg, outcomes=args.outcomes,
                                    evaluated=args.evaluated,
                                    window=args.window)
    elif args.cmd == "ta-review":
        return cmd_ta_review(cfg, evaluated=args.evaluated,
                             proposals=args.proposals,
                             no_proposals=args.no_proposals,
                             apply_path=args.apply)
    elif args.cmd == "live":
        # Vong lap live (Phase D): 1 chu ky (--once) hoac lap toi bien nen
        # tiep theo toi khi Ctrl+C. CHI TAI KHOAN DEMO; tren may khong co
        # MT5 thi bao loi sach (khong traceback).
        try:
            live_cfg = cfg.get("live") or {}
            timeframe = args.timeframe or live_cfg.get("timeframe", "M15")
            interval_min = (args.interval_min
                            if args.interval_min is not None
                            else int(live_cfg.get("interval_min", 15)))
            symbols = _desk_symbols(cfg, args.desk, args.symbol)
            if args.symbol is None:
                # Chi chay cac symbol DUOC live (muc 91) — symbol
                # ngoai live.enabled_symbols khong vao chu ky.
                # --symbol chi ro la lenh tay cua nguoi van hanh,
                # giu nguyen khong loc.
                symbols = _filter_live_symbols(cfg, symbols)
        except ValueError as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
        tprint("term.cli.live_header", cfg, desk=args.desk, timeframe=timeframe, symbols=', '.join(symbols))
        tprint("term.cli.live_demo_only", cfg)
        test_mode = test_mode_enabled(args.test_mode)
        if test_mode:
            tprint("term.cli.test_mode", cfg)
        try:
            if args.once:
                summary = run_live_cycle(cfg, args.desk, symbols=symbols,
                                         timeframe=timeframe,
                                         recommend_only=args.recommend_only,
                                         test_mode=test_mode)
                if summary["errors"] and not summary["results"]:
                    tprint("term.cli.live_cycle_failed", cfg)
                    return 1
                return 0
            # Lich lech pha (muc 90): offset cua desk nay trong chu
            # ky M15 + offset tuong doi cua tung symbol — vong lap
            # can chinh theo dong ho tuong, cac desk khong dung nhau.
            try:
                schedule = symbol_schedule(cfg)
            except ValueError as exc:
                tprint("term.cli.error", cfg, exc=exc)
                return 1
            loop_offset = desk_start_offset(cfg, args.desk, schedule)
            rel_offsets = {s: schedule[s] - loop_offset
                           for s in symbols if s in schedule}
            summaries = run_live_loop(
                cfg, args.desk, symbols=symbols, timeframe=timeframe,
                interval_min=interval_min, max_cycles=args.max_cycles,
                recommend_only=args.recommend_only,
                test_mode=test_mode,
                offset_seconds=loop_offset, symbol_offsets=rel_offsets)
            tprint("term.cli.live_loop_done", cfg, n=len(summaries))
            return 0
        except KeyboardInterrupt:
            tprint("term.cli.live_interrupted", cfg)
            return 0
        except (ImportError, ValueError) as exc:
            tprint("term.cli.error", cfg, exc=exc)
            return 1
    elif args.cmd == "telegram-test":
        return cmd_telegram_test(cfg)
    elif args.cmd == "telegram-listen":
        # Nhan nut bam Dat lenh / Bo qua tren Telegram (che do khuyen
        # nghi, xem docs/live-loop.md §6). Phai chay tren CUNG may
        # Windows co MT5 terminal. Long-poll getUpdates toi khi Ctrl+C.
        from .listener import run_listener
        return run_listener(cfg, once=args.once,
                            interval_sec=args.interval_sec)
    elif args.cmd == "briefing":
        if args.send:
            return _cmd_briefing_send(cfg, desk=args.desk, days=args.days,
                                      all_desks=args.all)
        return cmd_briefing(cfg, desk=args.desk, days=args.days,
                            all_desks=args.all)
    elif args.cmd == "muse-setup":
        return cmd_muse_setup(cfg)
    elif args.cmd == "muse-send":
        return cmd_muse_send(cfg, args.file, prompt=args.prompt,
                             headless=args.headless,
                             wait_min=args.wait_min, no_wait=args.no_wait)
    elif args.cmd == "muse-auto":
        return cmd_muse_auto(cfg, desk=args.desk, all_desks=args.all,
                             wait_min=args.wait_min,
                             headless=args.headless)
    elif args.cmd == "ai-setup":
        return cmd_ai_setup()
    elif args.cmd == "ai-train":
        return cmd_ai_train(cfg, symbol=args.symbol,
                            all_symbols=args.all, days=args.days,
                            epochs=args.epochs, source=args.source,
                            no_promote=args.no_promote,
                            model=args.model, seed=args.seed)
    elif args.cmd == "ai-tune":
        return cmd_ai_tune(cfg, symbol=args.symbol,
                           all_symbols=args.all, days=args.days,
                           source=args.source, top_k=args.top,
                           rank_bars=args.rank_bars,
                           min_trades=args.min_trades,
                           min_oos_n=args.min_oos_n)
    elif args.cmd == "stacking-fit":
        return cmd_stacking_fit(cfg, symbol=args.symbol,
                                days=args.days, stride=args.stride,
                                seeds=args.seeds, epochs=args.epochs,
                                source=args.source,
                                models_dir=args.models_dir,
                                meta_l2=args.meta_l2,
                                meta_features=args.meta_features,
                                save_probs=args.save_probs)
    elif args.cmd == "verdict":
        return cmd_verdict(cfg, args.file)
    elif args.cmd == "verdict-pull":
        if args.symbol:
            return cmd_verdict_pull(cfg, repo=args.repo,
                                    no_git=args.no_git,
                                    symbol=args.symbol)
        if args.desk:
            return cmd_verdict_pull(cfg, desk=args.desk, repo=args.repo,
                                    no_git=args.no_git)
        return cmd_verdict_pull_all(cfg, repo=args.repo,
                                    no_git=args.no_git)
    elif args.cmd == "verdict-watch":
        return cmd_verdict_watch(cfg, desk=args.desk, repo=args.repo,
                                 no_git=args.no_git, once=args.once)
    elif args.cmd == "forget-password":
        return cmd_forget_password(cfg, broker_id=args.broker)
    elif args.cmd == "forget-github-token":
        return cmd_forget_github_token(cfg)
    elif args.cmd == "synthesize":
        return cmd_synthesize(cfg, args.desk, args.symbol,
                              publish=args.publish,
                              test_mode=True if args.test_mode else None)
    elif args.cmd == "publish-post":
        return cmd_publish_post(cfg, args.desk, args.symbol, args.action,
                                args.summary, confidence=args.confidence,
                                entry=args.entry, sl=args.sl, tp=args.tp,
                                drivers=args.drivers, risks=args.risks)
    elif args.cmd in ("mt5-dry-run", "mt5-trade"):
        mode = "DRY-RUN" if args.cmd == "mt5-dry-run" else "TRADE"
        symbols = _desk_symbols(cfg, args.desk, args.symbol)
        tprint("term.cli.mt5_header", cfg, mode=mode, desk=args.desk, symbols=', '.join(symbols))
        tprint("term.cli.live_demo_only", cfg)
        # Von (muc 75): muc capital.use_demo_balance TAT thi dung von mo
        # phong trong config (hanh vi cu); BAT thi giai von tu so du
        # demo o lan mo feed dau tien (can account moi co balance).
        desk_cap = per_symbol_cap = None
        resolved_total = resolved_caps = None
        capital_resolved = False
        if not use_demo_balance(cfg):
            pf = Portfolio.from_config(cfg)
            desk_cap = pf.desks[args.desk].capital_usd
            per_symbol_cap = split_desk_capital(desk_cap, len(symbols))
            resolved_total = float(
                (cfg.get("fund") or {}).get("total_capital_usd", 10000))
            desks_cfg = (cfg.get("fund") or {}).get("desks") or {}
            resolved_caps = {d: float(v.get("capital_usd", 0))
                             for d, v in desks_cfg.items()}
            capital_resolved = True
            tprint("term.cli.mt5_capital", cfg, cap=f"{desk_cap:.0f}", n=len(symbols), per=f"{per_symbol_cap:.0f}")
        # Chien luoc lay tham so tu config (muc "strategy"); mac dinh
        # dung gia tri da chot Phase 2 neu config khong co muc do.
        # Tham so RIENG theo symbol (Phase B) duoc build trong vong lap
        # theo tung symbol (build_strategy), khong dung chung 1 instance
        # cho ca desk nua.
        strategies = build_strategies(cfg.get("strategy"))
        failed = 0
        for symbol in symbols:
            tprint("term.live.symbol_header", cfg, symbol=symbol, risk=f"{risk_pct_for_symbol(cfg, symbol):g}")
            try:
                feed, mt5, account, server = _mt5_context(cfg, args.desk, symbol)
            except (ImportError, ConnectionError, ValueError) as exc:
                tprint("term.cli.symbol_error", cfg, symbol=symbol, exc=exc)
                failed += 1
                continue
            try:
                allowed, via_flag = account_gate(cfg, mt5, account,
                                                 server)
                if not allowed:
                    raise SystemExit(
                        "TU CHOI: tai khoan MT5 dang dang nhap KHONG phai demo "
                        f"(server={server!r}). Chi chay demo."
                    )
                if via_flag:
                    # Muc 95: chap nhan qua allow_non_demo cua ho so
                    # broker dang dung — canh bao LOUD + ghi log.
                    warn_non_demo_accepted(cfg, account, server)
                manager = cfg["fund"]["desks"][args.desk]["manager"]
                # Von live (muc 75): giai von tu so du demo o lan mo
                # feed dau tien; khong doc duoc thi GIU symbol nay.
                if not capital_resolved:
                    resolved_total, resolved_caps = resolve_live_capital(
                        cfg, account)
                    if resolved_total is None:
                        tprint("term.live.demo_balance_unreadable", cfg,
                               symbol=symbol)
                        failed += 1
                        continue
                    desk_cap = resolved_caps.get(
                        args.desk,
                        resolved_total / max(1, len(resolved_caps)))
                    per_symbol_cap = split_desk_capital(desk_cap,
                                                        len(symbols))
                    capital_resolved = True
                    tprint("term.cli.mt5_capital", cfg, cap=f"{desk_cap:.0f}", n=len(symbols), per=f"{per_symbol_cap:.0f}")
                if args.cmd == "mt5-trade":
                    # Duong dat lenh dung chung live.process_symbol:
                    # doi chieu -> drawdown -> no-trade ->
                    # tin hieu -> levels ATR/size -> place_demo_order
                    # (demo-only + margin check trong do). State luu sau
                    # moi symbol (ca khi bi chan — vi the dong luc doi
                    # chieu cung phai luu).
                    guard, positions = _load_guard_and_positions(
                        cfg, fund_total=resolved_total,
                        desk_capitals=resolved_caps)
                    result = process_symbol(
                        cfg, args.desk, symbol, feed=feed, mt5=mt5,
                        account=account, server=server, manager=manager,
                        guard=guard, positions=positions,
                        volume=args.volume,
                        per_symbol_cap=per_symbol_cap,
                        strategies=strategies,
                        recommend_only=args.recommend_only)
                    try:
                        _save_guard_and_positions(guard, positions)
                    except Exception as exc:  # noqa: BLE001
                        tprint("term.cli.mt5_state_warn", cfg, exc=exc)
                    # mt5-trade cung gui khuyen nghi Telegram nhu vong live
                    # (chi khi co lenh DEMO da dat hoac lenh bi chan; HOLD
                    # thi khong gui). Dry-run o nhanh duoi KHONG gui.
                    _maybe_send_alert(cfg, args.desk, result, telegram=None)
                    if result["status"] in ("ERROR", "BLOCKED-MARGIN"):
                        failed += 1
                    continue
                # mt5-dry-run: chi doi chieu + in tin hieu, KHONG dat lenh.
                bars = feed.bars(60)
                # Phase B: chien luoc RIENG theo symbol (tham so resolve
                # mac dinh < chung < desk < symbol); dung cho ca doi chieu
                # vi the va tin hieu.
                strat = build_strategy(args.desk, symbol=symbol, cfg=cfg)
                # Phase 4 (1): doi chieu vi the mo TRUOC khi xu ly tin hieu
                # moi. State loi thi bo qua symbol nay thay vi giao dich
                # mu — khong bao gio crash ca lenh.
                try:
                    guard, positions = _load_guard_and_positions(
                        cfg, fund_total=resolved_total,
                        desk_capitals=resolved_caps)
                    _reconcile_for_symbol(cfg, args.desk, symbol, bars, strat,
                                          guard, positions, mt5, manager)
                    _save_guard_and_positions(guard, positions)
                except Exception as exc:  # noqa: BLE001 — giu vong lap chay
                    tprint("term.live.reconcile_error", cfg, symbol=symbol, exc=exc)
                    failed += 1
                    continue
                sig = generate_signals(args.desk, bars, symbol=symbol,
                                       cfg=cfg, strategies=strategies)
                tprint("term.live.latest_price", cfg, symbol=symbol, entry=feed.latest_price(symbol))
                # Quy tac 102 (v70): chi in 1 dong gon — xem live.py.
                tprint("term.live.signal", cfg, sig=format_signal_line(sig))
                if sig.get("levels"):
                    lv = sig["levels"]
                    tprint("term.live.levels", cfg, entry=f"{lv['entry']:.4f}", sl=f"{lv['sl']:.4f}", tp=f"{lv['tp']:.4f}", atr=f"{lv['atr']:.4f}")
                log_decision(symbol, f"DRY-RUN-{sig['action']}",
                             f"MT5 demo dry-run: {sig['reason']} [khong gui lenh]",
                             desk=args.desk,
                             manager=manager)
                tprint("term.cli.mt5_dryrun_ok", cfg)
                continue
            finally:
                feed.close()
        tprint("term.cli.mt5_done", cfg, mode=mode, desk=args.desk, n=len(symbols))
        if failed:
            tprint("term.cli.mt5_failed", cfg, failed=failed, n=len(symbols))
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
