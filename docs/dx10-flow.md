# Flow van hanh dx10 (DiamondX10 Trading) — 24/7

`dx10` = DiamondX10 Trading (ten gon tu 2026-11-27). Day la flow DA
CHINH theo thuc te code hien tai — nhung cho nao mo ta cu chua dung
thi ghi ro o duoi.

## 0. Khoi dong (1 lan, tren may Windows)

1. Mo MT5 terminal cua broker se dung (FTMO — mac dinh tu v61,
   muc 95 — hoac Exness), dang nhap tai khoan trong terminal
   (giữ terminal mở).
2. Nhap doi **`quickstart.bat`** (hoac `python quickstart.py`):
   quet terminal -> cai goi -> hoi dang nhap MT5 (server demo, so
   login, mat khau nhap an — lan dau hoi 1 lan roi tu luu MA HOA
   bang DPAPI, lan sau khong hoi nua, muc 81; xoa mat khau da luu:
   `python -m diamondx10 forget-password`; xem `docs/mt5-demo.md`
   §0) -> kiem tra demo -> dry-run (buoc 6; config.yaml sinh ra
   phai co data.provider: mt5 — muc 96) -> hoi
   Telegram (token bot + chat_id, Enter de bo qua) -> token GitHub
   cho TA sync (muc 83: lan dau hoi 1 lan roi tu luu MA HOA bang
   DPAPI, lan sau khong hoi nua; Enter de bo qua — live van chay,
   chi khong day TA len GitHub) -> chay bo kiem
   tra `test_run.py` (buoc 7). Chi muon setup roi thoat:
   `quickstart.bat --setup-only`. Chay ngam khong giao dien
   (START ALL ngay trong cua so quickstart, Ctrl+C de dung) la
   MAC DINH tu v75 (muc 101, 106); muon mo web UI thi
   `quickstart.bat --webui`.
3. **Web UI (chi khi chay voi `--webui`):** cuoi luong chay (sau buoc 8),
   quickstart khoi dong server web UI (tien trinh con, ke thua
   mat khau MT5 + token Telegram tu bo nho) va mo trinh duyet o
   http://127.0.0.1:8000.
   Cua so quickstart o lai tien canh — bam **Ctrl+C de dung
   quickstart, server web UI cung dung theo**. Port 8000 da co
   server khac dang chay thi quickstart chi mo trinh duyet toi
   server do. (Muon mo UI don le ma khong chay lai quickstart:
   nhap doi `start-webui.bat` — xem `docs/web-ui.md` §1.)
4. Web UI mo thang tab **Quan ly** (khong can dang nhap OTP,
   muc 82) va tu khoi dong ca live + listener + verdict-watch
   (START ALL) ngay khi server len — khong can bam gi them.
   Tu v55 (muc 90): live gom 5 tien trinh, moi desk active 1 tien
   trinh (`live --desk <desk> --recommend-only`), chay cac symbol
   lech pha trong chu ky M15 (XAUUSD o bien nen, moi symbol sau
   cach 60 giay — xem `docs/live-loop.md`); verdict-watch keo
   verdict PTCB rieng cho tung symbol. Tu v56 (muc 91): chi 6
   symbol DUOC live theo `live.enabled_symbols` — XAUUSD (R2),
   EURUSD (EU-P1), BTCUSD (BTC-P1), INTC (INTC-P1), NVDA (NVDA-P1),
   USOIL (USOIL-P1); AMD / UKOIL / ETHUSD chi con data + tin tuc +
   verdict, khong phat khuyen nghi. Tu v57 (muc 92): BNBUSD quay
   lai RESEARCH ONLY trong data.symbols (data + backtest bang
   `backtest-bnbusd-exness.bat`, params placeholder, khong rule da
   san) — tap live van dung 6 symbol, khong sinh verdict cho BNB.
   Tu v58 (muc 93): TOAN BO he thong chay thu hep con 3 symbol
   da XAC NHAN tren Exness — XAUUSD (R2), EURUSD (EU-P1), BTCUSD
   (BTC-P1): live chi chay 3 tien trinh (3 desk active: xauusd /
   forex / crypto), lech pha XAUUSD +0s / EURUSD +60s / BTCUSD
   +120s; verdict PTCB cung chi sinh (gen-verdict.py tren VM) va
   chi keo (verdict-watch) cho 3 symbol nay; ban ghi TA chi phat
   sinh tu chu ky live nen cung chi co cho 3 symbol. INTC /
   NVDA / USOIL / AMD / UKOIL / ETHUSD / BNBUSD van o muc data +
   backtest + nghien cuu, khong live, khong verdict.
   Tu v60 (muc 94): REFOCUS con 2 symbol — XAUUSD (XA-M1),
   EURUSD (EU-P1): live chi chay 2 tien trinh (2 desk active:
   xauusd / forex), lech pha XAUUSD +0s / EURUSD +60s; lenh moi
   CHI trong khung sang My 08:00-12:00 ET (cong hour_window neo
   America/New_York, tu dong theo DST); verdict chi sinh va keo
   cho 2 symbol nay theo luoi sang 07:30-12:30 ET (Thu 2 - Thu
   6 gio New York, moi 30 phut); BTCUSD ve RESEARCH ONLY (data
   + backtest, khong live, khong verdict).
   Tu v61 (muc 95): quickstart cho CHON BROKER khi may co nhieu
   MT5 terminal — liet ke FTMO truoc, Enter = mac dinh FTMO moi
   khi co terminal FTMO (ke ca lan truoc da luu Exness); chi co
   1 terminal thi dung luon khong hoi. Dang nhap luu THEO BROKER
   (`mt5.profiles.<broker>` trong config.yaml + mat khau DPAPI
   rieng tung file `mt5_password_<broker>.bin`; file goc
   `mt5_password.bin` cu la cua Exness — doc fallback), doi
   broker qua lai khong phai nhap lai; ho so dang dung duoc sao
   vao `mt5.login`/`mt5.server` nen moi phan khac doc nhu cu.
   Tai khoan FTMO cua user la tai khoan DUOC TAI TRO (that):
   cong demo-only chap nhan khi ho so broker DANG DUNG co
   `allow_non_demo: true` (ship chi cho ho so ftmo) — moi lan
   chap nhan deu in canh bao WARNING va ghi decisions log
   (NON-DEMO-ACCEPTED); Exness van demo-only nhu cu.
   Tu v66 (muc 98): CHALLENGE CONFIG cho FTMO Challenge Phase 1
   — live chi chay 1 tien trinh (1 desk active: xauusd) voi
   XAUUSD (XA-M1.FTMO1 tu v66; tu v77, muc 108: XA-AW1 — chi
   mo lenh moi trong khung gio thuc 12:15 SGT-12:00 ET, thoat
   lenh khong bi cong); EURUSD ve
   RESEARCH ONLY (params EU-P1 + cong sang giu nguyen cho
   backtest, khong live, khong verdict mac dinh); risk XAUUSD
   1,5% von desk = 150,00 USD/lenh tren tai khoan 10.000 USD.
   Config nay CHI cho Phase 1 — quay lai bo 2 desk XA-M1/EU-P1
   (muc 94) sau challenge la quyet dinh rieng cua Phu.
   Muon bat OTP lai: doi `webui.require_auth: true` trong
   config.yaml (khong can restart server — config doc moi moi
   request); muon tat tu khoi dong: `webui.auto_start: false`.
5. Chi khi khong dung nut o tab Quan ly moi chay tay bang 2 cua
   so terminal:
   ```
   python -m diamondx10 live --recommend-only --desk xauusd
   set PYTHONPATH=src
   python -m diamondx10 telegram-listen
   ```
   (Moi lenh `python -m diamondx10 ...` chay truc tiep deu can
   `set PYTHONPATH=src` truoc — PowerShell:
   `$env:PYTHONPATH = "src"`; `quickstart.bat` da luu PYTHONPATH
   vinh vien bang setx nen cua so mo sau do khong can go lai.)
   Muon 24/7 that thi may phai luon bat; dung Task Scheduler de tu
   chay lai khi khoi dong may (xem cong thuc trong `docs/mt5-demo.md`).

   **Che do TEST (muc 76):** `quickstart.bat test` chay he thong o che
   do thu — live gui ngay 1 khuyen nghi THU cho XAUUSD (0,01 lot) du
   khong co tin hieu dat chuan, van qua day du cua an toan (demo-only,
   kill switch, margin, Algo Trading, TTL 15 phut, chi chat_id uy
   quyen); Phu bam [Place order] tren Telegram thi listener moi dat.
   `quickstart.bat` thuong (khong `test`): chi tin hieu vuot qua moi
   cua moi co khuyen nghi.

   **Von live (muc 75 + 94 + 98):** live tinh size theo SO DU DEMO MT5 that
   (`account_info().balance`) chia deu cho cac desk DANG CHAY LIVE
   (`capital.active_desks`) — tu v66 con 1 desk (xauusd)
   nen balance 10.000 USD -> 10.000,00 USD/desk; desk dung 1
   symbol live nen risk/lenh: XAUUSD 1,5% = 150,00 USD (FTMO1
   muc 98, giu nguyen o XA-AW1 muc 108 — muc cu 10% = 500,00
   USD da bo vi bang dung gioi han
   lo/ngay FTMO); thay cho von mo phong 2.500/desk trong config.
   Them/bot desk trong `capital.active_desks` thi so du tu chia
   lai. Backtest/optimizer van dung von mo phong 10.000 USD.
   Khong doc duoc so du -> live GIU, khong phat khuyen nghi.

**Cac tien trinh chay song song tren CUNG 1 may Windows:**
(1) MT5 terminal Exness (demo), (2) quickstart (o tien canh, giu
server web UI chay — tat quickstart thi web UI cung tat),
(3) vong live che do recommend, (4) telegram-listen,
(5) verdict-watch (keo verdict PTCB tu kho GitHub, muc 80) —
(3), (4) va (5) tu khoi dong khi server len (muc 82) — hoac bam
START ALL o tab Quan ly, la tien trinh con cua web UI.
`test_run.py` chi chay 1 lan luc khoi dong (buoc 7), khong chay
24/7.

## 1. PTKT — lay chart live tu MT5, phan tich offline (tu dong)

Moi nen M15, vong live lay nen truc tiep tu MT5 terminal (MT5Feed)
cho tung symbol cua tung desk, tinh offline trong tool: SMA5/20, RSI,
ATR, ADX regime, mau hinh nen (engulfing, hammer, doji...), ho
tro/khang cu -> tin hieu BUY / SELL / HOLD. Khong can mang ngoai, khong
can AI.

## 2. PTCB — tin tuc -> Muse phan tich (BAN tu dong qua trinh duyet — xem ky)

**Diem can sua so voi mo ta cu:** khau nay truoc day hoan toan
thu cong vi khong co API de tool goi Muse. Nay da co cach **ban
tu dong**: dx10 dieu khien cua so Chromium (Playwright) de gui
file briefing vao chat Muse va doi verdict tra ve (xem
`docs/muse-browser.md`). Van **KHONG co API** — gui can cua so
trinh duyet headed + phien dang nhap Muse cua user (dang nhap
tay 1 lan, phien luu local o `data/muse-profile`), va luong tra
ve (doc verdict tu chat) chi la best-effort: neu hong thi quay
ve nap tay bang `verdict --file`.

1. Truoc phien (hoac dinh ky), chay lenh lay tin + briefing,
   gui luon cho Muse — chay tay 1 lan:
   ```
   python -m diamondx10 briefing --all --send   # hoac --desk forex --send
   ```
   hoac chay **tu dong theo lich** bang lenh moi `muse-auto`
   (Task Scheduler 2–3 lan/ngay, truoc phien A + truoc phien My —
   cong thuc day du xem `docs/muse-browser.md` §8):
   ```
   python -m diamondx10 muse-auto --all --wait-min 10
   ```
   File ra o `briefings/briefing-<desk>-<gio>.md` (+ `.json`).
   Khong muon gui tu dong thi bo `--send`, gui tay nhu cu.
2. Tool gui file briefing vao chat Muse (cua so Chromium mo
   len, user nhin thay duoc — `muse-auto` chay headless mac
   dinh, dung lai phien dang nhap da luu san).
3. Muse phan tich voi vai Kathy / Yumi / Rich tuy desk, tra ve
   **verdict JSON** (huong mua/ban/trung lap, do tin cay, ly do, rui ro).
4. Tool doi verdict trong chat (mac dinh toi da 10 phut), lay
   khoi ```json cuoi cung, kiem tra bang `validate_verdict`
   roi nap vao `decisions/fundamental-verdicts.json`.
   **Fallback:** het gio doi, doc khong duoc verdict, hay
   verdict khong hop le thi lenh thoat 1 (`muse-send`) — Phu copy
   verdict JSON tu chat roi nap tay:
   ```
   python -m diamondx10 verdict --file verdict-forex.json
   ```
   Rieng `muse-auto` (chay dinh ky): het gio doi verdict chi la
   CANH BAO, lenh thoat 0 vi briefing da gui — vong live van dung
   verdict cu, khong bao gio bi chan vi thieu verdict moi. Trang
   thai moi lan chay ghi vao `decisions/fa-cycle-state.json`
   (de web UI hien thi). Phien Muse het han thi `muse-auto` gui
   canh bao Telegram (tieng Anh) de Phu dang nhap lai bang tay.
   Verdict co han 24 gio (quy tac 39). Vong live chi DOC verdict da
   nap — no khong tu di lay tin, khong tu nap verdict chua kiem tra.

Nhip thuc te de xuat: briefing + verdict moi buoi truoc phien (dau
phien My / dau phien A), hoac moi 24h; co tin dot xuat thi briefing
them 1 desk. Voi `muse-auto` + Task Scheduler thi nhip nay chay tu
dong (vd 06:30 ICT truoc phien A, 21:00 ICT mua dong / 20:00 ICT
mua he truoc phien My — xem `docs/muse-browser.md` §8).

## 2b. PTCB tu dong qua GitHub — verdict auto-pull (v41–v43, muc 80)

Duong thu 3, chay song song voi 2 duong tren: **may VM tao verdict
tu dong -> push len GitHub -> may Windows tu keo ve**. Phu khong
can nap tay nua; verdict Muse nap tay van duoc (xem luu y cuoi muc).

1. **May tao (VM, `gen-verdict.py`):** moi luot chay lay tin vang
   moi bang module tin cua dx10 (`run_news`, desk xauusd, 2 ngay
   gan nhat) + gia spot vang live tu API cong khai (gold-api.com;
   hong thi ra verdict theo tin, khong bao gio hong luot chay vi
   gia). Bo cham diem xac dinh (tier 1 ×2, tier 2 ×1, tier 3 ×0,5;
   tu khoa dieu hau/bo cau; dai trung lap o giua; do tin cay theo
   |diem|, toi da 0,9) cho ra verdict JSON (direction, confidence,
   drivers, risks) — kiem tra bang `validate_verdict` roi push 2
   file len GitHub (1 commit/luot): `verdicts/xauusd-YYYYMMDD-HHMM.json`
   (gio UTC) + `verdicts/xauusd-latest.json` (luon la ban moi nhat).
   File dated giu 7 ngay (generator tu xoa file cu hon 7 ngay).
   Lich chay — dong bo gio thi truong XAUUSD, tu dong theo DST My
   (muc 88, v52): quy tac theo gio New York — pre-open Chu nhat
   17:30 ET, trong phien Chu nhat 18:30 ET den Thu sau 16:30 ET
   moi 30 phut, post-close Thu sau 17:30 ET — 239/tuan; khong slot
   ngay Thu bay / ngay Chu nhat. Mua dong (EST, UTC-5, den
   13/03/2027): pre-open CN 22:30 UTC, trong phien CN 23:30 ->
   T6 21:30 UTC, post-close T6 22:30 UTC (gio VN: pre-open Thu hai
   06:30, trong phien Thu hai 07:30 -> Thu bay 05:30, post-close
   Thu bay 06:30). Mua he (EDT, UTC-4, 14/03–06/11/2027):
   pre-open CN 21:30 UTC, trong phien CN 22:30 -> T6 20:30 UTC,
   post-close T6 21:30 UTC (gio VN: pre-open Thu hai 05:30, trong
   phien Thu hai 06:30 -> Thu bay 04:30, post-close Thu bay 05:30).
   Doi mua tiep theo 14/03/2027, tu dong — khong can sua tay. Chay
   bang cron tren VM (xem `docs/verdict-auto.md`).
2. **May Windows keo (`verdict-pull` / `verdict-watch`):**
   `verdict-pull` git pull trong repo (loi thi dung file local +
   canh bao), chon file moi nhat (uu tien latest, roi file dated
   moi nhat hom nay, roi moi nhat noi chung), validate roi nap vao
   `decisions/fundamental-verdicts.json` qua dung duong luu cua
   `verdict --file`. `verdict-watch` lap vo han theo dung lich tren
   (239 slot/tuan, ngoai slot ngu yen). Khoi dong cung live/listener
   khi bam START ALL (tab Quan ly); chay tay:
   ```
   python -m diamondx10 verdict-pull
   python -m diamondx10 verdict-watch --once
   ```
   (PowerShell: `$env:PYTHONPATH = "src"` truoc.) Khong can MT5.
3. **Fallback:** khong keo duoc verdict moi thi live van dung
   verdict cu trong han 24h; qua han thi vao nua size + canh bao
   (muc 39/40) — khong bao gio chan vi thieu verdict. Verdict keo
   ve cu hon ban da luu trong kho thi khong ghi de.
4. **Luu y trung thuc:** verdict tu dong la bo cham tu khoa xac
   dinh, KHONG phai phan tich cua Muse — verdict Muse nap tay van
   co hieu luc, nhung se bi verdict tu dong moi hon ghi de sau toi
   da 30 phut trong phien (kho chi giu ban moi nhat theo
   `created_utc`); muon giu verdict Muse thi dung verdict-watch
   (`POST /api/verdict-watch/stop` hoac nut Stop neu co).

## 2c. TA sync — live day ket qua TA len GitHub (v45, muc 83)

Duong nguoc lai voi 2b: **may Windows day ket qua TA -> GitHub ->
Muse tren VM doc duoc**. Phu lenh chieu 2026-12-04 ("khi chay ra cac
ket qua TA thi no cung push len 1 cho tren github, de ban co the nam
duoc TA") — de tra loi "toi qua co tin hieu khong" ma khong can log
Windows.

1. **May Windows day (`ta_sync.py`, goi tu `run_live_cycle`):** moi
   chu ky live M15, live ghi ban ghi TA (xem `docs/ta-sync.md`) vao
   local mirror `decisions/ta-sync/` LUON, roi day `ta/<desk>-latest.json`
   len GitHub (ghi de moi chu ky). Chu ky co su kien quyet dinh (tin
   hieu BUY/SELL, hoac ket qua RECOMMENDED / TRADED / BLOCKED-*) thi
   day them `ta/<desk>-YYYYMMDD-HHMM.json` + prune file dated cu hon
   7 ngay (khong bao gio xoa latest). Day bang Contents API (GET sha
   roi PUT base64, branch main) voi token GitHub — token hoi 1 lan o
   quickstart (sau buoc Telegram), luu MA HOA bang DPAPI
   (`github_token.bin`, file rieng — cung co che nhu mat khau MT5 muc
   81), cac lan sau dung lang. **Day loi khong bao gio lam hong
   live**: log canh bao + chay tiep, thu lai chu ky sau. Khong co
   token thi chi ghi local, khong loi. Che do TEST khong sync.
2. **Muse tren VM doc:** helper verdict-push (token trong vault):
   `github_push.py get ta/xauusd-latest.json` (TA chu ky gan nhat) hoac
   `list ta/` (cac su kien trong ngay). `updated_utc` cu hon ~30 phut
   trong phien = live co the da dung (kiem tra log Windows).
3. **Kich hoat:** `git pull` → `quickstart.bat` 1 lan → nhap token
   GitHub khi duoc hoi (dung chung PAT verdict push neu da co, khong
   thi tao PAT thu hai giong het — fine-grained, Contents Read+write,
   chi repo DiamondX10Trading). Khong can chay them gi — live day TA
   tu chu ky dau tien sau do. Xoa token da luu:
   `python -m diamondx10 forget-github-token`.

## 3. Tong hop — Muse + tool, moi ben 1 nua (can sua mo ta cu)

- **Muse tong hop PTCB tung desk** (Kathy / Yumi / Rich) tu briefing.
- **Tong hop CUOI (TA + PTCB -> khuyen nghi) la TOOL lam**, theo ma
  tran cua Yuling (quy tac 39, muc `synthesis:` trong config): trong
  vong live (cong FA, buoc 6b) hoac lenh `synthesize`. Muse trong chat
  co the tong hop bang loi them, nhung quyet dinh vao lenh cua tool
  dua tren code, khong dua tren chat.

## 4. Khuyen nghi qua Telegram (chi o che do recommend)

Tin hieu BUY/SELL qua du 7 cong (kill switch, drawdown, margin, gioi
han ngay, cua so cam, cong FA, tin hieu) thi o che do recommend
(`live --recommend-only` hoac `trading.require_confirmation: true`):
tool KHONG dat lenh ngay — no tao lenh cho (het han 15 phut) roi gui
khuyen nghi Telegram kem nut **Place order / Ignore** (tieng Anh).

O che do auto mac dinh thi nguoc lai: tool tu dat lenh roi moi bao
Telegram (tin chi la thong bao, khong co nut).

## 5. Vao lenh — bam nut, dx10 vao lenh tren MT5 demo

1. Phu bam **Place order** tren Telegram.
2. `telegram-listen` (dang chay) nhan callback, doc lai lenh cho tu
   file `decisions/pending-orders.json` ngay tai callback (muc 78:
   live va listener la 2 process rieng chung 1 file, store doc lai
   truoc moi lan xu ly — truoc v39, listener chi load file 1 lan
   luc khoi dong nen lenh live tao sau do bi bao "Order not found"),
   roi kiem tra lai: kill switch TAT, tai khoan DEMO, du margin,
   gia thi truong lech khoi gia khuyen nghi <= 1%.
3. Dat duoc thi dx10 vao lenh tren MT5 demo **theo gia thi truong
   luc bam** (khong phai dung gia entry da bao — co chan lech 1%),
   ghi log `ORDER-PLACED-VIA-TELEGRAM`, sua tin thanh
   `ORDER PLACED — ticket #X`, go nut.
4. Bam **Ignore** thi lenh cho bi huy. Bam sau 15 phut thi het han.

## Tu dong vs thu cong (tom tat)

| Buoc | Tu dong? |
|---|---|
| Quet terminal, dry-run, test | 1 lan luc khoi dong (`quickstart`) |
| Lay chart MT5 + PTKT moi nen M15 | Tu dong (vong live) |
| Lay tin + tao briefing | Tu dong (`muse-auto` theo lich Task Scheduler) hoac thu cong (`briefing`, truoc phien) |
| Gui briefing cho Muse, nhan verdict | Tu dong (`muse-auto` / `briefing --send` / `muse-send`, luong tra ve best-effort; hong thi nap tay `verdict --file`) |
| Nap verdict vao tool | Tu dong khi `muse-send` / `muse-auto` doi duoc verdict hop le; thu cong (`verdict --file`) khi doi that bai |
| Tong hop TA+PTCB | Tu dong (tool, ma tran Yuling) |
| Day ket qua TA len GitHub | Tu dong (vong live, muc 83) |
| Gui khuyen nghi Telegram | Tu dong (che do recommend) |
| Vao lenh | Nguoi bam nut (listener dat lenh) |

## Nhung gi chua co (noi thang)

- Khong co cach nao de tool goi Muse qua API — chi co tu dong hoa
  trinh duyet (mo muse.ai, gui file, doc verdict tu chat). Gui can
  cua so headed + phien dang nhap cua user; luong tra ve la
  best-effort, neu muse.ai doi giao dien thi hong va phai nap tay
  bang `verdict --file` (xem `docs/muse-browser.md`). Muon PTCB chay
  lien tuc thi lap lai buoc 2 theo nhip phien (muc 2) — nay da co
  `muse-auto` + Task Scheduler de lap lich tu dong, nhung ban chat
  van la tu dong hoa trinh duyet, khong phai API.
- Tool khong tu khoi dong lai khi may tat / mat dien — can may luon
  bat + Task Scheduler.
