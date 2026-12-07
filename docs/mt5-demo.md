# MT5 Demo — Exness demo + MetaTrader 5

> **CHI DEMO.** Connector nay chi chay voi tai khoan DEMO Exness.
> Khong bao gio dat lenh that. Xem chan DEMO-ONLY trong
> `src/diamondx10/execution.py` (co test trong `tests/test_mt5.py`).

## Hien trang

Tool co 2 che do du lieu:

| Provider | Du lieu | Can gi |
|---|---|---|
| `simulated` (mac dinh) | Gia mo phong, sinh ngau nhien | Khong can gi them, chay duoc o dau cung duoc |
| `mt5` | Gia that theo thoi gian thuc tu MT5 terminal | MT5 terminal + tai khoan demo Exness, chay cung may voi tool |

Ban demo / backtest / signals cu van chay voi `simulated` nhu truoc,
khong anh huong gi.

## 0. Chay nhanh — quickstart.bat / quickstart.py (khuyen dung)

Tren may Windows co MT5 terminal, chi can **nhap doi vao `quickstart.bat`**
— khong can Python hay pip san. File `.bat` se tu tim Python 3.10+,
neu chua co thi tu cai Python 3.12 (qua winget; neu khong co winget thi
tai bo cai chinh thuc tu python.org va cai lang, khong can quyen admin),
roi chay `quickstart.py`. Neu may da co Python thi chay thang:

```bash
python quickstart.py
```

**Nhap doi 1 lan la du:** quickstart hoi nhung gi con thieu, lam xong
setup, roi **tu dong khoi dong web UI** (server chay nhu tien trinh con
cua quickstart, ke thua mat khau MT5 + token Telegram tu bo nho) va
**mo trinh duyet o http://127.0.0.1:8000**. Tu do moi thao tac — dang
nhap OTP, bat live / listener, duyet lenh cho — lam tren web UI (xem
`docs/web-ui.md` §1 va `docs/dx10-flow.md` §0). Cua so quickstart o
lai tien canh cho den khi bam **Ctrl+C — Ctrl+C cung tat luon server
web UI**. Chi muon setup, khong mo web UI:

```bash
python quickstart.py --setup-only # chi setup roi thoat, khong chay gi ca
python quickstart.py --no-webui   # START ALL chay ngam (muc 101): khong web UI,
                                  # live + listener + verdict-watch chay den Ctrl+C
```

Neu port 8000 da co server web UI khac dang chay thi quickstart khong
khoi dong server moi — chi mo trinh duyet toi server dang chay do.

`quickstart.bat` con luu vinh vien `PYTHONPATH` (setx) de lenh
`python -m diamondx10 ...` chay duoc o bat ky cua so moi nao ma khong
can go `$env:PYTHONPATH` nua; buoc 7 luu token bot vua nhap vao bien
moi truong (setx) tren Windows — cac lan chay sau khong can nhap lai
(mo cua so moi de bien co hieu luc).

Script chay theo thu tu: **chuan bi xong moi hoi dang nhap**.
0. Kiem tra Python >= 3.10. 1. Tu dong cai `requirements.txt` +
`MetaTrader5` (cai loi thi dung ngay) va kiem tra/cai
Playwright + Chromium cho Muse neu chua co (chi cai khi thieu,
da co thi bo qua; cai loi chi canh bao roi chay tiep — Muse la
tuy chon; `--skip-muse-setup` de bo qua muc nay, xem
`docs/muse-browser.md` §1). 2. **Tu dong quet tim MT5
terminal roi kiem tra noi duoc khong** (`mt5.initialize(path=...)`);
terminal chua cai / chua mo thi dung ngay va huong dan cai/mo — chua
hoi gi ve tai khoan. Thu tu tim terminal: (1) bien moi truong
`MT5_TERMINAL_PATH` (neu dat va file ton tai); (2)
`mt5.terminal_path` trong `config.yaml` cu (neu dat va file ton tai);
(3) cac duong dan da biet — truoc het vi tri chinh
`C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe`, roi
`C:\Program Files\MetaTrader 5\terminal64.exe` va cac bien the o
`Program Files (x86)`; (4) quet 1 cap trong `Program Files` /
`Program Files (x86)` / `ProgramW6432` / `LOCALAPPDATA` tim
`*/terminal64.exe`, uu tien thu muc co ten chua "Exness", roi
"MetaTrader", roi "MT5". Duong dan tim thay duoc ghi vao
`mt5.terminal_path` trong `config.yaml` local o buoc 4 (ghi bang dau
`/`, vd `C:/Program Files/MetaTrader 5 EXNESS/terminal64.exe`); de
trong thi moi lan chay lai tu quet. Neu duong dan da chon ma
`initialize(path=...)` that bai thi tool BAO LOI chu khong tu doi
sang terminal mac dinh (co the nham broker khac) — xoa dong
`terminal_path` trong `config.yaml` local hoac chay lai
`quickstart.py` de quet lai. 3. Hoi server demo,
so login demo va mat khau demo luc chay. Mat khau nhap an; tren
Windows, lan dau hoi 1 lan roi **tu luu MA HOA bang DPAPI**
(file `%APPDATA%\DiamondX10Trading\mt5_password.bin`, chi user
Windows nay giai ma duoc, muc 81) — lan chay sau khong hoi nua;
tren Linux van hoi moi lan chay, khong luu. Bien moi truong
`MT5_PASSWORD` (neu co) van duoc uu tien hon mat khau da luu.
Xoa mat khau da luu: `python -m diamondx10 forget-password`.
KHONG dung setx cho mat khau (plaintext trong registry). 4. Ghi
`config.yaml` local. 5. Dang nhap MT5, kiem tra chac chan la tai
khoan DEMO, kiem tra symbol. 6. Dry-run tin hieu cho ca 4 desk. 7. Cai dat Telegram
(hoi token bot + chat_id — **Enter de bo qua ca hai**, bo qua duoc;
chat_id ghi `config.yaml` local, token nhap tay duoc luu vinh vien
bang setx tren Windows) roi **chay bo kiem tra `test_run.py`** — co
buoc LOI thi hoi co tiep tuc khong, khong tiep tuc thi dung lai truoc
khi dat lenh/chay live. 8. Tuy chon: `--trade` / `--live-once` /
`--live`. Mac dinh KHONG dat lenh. Cuoi cung (sau buoc 8):
**tu dong khoi dong web UI** (server la tien trinh con cua
quickstart) va mo trinh duyet o http://127.0.0.1:8000; quickstart o
lai tien canh den khi Ctrl+C. `--no-webui` (muc 101): bo qua web
UI nhung van START ALL chay ngam (live + listener + verdict-watch
o foreground, Ctrl+C dung tat ca). `--setup-only`: chi setup roi
thoat.

Cac che do them:

```bash
python quickstart.py --check-only   # chi buoc 0-2: cai goi + kiem tra
                                    # terminal, khong hoi dang nhap
python quickstart.py --skip-install # bo qua buoc cai goi pip
python quickstart.py --skip-muse-setup # bo qua kiem tra/cai
                                    # Playwright/Chromium cho Muse
                                    # o buoc 1 (Muse la tuy chon)
python quickstart.py --setup-only   # chi setup, khong chay gi o cuoi
                                    # (xem muc 0)
python quickstart.py --no-webui     # START ALL chay ngam o cuoi (muc 101):
                                    # khong web UI, live + listener +
                                    # verdict-watch chay den Ctrl+C
python quickstart.py --trade        # sau dry-run, go ro "dat lenh"
                                    # moi dat lenh DEMO
python quickstart.py --live-once    # sau dry-run, go ro "chay live"
                                    # moi chay 1 chu ky live M15,
                                    # ca 4 desk (co the dat lenh DEMO)
python quickstart.py --live         # nhu tren nhung chay vong lap live
                                    # M15 lien tuc cho 1 desk
                                    # (chon desk luc chay, Ctrl+C de dung)
```

Telegram (token bot + chat_id) duoc hoi o buoc 7, Enter de bo qua —
bo qua thi vong live chi khong gui duoc canh bao Telegram. Muon chay
live tu dong moi 15 phut tren Windows, dung Task Scheduler (1 tac vu
/ desk), vd:

```powershell
schtasks /create /tn "DiamondX10-live-forex" /tr "python -m diamondx10 live --once --desk forex" /sc minute /mo 15
```

Xem them `docs/live-loop.md` (vong live, canh bao, kill switch) va
`docs/fund-risk-ops.md` (gioi han quy, audit log).

## 0b. Kiem tra truoc khi chay that — test_run.py

`quickstart.py` **tu chay bo kiem tra nay o buoc 7** (sau khi setup
xong, truoc khi dat lenh/chay live); dung `--skip-tests` de bo qua.
Chay rieng tren may Windows (sau khi `quickstart.py` chay xong) cung
duoc — no tu kiem tra moi truong, cau hinh, ket noi MT5, symbol,
nen + tin hieu, kho lich su, Telegram (gui 1 tin thu) va bao cao ngay,
roi dump tat ca ra 1 file log. Buoc [2] cung tu quet tim terminal
(cung thu tu uu tien nhu quickstart buoc 2) roi noi bang
`mt5.initialize(path=...)`, va buoc [4] mo feed bang chinh duong dan
do.

```bash
python test_run.py                  # chi kiem tra, KHONG dat lenh
python test_run.py --with-tests     # them bo test pytest
python test_run.py --live-once      # them 1 chu ky live M15, ca 4 desk
                                    # (CO THE dat lenh DEMO — phai go ro
                                    # "chay live" moi chay)
```

Log ghi ra `logs/test-run-YYYYMMDD-HHMMSS.log` (da gitignore qua `*.log`),
cuoi log co bang TONG KET (PASS/FAIL/SKIP) va danh sach buoc loi. Log
**khong bao gio chua token Telegram hay mat khau MT5** (tu dong che
truoc khi ghi). Gui file log do cho Muse de debug — khong can che them
gi. Neu buoc nao FAIL, sua theo huong dan trong log truoc khi chay live
that (vd thieu token thi dat bien moi truong `DIAMONDX10_TELEGRAM_TOKEN`,
chua co kho thi chay `backfill`).

## 1. Tao tai khoan Exness demo

1. Vao trang Exness, tao tai khoan demo (khong nap tien that).
2. Chon nen tang **MT5**, ghi lai 3 thong tin: **so login**, **mat khau**,
   **ten server demo** (vd `Exness-MT5Trial7` — ten that xem trong
   email Exness gui hoac trong MT5 terminal).
3. Tai MT5 terminal ve may se chay tool (Windows), dang nhap bang
   3 thong tin tren, doi MT5 tai xong du lieu lich su cho cac symbol.

## 2. May nao chay tool?

**MT5 terminal va tool Python phai chay tren CUNG 1 may** (thuong la
may Windows, hoac VPS Windows). Ly do: goi Python `MetaTrader5` chi
noi duoc voi terminal dang chay local, khong noi qua mang duoc.

May Linux / VM khong co MT5 terminal thi chi chay duoc che do
`simulated` — khong test duoc ket noi MT5 that o do. Code MT5 o day
duoc test bang MT5 gia (`tests/test_mt5.py`), khong can terminal that.

## 3. Cai dat tren may Windows chay MT5

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install MetaTrader5
copy config.example.yaml config.yaml
```

Mo `config.yaml` (file local, **khong commit**) va dien:

```yaml
data:
  provider: mt5          # doi tu simulated sang mt5
mt5:
  demo_only: true        # giu nguyen true — chi demo
  login: 12345678        # so tai khoan DEMO Exness cua ban
  server: "Exness-MT5Trial7"   # ten server demo that cua ban
  timeframe: M15
```

Mat khau demo — **khong ghi vao file dang plaintext, khong gui
trong chat**: chay `quickstart.bat` 1 lan va go mat khau khi duoc
hoi — quickstart tu luu MA HOA bang DPAPI (muc 81), lan sau khong
hoi nua. Xoa mat khau da luu: `python -m diamondx10 forget-password`.

Bien moi truong `MT5_PASSWORD` (neu co) van duoc uu tien hon mat
khau da luu — dat tam trong 1 cua so PowerShell (khong luu vinh
vien) khi can chay lenh tay:

```powershell
$env:MT5_PASSWORD = "mat-khau-demo-cua-ban"
```

KHONG dung `setx MT5_PASSWORD` — setx ghi mat khau dang plaintext
vao registry. Tuyet doi khong ghi mat khau vao `config.yaml`
(khong co code nao doc mat khau tu file config — chi bien moi
truong `MT5_PASSWORD` hoac file DPAPI moi co tac dung).

## 4. Chay thu — dry-run truoc, dat lenh sau

```powershell
# 1. Kiem tra symbol nao co tren server demo (CDNS/SNPS khong co — da kiem chung 2026-11-29)
python -m diamondx10 mt5-symbols

# 2. Dry-run: lay gia that, in tin hieu, KHONG dat lenh
python -m diamondx10 mt5-dry-run --desk forex --symbol EURUSD
python -m diamondx10 mt5-dry-run --desk xauusd
python -m diamondx10 mt5-dry-run --desk crypto --symbol BTCUSD
python -m diamondx10 mt5-dry-run --desk us_securities --symbol NVDA

# 3. Dat lenh DEMO (chi khi dry-run dung): tin hieu BUY/SELL moi dat lenh,
#    HOLD thi khong dat. Len nao cung co stop loss, ghi vao decisions log.
python -m diamondx10 mt5-trade --desk forex --symbol EURUSD
```

Volume mac dinh duoc tinh tu von desk (2.500 USD, chia deu cho cac
symbol cua desk) va `max_risk_per_trade_pct` (1%) trong config, lam tron
xuong buoc 0.01 lot. Muon tu chon volume: them `--volume 0.01`.

## 4b. Server Trial them hau to "m" vao ten symbol

**Server Trial cua Exness them chu "m" vao cuoi ten moi symbol:**
`EURUSD` thanh `EURUSDm`, `XAUUSD` thanh `XAUUSDm`, `BTCUSD` thanh
`BTCUSDm` — tuong tu cho ETHUSD, BNBUSD, NVDA, AMD, INTC.
**Server Real thi khong them hau to** — cung 1 symbol nhung ten tren
server khac nhau tuy loai server. Day la quy uoc cua Exness, khong
phai loi cua tool.

**Ten chuan giu nguyen noi bo.** Trong `config.yaml`
(`data.symbols`), decisions log, tong hop Yuling, briefing, tin
Telegram va bao cao, symbol luon viet dang chuan khong hau to
(`EURUSD`). Chi o bien MT5 — luc goi `symbol_info`, lay nen, lay
gia, dat lenh — tool moi dich sang ten broker (`EURUSDm` tren
Trial).

**Phat hien hau to tu ten server (sau khi dang nhap):** ten server
chua "Trial" (vd `Exness-MT5Trial7`) thi hau to la `"m"`; chua
"Real" thi hau to la `""` (khong hau to); ten khac / khong ro thi
mac dinh `""` roi de buoc kiem tra ton tai quyet dinh. Sau khi dang
nhap, tool lap bang anh xa chuan -> broker cho tung symbol bang cach
thu lan luot `[ten co hau to, ten chuan]` qua `symbol_info` — ten
nao co tren server thi dung ten do. Ca hai ten deu khong co thi bao
loi (xem muc xu ly loi ben duoi).

**Ghi de bang config** (`mt5.symbol_suffix`, mac dinh `"auto"` —
tu phat hien theo ten server). Chi ghi de khi biet chac server cua
minh thuoc loai nao ma ten server khong noi ro:

```yaml
mt5:
  symbol_suffix: "auto"   # mac dinh: "Trial" -> "m", "Real" -> ""
  # symbol_suffix: "m"    # ep them "m" cho moi symbol
  # symbol_suffix: ""     # ep khong hau to
```

**Kiem tra ten symbol trong terminal:** mo cua so **Market Watch**
trong MT5 terminal — danh sach o do hien dung ten broker tren
server dang dang nhap (`EURUSDm` neu la Trial). Muon chac 1 symbol:
chuot phai vao symbol do -> **Specification**, ten day du hien o
dong dau. Doi chieu voi ten chuan trong `data.symbols` cua config.

**Bang anh xa in ra luc chay:** buoc `[5/8]` cua `quickstart.py`
va buoc `[3]` cua `test_run.py` in bang anh xa chuan -> broker cho
moi symbol, vd tren server Trial:

```
  Symbol tren server demo (anh xa chuan -> broker):
    [co] EURUSD -> EURUSDm (desk forex)
    [co] XAUUSD -> XAUUSDm (desk xauusd)
    [co] BTCUSD -> BTCUSDm (desk crypto)
```

Neu dong anh xa chi hien ten chuan ma khong co mui ten `->` thi
server dang dung khong co hau to (Real hoac ten da trung khop).

**Xu ly loi — ca hai ten deu khong co:** loi neu ro ca hai ten da
thu + ten server, vd `Symbol EURUSD khong co tren server
Exness-MT5Trial7 (da thu EURUSDm, EURUSD)`. Khi gap loi nay, kiem
tra theo thu tu: (1) dang dang nhap dung server chua — ten server
trong thanh trang thai / Navigator cua MT5 terminal co dung ten
trong config khong (Trial hay Real, nham server la nham ca hau
to); (2) symbol co ton tai tren server do khong — co symbol (vd
CDNS/SNPS) khong co tren server demo (da kiem chung 2026-11-29, da ra khoi danh muc; xem muc 5); (3) symbol co hien
trong Market Watch khong — chua hien thi chuot phai -> **Show all**;
(4) chinh ta trong `data.symbols` cua config. Khong sua tay ten
symbol trong config thanh dang co "m" — config giu ten chuan, tool
tu dich.

## 5. Gioi han can biet

- **Chua kiem chung ten symbol that tren server demo:** viec kiem tra
  cac symbol BNBUSD / INTC co that tren server demo
  Exness hay khong van can chay `mt5-symbols` tren may Windows co
  MT5 terminal — chua lam o day (VM Linux nay khong co MT5 terminal),
  va test chi dung MT5 gia. Xem them muc "pending" o cuoi file.
- **Chi demo:** neu tai khoan dang nhap khong phai demo (trade_mode
  khac DEMO, hoac server chua "Real"), hoac config ghi `demo_only: false`
  hay `provider: live`, tool tu choi gui lenh ngay — co test bao phu.
- **Chung khoan My tren Exness MT5 demo co the thieu symbol:** NVDA, AMD
  thuong co; **CDNS/SNPS khong co** tren server demo (kiem chung
  2026-11-29) va da ra khoi danh muc. Chay `mt5-symbols` de kiem tra
  cac symbol con lai; neu thieu them thi doi symbol cho desk
  us_securities hoac dung nguon du lieu khac cho desk do.
- **Rủi ro theo từng symbol — mọi symbol đặt được ít nhất 0,01 lot,
  mức chung vẫn là 1%/lệnh:** EURUSD 3% (0,01 lot, lỗ tối đa 75 USD),
  XAUUSD 10% (0,01 lot, 250 USD), BTCUSD 8% (0,01 lot, 67 USD),
  ETH 0,05 lot, BNB 0,18 lot, nhóm chứng khoán 0,22–2,50 lot — tất cả
  tính ở stop 5%, đã kiểm chứng bằng code. Trước đó nhóm đã thử một con
  số chung 10% cho mọi lệnh rồi bỏ, vì nó bắt cả những mã không cần phải
  chịu rủi ro cao. **Còn một điểm nhóm cần biết:** một lệnh vàng thua là
  lỗ 250 USD = 10% vốn desk = đúng giới hạn drawdown tối đa, nên desk
  vàng coi như chỉ được phép thua 1 lệnh trước khi chạm giới hạn.
- **Kiểm soát rủi ro lúc chạy (Phase 4):** trước khi đặt lệnh mới, tool
  đối chiếu vị thế mở theo nến mới (chạm SL/TP, trailing SL, đảo chiều —
  log `CLOSE` kèm P&L), rồi chặn lệnh mới khi drawdown chạm giới hạn quỹ
  10% / cảnh báo desk 5% (`BLOCKED-DRAWDOWN-FUND` / `BLOCKED-DRAWDOWN-DESK`),
  khi trong cửa sổ cấm giao dịch (`BLOCKED-NO-TRADE-WINDOW`, danh sách
  `no_trade_events` trong config, mặc định rỗng). Trước khi gửi lệnh,
  tool kiểm tra ký quỹ bằng `mt5.order_check` (`BLOCKED-MARGIN` khi
  không đủ; ở chế độ mô phỏng thì bỏ qua và ghi rõ). Vị thế mở và đường
  cong vốn lưu ở `decisions/equity-state.json` (file runtime, không commit).
- **MT5 terminal phai mo trong suot luc chay tool.** Tat terminal la
  mat ket noi du lieu va khong dat lenh duoc.
- **Khong co gia that / lenh that trong repo:** repo chi co code va
  du lieu mo phong. Gia that chi xuat hien luc chay tren may cua ban,
  voi tai khoan demo cua ban.

## 6. Quy trinh lam viec (LJ / Kel)

- **LJ (data scientist):** model / chien luoc trong `strategies/`,
  tin hieu trong `signals.py` — khong doi khi them MT5.
- **Kel (data analysis):** du lieu trong `data/` (`MT5Feed`,
  kiem tra symbol) va khop lenh trong `execution.py`.
- **Yuling:** nghien cuu ly thuyet, duyet chien luoc truoc khi cho
  chay `mt5-trade` tren demo.
- Quyet dinh mua/ban nao cung ghi vao `decisions/decisions-log.csv`
  va thong bao nhu cu.

## 7. Pending — can chay tren may Windows co MT5

- **Kiem chung ten symbol that tren server demo Exness:** cac symbol
  BNBUSD / INTC co that tren server demo hay khong van
  chua duoc kiem tra. Can chay `python -m diamondx10 mt5-symbols`
  tren may Windows co MT5 terminal dang nhap tai khoan demo Exness.
  **Khong lam o day** — VM Linux nay khong co MT5 terminal nen khong
  ket noi that duoc; test trong repo chi dung MT5 gia (FakeMT5).

## 8. Khắc phục sự cố

### UnicodeEncodeError: 'charmap' codec can't encode character '\u1ef9'
- **Triệu chứng (gặp 2026-11-29):** `test_run.py` bước [7] FAIL — `report` crash vì in chữ 'ỹ' (U+1EF9, trong "quỹ") ra stdout là pipe mà locale Windows mặc định là cp1252, không mã hóa được tiếng Việt có dấu. Các bước [0]–[6] vẫn PASS (in thẳng ra console UTF-8 nên không lỗi).
- **Sửa (v17):** mọi điểm vào CLI (`__main__.py`, `quickstart.py`, `test_run.py`) ép stdout/stderr sang UTF-8 ngay khi khởi động (`i18n.ensure_utf8_output()`); mọi `subprocess.run(..., text=True)` và `procman` đọc output tiến trình con bằng UTF-8. Cùng một lỗi này cũng sẽ làm crash vòng live/listener khi chạy qua Manager (stdout là pipe) — nên kéo v17 về trước khi chạy live.
- **Tạm thời trên v16:** đặt `$env:PYTHONUTF8 = "1"` trong cửa sổ PowerShell trước khi chạy `test_run.py` (ép mọi tiến trình Python con dùng UTF-8).
