#!/usr/bin/env python3
"""DiamondX10 quickstart — chay nhanh tool quant voi MT5 DEMO (Exness).

Thu tu chay (co y): CHUAN BI XONG moi hoi thong tin dang nhap.
  0. Kiem tra Python >= 3.10.
  1. Tu dong cai cac goi can thiet: requirements.txt (pyyaml, pytest)
     + MetaTrader5 (chi cai duoc tren Windows) + Playwright/Chromium
     khi chua co (de gui briefing sang Muse; cai khong duoc thi chi
     canh bao roi chay tiep — Muse la tuy chon). Cai requirements
     hoac MetaTrader5 loi thi dung ngay, chua hoi gi ve tai khoan.
  2. Quet tim MT5 terminal (uu tien: bien moi truong MT5_TERMINAL_PATH,
     roi cac duong dan da biet — truoc het C:/Program Files/MetaTrader 5
     EXNESS/terminal64.exe — roi quet 1 cap trong Program Files /
     Program Files (x86) / ProgramW6432 / LOCALAPPDATA). Tu muc 95:
     tim thay NHIEU terminal thi hoi chon BROKER (FTMO liet ke truoc,
     Enter = mac dinh FTMO khi co terminal FTMO; chi co 1 terminal
     thi dung luon khong hoi), roi kiem tra noi duoc khong
     (mt5.initialize(path=...)). Tim thay thi ghi duong dan vao
     config.yaml o buoc 4. Terminal chua cai / chua mo thi dung ngay
     va huong dan cai/mo, chua hoi gi ve tai khoan.
  3. Hoi thong tin dang nhap luc chay — chi hoi phan con thieu,
     THEO HO SO CUA BROKER vua chon (muc 95: mt5.profiles.<broker>
     trong config.yaml; login/server da luu trong ho so thi dung
     lai khong hoi; ho so dang dung duoc sao vao mt5.login/server
     top-level cho cac phan khac cua tool doc nhu cu; config cu
     chua co profiles thi login/server top-level thanh ho so
     "exness"). Mat khau (nhap an, khong hien len man hinh):
     uu tien bien moi truong MT5_PASSWORD neu co, roi mat khau da
     luu ma hoa bang DPAPI tren Windows THEO BROKER
     (%APPDATA%\\DiamondX10Trading\\mt5_password_<broker>.bin —
     chi user Windows nay giai ma duoc, muc 81/95; rieng broker
     "exness" doc ca file goc mt5_password.bin cu), khong co thi
     hoi 1 lan roi tu luu ma hoa. Tren Linux van hoi moi lan chay,
     khong luu.
  4. Ghi cau hinh vao config.yaml LOCAL (file nay da gitignore,
     khong bao gio len GitHub). MAT KHAU KHONG GHI VAO config.yaml —
     tren Windows no duoc luu MA HOA bang DPAPI o file ngoai repo
     (xem buoc 3); ban plaintext chi nam trong bo nho cua tien
     trinh nay (bien MT5_PASSWORD) de dang nhap MT5, tat script
     la mat. Xoa mat khau da luu: python -m diamondx10
     forget-password (xoa cua broker dang dung; --broker <id> de
     chi dinh).
  5. Dang nhap MT5, kiem tra chac chan la tai khoan DEMO (tu choi
     tai khoan that), kiem tra symbol.
  6. Dry-run tin hieu cho 4 desk (Forex / XAUUSD / Crypto /
     US securities). Mac dinh KHONG dat lenh.
  7. Cai dat Telegram (token bot lay tu bien moi truong neu co —
     ten bien doc tu telegram.bot_token_env trong config.yaml, mac
     dinh DIAMONDX10_TELEGRAM_TOKEN — khong thi hoi; chat_id dung
     lai neu da luu, khong thi hoi; Enter de bo qua. Bo qua het thi
     Telegram tat va dang nhap OTP cua web UI se dung ma tren
     terminal cua server; token nhap tay duoc luu vinh vien bang
     setx tren Windows)
     roi chay bo kiem tra test_run.py (chi kiem tra, KHONG dat
     lenh; log ghi ra logs/test-run-*.log). Co buoc LOI thi hoi co
     tiep tuc khong — khong tiep tuc thi dung lai truoc khi dat
     lenh/chay live.
  8. Tuy chon:
     - --trade: hoi them co dat lenh DEMO theo tin hieu khong
       (go ro "dat lenh" moi dat).
     - --live-once: chay 1 chu ky live M15 cho ca 4 desk (co the
       dat lenh DEMO theo tin hieu, go ro "chay live" moi chay).
     - --live: chay vong lap live M15 lien tuc cho 1 desk (chon
       desk luc chay, Ctrl+C de dung; go ro "chay live" moi chay).
  Mac dinh (khong co --trade/--live-once/--live/--check-only):
  sau buoc 8, START ALL chay ngam — khong mo web UI (live +
  listener + verdict-watch chay den Ctrl+C); --webui thi mo web UI
  (python -m diamondx10 webapi, http://127.0.0.1:8000) va giu
  quickstart chay o foreground den khi Ctrl+C; neu cong 8000 da
  co server chay thi chi mo trinh duyet toi do.

Chay:  python quickstart.py
       python quickstart.py --skip-install   (bo qua buoc cai goi pip)
       python quickstart.py --check-only     (chi buoc 0-2: cai goi +
                                             kiem tra terminal, khong
                                             hoi dang nhap)
       python quickstart.py --skip-tests     (bo qua buoc kiem tra test_run.py)
       python quickstart.py --skip-muse-setup (bo qua kiem tra/cai Playwright/Chromium cho Muse)
       python quickstart.py --trade          (them buoc dat lenh demo)
       python quickstart.py --live-once      (them 1 chu ky live 4 desk)
       python quickstart.py --live           (them vong lap live 1 desk)
       python quickstart.py --no-webui        (nhu mac dinh moi — giu lai de tuong thich;
                                              START ALL chay ngam, khong mo web UI)
       python quickstart.py --webui           (mo web UI; mac dinh moi la chay ngam)
       python quickstart.py --setup-only      (chi cai dat roi thoat, khong chay gi ca)
       python quickstart.py test             (CHE DO TEST — muc 76: dat bien
                                              DIAMONDX10_TEST_MODE=1 cho ca
                                              cay tien trinh con; live se gui
                                              ngay 1 khuyen nghi THU cho
                                              XAUUSD (0,01 lot) du khong co
                                              tin hieu dat chuan — van qua
                                              day du cua an toan)

       Tren Windows khong can Python san: nhap doi vao quickstart.bat —
       file .bat tu tim/cai Python 3.12 roi chay quickstart.py o tren.

Luu y: MT5 terminal va tool Python phai chay tren CUNG 1 may Windows.
"""

import argparse
import getpass
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

# Tim terminal MT5: dung 1 ham duy nhat trong package (khong viet lai
# o day) — xem src/diamondx10/data/mt5_feed.py.
from diamondx10.data.mt5_feed import (  # noqa: E402
    find_mt5_terminal, find_mt5_terminals, resolve_mt5_terminal_path,
    terminal_broker_info)
from diamondx10.dpapi import (  # noqa: E402
    load_github_token as _dpapi_load_github_token,
    load_password as _dpapi_load_password,
    save_github_token as _dpapi_save_github_token,
    save_password as _dpapi_save_password)
from diamondx10.i18n import ensure_utf8_output, get_language, t  # noqa: E402

MIN_PYTHON = (3, 10)
DEFAULT_SERVER = "Exness-MT5Trial6"
DESKS = ["forex", "xauusd", "crypto", "us_securities"]


# ---------------------------------------------------------------- helpers
def is_supported_python(version=None):
    """True neu Python >= 3.10 (code dung cu phap `X | None`)."""
    version = version if version is not None else sys.version_info[:2]
    return tuple(version) >= MIN_PYTHON


def parse_login(value):
    """So login demo hop le: chi gom chu so. Tra int, sai thi None."""
    value = (value or "").strip()
    if value.isdigit():
        return int(value)
    return None


def _pip_install(args, label, lang="en"):
    print(t("term.quickstart.pip_installing", lang, label=label))
    r = subprocess.run(
        [sys.executable, "-m", "pip", "install", *args],
        check=False,
    )
    if r.returncode != 0:
        print(t("term.quickstart.pip_install_failed", lang, label=label,
                code=r.returncode))
        return False
    print(t("term.quickstart.pip_install_ok", lang, label=label))
    return True


def _ensure_pip(lang="en"):
    """Dam bao pip ton tai; nang cap pip neu duoc (loi thi bo qua)."""
    r = subprocess.run([sys.executable, "-m", "pip", "--version"],
                       check=False, capture_output=True)
    if r.returncode != 0:
        print(t("term.quickstart.pip_missing", lang))
        subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"],
                       check=False)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "pip"],
        check=False, capture_output=True,
    )


def check_terminal(mt5_module=None, path=None, lang="en"):
    """Kiem tra MT5 terminal co noi duoc khong (chua can dang nhap).

    Tra (ok, message). mt5_module de truyen vao khi test; None thi
    import that goi MetaTrader5. path: duong dan terminal64.exe (tim
    duoc o buoc quet) — co thi goi mt5.initialize(path=...), khong
    thi goi initialize() khong duong dan.
    """
    if mt5_module is None:
        try:
            import MetaTrader5 as mt5_module
        except ImportError:
            return False, t("term.quickstart.check_terminal_no_package",
                            lang)
    try:
        if path is not None:
            ok = mt5_module.initialize(path=str(path))
        else:
            ok = mt5_module.initialize()
    except Exception as exc:  # noqa: BLE001 — terminal co the loi du kieu
        return False, t("term.quickstart.check_terminal_init_error", lang,
                        detail=exc)
    if not ok:
        return False, t("term.quickstart.check_terminal_connect_failed",
                        lang)
    try:
        info = mt5_module.terminal_info()
        detail = ""
        if info is not None:
            detail = (f" (terminal {getattr(info, 'name', '')} "
                      f"{getattr(info, 'version', '')} "
                      f"build {getattr(info, 'build', '')})")
        return True, t("term.quickstart.check_terminal_ok", lang,
                       detail=detail)
    finally:
        try:
            mt5_module.shutdown()
        except Exception:  # noqa: BLE001 — shutdown loi thi bo qua
            pass


def _terminal_candidates(cfg, search_roots=None):
    """Danh sach terminal ung vien cho buoc chon broker (muc 95).

    Gom: terminal auto-scan (find_mt5_terminals) + duong dan da luu
    trong config (mt5.terminal_path) neu file con ton tai va chua
    co trong danh sach scan. Moi muc: {"path": Path, "broker_id":
    str, "display": str, "saved": bool}. Thu tu scan giu nguyen;
    viec xep lai (FTMO len dau) nam o _order_terminal_candidates.
    """
    saved = str(((cfg or {}).get("mt5") or {}).get("terminal_path")
                or "").strip()
    saved_key = saved.lower()
    candidates, seen = [], set()
    for item in find_mt5_terminals(search_roots=search_roots):
        key = str(item["path"]).lower()
        if key in seen:
            continue
        seen.add(key)
        candidates.append({**item, "saved": key == saved_key})
    if saved and saved_key not in seen:
        path = Path(saved)
        try:
            exists = path.is_file()
        except OSError:
            exists = False
        if exists:
            broker_id, display = terminal_broker_info(path)
            candidates.append({"path": path, "broker_id": broker_id,
                               "display": display, "saved": True})
    return candidates


def _order_terminal_candidates(candidates):
    """Xep thu tu HIEN THI + chon mac dinh (muc 95).

    FTMO luon len dau va la MAC DINH khi co terminal FTMO (lenh
    cua user 2026-12-07 — ke ca khi lan truoc da luu broker khac);
    khong co FTMO thi terminal da luu len truoc, roi den thu tu
    scan. Tra (ordered, default_index).
    """
    def sort_key(item):
        idx, cand = item
        return (0 if cand["broker_id"] == "ftmo" else 1,
                0 if cand.get("saved") else 1,
                idx)
    ordered = [cand for _idx, cand in
               sorted(enumerate(candidates), key=sort_key)]
    default_index = 0
    for i, cand in enumerate(ordered):
        if cand["broker_id"] == "ftmo":
            default_index = i
            break
    else:
        for i, cand in enumerate(ordered):
            if cand.get("saved"):
                default_index = i
                break
    return ordered, default_index


def choose_mt5_terminal(cfg, ask=True, lang="en", search_roots=None):
    """Chon terminal MT5 se dung (muc 95).

    Tra (path: Path | None, broker_id: str | None):
    - bien moi truong MT5_TERMINAL_PATH dat + file ton tai: dung
      ngay, khong hoi (ghi de ro rang nhat cua user);
    - 0 ung vien: (None, None) — main() xu ly nhu truoc (thu noi
      mac dinh roi bao loi neu khong duoc);
    - 1 ung vien: dung luon, khong hoi;
    - >= 2 ung vien: ask=True thi in danh sach (FTMO dau tien) va
      hoi so thu tu — Enter/invalid -> mac dinh (FTMO neu co);
      ask=False (--check-only) thi lay mac dinh, khong hoi.
    """
    override = (os.environ.get("MT5_TERMINAL_PATH") or "").strip()
    if override:
        path = Path(override)
        try:
            if path.is_file():
                broker_id, _display = terminal_broker_info(path)
                return path, broker_id
        except OSError:
            pass
    candidates = _terminal_candidates(cfg, search_roots=search_roots)
    if not candidates:
        return None, None
    ordered, default_index = _order_terminal_candidates(candidates)
    if len(ordered) == 1 or not ask:
        chosen = ordered[default_index]
        return chosen["path"], chosen["broker_id"]
    print(t("term.quickstart.terminal_choice_intro", lang,
            count=len(ordered)))
    for i, cand in enumerate(ordered):
        mark = (t("term.quickstart.terminal_choice_default", lang)
                if i == default_index else "")
        print(t("term.quickstart.terminal_choice_item", lang,
                index=i + 1, display=cand["display"],
                path=cand["path"], mark=mark))
    raw = _ask(t("term.quickstart.terminal_choice_prompt", lang))
    chosen = ordered[default_index]
    if raw:
        try:
            num = int(raw)
        except ValueError:
            num = None
        if num is not None and 1 <= num <= len(ordered):
            chosen = ordered[num - 1]
        else:
            print(t("term.quickstart.terminal_choice_invalid", lang,
                    display=chosen["display"]))
    return chosen["path"], chosen["broker_id"]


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


def check_demo_symbols(feed, cfg, server, suffix=None, lang="en"):
    """Kiem tra symbol tren server demo qua build_symbol_map.

    In 1 dong moi symbol: "[co] EURUSD -> EURUSDm (desk forex)" khi
    tim thay, "[THIEU] ..." khi khong co. Tra (mapping, missing):
    mapping {ten chuan: ten broker | None}, missing [ten chuan, ...].
    Ten broker lay tu build_symbol_map trong mt5_feed (khong tu doan
    hau to o day): Trial chi co *m, Real chi co ten goc.
    """
    from diamondx10.data.mt5_feed import build_symbol_map, resolve_mt5_symbol
    mapping = {}
    missing = []
    for desk in DESKS:
        symbols = (cfg.get("data", {}).get("symbols", {}) or {}).get(desk) or []
        if not symbols:
            continue
        found = build_symbol_map(feed.mt5, list(symbols), server, suffix)
        mapping.update(found)
        for sym in symbols:
            broker = found.get(sym)
            if broker is None:
                missing.append(sym)
                suffixed = resolve_mt5_symbol(sym, server, suffix)
                tried = [suffixed] if suffixed == sym else [suffixed, sym]
                print(t("term.quickstart.symbol_missing", lang, symbol=sym,
                        desk=desk, server=server,
                        tried=", ".join(tried)))
            else:
                print(t("term.quickstart.symbol_found", lang, symbol=sym,
                        broker=broker, desk=desk))
    return mapping, missing


def _missing_symbols_fatal(mapping, missing):
    """Thieu symbol co chan khoi dong khong: chi chan khi KHONG tim
    thay symbol nao (sai server/tai khoan). Thieu mot vai symbol thi
    chi canh bao roi tiep tuc voi cac symbol con lai."""
    return bool(missing) and not any((mapping or {}).values())


def _ask(prompt, default=None):
    """Hoi 1 gia tri; Enter thi lay mac dinh (neu co)."""
    hint = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{hint}: ").strip()
    except EOFError:
        value = ""
    return value or (default or "")


def _ask_password(prompt="Mat khau demo MT5 (nhap an, khong luu vao file)",
                  lang="en"):
    """Nhap mat khau an; chi giu trong bo nho tien trinh nay."""
    try:
        return getpass.getpass(f"{prompt}: ")
    except Exception:
        # Khong co tty (vd chay qua pipe): dung input thuong.
        print(t("term.quickstart.password_not_hidden", lang))
        return _ask(prompt)


def _ask_secret(prompt):
    """Nhap token an (Enter de bo qua)."""
    try:
        return getpass.getpass(f"{prompt}: ")
    except Exception:
        return _ask(prompt)


def _telegram_token_env_name():
    """Ten bien moi truong chua token bot Telegram.

    Doc `bot_token_env:` trong muc telegram: cua config.yaml neu co,
    khong thi mac dinh DIAMONDX10_TELEGRAM_TOKEN (xem
    config.example.yaml).
    """
    try:
        text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    except OSError:
        return "DIAMONDX10_TELEGRAM_TOKEN"
    in_telegram = False
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if not line.startswith((" ", "\t")):
            in_telegram = s.startswith("telegram:")
            continue
        if in_telegram and s.startswith("bot_token_env:"):
            name = s.split(":", 1)[1].strip().strip('"').strip("'")
            if name:
                return name
    return "DIAMONDX10_TELEGRAM_TOKEN"


def _load_broker_password(broker_id):
    """Doc mat khau DPAPI theo broker (muc 95). broker_id=None thi
    goi dung hanh vi cu (file goc, khong doi so) — cac ban truoc
    muc 95 va test cu dua tren duong nay."""
    if broker_id:
        return _dpapi_load_password(broker_id)
    return _dpapi_load_password()


def _save_broker_password(password, broker_id):
    """Luu mat khau DPAPI theo broker (muc 95); broker_id=None thi
    luu vao file goc nhu cu."""
    if broker_id:
        return _dpapi_save_password(password, broker_id)
    return _dpapi_save_password(password)


def _ask_mt5_login_info(old_login, old_server, env=None, lang="en",
                        broker_id=None):
    """Hoi thong tin dang nhap MT5 demo — chi hoi phan con thieu.

    server + login da luu hop le trong config.yaml thi dung lai, chi
    in 1 dong thong bao (khong hoi lai). Thieu phan nao thi hoi phan
    do, noi ro vi sao can. Mat khau: lay tu bien moi truong
    MT5_PASSWORD neu co; khong thi tren Windows doc mat khau da luu
    ma hoa bang DPAPI (muc 81), chua co thi hoi an bang getpass 1
    lan roi tu luu ma hoa; tren Linux van hoi moi lan chay.
    MAT KHAU KHONG BAO GIO duoc ghi vao config.yaml/setx/log —
    chi tra ve trong bo nho de main() dat vao os.environ.
    broker_id (muc 95): ho so dang nhap + file mat khau DPAPI rieng
    theo broker; None thi dung hanh vi cu (file goc).

    Tra (server: str, login: int, password: str).
    """
    env = os.environ if env is None else env
    server = (old_server or "").strip()
    login = parse_login(old_login)
    if server and login is not None:
        print(t("term.quickstart.mt5_reuse", lang, server=server,
                login=login))
    else:
        if not server:
            print(t("term.quickstart.ask_server_missing", lang))
            server = _ask(t("term.quickstart.ask_server", lang),
                          DEFAULT_SERVER)
        if login is None:
            if (old_login or "").strip():
                print(t("term.quickstart.ask_login_invalid", lang))
            else:
                print(t("term.quickstart.ask_login_missing", lang))
            while True:
                raw = _ask(t("term.quickstart.ask_login", lang))
                login = parse_login(raw)
                if login is not None:
                    break
                print(t("term.quickstart.login_must_be_number", lang))
    password = (env.get("MT5_PASSWORD") or "").strip()
    if password:
        print(t("term.quickstart.password_from_env", lang))
    elif sys.platform == "win32":
        # Windows: dung mat khau DPAPI da luu neu co; chua co thi
        # hoi 1 lan roi tu luu ma hoa (muc 81). Tu muc 95 mat khau
        # luu THEO BROKER (broker_id): moi broker 1 file rieng;
        # broker "exness" doc ca file goc cu (fallback trong dpapi).
        password = _load_broker_password(broker_id) or ""
        if password:
            print(t("term.quickstart.password_from_saved", lang))
        else:
            password = _ask_password(
                t("term.quickstart.ask_password", lang), lang=lang)
            if password:
                if _save_broker_password(password, broker_id):
                    print(t("term.quickstart.password_saved_dpapi", lang))
                else:
                    print(t("term.quickstart.password_save_failed", lang))
    else:
        # Linux/macOS: giu hanh vi cu — hoi moi lan chay, khong luu.
        password = _ask_password(t("term.quickstart.ask_password", lang),
                                 lang=lang)
    return server, login, password


def _ask_telegram_info(old_chat_id, env=None, lang="en"):
    """Hoi thong tin Telegram — chi hoi phan con thieu.

    Token: lay tu bien moi truong (ten doc tu `telegram.bot_token_env`
    trong config.yaml, mac dinh DIAMONDX10_TELEGRAM_TOKEN) neu co,
    khong thi hoi an (Enter = bo qua). chat_id: dung lai neu da luu
    trong config.yaml, khong thi hoi (Enter = bo qua).
    Tra (token: str, chat_id: str); chuoi rong nghia la bo qua/thieu.
    Token tra ve KHONG duoc in ra man hinh/log o bat cu cho nao.
    """
    env = os.environ if env is None else env
    token = (env.get(_telegram_token_env_name()) or "").strip()
    if not token:
        print(t("term.quickstart.ask_token_missing", lang))
        token = _ask_secret(t("term.quickstart.ask_token", lang)).strip()
    chat_id = (old_chat_id or "").strip()
    if chat_id:
        print(t("term.quickstart.telegram_chat_reuse", lang,
                chat_id=chat_id))
    else:
        print(t("term.quickstart.ask_chat_missing", lang))
        chat_id = _ask(t("term.quickstart.ask_chat", lang))
    return token, chat_id


def _ensure_github_token(lang="en"):
    """Lay token GitHub cho TA sync (muc 83) — NHO LUON tren may local,
    y het mat khau MT5 (muc 81): hoi 1 lan -> luu ma hoa DPAPI ->
    cac lan sau dung lang, khong hoi lai.

    Thu tu: bien moi truong DIAMONDX10_GITHUB_TOKEN truoc, roi token
    DPAPI da luu, chua co thi hoi an 1 lan roi tu luu (Windows).
    Enter de bo qua: tra "" — live van chay, chi khong day TA len
    GitHub (local mirror van ghi). Tren Linux/macOS: hoi 1 lan, chi
    giu trong bo nho (khong luu — giong mat khau). Khong bao gio in
    token, khong ghi vao config/setx/log."""
    env = os.environ
    token = (env.get("DIAMONDX10_GITHUB_TOKEN") or "").strip()
    if token:
        print(t("term.quickstart.github_token_from_env", lang))
        return token
    if sys.platform == "win32":
        token = _dpapi_load_github_token() or ""
        if token:
            print(t("term.quickstart.github_token_from_saved", lang))
            return token
        print(t("term.quickstart.github_token_intro", lang))
        token = _ask_secret(
            t("term.quickstart.ask_github_token", lang)).strip()
        if token:
            if _dpapi_save_github_token(token):
                print(t("term.quickstart.github_token_saved_dpapi", lang))
            else:
                print(t("term.quickstart.github_token_save_failed", lang))
        return token
    print(t("term.quickstart.github_token_intro", lang))
    return _ask_secret(
        t("term.quickstart.ask_github_token", lang)).strip()


def _is_port_in_use(host, port):
    """True neu co tien trinh dang nghe tren (host, port)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _wait_for_port(host, port, timeout_sec=10.0):
    """Doi cong mo (poll ~0.2s); True neu noi duoc trong timeout_sec."""
    deadline = time.monotonic() + timeout_sec
    while True:
        if _is_port_in_use(host, port):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.2)


def _start_webui(port=8000, host="127.0.0.1", *, popen=None,
                 open_browser=None, lang="en"):
    """Mo web UI (python -m diamondx10.webapi) roi giu o foreground den Ctrl+C.

    Cong da co server chay thi KHONG mo them — chi mo trinh duyet toi
    URL do. Khong thi khoi dong webapi nhu tien trinh con (stdout/
    stderr ke thua terminal nay), doi cong mo (toi da ~10 giay), mo
    trinh duyet, roi doi tien trinh con. Ctrl+C: dung con sach se,
    tra 0. popen/open_browser chi de test truyen fake vao.
    """
    popen = subprocess.Popen if popen is None else popen
    open_browser = webbrowser.open if open_browser is None else open_browser
    url = f"http://{host}:{port}"
    if _is_port_in_use(host, port):
        print(t("term.quickstart.webui_already_running", lang, url=url))
        try:
            open_browser(url)
        except Exception:  # noqa: BLE001 — khong mo duoc trinh duyet thi thoi
            pass
        return 0
    print(t("term.quickstart.webui_starting", lang))
    try:
        proc = popen(
            [sys.executable, "-m", "diamondx10.webapi"],
            cwd=ROOT, env=_child_env(),
        )
    except Exception as exc:  # noqa: BLE001 — khoi dong loi thi bao + dung
        print(t("term.quickstart.webui_start_failed", lang, detail=exc))
        return 1
    if not _wait_for_port(host, port, 10.0):
        print(t("term.quickstart.webui_port_timeout", lang,
                timeout=10, port=port))
    print(t("term.quickstart.webui_ready", lang, url=url))
    try:
        open_browser(url)
    except Exception:  # noqa: BLE001 — khong mo duoc trinh duyet thi thoi
        pass
    try:
        return proc.wait()
    except KeyboardInterrupt:
        print(t("term.quickstart.webui_stopped", lang))
        try:
            alive = proc.poll() is None
        except (KeyboardInterrupt, Exception):
            # Fake khong co poll() / Ctrl+C lan nua: cu dung con.
            alive = True
        if alive:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                # Qua 10s van chua dung, hoac Ctrl+C lan nua: kill.
                try:
                    proc.kill()
                except (KeyboardInterrupt, Exception):
                    pass
                try:
                    proc.wait()
                except (KeyboardInterrupt, Exception):
                    pass
        return 0


def _headless_components(cfg):
    """Danh sach (ten, argv) cua START ALL chay ngam (muc 101).

    CUNG lenh nhu webapi._start_all (nut START ALL cua web UI):
    live cho MOI desk active trong config (capital.active_desks —
    qua live.active_live_desks, che do --recommend-only), telegram
    listener, verdict-watch. Desk doc tu config DA GHI o buoc 4 —
    KHONG hoi tuong tac o che do nay. Config khong co desk active
    thi roi ve ["forex"] nhu mac dinh cu cua webapi.
    """
    desks = []
    try:
        from diamondx10.live import active_live_desks
        desks = [str(d) for d in (active_live_desks(cfg) or [])]
    except Exception:  # noqa: BLE001 — config/module loi thi mac dinh
        desks = []
    if not desks:
        desks = ["forex"]
    components = []
    for desk in desks:
        components.append((
            f"live-{desk}",
            [sys.executable, "-m", "diamondx10", "live",
             "--desk", desk, "--recommend-only"]))
    components.append((
        "listener",
        [sys.executable, "-m", "diamondx10", "telegram-listen"]))
    components.append((
        "verdict-watch",
        [sys.executable, "-m", "diamondx10", "verdict-watch"]))
    return components


def _stop_headless_procs(procs, timeout=10):
    """Dung sach cac tien trinh con headless: terminate -> cho ->
    qua timeout thi kill. Nuot moi loi (ke ca Ctrl+C lan 2) — muc
    tieu la khong de tien trinh mo coi o bat ky duong thoat nao."""
    for _name, proc in procs:
        try:
            alive = proc.poll() is None
        except (KeyboardInterrupt, Exception):  # noqa: BLE001
            alive = True
        if not alive:
            continue
        try:
            proc.terminate()
        except (KeyboardInterrupt, Exception):  # noqa: BLE001
            pass
        try:
            proc.wait(timeout=timeout)
        except (KeyboardInterrupt, Exception):  # noqa: BLE001
            try:
                proc.kill()
            except (KeyboardInterrupt, Exception):  # noqa: BLE001
                pass
            try:
                proc.wait()
            except (KeyboardInterrupt, Exception):  # noqa: BLE001
                pass


def _run_headless(*, cfg=None, popen=None, lang="en",
                  poll_interval=0.2, stop_timeout=10, sleep=None):
    """START ALL chay ngam (muc 101 — Phu lenh 2026-12-07 20:17):
    quickstart --no-webui chay live + listener + verdict-watch o
    foreground, KHONG mo web UI, den khi Ctrl+C.

    - Thanh phan: _headless_components (cung lenh webapi START ALL).
    - Env con = _child_env() — ke thua MT5_PASSWORD ma buoc 3 da dat
      vao os.environ cua tien trinh nay (chi trong bo nho, khong in,
      khong ghi them o dau) — sua dung papercut "CLI doc lap khong
      doc duoc file DPAPI" cho duong chay ngam.
    - Output con doc theo dong, in kem tien to [ten-thanh-phan].
    - Ctrl+C: dung sach moi con (terminate -> wait -> kill), in tom
      tat, tra 0. Mot con chet bat thuong: bao ro con nao + ma
      thoat, dung cac con con lai, tra 1. Khoi dong loi 1 con: dung
      cac con da chay, tra 1.
    popen/sleep chi de test truyen fake vao.
    """
    popen = subprocess.Popen if popen is None else popen
    sleep = time.sleep if sleep is None else sleep
    if cfg is None:
        try:
            from diamondx10.config import load_config
            cfg = load_config()
        except Exception:  # noqa: BLE001 — config loi thi cfg rong
            cfg = {}
    components = _headless_components(cfg)
    names = ", ".join(name for name, _argv in components)
    desks = [name[len("live-"):] for name, _a in components
             if name.startswith("live-")]
    symbols = ", ".join(
        str(s) for s in
        ((cfg.get("live") or {}).get("enabled_symbols") or [])) or "-"
    print(t("term.quickstart.headless_banner", lang, components=names))
    procs = []
    readers = []

    def _pump(name, proc):
        try:
            for line in proc.stdout:
                print(f"[{name}] {line}", end="", flush=True)
        except Exception:  # noqa: BLE001 — pipe dong thi thread xong
            pass

    for name, argv in components:
        try:
            proc = popen(argv, cwd=ROOT, env=_child_env(),
                         stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1)
        except Exception as exc:  # noqa: BLE001 — khoi dong loi thi bao
            print(t("term.quickstart.headless_start_failed", lang,
                    name=name, detail=exc))
            _stop_headless_procs(procs, stop_timeout)
            return 1
        procs.append((name, proc))
        reader = threading.Thread(target=_pump, args=(name, proc),
                                  daemon=True)
        reader.start()
        readers.append(reader)
    print(t("term.quickstart.headless_running", lang,
            desks=", ".join(desks), symbols=symbols))
    died = None
    try:
        while died is None:
            for name, proc in procs:
                code = proc.poll()
                if code is not None:
                    died = (name, code)
                    break
            if died is None:
                sleep(poll_interval)
    except KeyboardInterrupt:
        print(t("term.quickstart.headless_stopping", lang))
        _stop_headless_procs(procs, stop_timeout)
        for reader in readers:
            reader.join(timeout=2)
        print(t("term.quickstart.headless_stopped", lang,
                components=names))
        return 0
    print(t("term.quickstart.headless_child_died", lang,
            name=died[0], code=died[1]))
    _stop_headless_procs(procs, stop_timeout)
    for reader in readers:
        reader.join(timeout=2)
    return 1


def _persist_token_env(token, existing="", lang="en"):
    """Luu token bot vao bien moi truong user tren Windows (setx).

    Chi chay tren Windows, chi khi user vua nhap token moi (khac gia tri
    da co trong bien moi truong). Khong bao gio in token ra man hinh/log.
    Tra True neu setx bao thanh cong.
    """
    if not token or token == existing or sys.platform != "win32":
        return False
    try:
        proc = subprocess.run(
            ["setx", "DIAMONDX10_TELEGRAM_TOKEN", token],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30)
        ok = proc.returncode == 0
    except Exception:
        ok = False
    if ok:
        print(t("term.quickstart.token_saved", lang))
    else:
        print(t("term.quickstart.token_save_failed", lang))
    return ok


def _read_existing_config():
    """Doc login/server + muc telegram cu trong config.yaml neu co.

    Tra (login, server, telegram_enabled, telegram_chat_id) de goi y
    mac dinh va giu lai cai dat Telegram khi ghi lai config.
    """
    cfg_path = ROOT / "config.yaml"
    login, server = "", ""
    tg_enabled, tg_chat_id = False, ""
    if cfg_path.exists():
        in_telegram = False
        for line in cfg_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s:
                continue
            if not line.startswith((" ", "\t")):
                in_telegram = s.startswith("telegram:")
            if s.startswith("login:"):
                login = s.split(":", 1)[1].strip()
            elif s.startswith("server:"):
                server = s.split(":", 1)[1].strip().strip('"').strip("'")
            elif in_telegram and s.startswith("enabled:"):
                tg_enabled = s.split(":", 1)[1].strip().lower() == "true"
            elif in_telegram and s.startswith("chat_id:"):
                tg_chat_id = s.split(":", 1)[1].strip().strip('"').strip("'")
    return login, server, tg_enabled, tg_chat_id


def _apply_telegram_to_config_text(text, enabled, chat_id):
    """Ap dung muc telegram (enabled/chat_id) vao noi dung config.yaml.

    Tim khoi `telegram:` o cap cao nhat roi doi 2 dong enabled/chat_id
    trong khoi do; khong co khoi thi them moi o cuoi file. Cac muc khac
    giu nguyen (khong ghi de toan bo file).
    """
    lines = text.splitlines()
    out = []
    in_telegram = False
    seen_telegram = False
    seen_enabled = False
    seen_chat_id = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            out.append(line)
            continue
        if not line.startswith((" ", "\t")):
            if in_telegram:
                if not seen_enabled:
                    out.append(f"  enabled: {'true' if enabled else 'false'}")
                if not seen_chat_id:
                    out.append(f'  chat_id: "{chat_id}"')
                in_telegram = False
            if stripped.startswith("telegram:"):
                in_telegram = True
                seen_telegram = True
                seen_enabled = False
                seen_chat_id = False
            out.append(line)
            continue
        if in_telegram:
            if stripped.startswith("enabled:"):
                out.append(f"  enabled: {'true' if enabled else 'false'}")
                seen_enabled = True
                continue
            if stripped.startswith("chat_id:"):
                out.append(f'  chat_id: "{chat_id}"')
                seen_chat_id = True
                continue
        out.append(line)
    if in_telegram:
        if not seen_enabled:
            out.append(f"  enabled: {'true' if enabled else 'false'}")
        if not seen_chat_id:
            out.append(f'  chat_id: "{chat_id}"')
    elif not seen_telegram:
        if out and out[-1].strip():
            out.append("")
        out.append("telegram:")
        out.append(f"  enabled: {'true' if enabled else 'false'}")
        out.append(f'  chat_id: "{chat_id}"')
        out.append("  bot_token_env: DIAMONDX10_TELEGRAM_TOKEN")
    return "\n".join(out) + "\n"


def _update_telegram_config(chat_id, enabled=True):
    """Ghi muc telegram vao config.yaml local (khong doi muc khac)."""
    cfg_path = ROOT / "config.yaml"
    text = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    text = _apply_telegram_to_config_text(text, enabled, chat_id)
    cfg_path.write_text(text, encoding="utf-8")


def _apply_terminal_path_to_config_text(text, terminal_path):
    """Ghi duong dan terminal vao muc mt5: cua noi dung config.yaml.

    Duong dan Windows ghi bang dau / (vd C:/Program Files/MetaTrader 5
    EXNESS/terminal64.exe) de YAML doc duoc. Tim khoi `mt5:` o cap cao
    nhat roi doi dong terminal_path trong khoi do; khong co dong thi
    chen them; khong co khoi mt5 thi them moi o cuoi file.
    """
    value = str(terminal_path).replace("\\", "/")
    line = f'  terminal_path: "{value}"'
    lines = text.splitlines()
    out = []
    in_mt5 = False
    seen_mt5 = False
    seen_path = False
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            out.append(raw)
            continue
        if not raw.startswith((" ", "\t")):
            if in_mt5 and not seen_path:
                out.append(line)
                seen_path = True
            in_mt5 = stripped.startswith("mt5:")
            if in_mt5:
                seen_mt5 = True
                seen_path = False
            out.append(raw)
            continue
        if in_mt5 and stripped.startswith("terminal_path:"):
            out.append(line)
            seen_path = True
            continue
        out.append(raw)
    if in_mt5 and not seen_path:
        out.append(line)
        seen_path = True
    elif not seen_mt5:
        if out and out[-1].strip():
            out.append("")
        out.append("mt5:")
        out.append(line)
    return "\n".join(out) + "\n"


def _normalize_profile(raw):
    """Chuan hoa 1 ho so broker: {"login": int, "server": str} +
    "allow_non_demo": bool CHI khi khoa co mat trong ho so tho
    (de phan biet "chua dat" voi "dat false")."""
    if not isinstance(raw, dict):
        return {"login": 0, "server": ""}
    login = parse_login(str(raw.get("login") or ""))
    prof = {"login": login if login is not None else 0,
            "server": str(raw.get("server") or "").strip()}
    if "allow_non_demo" in raw:
        prof["allow_non_demo"] = raw.get("allow_non_demo") is True
    return prof


def migrate_mt5_profiles(cfg):
    """Doc mt5.profiles tu 1 config dict (muc 95).

    Chua co profiles thi DI TRU: login/server top-level cu (ban
    truoc muc 95 — chi co 1 broker Exness) thanh ho so "exness".
    Tra {} neu khong co gi de di tru (config trong lan dau).
    """
    mt5_cfg = (cfg or {}).get("mt5") or {}
    if not isinstance(mt5_cfg, dict):
        return {}
    profiles = {}
    raw = mt5_cfg.get("profiles")
    if isinstance(raw, dict):
        for broker, prof in raw.items():
            broker = str(broker).strip().lower()
            if broker:
                profiles[broker] = _normalize_profile(prof)
    if not profiles:
        login = parse_login(str(mt5_cfg.get("login") or ""))
        server = str(mt5_cfg.get("server") or "").strip()
        if login is not None or server:
            profiles["exness"] = {"login": login or 0,
                                  "server": server}
    return profiles


def merge_profile_defaults(profiles, example_profiles):
    """Ghep ho so da luu LEN TREN mac dinh ship trong
    config.example.yaml (muc 95): login/server lay tu ho so da
    luu; khoa tuy chon (allow_non_demo) chi ghi de khi ho so da
    luu co dat — khong thi giu mac dinh ship (vd ftmo ship san
    allow_non_demo: true)."""
    merged = {}
    for broker, prof in (example_profiles or {}).items():
        broker = str(broker).strip().lower()
        if broker:
            merged[broker] = _normalize_profile(prof)
    for broker, prof in (profiles or {}).items():
        broker = str(broker).strip().lower()
        if not broker:
            continue
        norm = _normalize_profile(prof)
        base = merged.get(broker, {"login": 0, "server": ""})
        base["login"] = norm["login"]
        base["server"] = norm["server"]
        if "allow_non_demo" in norm:
            base["allow_non_demo"] = norm["allow_non_demo"]
        merged[broker] = base
    return merged


def _yaml_quote(value):
    """Quote 1 chuoi thanh YAML double-quoted an toan."""
    return '"' + str(value).replace("\\", "\\\\").replace(
        '"', '\\"') + '"'


def _apply_mt5_profiles_to_config_text(text, profiles, broker_id):
    """Ghi mt5.broker + mt5.profiles vao khoi `mt5:` cua noi dung
    config.yaml (muc 95).

    Xoa dong `broker:` cu va khoi `profiles:` cu trong mt5: (neu
    co) roi chen khoi moi ngay sau dong `mt5:`. Khong co khoi mt5
    thi them moi o cuoi file. Ho so cua broker dang dung da duoc
    main() cap nhat vao `profiles` truoc khi goi; mt5.login/server
    top-level (ban sao cua ho so dang dung) do _write_config ghi
    rieng nhu cu.
    """
    block = [f"  broker: {_yaml_quote(broker_id or '')}"]
    if profiles:
        block.append("  profiles:")
        for broker in sorted(profiles):
            prof = profiles[broker] or {}
            block.append(f"    {broker}:")
            block.append(f"      login: {int(prof.get('login') or 0)}")
            block.append(
                f"      server: {_yaml_quote(prof.get('server') or '')}")
            if "allow_non_demo" in prof:
                block.append(
                    "      allow_non_demo: "
                    f"{'true' if prof['allow_non_demo'] else 'false'}")
    else:
        block.append("  profiles: {}")
    lines = text.splitlines()
    out = []
    in_mt5 = False
    seen_mt5 = False
    skipping_profiles = False
    for raw in lines:
        stripped = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        if stripped and indent == 0:
            in_mt5 = stripped.startswith("mt5:")
            skipping_profiles = False
            if in_mt5:
                seen_mt5 = True
                out.append(raw)
                out.extend(block)
                continue
            out.append(raw)
            continue
        if in_mt5:
            if skipping_profiles:
                if stripped and indent > 2:
                    continue
                skipping_profiles = False
            if indent == 2 and stripped.startswith("broker:"):
                continue
            if indent == 2 and stripped.startswith("profiles:"):
                skipping_profiles = True
                continue
        out.append(raw)
    if not seen_mt5:
        if out and out[-1].strip():
            out.append("")
        out.append("mt5:")
        out.extend(block)
    return "\n".join(out) + "\n"


def _apply_language_to_config_text(text, language):
    """Giu lai muc `language:` cu khi ghi lai config.yaml.

    quickstart ghi lai config tu file mau (mac dinh en) — khong giu
    thi nguoi dung dang dung en se bi tra ve vi sau moi lan chay.
    Tim dong `language:` o cap cao nhat roi doi gia tri; khong co
    dong thi them moi o cuoi file.
    """
    language = language if language in ("vi", "en") else "en"
    lines = text.splitlines()
    out = []
    seen = False
    for line in lines:
        if not line.startswith((" ", "\t")) and line.strip().startswith(
                "language:"):
            out.append(f"language: {language}")
            seen = True
            continue
        out.append(line)
    if not seen:
        if out and out[-1].strip():
            out.append("")
        out.append(f"language: {language}")
    return "\n".join(out) + "\n"


def _write_config(server, login, telegram_enabled=False, telegram_chat_id="",
                  terminal_path=None, language=None, lang="en",
                  profiles=None, broker_id=None):
    """Ghi config.yaml tu config.example.yaml; KHONG ghi mat khau.

    Giu lai cai dat Telegram cu (enabled/chat_id) neu co, de ghi lai
    config khong tat mat canh bao da bat. terminal_path: duong dan
    terminal64.exe tim duoc o buoc 2 — co thi ghi vao muc mt5: (dau /),
    khong co thi giu mac dinh trong file mau (terminal_path: "").
    language: ngon ngu dang dung trong config cu (neu co) — giu lai
    de khong tra nguoi dung en ve vi; None thi giu mac dinh file mau.
    profiles/broker_id (muc 95): ho so dang nhap theo broker — co
    truyen thi ghi mt5.broker + mt5.profiles (da ghep mac dinh ship
    trong file mau); login/server o tren la ban sao cua ho so dang
    dung ghi vao mt5.login/server top-level nhu cu. profiles=None
    thi giu nguyen khoi profiles cua file mau.
    """
    example = ROOT / "config.example.yaml"
    text = example.read_text(encoding="utf-8")
    # Neo vao dong config that (newline + indent): needle tran
    # "provider: simulated" trung dong COMMENT "# provider: simulated
    # | mt5" o tren truoc, khien config sinh ra giu provider simulated
    # va step 6 dry-run chet (muc 96).
    text = text.replace("\n  provider: simulated", "\n  provider: mt5", 1)
    text = text.replace("login: 0", f"login: {login}", 1)
    text = text.replace('server: ""', f'server: "{server}"', 1)
    text = _apply_telegram_to_config_text(text, telegram_enabled,
                                          telegram_chat_id)
    if terminal_path is not None:
        text = _apply_terminal_path_to_config_text(text, terminal_path)
    if profiles is not None:
        example_profiles = {}
        try:
            import yaml as _yaml
            example_cfg = _yaml.safe_load(
                example.read_text(encoding="utf-8")) or {}
            example_profiles = (
                (example_cfg.get("mt5") or {}).get("profiles") or {})
        except Exception:  # noqa: BLE001 — file mau loi thi bo mac dinh
            example_profiles = {}
        merged = merge_profile_defaults(profiles, example_profiles)
        text = _apply_mt5_profiles_to_config_text(text, merged,
                                                  broker_id)
    if language is not None:
        text = _apply_language_to_config_text(text, language)
    (ROOT / "config.yaml").write_text(text, encoding="utf-8")
    print(t("term.quickstart.config_written", lang))
    print(t("term.quickstart.config_no_password", lang))


def _child_env():
    """Env cho tien trinh con: them src/ vao PYTHONPATH de
    `python -m diamondx10` tim duoc package (tien trinh con KHONG ke
    thua sys.path cua tien trinh nay). Dat PYTHONUNBUFFERED=1 de
    stdout cua tien trinh con khong bi block-buffer khi ghi ra pipe
    (~8KB) — log chay thang ra man hinh / log viewer trong luc tien
    trinh con van dang chay, thay vi don den khi ket thuc."""
    env = dict(os.environ)
    src = str(ROOT / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = src + (os.pathsep + existing if existing else "")
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _run_cli(argv):
    """Chay lenh diamondx10 that (tai su dung code da test).

    Tien trinh con KHONG ke thua sys.path cua tien trinh nay, nen phai
    them src/ vao PYTHONPATH — neu khong `python -m diamondx10` se loi
    "No module named diamondx10" khi chay tren may that.
    """
    r = subprocess.run(
        [sys.executable, "-m", "diamondx10", *argv],
        cwd=ROOT, env=_child_env(), check=False,
    )
    return r.returncode


def _run_test_suite(lang="en"):
    """Chay bo kiem tra test_run.py (chi kiem tra, KHONG dat lenh).

    Tra exit code cua test_run.py (0 = tat ca PASS, 1 = co buoc LOI).
    Log chi tiet ghi ra logs/test-run-*.log; ket qua hien truc tiep
    tren man hinh khi chay.
    """
    print(t("term.quickstart.running_tests", lang))
    r = subprocess.run([sys.executable, str(ROOT / "test_run.py")],
                       cwd=ROOT, env=_child_env(), check=False)
    return r.returncode


def _ensure_muse_browser(lang="en"):
    """Kiem tra/cai Playwright + Chromium cho Muse o buoc 1.

    Goi ensure_muse_browser_ready() trong diamondx10.muse_browser.
    Import LAZY trong ham: helper moi duoc viet, chua chac da co
    trong moi ban, va quickstart phai chay duoc ca khi module chua
    co helper (luc do chi canh bao roi chay tiep). Tra True neu
    san sang, False neu khong. KHONG BAO GIO raise, khong doi
    exit code: Muse la tuy chon, cai loi khong chan trading.
    Sau khi cai MOI xong, chinh helper in 3 buoc dang nhap lan
    dau — khong in lai o day.
    """
    try:
        from diamondx10.muse_browser import ensure_muse_browser_ready
    except Exception:  # noqa: BLE001 — helper chua co thi chi canh bao
        print(t("term.quickstart.muse_not_checkable", lang))
        print(t("term.quickstart.muse_manual", lang))
        print(t("term.quickstart.muse_optional", lang))
        return False
    try:
        ready = ensure_muse_browser_ready()
    except Exception:  # noqa: BLE001 — loi cai dat thi chi canh bao
        print(t("term.quickstart.muse_install_failed", lang))
        print(t("term.quickstart.muse_manual", lang))
        print(t("term.quickstart.muse_optional", lang))
        return False
    if not ready:
        print(t("term.quickstart.muse_not_installed", lang))
        print(t("term.quickstart.muse_manual", lang))
        print(t("term.quickstart.muse_optional", lang))
        return False
    return True


# ---------------------------------------------------------------- main
def main(argv=None):
    # Windows: stdout la pipe thi locale mac dinh cp1252 — xem
    # i18n.ensure_utf8_output (loi 2026-11-29: buoc [7] report crash).
    ensure_utf8_output()
    p = argparse.ArgumentParser(description="DiamondX10 quickstart (MT5 DEMO)")
    p.add_argument("mode", nargs="?", default="",
                   help="che do chay: 'test' = che do TEST (muc 76) — live "
                        "gui ngay 1 khuyen nghi THU cho XAUUSD; de trong "
                        "= chay thuong (chi tin hieu dat chuan moi co "
                        "khuyen nghi)")
    p.add_argument("--skip-install", action="store_true",
                   help="bo qua buoc cai goi pip")
    p.add_argument("--check-only", action="store_true",
                   help="chi kiem tra san sang (cai goi + terminal), "
                        "khong hoi dang nhap")
    p.add_argument("--trade", action="store_true",
                   help="sau dry-run, hoi co dat lenh DEMO theo tin hieu khong")
    p.add_argument("--live-once", action="store_true",
                   help="sau dry-run, chay 1 chu ky live M15 cho ca 4 desk "
                        "(co the dat lenh DEMO)")
    p.add_argument("--live", action="store_true",
                   help="sau dry-run, chay vong lap live M15 lien tuc cho "
                        "1 desk (Ctrl+C de dung)")
    p.add_argument("--skip-tests", action="store_true",
                   help="bo qua buoc kiem tra test_run.py o buoc 7")
    p.add_argument("--skip-muse-setup", action="store_true",
                   help="bo qua kiem tra/cai Playwright/Chromium cho Muse "
                        "o buoc 1")
    p.add_argument("--no-webui", action="store_true",
                   help="START ALL chay ngam (muc 101): khong mo web "
                        "UI, chay live + listener + verdict-watch o "
                        "foreground den khi Ctrl+C (nay la mac dinh; "
                        "giu lai de tuong thich)")
    p.add_argument("--webui", action="store_true",
                   help="mo web UI sau buoc 8 (mac dinh moi: chay "
                        "ngam, khong mo web UI)")
    p.add_argument("--setup-only", action="store_true",
                   help="chi cai dat roi thoat — khong mo web UI, "
                        "khong chay headless (dung cho script/test)")
    args = p.parse_args(argv)

    # Ngon ngu cho toan bo terminal: doc tu config.yaml cu neu co
    # (chua co file thi mac dinh en); buoc [4] ghi lai giu nguyen
    # ngon ngu nay de khong tra nguoi dung en ve vi.
    try:
        from diamondx10.config import load_config
        _existing_cfg = load_config(ROOT / "config.yaml")
        if not isinstance(_existing_cfg, dict):
            _existing_cfg = {}
    except Exception:  # noqa: BLE001 — chua co yaml/config thi dung en
        _existing_cfg = {}
    # Quy tac 68: output cua quickstart LUON tieng Anh — khong doc
    # `language:` cua config (chi danh cho web UI). Gia tri language:
    # cu van duoc giu lai khi ghi config (xem _write_config).
    lang = "en"

    def T(key, **kwargs):
        return t(key, lang, **kwargs)

    print(T("term.quickstart.header"))
    print("=" * 68)

    # Che do TEST (muc 76): dat bien moi truong cho CA TIEN TRINH NAY
    # (ke thua xuong web UI qua _child_env, roi xuong live/listener
    # qua webapi._spawn_proc) — live doc bien nay de gui 1 khuyen
    # nghi THU cho XAUUSD. Dat ngay tu dau de ca --check-only cung
    # thay duoc che do (test chi kiem tra arg, khong chay live).
    test_mode = (args.mode or "").strip().lower() == "test"
    if test_mode:
        os.environ["DIAMONDX10_TEST_MODE"] = "1"
        print(T("term.quickstart.test_mode"))

    # --- 0. Python ---------------------------------------------------
    print(T("term.quickstart.step0"))
    if not is_supported_python():
        print(T("term.quickstart.python_too_old",
                major=sys.version_info.major,
                minor=sys.version_info.minor))
        print(T("term.quickstart.python_download"))
        return 1
    print(T("term.quickstart.python_ok",
            major=sys.version_info.major,
            minor=sys.version_info.minor, platform=sys.platform))

    # --- 1. Cai goi (tu dong) ----------------------------------------
    print(T("term.quickstart.step1"))
    if args.skip_install:
        print(T("term.quickstart.skip_install"))
    else:
        _ensure_pip(lang)
        if not _pip_install(["-r", str(ROOT / "requirements.txt")],
                            "requirements.txt", lang):
            print(T("term.quickstart.requirements_failed"))
            return 1
        if not _pip_install(["MetaTrader5"], "MetaTrader5 (Windows)", lang):
            print(T("term.quickstart.mt5_windows_only"))
            print(T("term.quickstart.running_on", platform=sys.platform))
            print(T("term.quickstart.run_on_windows"))
            return 1
        # Playwright/Chromium cho Muse (tuy chon): cai loi chi canh bao,
        # khong dung chay. --skip-install o tren da bo qua ca muc nay.
        if args.skip_muse_setup:
            print(T("term.quickstart.skip_muse"))
        else:
            _ensure_muse_browser(lang)

    # --- 2. Kiem tra MT5 terminal (truoc khi hoi dang nhap) -----------
    print(T("term.quickstart.step2"))
    # Muc 95: co nhieu terminal thi cho user CHON broker (mac dinh
    # FTMO); 1 terminal thi dung luon; bien MT5_TERMINAL_PATH ghi
    # de thi khong hoi. --check-only khong hoi (lay mac dinh).
    terminal, broker_id = choose_mt5_terminal(
        _existing_cfg, ask=not args.check_only, lang=lang)
    if terminal is not None:
        print(T("term.quickstart.terminal_found", path=terminal))
    else:
        print(T("term.quickstart.terminal_not_found"))
    ok, msg = check_terminal(path=terminal, lang=lang)
    print(f"  {'OK' if ok else '!'}: {msg}")
    if not ok:
        print(T("term.quickstart.terminal_not_installed_help"))
        return 1

    if args.check_only:
        print("=" * 68)
        print(T("term.quickstart.check_only_ready"))
        print(T("term.quickstart.check_only_rerun"))
        print("  python quickstart.py")
        return 0

    # --- 3. Hoi thong tin dang nhap (chi hoi khi may da san sang) -----
    print(T("term.quickstart.step3"))
    old_login, old_server, old_tg_enabled, old_tg_chat_id = _read_existing_config()
    # Muc 95: dang nhap theo HO SO cua broker vua chon — broker nao
    # dung login/server + mat khau DPAPI cua broker do; ho so cu
    # (top-level truoc muc 95) da di tru thanh ho so "exness".
    profiles = migrate_mt5_profiles(_existing_cfg)
    if broker_id:
        prof = dict(profiles.get(broker_id) or {})
        ask_login = str(prof["login"]) if prof.get("login") else ""
        server, login, password = _ask_mt5_login_info(
            ask_login, prof.get("server") or "", lang=lang,
            broker_id=broker_id)
        prof["login"] = login
        prof["server"] = server
        profiles[broker_id] = prof
    else:
        server, login, password = _ask_mt5_login_info(old_login, old_server,
                                                      lang=lang)
    if not password:
        print(T("term.quickstart.password_missing"))
        return 1
    # Chi giu trong bo nho tien trinh nay; tat script la mat.
    os.environ["MT5_PASSWORD"] = password

    # --- 4. Ghi config.yaml (khong mat khau) --------------------------
    print(T("term.quickstart.step4"))
    _write_config(server, login, old_tg_enabled, old_tg_chat_id,
                  terminal_path=terminal,
                  language=get_language(_existing_cfg), lang=lang,
                  profiles=profiles if broker_id else None,
                  broker_id=broker_id)

    # --- 5. Dang nhap MT5 + kiem tra demo + symbol --------------------
    print(T("term.quickstart.step5"))
    try:
        from diamondx10.config import load_config
        from diamondx10.data.mt5_feed import MT5Feed
        from diamondx10.execution import (
            account_gate, warn_non_demo_accepted)
    except ImportError as exc:
        print(T("term.quickstart.error", detail=exc))
        return 1
    cfg = load_config()
    # Quy tac 68: output cua quickstart LUON tieng Anh (xem tren).
    lang = "en"
    suffix = _mt5_symbol_suffix(cfg)
    first_symbol = (cfg.get("data", {}).get("symbols", {}) or {}).get("forex", ["EURUSD"])[0]
    try:
        feed = MT5Feed(first_symbol, login=int(login), server=server,
                       path=terminal, symbol_suffix=suffix)
    except (ImportError, ConnectionError, ValueError, TypeError) as exc:
        # TypeError: MT5Feed chua nhan symbol_suffix (ban mt5_feed cu).
        print(T("term.quickstart.error", detail=exc))
        return 1
    try:
        account = feed.account_info()
        # Cong tai khoan (muc 95): demo thi qua; khong demo chi qua
        # khi ho so broker dang dung co allow_non_demo — va PHAI
        # canh bao LOUD + ghi decisions log, khong bao gio im lang.
        allowed, via_flag = account_gate(cfg, None, account, server)
        if not allowed:
            print(T("term.quickstart.not_demo"))
            return 1
        if via_flag:
            print(T("term.quickstart.non_demo_accepted",
                    broker=broker_id or "?"))
            warn_non_demo_accepted(cfg, account, server)
            print(T("term.quickstart.funded_account",
                    login=getattr(account, 'login', login),
                    server=getattr(account, 'server', server),
                    balance=getattr(account, 'balance', '?')))
        else:
            print(T("term.quickstart.demo_account",
                    login=getattr(account, 'login', login),
                    server=getattr(account, 'server', server),
                    balance=getattr(account, 'balance', '?')))
        print(T("term.quickstart.symbols_on_server"))
        try:
            _mapping, missing = check_demo_symbols(feed, cfg, server,
                                                   suffix, lang=lang)
        except ImportError as exc:
            # build_symbol_map chua co trong mt5_feed (ban cu).
            print(T("term.quickstart.error", detail=exc))
            return 1
        if missing:
            if _missing_symbols_fatal(_mapping, missing):
                print(T("term.quickstart.symbols_missing", count=len(missing),
                        server=server))
                return 1
            print(T("term.quickstart.symbols_missing_warn",
                    count=len(missing), server=server,
                    missing=", ".join(missing)))
    finally:
        feed.close()

    # --- 6. Dry-run tin hieu 4 desk -----------------------------------
    print(T("term.quickstart.step6"))
    failed = 0
    for desk in DESKS:
        print(f"--- desk {desk} ---")
        rc = _run_cli(["mt5-dry-run", "--desk", desk])
        if rc != 0:
            failed += 1
            print(T("term.quickstart.dry_run_failed", desk=desk, code=rc))
    print("=" * 68)
    if failed:
        print(T("term.quickstart.dry_run_some_failed", count=failed))
        return 1
    print(T("term.quickstart.dry_run_done"))
    print(T("term.quickstart.see_signal_history"))

    # --- 7. Telegram + chay bo test -------------------------------------
    print(T("term.quickstart.step7"))
    token_env_name = _telegram_token_env_name()
    old_token = os.environ.get(token_env_name, "")
    token, chat_id = _ask_telegram_info(old_tg_chat_id, lang=lang)
    if token:
        os.environ[token_env_name] = token
        if token_env_name == "DIAMONDX10_TELEGRAM_TOKEN":
            _persist_token_env(token, old_token, lang)
        else:
            print(T("term.quickstart.token_env_custom"))
    if chat_id:
        _update_telegram_config(chat_id)
        print(T("term.quickstart.telegram_enabled", chat_id=chat_id))
        if token:
            print(T("term.quickstart.telegram_will_send"))
        else:
            if token_env_name == "DIAMONDX10_TELEGRAM_TOKEN":
                print(T("term.quickstart.telegram_no_token"))
            else:
                print(T("term.quickstart.telegram_no_token_env",
                        env_name=token_env_name))
    elif not token:
        # Bo qua Telegram hoan toan: tat Telegram trong config; dang
        # nhap OTP cua web UI se dung ma hien tren terminal server.
        _update_telegram_config("", enabled=False)
        print(T("term.quickstart.telegram_disabled_otp"))
    else:
        print(T("term.quickstart.telegram_skipped"))

    # --- 7b. Token GitHub cho TA sync (muc 83) -------------------------
    # Ho i 1 lan roi luu MA HOA bang DPAPI (giong mat khau MT5 muc 81);
    # cac lan sau dung lang, khong hoi lai. Enter de bo qua — live van
    # chay, chi khong day TA len GitHub (local mirror van ghi).
    gh_token = _ensure_github_token(lang=lang)
    if gh_token:
        os.environ["DIAMONDX10_GITHUB_TOKEN"] = gh_token

    if args.skip_tests:
        print(T("term.quickstart.skip_tests"))
    else:
        rc = _run_test_suite(lang)
        if rc != 0:
            print("=" * 68)
            print(T("term.quickstart.tests_have_failures"))
            print(T("term.quickstart.fix_before_live"))
            confirm = _ask("Tiep tuc bat chap cac loi tren? "
                           "Go ro 'tiep tuc' de xac nhan", "")
            if confirm.strip().lower() != "tiep tuc":
                print(T("term.quickstart.stopping_log"))
                return 1
            print(T("term.quickstart.continuing_despite_errors"))
        else:
            print(T("term.quickstart.tests_all_pass"))

    # --- 8. Tuy chon: dat lenh demo / chay live ------------------------
    print(T("term.quickstart.step8"))
    if args.trade:
        confirm = _ask("Dat lenh DEMO theo tin hieu vua roi? Go ro 'dat lenh' de xac nhan",
                       "")
        if confirm.strip().lower() == "dat lenh":
            print(T("term.quickstart.placing_demo_orders"))
            for desk in DESKS:
                _run_cli(["mt5-trade", "--desk", desk])
        else:
            print(T("term.quickstart.no_orders"))

    if args.live_once or args.live:
        confirm = _ask("Chay LIVE (co the dat lenh DEMO theo tin hieu)? "
                       "Go ro 'chay live' de xac nhan", "")
        if confirm.strip().lower() != "chay live":
            print(T("term.quickstart.not_running_live"))
            return 0
        if args.live_once:
            print(T("term.quickstart.running_live_once"))
            for desk in DESKS:
                print(f"--- live --once desk {desk} ---")
                _run_cli(["live", "--once", "--desk", desk])
        else:
            desk = _ask("Chay vong lap live cho desk nao? "
                        "(forex/xauusd/crypto/us_securities)",
                        "forex")
            if desk not in DESKS:
                print(T("term.quickstart.desk_invalid", desk=desk))
                return 1
            print(T("term.quickstart.running_live_loop", desk=desk))
            try:
                _run_cli(["live", "--desk", desk])
            except KeyboardInterrupt:
                print(T("term.quickstart.live_loop_stopped"))
    else:
        print(T("term.quickstart.run_live_later"))
        print("  python quickstart.py --live-once   # 1 chu ky M15, ca 4 desk")
        print("  python quickstart.py --live        # vong lap lien tuc, 1 desk")
        print("  python -m diamondx10 live --once --desk forex   # 1 chu ky, 1 desk")
        print("  python -m diamondx10.dashboard     # xem dashboard (chi doc)")
        print(T("term.quickstart.schedule_every_15"))
        print('  schtasks /create /tn "DiamondX10-live-forex" /tr '
              '"python -m diamondx10 live --once --desk forex" /sc minute /mo 15')

    # --- Web UI tu dong / headless (chi duong mac dinh) ----------------
    # Khong --trade/--live-once/--live/--check-only:
    #   mac dinh (v75): START ALL chay ngam — khong web UI, live +
    #   listener + verdict-watch chay foreground den Ctrl+C;
    #   --webui: mo web UI roi giu quickstart o foreground den Ctrl+C;
    #   --no-webui: nhu mac dinh (giu lai de tuong thich);
    #   --setup-only: chi cai dat roi thoat (script/test dung co nay,
    #   khong bao gio vao duong chay dai).
    if args.trade or args.live_once or args.live or args.check_only:
        return 0
    if args.setup_only:
        return 0
    if args.webui:
        return _start_webui(lang=lang)
    return _run_headless(lang=lang)


if __name__ == "__main__":
    raise SystemExit(main())
