# Web UI dx10 — giao dien web quan ly giao dich

Giao dien web cho dx10: xem trang thai quy, vi the, tin hieu, tong hop
TA+PTCB, duyet / bo lenh cho, bat tat kill switch, tao briefing, gui
cho Muse, nap verdict, xem tin + backtest + bieu do nen — tat ca tu
trinh duyet, khong can go lenh CLI.

> Da doi chieu 2026-11-27: danh sach endpoint o muc 4 khop 1-1 voi route
> table trong `src/diamondx10/webapi.py` (44 route `/api/*`).

## 1. Chay

**Cach chinh — `quickstart.bat --webui` (khuyen dung khi can giao dien).**
Nhap doi vao `quickstart.bat --webui`: no lam xong setup (cai goi,
quet MT5 terminal, hoi dang nhap MT5 + Telegram — xem
`docs/mt5-demo.md` §0), roi **khoi dong server web UI** (tien trinh
con cua quickstart) va **mo trinh duyet o http://127.0.0.1:8000**.
Cua so quickstart o lai tien canh — bam **Ctrl+C de dung quickstart,
server web UI cung dung theo**. Neu port 8000 da co server khac dang
chay thi quickstart chi mo trinh duyet toi server do, khong khoi dong
server moi. (Khong co `--webui`, quickstart chay ngam mac dinh — xem
ngay duoi.)

**Chay ngam khong giao dien — MAC DINH tu v75 (truoc day
`quickstart.bat --no-webui`, muc 101, v69):** setup xong (qua cong
test_run) thi quickstart tu START ALL ngay trong cua so do — live
tung desk active
(`--recommend-only`) + telegram listener + verdict-watch, khong
mo web UI, khong hoi them gi; output cua tung thanh phan in kem
tien to `[live-<desk>]` / `[listener]` / `[verdict-watch]`. Bam
**Ctrl+C 1 lan de dung sach tat ca** (khong con phai mo 3 cua so
PowerShell nhu cach thu cong cu). Mat khau MT5 da giai o buoc
setup duoc truyen cho cac tien trinh con qua bien moi truong
trong bo nho. Chi muon setup roi thoat, khong chay gi ca:
`quickstart.bat --setup-only`.

**Cach thu cong — `start-webui.bat` (chi khoi dong UI don le).**
Khi setup da xong (da chay quickstart 1 lan) ma chi muon mo lai
web UI ma khong chay lai toan bo quickstart: nhap doi
**`start-webui.bat`** (tu set PYTHONPATH roi chay server), roi mo
trinh duyet o http://127.0.0.1:8000. Cach nay khong hoi lai dang
nhap MT5 / Telegram — mat khau MT5 van lay tu bien moi truong
`MT5_PASSWORD` cua phien do neu co (xem `docs/mt5-demo.md` §0).

Chay tay bang lenh (mo 1 cua so terminal trong thu muc repo):

```
set PYTHONPATH=src
python -m diamondx10.webapi [--port 8000] [--host 127.0.0.1]
```

(PowerShell: `$env:PYTHONPATH = "src"` thay cho dong `set`.)
`PYTHONPATH=src` la bat buoc — khong co no se loi `No module named
'diamondx10'` (repo dung bo cuc src/, chua co goi cai dat).
Cai phu thuoc web UI 1 lan (them vao `requirements.txt` — quickstart
da cai san khi chay lan dau):

```
pip install -r requirements.txt
```

Mo trinh duyet: http://127.0.0.1:8000

- Mac dinh host `127.0.0.1`, port `8000`. Chi mo tren may dang chay
  server — muon xem du lieu live day du thi chay tren CUNG may
  Windows co MT5 terminal + vong live (xem `docs/dx10-flow.md`).
- Chay tren Linux khong co MT5 thi UI van mo duoc, nhung muc live /
  vi the / tin hieu se trong hoac bao loi do khong doc duoc MT5 —
  dung de xem giao dien, khong dung de giao dich.
- Icon trinh duyet (favicon) la logo DiamondX:
  `webui/public/favicon.png` — `npm run build` dem vao
  `src/diamondx10/static/favicon.png`, server tra o
  `GET /favicon.png` (khong doi dang nhap), `index.html` co link
  `<link rel="icon" type="image/png" href="./favicon.png">`.

## 2. Build lai frontend — chi khi code frontend doi

Frontend la React + Vite + TypeScript trong `webui/`. Ban build san
nam o `src/diamondx10/static/` va duoc FastAPI phuc vu truc tiep, nen
**chay UI khong can Node**. Chi can Node khi sua code frontend:

```
cd webui && npm install && npm run build
```

- `npm run build` bien dich TypeScript roi build ra
  `src/diamondx10/static/` (cau hinh `outDir` trong
  `webui/vite.config.ts`); build xong thi khoi dong lai server
  webapi de nhan ban moi.
- Phat trien frontend: `npm run dev` chay Vite o port 5173, tu proxy
  `/api` ve `http://127.0.0.1:8000` (cau hinh san trong
  `vite.config.ts`) — can chay `python -m diamondx10.webapi` song
  song.

## 3. Kien truc

```
trinh duyet  ->  FastAPI (webapi.py, 127.0.0.1:8000)
                   |-- /            : file tinh React build
                   |                  (src/diamondx10/static/)
                   |-- /api/*       : JSON (xem muc 4)
                   |-- quan ly vong live + telegram-listen
                   |   duoi dang tien trinh con (subprocess),
                   |   bat/tat duoc tu UI
                   |-- doc/ghi cung file voi CLI:
                       decisions/*, briefings/*, config.yaml
```

- UI khong co database rieng, khong co logic giao dich rieng: no doc
  cung file quyet dinh / lenh cho / verdict nhu CLI, va goi cung ham
  backend nhu CLI (quy tac 47–48 trong
  `docs/trading-principles.md`).
- Vong live (`live --recommend-only`) va `telegram-listen` van la 2
  tien trinh rieng; web UI chi bat/tat va theo doi chung, khong thay
  the flow o `docs/dx10-flow.md`.

## 4. Endpoint API

Goc: `http://127.0.0.1:8000`. Tat ca tra JSON. Tru 3 route
`/api/auth/request-otp`, `/api/auth/verify-otp`,
`/api/auth/status`, moi `/api/*` khac doi cookie phien
`dx10_session` hop le, khong thi tra 401 (xem muc 9).

| Phuong thuc | Duong dan | Dung de lam gi |
|---|---|---|
| GET | `/api/status` | Trang thai quy: von, drawdown, kill switch, MT5, Telegram, live/listener co dang chay khong |
| POST | `/api/auth/request-otp` | Gui ma OTP 6 so qua Telegram (hoac fallback terminal); tra `{"sent": true}` hoac `{"sent": false, "fallback": "terminal", ...}`; yeu cau qua nhanh → 429 `{"retry_after": N}` (xem muc 9) |
| POST | `/api/auth/verify-otp` | Nhap ma OTP; dung thi set cookie `dx10_session` (httpOnly), sai → 401 `{"reason": ...}` (xem muc 9) |
| POST | `/api/auth/sign-out` | Dang xuat (huy phien server + xoa cookie) |
| GET | `/api/auth/status` | Da dang nhap chua (`{"authenticated": bool}`) |
| GET | `/api/logs?process=&after=` | Log terminal cua tien trinh duoc quan ly (`live` / `listener` / `diagnostics`); tra `{"process","running","started_utc","exit_code","lines","total"}` (xem muc 9) |
| POST | `/api/diagnostics` | Chay `test_run.py` che do an toan (khong dat lenh) nhu tien trinh "diagnostics" (xem muc 9) |
| POST | `/api/telegram-test` | Gui 1 tin nhan thu qua Telegram bot; tra `{"ok","reason"}` |
| GET | `/api/positions` | Vi the dang mo |
| GET | `/api/signals?desk=` | Tin hieu TA moi nhat theo desk (`forex` / `xauusd` / `crypto` / `us_securities`) |
| GET | `/api/ta-live?desk=` | Ban ghi TA/FA LIVE cua vong live moi nhat theo desk (mac dinh `xauusd`): doc tu mirror cuc bo `decisions/ta-sync/<desk>-latest.json` (rule 83) — KHONG fetch tu GitHub; tra `{"desk", "record": {...} \| null}`; mirror thieu/hong hoac desk chua co ban ghi thi `record: null`, khong bao gio 500. Ban ghi gom indicators (SMA10/30, RSI, ADX, ATR%, H1 trend), `ta_signal`/`ta_reason`, FA (`direction`/`confidence`/`factor`/`blocked`/`status`, null khi HOLD), AI (`win_prob`/`blocked`, null khi HOLD), gates, `decision`/`reason`, gia/SL/TP/volume/risk, `pending_order_id`, `updated_utc` (xem muc 8) |
| GET | `/api/synthesis?desk=` | Tong hop TA+PTCB theo desk (ma tran Yuling, quy tac 39) |
| GET | `/api/pending` | Danh sach lenh cho |
| POST | `/api/pending/{id}/place` | Dat lenh cho (duyet) |
| POST | `/api/pending/{id}/ignore` | Huy lenh cho |
| POST | `/api/kill-switch` | Bat/tat kill switch |
| GET | `/api/decisions` | Lich su quyet dinh (decisions log) |
| GET | `/api/briefings` | Danh sach briefing da tao |
| POST | `/api/briefing` | Tao briefing moi (theo desk) |
| POST | `/api/muse-send` | Gui briefing cho Muse qua trinh duyet (xem `docs/muse-browser.md`) |
| GET | `/api/muse-send/{job_id}` | Trang thai job gui Muse / verdict da ve chua |
| GET | `/api/verdicts` | Danh sach verdict PTCB da nap |
| POST | `/api/verdicts` | Nap verdict (paste JSON tu chat Muse) |
| GET | `/api/news?desk=` | Tin tuc theo desk |
| GET | `/api/backtest` | Ket qua backtest |
| GET | `/api/bars?symbol=&n=` | Nen gia de ve bieu do |
| GET | `/api/live` | Trang thai vong live |
| POST | `/api/live/start` | Bat vong live |
| POST | `/api/live/stop` | Tat vong live |
| GET | `/api/listener` | Trang thai telegram-listen |
| POST | `/api/listener/start` | Bat telegram-listen |
| POST | `/api/listener/stop` | Tat telegram-listen |
| POST | `/api/start-all` | Bat ca Live (che do recommend) + telegram-listen trong 1 lan goi; tra `{"live": {"ok","reason"}, "listener": {"ok","reason"}}` — moi thanh phan khoi dong doc lap, 1 cai loi thi cai kia van thu; thanh phan da chay thi `ok: true` (khong phai loi) (xem muc 9) |
| GET | `/api/language` | Ngon ngu giao dien hien tai (`vi` \| `en`) |
| POST | `/api/language` | Doi ngon ngu (`{"language": "vi" \| "en"}`) |
| GET | `/api/team-news` | Tin doi da phan tich trang chu (xem muc 7) |
| GET | `/api/news-cards?limit=&desk=` | The tin tuc tren feed, moi nhat len dau; `limit` mac dinh 50, kep 1–200; `desk` tuy chon (`forex` / `xauusd` / `crypto` / `us_securities`); tra `{"cards": [...]}` (moi the co `impact` hoac `null` khi chua co phan tich tac dong) — kho thieu/hong thi tra list rong, khong bao gio 500 (xem muc 7–8) |
| POST | `/api/news-fetch` | Lay tin ngay (tat ca desk, giong lenh `news --all`) + dang the tin moi len feed; tra `{"fetched","matched","new","cards_created","errors"}`; chua cau hinh nguon tin thi 400 (xem muc 7) |
| POST | `/api/fetch-now` | Chay 1 moc verdict 30 phut theo yeu cau (nut "Fetch now" tab News): lay tin vang + gia spot, cham diem + hysteresis, validate + luu verdict, dang the tin moi; tra `{"direction","confidence","score","score_adj","articles","price","verdict_stored","cards_created","errors"}`; verdict sai → 500 (khong luu gi), chua cau hinh nguon tin → 400; khong gui Telegram, khong push GitHub (xem muc 7) |
| GET | `/api/news-test-mode` | Che do TEST tin tuc hien tai (`{"test_mode": bool}`, quy tac 59) |
| POST | `/api/news-test-mode` | Bat/tat che do TEST tin tuc (`{"test_mode": bool}`, luu vao config.yaml; config thieu thi 404, quy tac 59) |
| GET | `/api/news-auto-fetch` | Trang thai tu dong lay tin (`{"enabled","interval_min","last_fetch_utc","next_fetch_utc"}`, quy tac 60) |
| POST | `/api/news-auto-fetch` | Bat/tat + doi khoang thoi gian tu dong lay tin (`{"enabled": bool, "interval_min": int}` — kep 1–60, sai kieu thi 400; luu vao config.yaml; config thieu thi 404, quy tac 60) |
| GET | `/api/posts?limit=&desk=` | Feed bai dang phan tich, moi nhat len dau; `limit` mac dinh 20, kep 1–200; `desk` tuy chon (`forex` / `xauusd` / `crypto` / `us_securities`); tra `{"posts": [...]}` (xem muc 8) |
| POST | `/api/posts` | Dang 1 bai phan tich thu cong (composer); body `{desk, symbol, action, summary, confidence?, entry?, sl?, tp?, drivers?, risks?}`; 201 tra `{"post": {...}}`; thieu/sai truong → 400 (xem muc 8) |
| POST | `/api/publish` | Chay tong hop Yuling + dang 1 bai / symbol; body `{desk?, symbol?}` (mac dinh `desk=forex`, tat ca symbol cua desk); tra `{"posts": [...]}` chi bai MOI tao (bai da co do dedupe khong nam trong danh sach); desk sai → 400; tong hop loi → 500 (xem muc 8) |

## 5. Lam duoc / khong lam duoc

Lam duoc:

- Xem trang thai, vi the, tin hieu, tong hop, tin tuc, backtest,
  bieu do nen, lich su quyet dinh.
- Xem + dang bai phan tich tren feed trang chu (muc 8): moi bai deu
  co ket luan BUY/SELL/NEUTRAL; bai BUY/SELL thi gui tom tat qua
  Telegram, bai NEUTRAL thi khong gui.
- Doi ngon ngu giao dien Anh/Viet (muc 7) va xem tin doi da phan
  tich o trang chu (muc 7).
- Duyet / bo lenh cho; bat tat kill switch; bat tat vong live va
  telegram-listen.
- Tao briefing, gui briefing cho Muse, nap verdict paste tu chat.
- Chay 1 moc cham diem theo yeu cau (nut **Fetch now**, tab Tin tuc): lay tin + cham diem XEM TRUOC + dang the — tu muc 100 verdict xem truoc KHONG bao gio luu, verdict chinh thuc den tu pipeline phan tich / verdict-watch (xem muc 7).

Khong lam duoc (va khong bao gio lam):

- **Khong lam gi hon CLI.** Dat lenh tu UI chay dung phep kiem tra
  nhu nut Telegram: kill switch TAT, tai khoan DEMO, du ky quy, gia
  thi truong lech khoi gia khuyen nghi <= 1,0% (quy tac 43, 48).
  Khong co duong tat, khong bo qua cong nao.
- **Khong giao dich tien that — chi demo.** Cung gioi han demo-only
  nhu CLI (quy tac 19): tai khoan khong phai demo thi bi chan.
- **Khong thay viec dang nhap Muse bang tay.** Lan dau dang nhap
  muse.ai van lam bang tay trong cua so trinh duyet (phien luu local
  o `data/muse-profile`); UI chi bam nut gui, khong hoi / khong luu
  mat khau Muse (xem `docs/muse-browser.md`).

## 6. Bao mat — localhost-only + dang nhap OTP (quy tac 55, 82)

- Server mac dinh chi bind `127.0.0.1` (localhost). Ai mo duoc port
  8000 tren may do thi van can dang nhap OTP moi dung duoc API —
  moi `/api/*` (tru 3 route auth) doi cookie phien `dx10_session`
  hop le, khong thi tra 401. Trang tinh (`/` va `/assets/*`) van
  mo duoc de hien man hinh dang nhap.
- **Tu v43 (muc 82):** `webui.require_auth: false` (mac dinh trong
  config.example.yaml) bo dang nhap OTP — mo web UI la vao thang
  tab Quan ly, moi `/api/*` mo khong can cookie. Chi an toan vi
  server chi bind 127.0.0.1; KHONG mo port ra ngoai. Muon bat OTP
  lai: doi `webui.require_auth: true` trong config.yaml (khong can
  restart server — config doc moi moi request) thi middleware lai
  doi cookie + `/api/auth/status` lai tra theo phien that. Code
  OTP giu nguyen sau co.
- **Khong mo port ra ngoai, khong bind `0.0.0.0`**, khong mo
  firewall cho port nay, khong chay tren may dung chung ma khong
  khoa man hinh. Can xem tu xa thi dung remote desktop vao may
  Windows do, khong phoi API ra internet.
- OTP va token phien chi nam trong bo nho server, khong ghi file,
  khong ghi log, khong tra ve trong response API. Tat server la
  mat het phien (xem muc 9).
- Khong co token, mat khau hay du lieu phien dang nhap trong doc
  nay hay trong code frontend — token Telegram van chi qua bien
  moi truong luc chay nhu cu; mat khau MT5 tren Windows duoc luu
  ma hoa bang DPAPI (muc 81), khong qua bien moi truong nua neu
  da luu.

## 7. Ngon ngu giao dien + tin doi trang chu (quy tac 52, 68)

### Chon ngon ngu (Anh / Viet)

- Web UI co **nut doi ngon ngu** (toggle VI/EN). Bam nut goi
  `POST /api/language` voi `{"language": "vi" | "en"}`; gia tri khac
  bi tra 400. Server ghi khoa `language:` o cap cao nhat cua
  `config.yaml` local bang cach thay dong (giu nguyen moi khoa va
  comment khac; chua co khoa thi them o cuoi file) — khong ghi de
  toan bo file. Neu `config.yaml` chua co thi tra loi ro rang, khong
  tu tao config nua voi. `GET /api/language` tra
  `{"language": "vi" | "en"}`; thieu/sai thi mac dinh `"en"`.
- **Lua chon CHI ap dung cho web UI (quy tac 68):** nhan, tab, ly
  do Manager. **Telegram + briefing + terminal LUON tieng Anh**,
  khong doi theo nut nay (tin khuyen nghi/chan/thu/OTP — xem
  `docs/live-loop.md` §4/§6, quy tac 44; briefing — xem
  `docs/analysis-workflow.md` §2a; terminal — khoa `term.*` trong
  `src/diamondx10/i18n.py`, quy tac 67). Backend doc lai config moi
  request nen doi ngon ngu co hieu luc ngay, khong can khoi dong
  lai server.
- **Khong dich:** noi dung bai bao goc trong kho tin giu nguyen ngon
  ngu goc. Nhan tieng Viet tren web UI co dau day du (xem
  `webui/src/i18n.tsx`); **output terminal LUON tieng Anh (quy tac
  67, 68).**

### The tin tuc tren feed trang chu (quy tac 58)

Muc "Tin team da phan tich" rieng biet o trang chu da bo — tin tuc
hien **cung feed** voi bai dang phan tich (xem muc 8), khong con 2
danh sach tin canh tranh nhau. Endpoint
`GET /api/news-cards?limit=&desk=` tra `{"cards": [...]}`:

- Moi the: `id`, `title`, `link` (ra nguon, mo tab moi), `source`,
  `summary`, `tier` (1 chinh thong / 2 bao chi / 3 ro ri — chua
  xac minh), `desk`, `analyst` (Yuling Pan / Yumi / Rich / Kathy),
  `published_utc`, `created_utc`, `impact`.
- `impact`: nhan dinh tac dong cua Muse cho chinh tin do
  (`{impact: positive|negative|neutral, direction: buy|sell|neutral,
  confidence, summary, affected_symbol, verdict_created_utc}`) hoac
  `null` khi chua co phan tich — feed hien trang thai "dang cho
  phan tich tac dong".
- The luu o `decisions/news-cards.json` (file runtime, da gitignore),
  1 bai bao chi co 1 the (dedupe theo id).
- Thieu/hong kho thi tra list rong, khong bao gio loi — feed chi
  hien bai dang phan tich.
- Endpoint cu `GET /api/team-news` van con (tra `{"items",
  "verdicts", "briefings"}` nhu truoc) nhung trang chu khong dung
  nua.

### Fetch now + tu dong tai tin (quy tac 58, 60)

Truoc day khong co nut nao lay tin o web UI — tab Tin tuc chi hien
tin da phan tich (trong khi chua co briefing/verdict thi trong),
`news` / `briefing` chi co o CLI. Gio tab Tin tuc co nut
**"Fetch now"** (`POST /api/fetch-now`, khong can tham so): chay 1
moc cham diem theo yeu cau — dung pipeline cham diem nhu moc tu
dong, chi khac trigger (bam nut thay vi cron): lay tin vang moi +
gia spot XAU, cham diem xac dinh (tier-weighted, `verdict_scorer.py` —
port phan cham diem cua gen-verdict.py) + hysteresis theo verdict
CHINH THUC da luu, validate, roi dang the tin moi len feed qua
`_fetch_news_once` (cung duong vong rule 84). **PREVIEW ONLY tu
muc 100 (v68): verdict cham duoc KHONG luu** — truoc day endpoint
luu verdict qua `save_verdict` va live doc no nhu verdict hieu
luc (cua hau vuot qua pipeline phan tich FA); nay tra
`"verdict_stored": false, "preview": true` va UI hien nhan "Preview
only — not an official FA verdict"; verdict chinh thuc chi den tu
pipeline phan tich / verdict-watch. Tra
`{"direction","confidence","score","score_adj","articles","price",
"verdict_stored","preview","cards_created","errors"}` va hien tom
tat ngay duoi nut, roi tai lai danh sach. Verdict sai -> 500, khong
luu gi; chua cau hinh nguon tin (muc `news:` trong config) thi 400.
Nut khong gui Telegram va khong push GitHub. Khi chua co the tin nao, feed
va tab Tin tuc noi ro "chua tai tin nao" va chi ve nut "Fetch now"
thay vi chi hien danh sach trong. Endpoint cu `POST /api/news-fetch`
(chi lay tin + dang the, khong verdict) van con cho vong daemon.

Cung tab Tin tuc co dieu khien **tu dong tai tin** (quy tac 60):
checkbox bat/tat + o nhap khoang thoi gian (phut) + nut Luu.
Co `news.auto_fetch_enabled` (mac dinh false) va
`news.auto_fetch_interval_min` (mac dinh 5, kep 1–60 phut o ca
server lan UI) — luu vao config.yaml nen song qua khoi dong lai
server. Vong nen (daemon thread trong server, doc config moi
luot): bat thi lay tin ngay 1 luot roi cu moi interval lai lay,
tat thi cho 5 giay roi doc lai config; dong trinh duyet van lay
tin. Trang thai hien ngay duoi dieu khien: dang bat/tat, lan lay
gan nhat, lan lay tiep theo (`GET /api/news-auto-fetch` tra
`{"enabled","interval_min","last_fetch_utc","next_fetch_utc"}`).
Lay tin (tay hay tu dong) chi lay + dang the — the moi o trang
thai "dang cho phan tich" den khi verdict ve qua chu ky
briefing/verdict (muse-auto); vong tu dong **khong bao gio gui
Telegram** va khong tu kich hoat gui briefing cho Muse.

**Lay tin theo verdict moi — nhip 30 phut (muc 84, v46).** Ngoai
vong tu dong theo config o tren, server luon chay them 1 vong nen
(daemon thread, khong co cong tac): cu 60 giay kiem tra verdict
xauusd moi nhat trong kho; `created_utc` doi — tuc la verdict moi
vua ve (moi 30 phut qua verdict-watch) — thi lay tin ngay 1 luot
va dang the moi len feed. Phu khong can bat auto-fetch hay bam
nut gi them. Chi tin THAT MOI moi dang: dedupe MD5 trong
`run_news` + dedupe id trong `NewsCardStore` nen tin cu khong bao
gio dang lai, khong spam feed. Vong lay tin loi thi giu lai
verdict cu de nhip sau thu lai; khoi dong server chi ghi nhan
verdict hien co, khong lay tin (tranh dang lai tin cu khi restart).
Ly do truoc day tin chi dang 1 lan: `news.auto_fetch_enabled`
mac dinh `false` nen vong tu dong khong chay, va verdict-watch
khong kich hoat lay tin — chi co 1 lan bam nut tay la co tin moi.

## 8. Feed bai dang phan tich o trang chu (quy tac 53–54, 58)

Trang chu (tab Overview) la **feed kieu Facebook**: ket qua phan
tich cua doi dang len nhu bai dang, moi nhat len dau, moi bai deu
mang 1 ket luan — **tron chung voi the tin tuc** (quy tac 58): bai
dang va the tin xep chung 1 dong thoi gian theo `created_utc`, moi
nhat len dau. Code: `webui/src/components/Feed.tsx`
(`AnalysisFeed`: composer + post card + news card + feed),
`Overview.tsx` dat feed vao trang chu, `webui/src/api.ts` (`Post` /
`PostCreate`, `fetchPosts` / `createPost` / `publishPosts`,
`NewsCard` / `fetchNewsCards`), `webui/src/i18n.tsx`
(30 khoa `feed.*` + 4 khoa `newsCard.*`, ca `vi` + `en`),
`webui/src/styles.css` (style feed). Backend:
`src/diamondx10/posts.py` (`PostStore`), `src/diamondx10/newsfeed.py`
(`NewsCardStore`), `src/diamondx10/telegram.py`
(`format_post_summary`), `src/diamondx10/webapi.py` (4 endpoint
muc 4).

### Bo cuc trang chu (feed-first)

Thu tu tu tren xuong trong `Overview.tsx`:

1. Nut **Refresh** (goc phai tren cung, `common.refresh`): tai lai
   TOAN BO tab — stat grid (`/api/status`), the TA/FA live + khoi
   verdict moi nhat + feed tin (`AnalysisFeed`) + muc rui ro
   (`PortfolioRiskSection`) — qua 1 `refreshKey` chung; nut khoa
   trong luc dang tai. Refresh chi doc lai cac card da post tren
   server, KHONG crawl tin moi (tin moi van do daemon verdict-news
   tao khi co verdict moi, quy tac 84, hoac nut "Fetch now" o
   tab News). Khi refresh, du lieu cu van hien trong luc tai lai
   (khong chop toan tab).
2. Day thong tin quy (4 the: Equity + von, drawdown + gauge, so vi
   the dang mo, trang thai MT5 / Telegram / Live / Listener).
3. **The TA/FA live** (`LiveSignalCard`, co dinh desk `xauusd`) —
   ban ghi vong live moi nhat tu `/api/ta-live`: tin hieu TA + ly do,
   chi bao, FA, AI, gates, quyet dinh, lenh (gia/SL/TP/volume/risk,
   `pending_order_id`), thoi gian cap nhat + co "stale" khi cu hon
   30 phut; chua co ban ghi thi hien ghi chu mo, khong bao loi.
   Cung the nay co o tab Signals, theo desk dang chon.
4. **Khoi verdict moi nhat** (`LatestVerdictBlock`, tu
   `/api/verdicts`): chi verdict moi nhat (huong, do tin cay, desk,
   analyst, tuoi, drivers, risks). Lich su day du van o tab Muse.
5. **Feed** — cot giua toi da **680px** (`.feed-column`:
   `max-width: 680px; margin: 0 auto`), composer o tren cung, duoi
   la danh sach bai dang tron voi the tin tuc.
6. Muc rui ro (`PortfolioRiskSection`), kill switch, dieu khien
   live/listener, von theo desk.

### Composer — dang bai thu cong

Thanh composer luc dau chi la 1 dong mo (`feed.composerPlaceholder`,
avatar "DX"); bam vao thi mo form day du:

- **Desk** (select, mac dinh `forex`), **symbol** (text, tu viet
  hoa khi gui), **ket luan** (3 nut chon: MUA / BAN / CHO — mac dinh
  CHO/NEUTRAL), **tom tat** (1–3 cau ve ket luan).
- Tuy chon: **do tin cay %** (0–100, doi sang 0..1 khi gui, kep
  trong 0..100), **entry / SL / TP** (so, tuy chon), **drivers /
  risks** (moi dong 1 muc).
- Kiem tra (validation): thieu **symbol hoac tom tat** thi bao loi
  ngay tren form (`feed.validation`), khong goi API. Gui len
  `POST /api/posts`; backend thieu/sai truong (desk la, action la,
  confidence ngoai 0..1, drivers/risks khong phai list chuoi) thi
  tra 400 va form hien loi do. Dang xong thi bai moi chen len dau
  feed, form dong + reset, hien `feed.posted`.

### Bai dang (post card) — giai phau 1 bai

- **Dau bai:** avatar tron (2 chu cai dau ten analyst, nen mau theo
  desk) + ten analyst + desk + thoi gian tuong doi (`Vua xong` /
  `{n} phut truoc` / `{n} gio truoc` / `{n} ngay truoc`) + **badge
  ket luan** ben phai (MUA xanh / BAN do / CHO xam; tieng Anh:
  BUY / SELL / WAIT).
- **Than bai:** dong symbol (vd `EURUSD`), tom tat ket luan.
- **Hang so chinh** (chi hien khi co it nhat 1 so): entry / SL / TP
  / do tin cay %. Bai NEUTRAL hoac bi chan thi khong co entry/SL/TP.
- **Chi tiet mo rong:** neu co drivers/risks thi co nut `Xem them`
  / `Thu gon` mo list drivers + risks.
- **Chan bai:** desk + nguon (`Tong hop TA+FA` neu `source` la
  `synthesis`, `Dang tay` neu `manual`) + thoi gian verdict neu co
  (`Verdict: {thoi gian tuong doi}`).

### The tin (news card) — giai phau 1 the (quy tac 58)

The tin dung chung khung `.post-card` voi bai dang, nhan
`Tin tức` / `News` o goc phai thay cho badge ket luan:

- **Dau the:** avatar tron (2 chu cai dau ten analyst, nen mau theo
  desk) + ten analyst + desk + thoi gian tuong doi (giong bai dang).
- **Than the:** tieu de bai bao (link ra nguon, mo tab moi) + tom tat
  tin neu co.
- **Phan tich tac dong** (khung `.news-impact`, doc nhu 1 comment ben
  duoi the): neu co `impact` thi hien badge huong (MUA / BAN / CHO
  theo `direction`), symbol chiu tac dong (`affected_symbol`), do
  tin cay % va tom tat cach tin tac dong (`summary`) + thoi gian
  verdict neu co; neu `impact` la `null` thi hien trang thai
  "Đang chờ phân tích tác động từ Muse" (`newsCard.awaitingAnalysis`).
- **Chan the:** nguon tin + nhan tier (`Tier 1/2/3` + nhan tin cay:
  chinh thong / bao chi / ro ri — chua xac minh).

Nut loc theo desk ap dung cho ca bai dang lan the tin; neu
`/api/news-cards` loi thi feed chi hien bai dang (khong vo trang
chu). Composer va bai dang phan tich khong doi. **Bai o che do
TEST** (`test_mode: true` tren bai dang, quy tac 59) co badge
**[TEST]** o dau bai, canh badge ket luan.

Truong bai dang (backend `PostStore`, luu o
`decisions/analysis-posts.json` — file runtime, da gitignore):

`id` (8 ky hex) | `created_utc` | `desk` | `analyst` | `symbol` |
`action` (`BUY` | `SELL` | `NEUTRAL`) | `confidence` (0..1) |
`summary` | `drivers` / `risks` (list chuoi) | `entry` / `sl` /
`tp` (so hoac null) | `source` (`synthesis` | `manual`) |
`verdict_created_utc` (null neu khong tu verdict).

Feed co **nut loc theo desk** (Tat ca + 4 desk), nut **Refresh**,
va nut **"Dang tu tong hop"** goi `POST /api/publish` voi desk
dang loc (loc Tat ca thi khong gui desk, backend mac dinh
`desk=forex`); thong bao tra ve cho biet da dang bao nhieu bai MOI
(`feed.publishDone`). **Khong co** like / comment / reaction /
stories — feed chi de doc + dang ket luan phan tich.

### Quy tac Telegram — BUY/SELL gui tom tat, NEUTRAL khong gui

Moi bai dang co ket luan (quy tac 53). Khi bai **BUY hoac SELL**
duoc dang, backend gui **1 tin tom tat qua Telegram**
(`telegram.py` `format_post_summary`, qua `PostStore._notify`,
chi khi `telegram.enabled: true`): tieu de phan tich + symbol +
ket luan, desk + analyst, entry / SL / TP (neu co), do tin cay,
tom tat. Bai **NEUTRAL khong gui gi**. Tin chi la **thong tin**:
khong kem nut dat lenh, khong tao lenh cho — muon dat lenh thi
dung duong khuyen nghi live / nut Telegram o `docs/live-loop.md`
§6, khong phai tu bai dang. Gui loi thi chi in canh bao, khong bao
gio lam hong viec dang bai. Ngon ngu tin theo lua chon cua user
(quy tac 44, 51); luu y cac chuoi `tg.*` tieng Viet trong
`src/diamondx10/i18n.py` **co dau** (theo thoi quen cu cua tin
Telegram), khac voi noi dung log tieng Viet khong dau (output
terminal nay theo ngon ngu da chon, quy tac 67).

**Dedupe (quy tac 54):** bai tu tong hop (`source: synthesis`)
duoc dedupe theo symbol + action + `verdict_created_utc` — neu bai
moi nhat cua cung symbol co cung ket luan VA cung thoi gian verdict
thi tra lai bai cu, khong tao bai moi, khong gui Telegram lai.
Bai dang tay (`publish-post` / composer / `POST /api/posts`)
luon tao bai moi, khong dedupe.

**Khong trung lap voi vong live:** vong live **khong** dang bai
phan tich va **khong** gui tom tat bai dang — 2 duong Telegram
(khuyen nghi live dat lenh DEMO, tom tat bai phan tich) tach biet,
khong co double-send (xem `docs/live-loop.md` §4).

### Tham chieu thiet ke — Kinfolk

Bo cuc feed (composer o tren, cot giua la cac post card: avatar +
ten + thoi gian, than bai, hang so, chi tiet mo rong, chan bai)
tham khao **Kinfolk** — ban Facebook clone ma nguon mo cua
suhasbhairav (github.com/suhasbhairav/facebook-clone, **giay phep
MIT**). Chi lay y tuong bo cuc; **khong copy code, khong them
dependency** — feed dx10 viet bang React + token thiet ke Apple-style
san co cua dx10, khong dung Next.js/Tailwind cua Kinfolk.

## 9. Dang nhap OTP + tab Quan ly + xem log terminal (quy tac 55–57, 82)

**Dang nhap (quy tac 55).** Mac dinh tu v43 (muc 82,
`webui.require_auth: false`): mo web UI len thi vao thang tab
Quan ly, khong co man hinh dang nhap, khong gui OTP. Muon bat
dang nhap lai thi doi `webui.require_auth: true` trong
config.yaml — luc do mo web UI len thi gap man hinh dang
nhap truoc, khong vao thang giao dien. Bam "Gui ma OTP qua
Telegram" — bot gui 1 ma 6 so ve chat Telegram da cau hinh
(`telegram.chat_id`). Ma chi song **60 giay**, dung **1 lan**;
nhap sai toi da **5 lan** thi ma bi huy. Gui ma qua nhanh thi bi
chan ~15 giay (429 + `retry_after`). Neu Telegram chua cau hinh
hoac gui loi: server **in ma ra cua so terminal dang chay server**
(de doc truc tiep) va man hinh dang nhap bao user doc ma o
terminal — giao dien khong bao gio bi khoa vi thieu Telegram.
Ma OTP va token phien **chi nam trong bo nho server** (khong ghi
file, khong ghi log, khong tra ve trong response API); phien la
cookie httpOnly `dx10_session`. **Tat server/host la dang xuat**
(khoi dong lai server thi het phien, phai dang nhap lai) — ngoai
ra co nut **Dang xuat** o header luc nao cung thay. Nut chon
ngon ngu VI | EN van hien tren man hinh dang nhap va o header.
Moi `/api/*` (tru 3 route auth) doi cookie phien hop le, khong
thi tra 401 JSON, khong traceback.

**Tab Quan ly (quy tac 56).** Sau khi dang nhap, tab **Quan ly**
la trang chinh: the trang thai (MT5, Live, Listener, Telegram,
kill switch, von quy) + cac nut bat dau chay: **Bat/Tat Live**
che do recommend (`POST /api/live/start {"mode":"recommend"}` —
mac dinh recommend, lenh chi dat qua nut Telegram), **Bat/Tat
Telegram listener**, **Chay kiem tra he thong** (`POST
/api/diagnostics` — chay `test_run.py` che do an toan, khong dat
lenh), **Gui tin Telegram thu** (`POST /api/telegram-test`),
**bat/tat kill switch**. Moi nut hien lai ly do (`reason`) tra ve
tu backend.

**Nut Khoi dong tat ca — START ALL (quy tac 57, 82).** Dau tab Quan
ly, muc Dieu khien co nut **Khoi dong tat ca (Live + Listener +
Verdict)** (`POST /api/start-all`): 1 lan bam khoi dong vong Live (che do
recommend — tu v55/muc 90 la 1 tien trinh `live-<desk>` cho MOI desk
active trong `capital.active_desks`, hien ca 5 desk; truoc v55 chi
desk active dau tien, muc 77), Telegram listener va verdict-watch (muc 80) qua
dung helper nhu nut rieng. `GET /api/live` tra trang thai gop
(`running` = co bat ky desk nao chay) kem truong `desks` (tung desk
chay hay khong); Stop Live dung moi tien trinh live. Tu v43 (muc 82,
`webui.auto_start: true`): server tu chay dung tap nay ngay khi
len, khong can bam nut. Moi thanh phan khoi dong doc lap — 1 cai
loi thi cai kia van duoc thu, ca ba ket qua deu tra ve dang
`{"live": {"ok","reason"}, "listener": {"ok","reason"},
"verdict-watch": {"ok","reason"}}` (reason cua live ghep theo tung
desk khi co nhieu desk); giao
dien hien ca ba ly do (`Live: ... · Listener: ... · Verdict: ...`). Goi lai
khi da chay la **idempotent**: thanh phan da chay tra `ok: true`
(ly do "dang chay"), khong khoi dong lai, van tra 200. Nut tu
vo hieu hoa khi ca ba deu dang chay.

**Ly do Manager dich theo ngon ngu (quy tac 57).** Moi ly do
(`reason`) tra ve cho tab Quan ly — khoi dong / da chay / loi
spawn / thoat ngay, che do live sai, log sai ten tien trinh,
kill switch sai truong, telegram-test — deu duoc dich theo ngon
ngu dang chon (VI | EN, theo `language:` trong config, mac dinh
`en`): tieng Viet co dau day du ("Đã khởi động Live",
"Live đang chạy"), tieng Anh dich het, khong con manh tieng Viet
khong dau nao trong ban tieng Anh. Ten tien trinh hien thi cung
duoc dich (Live / Telegram listener / Kiem tra he thong); chi
tiet ky thuat (exception, ma thoat) giu nguyen dang goc.

**Che do TEST tin tuc (quy tac 59).** Duoi nut kill switch o muc
Dieu khien co them toggle **Che do thu nghiem**: GET gia tri hien
tai tu `GET /api/news-test-mode`, bat/tat thi `POST
/api/news-test-mode {"test_mode": bool}` (luu vao config.yaml
local theo kieu sua theo dong nhu endpoint language; config.yaml
thieu thi 404, khong tu tao file). Bat len thi moi tin co verdict
tac dong buy/sell deu duoc dang bai + gui khuyen nghi Telegram
(bo qua nguong 0.6 / dong thuan / loai tier); bai test luon danh
dau [TEST] tren feed va "[TEST] " trong tin Telegram.

**Xem log terminal (quy tac 56).** Trong tab Quan ly co khung
terminal: chon tien trinh (Live / Telegram / Kiem tra he thong /
Verdict — tu v46 moi co Verdict, truoc day khung log khong co muc
nay nen Phu khong xem duoc log verdict-watch), poll
`GET /api/logs?process=...&after=...` moi ~2 giay, hien ~200
dong moi nhat (nen toi, chu monospace, tu cuon xuong co nut tam
dung). Tren khung co dong trang thai: dang chay / da dung, gio
bat dau, ma thoat — de biet dang chay o buoc nao, ket qua ra sao
(`test_run.py` in buoc `[n/8]`; vong live in tung vong). Tien trinh
con duoc spawn voi `PYTHONUNBUFFERED=1` (quy tac 58) nen log chay
thang ra stdout khi tien trinh van dang chay — khung terminal thay
dong moi ngay sau moi lan poll, khong phai doi tien trinh thoat
moi thay (truoc day stdout bi dem theo khoi khi noi qua pipe).
Log chi luu trong bo nho server (vong dem ~500 dong / tien trinh, khong
ghi file); chi gom log cua tien trinh duoc quan ly (live,
listener, diagnostics, verdict-watch) — dong khoi dong cua chinh server webapi
van chi o cua so console.

## 10. Kiem tra web UI 2026-12-04 (v46) — cac loi da sua

Phu bao nhieu trang web UI khong chay + tin chi dang 1 lan.
Kiem tra tren VM (server that + curl tung endpoint + build React):
moi endpoint deu tra 200 — loi nam o frontend va o vong kich
hoat, khong phai endpoint thieu:

1. **Tab Signals: dropdown symbol trong voi desk xauusd va
   us_securities** — `Signals.tsx` dung key cu `gold` /
   `securities` trong khi desk id that la `xauusd` /
   `us_securities`; dong thoi doi symbol dung vu tru giao dich
   hien tai (forex: EURUSD; xauusd: XAUUSD; crypto: BTCUSD, ETHUSD,
   BNBUSD; us_securities: NVDA, AMD, INTC — bo GBPUSD/USDJPY,
   BNBUSDT, SNPS/CDNS).
2. **Tab Signals: bieu do nen sai truc thoi gian** —
   `CandleChart.tsx` lam `new Date(epochGiay)` (doc epoch giay
   thanh mili-giay) nen tat ca bar ve thang 1/1970; da sua: so
   giu nguyen epoch giay, chuoi ISO moi doi qua Date.
3. **Tab Quan ly: khong thay verdict-watch** — them the trang
   thai + nut Bat/Dung Verdict watch; nut START ALL hien ca ba
   ly do (Live / Listener / Verdict) va chi vo hieu hoa khi ca
   ba deu chay (truoc day vo hieu hoa chi theo live + listener
   nen verdict-watch chet thi khong co cach khoi dong lai tu UI);
   trang thai tien trinh load ngay khi mo tab (truoc day chi
   load khi bam Refresh).
4. **Khung log: khong co Verdict** — them `verdict-watch` vao
   danh sach tien trinh cua LogViewer; thong bao 400 cua
   `/api/logs` sua thanh "(choose live | listener | diagnostics |
   verdict-watch)".
5. **Tin chi dang 1 lan** — xem muc 7 (lay tin theo verdict
   moi, nhip 30 phut).

## Tai lieu lien quan

- `docs/trading-principles.md` quy tac 47–48 (web UI, UI dung
  lai kiem tra cua backend), quy tac 51–52 (song ngu + tin doi),
  quy tac 53–54 (feed bai dang phan tich + dedupe + Telegram),
  quy tac 58 (the tin tuc tren feed + phan tich tac dong +
  chuan kich hoat Telegram + log streaming), quy tac 59 (che do
  TEST tin tuc) va quy tac 60 (tu dong lay tin),
  quy tac 55–56 (dang nhap OTP + tab Quan ly + log terminal).
- `docs/dx10-flow.md` — flow van hanh 24/7 (live + listener).
- `docs/live-loop.md` §6 — che do khuyen nghi + nut dat lenh.
- `docs/muse-browser.md` — gui briefing cho Muse qua trinh duyet.
- `docs/analysis-workflow.md` — workflow PTKT + PTCB + tong hop.
