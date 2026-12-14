# DX10 Android Live — runbook (Phase D: VM-side xong, chờ thiết bị)

Engine live đầy đủ chạy trong Termux qua cầu nối MT5 có khóa
(Phase A), cùng code với Windows: chu kỳ M15, XA-AW1, rule 39,
review vị thế, rule 104, TA sync + Format B. Phase B chạy ở
**OBSERVE**: mọi đường gửi lệnh bị chặn tại điểm gửi và ghi log
dưới dạng hành động would-be; không khuyến nghị Telegram nào
được gửi. Phase C thêm khóa một-máy giữa Windows và Android
(heartbeat GitHub), nhận lại vị thế khi chuyển máy, chống đặt
lệnh trùng và xử lý Telegram 409 — máy móc an toàn phải có
trước khi arm. **Phase D phía VM đã xong** (replay parity
native↔bridge↔backtest, quy ước giờ UTC thống nhất, hợp đồng
thực thi qua cầu nối, shadow report — xem mục Kiểm chứng
Phase D ở cuối file); phần còn lại là checklist trên điện
thoại `phone-ta/PHASE-D-DEVICE.md` (backfill + backtest FTMO,
tuần shadow, lệnh test-mode 0,01 lot). Lệnh thật chỉ bật khi
checklist thiết bị đạt và arm đủ hai khóa.

## Kiến trúc

```
MT5 desktop (Wine/Hangover) ── rpyc 127.0.0.1:18812 (bridge_secret)
        │  whitelist 14 hàm MT5 + 2 hàm phụ TA
        ▼
MT5BridgeAdapter (DX10_MT5_BRIDGE=1) — cùng giao diện MetaTrader5
        ▼
Engine live (src/diamondx10/live.py) — không đổi logic
        ▲
live_android.py (launcher + watchdog) ◄── run-live.sh
        │
phone-ta/config.json (600) — bí mật chỉ trên điện thoại
```

## Cài đặt / lần chạy đầu

Điều kiện: đã chạy `bash run.sh` ít nhất một lần (MT5 cài + đăng
nhập FTMO, cầu nối + `bridge_secret` đồng bộ, `config.json` đủ
MT5/Telegram/GitHub). Sau đó:

```bash
cd ~/DiamondX10Trading
git pull
bash run.sh                    # một lần: đồng bộ khóa + bật MT5/cầu nối
# Ctrl+C dừng TA-only
bash run-live.sh --check-only  # chỉ kiểm tra: config + cầu nối + tài khoản
bash run-live.sh               # chạy live OBSERVE
```

`--check-only` in kết quả từng bước và thoát: sinh config,
kiểm tra đăng nhập MT5 qua cầu nối, cổng tài khoản (FTMO cần
profile `allow_non_demo` như Windows — config sinh ra đã có),
trạng thái kill switch, chế độ OBSERVE/ARMED. Bất kỳ bước nào
hỏng (sai khóa cầu nối, sai tài khoản, tài khoản thật không có
cờ cho phép) là launcher **từ chối khởi động live**.

## Hai chế độ trên cùng điện thoại

| Chế độ | Lệnh | Vai trò |
|---|---|---|
| TA-only | `bash run.sh` | phone_ta.py: TA + tiếp quản TA khi Windows tắt |
| Full-live OBSERVE | `bash run-live.sh` | Engine live: TA writer + mọi cổng, không đặt lệnh |

Khóa chế độ `decisions/android-node-mode.json` (pid + heartbeat
30s, hết hạn sau 180s) bảo đảm một writer TA duy nhất:

- Live đang chạy → `run.sh` in thông báo và chờ, không chạy
  phone_ta; phone_ta đang chạy dở tự bỏ quyền ghi GitHub/Aura
  ngay chu kỳ kế và không gửi cảnh báo "Windows đã chạy lại".
- Live dừng (Ctrl+C) → khóa xóa, `run.sh` chạy lại bình thường;
  nếu live chết cứng, khóa tự hết hạn sau 180s.
- Live từ chối khởi động nếu khóa còn sống của tiến trình khác.

Khóa chế độ trên chỉ là khóa **trong cùng điện thoại**. Khóa
**giữa hai máy** là node guard (Phase C, mục dưới): cả khi
ông chủ lỡ bật cả hai máy, chỉ một máy được quyền hoạt động.

## Config và bí mật

- Nguồn duy nhất: `phone-ta/config.json` (chmod 600, gitignored):
  `mt5_login`, `mt5_password`, `mt5_server`,
  `telegram_bot_token`, `telegram_chat_id`, `github_token`,
  `bridge_secret` (+ tùy chọn `mt5_broker`, `mt5_bridge_host`,
  `mt5_bridge_port`).
- Launcher sinh `config.yaml` bằng chính `quickstart._write_config`
  của Windows từ `config.example.yaml` — cùng đầu vào cho cùng
  file, kể cả giữ nguyên `allow_non_demo: false` nếu ông chủ đã
  tắt tay. Profile suy từ server (chứa "FTMO" → ftmo, còn lại
  exness) như quickstart.
- Mật khẩu MT5, token Telegram, token GitHub, khóa cầu nối đi
  vào tiến trình con **qua biến môi trường**, không ghi vào
  config.yaml, không vào log, không vào decisions. Khác Windows
  ở chỗ bí mật nằm dạng rõ trong config.json 600 trên điện thoại
  (Windows dùng DPAPI) — khóa màn hình điện thoại là hàng rào.
- `config.yaml` sinh ra bị gitignore như Windows.

## OBSERVE — chi tiết hành vi

Bật khi: biến `DX10_OBSERVE` đúng, **hoặc** đang qua cầu nối
(`DX10_MT5_BRIDGE=1`) mà chưa arm đủ hai khóa. Trên Android mặc
định luôn OBSERVE.

| Đường | Windows live | Android OBSERVE |
|---|---|---|
| Tín hiệu + cổng | chạy đầy đủ | chạy đầy đủ (kể cả margin check) |
| Khuyến nghị | pending 15' + Telegram [Place order] | log `OBSERVE-WOULD-RECOMMEND`, không pending, không Telegram |
| Đặt lệnh trực tiếp | `order_send` | log `OBSERVE-WOULD-PLACE`, không gửi |
| Đóng sớm (review) | khuyến nghị [Close now] | log `OBSERVE-WOULD-CLOSE-EARLY`, không gửi |
| Rule 104 | tự đóng trước break dài | log `OBSERVE-WOULD-CLOSE` + `LONG-BREAK-FLAT-OBSERVE`, không đóng |
| Cảnh báo Telegram của cycle | gửi | chặn, log `OBSERVE-ALERT-SUPPRESSED` |
| Listener (nút bấm) | chạy | **không chạy** — từ chối khởi động |
| TA sync + Format B | ghi/đăng | ghi/đăng như Windows (engine là TA writer) |
| Kill switch | chặn mọi lệnh | vẫn chặn như Windows |
| Outcome/AI training log | ghi | bỏ qua (không có lệnh thật để học) |

Hành động would-be ghi vào `decisions/decisions-log.csv` (tiền
tố `OBSERVE-`) và in ra terminal với tiền tố `[OBSERVE]`.
Bản ghi TA mang `decision: OBSERVE-RECOMMENDED` và
`pending_order_id: null` khi có tín hiệu.

## Khóa một-máy — node guard (Phase C)

Windows và Android là hai node của cùng một engine, cùng tài
khoản FTMO, cùng bot Telegram. Tại mọi thời điểm chỉ **một**
node active. Node active ghi heartbeat lên GitHub
`ta/node-heartbeat.json` mỗi chu kỳ (node_id, hostname,
platform, thời điểm, trạng thái kill switch, mode). Node còn
lại khi thấy heartbeat của máy kia còn tươi (< 20 phút) sẽ
**từ chối**: chạy listener, đặt/đóng lệnh, ghi TA lên GitHub,
thực thi rule 104 — mỗi lần từ chối đều ghi decisions log
(`BLOCKED-NODE-GUARD`, `NODE-GUARD-RULE104-SKIPPED`,
`NODE-GUARD-LISTENER-WAITING`...). TA vẫn tính local để chẩn
đoán nhưng không ghi đè bản ghi của node active.

Hành vi chi tiết:

- **Khởi động khi máy kia đang active**: node mới không tranh
  giành — vòng chờ + kiểm tra lại mỗi 60s, in log rõ ràng
  (`[node-guard] node ... is yielded ... rechecking in 60s`).
  Khi máy kia dừng hoặc heartbeat hết tươi thì tự claim.
- **Dừng sạch**: ghi marker `released` (`NODE-GUARD-RELEASED`)
  — máy kia claim ngay, không phải chờ 20 phút.
- **Chết cứng**: không có marker; máy kia chờ heartbeat hết
  tươi (20 phút) rồi claim. Nếu cả hai cùng claim do chồng
  lấn (split-brain), claim mới hơn thắng, máy còn lại tự
  nhường ở lần refresh kế.
- **Kill switch mang theo**: heartbeat mang
  `kill_switch_engaged`; node mới thấy máy cũ đang bật kill
  switch thì tự bật kill switch local của mình
  (`KILL-SWITCH-PROPAGATED`) và **không bao giờ tự tắt** — ông
  chủ tắt tay khi sẵn sàng.
- **GitHub không tới được**: node đang active giữ vai trò và
  ghi log; node mới khởi động mà không chứng minh được quyền
  sở hữu (chưa từng claim thành công gần đây) thì ở
  observe-only — mọi đường lệnh bị từ chối cho tới khi
  heartbeat ghi được.
- **Force (chỉ khi chuyển máy có chủ đích)**: cần **cả hai**
  khóa — `node_guard.force: true` trong config.yaml **và**
  biến môi trường `DX10_NODE_FORCE=1`. Mỗi lần force đều gửi
  cảnh báo Telegram riêng + log `NODE-GUARD-OVERRIDE`. Chỉ
  dùng khi chắc chắn máy kia đã dừng thật.
- **node_id**: tự suy `windows-<hostname>` /
  `android-<hostname>`; ghi đè bằng `node_guard.node_id`
  hoặc biến `DX10_NODE_ID`.
- Windows dùng cùng guard trong `quickstart`/live (cùng
  semantics, node_id phân biệt). Chưa có file heartbeat thì
  node đầu tiên claim.

### Nhận lại vị thế khi chuyển máy (adoption)

Khi một node trở thành active (khởi động đầu tiên hoặc sau
chuyển máy), chu kỳ đầu tiên nhận lại vị thế từ MT5
(`positions_get` + `history_deals_get`):

- Vị thế DX10 (magic 20261126): đưa vào sổ local với ticket,
  thời điểm mở thật (tuổi so max_hold 72 bar tính từ lúc mở
  thật), SL/TP, volume; ATR suy từ khoảng SL/3.0. Log
  `ADOPT-POSITION` cho từng vị thế.
- Vị thế lạ (magic khác — lệnh tay của ông chủ / EA khác):
  **watch-only** — review chỉ watch, rule 104 bỏ qua, DX10
  không bao giờ đóng vị thế mình không mở. Log
  `ADOPT-FOREIGN-WATCHONLY`.
- Guard drawdown neo lại theo balance thật; baseline lỗ ngày
  lấy từ deals lịch sử (máy mới không có dòng CLOSE của máy
  cũ trong log local) — cổng lỗ ngày $500 và escalation rule
  100 dùng số đúng ngay từ chu kỳ đầu.
- Bộ đếm review reset (chấp nhận được: khuyến nghị đóng sớm
  có thể chậm một chu kỳ), nhưng trạng thái WATCH suy từ số
  thật (tuổi, R) của vị thế nhận lại.

### Chống đặt lệnh trùng (idempotency)

Trước mọi `order_send` (cả hai máy): nếu DX10 đã mở lệnh
cùng symbol + hướng trong 20 phút (vị thế đang mở hoặc deal
vào lệnh gần đây) thì từ chối, log `DUPLICATE-ORDER-BLOCKED`
+ cảnh báo Telegram riêng. Khuyến nghị chờ (pending) mang
`node_id`: listener của máy kia không bao giờ thực thi
pending của máy này — nó hết hạn pending đó và từ chối
(`FOREIGN-PENDING-EXPIRED`). Listener gặp Telegram 409 (máy
kia đang poll cùng bot) thì backoff, ghi
`TELEGRAM-409-CONFLICT`, kiểm tra heartbeat và nhường nếu
máy kia còn tươi.

## Chuyển máy (switching runbook)

Chuyển từ máy A sang máy B (ví dụ Windows → Android):

1. **Dừng máy A sạch**: Windows — Ctrl+C ở cửa sổ live (hoặc
   đóng quickstart); Android — Ctrl+C trong Termux chạy
   `run-live.sh`. Dừng sạch ghi marker `released`; kiểm tra
   log có `NODE-GUARD-RELEASED`. Nếu máy A chết cứng (mất
   điện/treo), bỏ qua bước này và chờ thêm ở bước 3.
2. **Khởi động máy B**: Android — `bash run-live.sh` (kiểm
   tra trước bằng `--check-only` nếu muốn: nó in trạng thái
   node guard). Windows — `quickstart.bat` như thường.
3. **Chờ claim**: nếu A dừng sạch, B claim ngay (log
   `[node-guard] node ... ACTIVE`). Nếu A chết cứng, B chờ
   heartbeat hết tươi (tối đa ~20 phút từ nhịp cuối của A),
   in log rechecking mỗi 60s — đừng force trừ khi chắc A đã
   tắt hẳn.
4. **Kiểm tra nhận vị thế**: xem decisions log của B —
   `ADOPT-POSITION` cho từng vị thế DX10 đang mở,
   `ADOPT-FOREIGN-WATCHONLY` cho vị thế lạ,
   `ADOPT-GUARD-REANCHORED` nếu sổ thay đổi. Đối chiếu số
   ticket với MT5 trên điện thoại/máy.
5. **Kill switch**: nếu A đang bật kill switch, B tự bật theo
   (`KILL-SWITCH-PROPAGATED`) — tắt tay khi ông chủ sẵn sàng
   giao dịch lại.
6. **Khuyến nghị chờ cũ**: pending của A không chạy được ở B
   (tự hết hạn khi có tap) — nếu tín hiệu còn đúng, chu kỳ
   M15 kế của B sẽ tạo khuyến nghị mới.

Không bao giờ chạy cả hai máy live cùng lúc ngoài diễn tập
chuyển máy ở Phase D; guard là lưới an toàn, không phải chế
độ vận hành song song.

## Arm lệnh thật (Phase D — VM-side xong, chờ checklist thiết bị)

Hai khóa độc lập, thiếu một là vẫn OBSERVE:

1. `android_live.arm_orders: true` trong `config.yaml` (mặc định
   `false` trong config.example.yaml + config.aw1.yaml).
2. Biến môi trường `DX10_ARM_ORDERS=1` đúng chuỗi "1".

Launcher không bao giờ tự đặt biến môi trường này; arm là hành
động tay có chủ đích sau khi checklist thiết bị
`phone-ta/PHASE-D-DEVICE.md` đạt toàn bộ (backtest FTMO đối
chiếu xong, tuần shadow sạch, lệnh test-mode 0,01 lot đặt +
đóng thành công). Phần VM của Phase D (replay parity,
`order_check`/retcode qua cầu nối, quy ước giờ) đã đạt — xem
mục Kiểm chứng Phase D. Phase C (khóa một-máy + nhận lại vị
thế + idempotency trước gửi) đã xong và là điều kiện tiên
quyết đã đạt. Khi arm đủ, listener Telegram mới được khởi
động cùng các tiến trình live — và chỉ poll khi node guard
cho phép.

## Watchdog

- Giám sát: live cycle, TA sync, listener (khi arm) — cùng bộ
  thành phần quickstart headless của Windows.
- Chết → khởi động lại sau 5s/15s/45s/120s (trần). Trước khi
  khởi động lại live: kiểm tra cầu nối (initialize +
  account_info + cổng tài khoản); cầu nối chết thì chạy
  `~/mt5bridge.sh` hồi sinh MT5/cầu nối rồi kiểm tra lại; chưa
  khỏe thì giữ, không khởi động live mù.
- ≥3 lần khởi động lại trong 600s → cảnh báo Telegram riêng
  (văn bản thuần, không nút bấm), tối đa một cảnh báo mỗi 600s.
- Log hợp nhất `logs/android-live.log`, xoay vòng 5MB × 3.
- Wake-lock do `run-live.sh` giữ; cắm sạc suốt phiên như TA-only.

## Dừng và sự cố

- Dừng: Ctrl+C. Khóa chế độ bị xóa; tiến trình con bị dừng
  theo; node guard ghi marker `released` để máy kia claim ngay.
- "[node-guard] ... is yielded ... rechecking": máy kia đang
  active (hoặc heartbeat chưa hết tươi sau khi máy kia chết
  cứng). Dừng máy kia sạch, hoặc chờ tối đa ~20 phút. Chỉ
  force (`node_guard.force: true` + `DX10_NODE_FORCE=1`) khi
  chắc chắn máy kia đã tắt.
- Node ở observe-only vì GitHub không tới được: kiểm tra mạng
  điện thoại / token GitHub trong config.json; node tự claim
  khi heartbeat ghi lại được.
- Kill switch: file `decisions/kill-switch.json` như Windows
  (engine đọc mỗi chu kỳ; OBSERVE vẫn tôn trọng). Lệnh Telegram
  bật/tắt kill switch cần listener — chỉ có khi arm ở Phase D.
- "bridge authentication failed": `bridge_secret` trong
  config.json lệch phía MT5 — chạy `bash run.sh` một lần để
  đồng bộ khóa, rồi `bash run-live.sh`.
- "account gate refused": tài khoản thật mà profile không có
  `allow_non_demo` — kiểm tra `mt5_server` trong config.json
  (FTMO-Server cho challenge) hoặc cờ trong config.yaml.
- Live không khởi động vì khóa chế độ: còn tiến trình live cũ —
  kiểm tra Termux, chờ 180s cho khóa hết hạn nếu tiến trình đã
  chết cứng.
- Xem would-be gần nhất: `grep OBSERVE decisions/decisions-log.csv | tail`.

## Kiểm chứng Phase B (VM)

- `tests/test_observe_mode.py` — ma trận arm hai khóa, chặn
  order_send/close, parity margin-fail, chu kỳ observe không
  Telegram, kill switch, listener từ chối.
- `tests/test_android_live_launcher.py` — parity config với
  quickstart (byte-identical), bí mật không lọt config/log, cổng
  tài khoản, watchdog restart/backoff/cảnh báo, khóa chế độ,
  phone_ta nhường writer.
- `tests/test_android_live_observe_e2e.py` — cầu nối rpyc thật +
  MT5 giả + engine thật: 3 chu kỳ (HOLD, BUY XA-AW1, BUY + review
  vị thế mở), 0 `order_send` chạm cầu nối, would-be log đúng, TA
  record ghi; rule 104 thứ Sáu ghi would-close không đóng.

## Kiểm chứng Phase C (VM)

- `tests/test_node_guard.py` — ma trận guard: heartbeat lạ còn
  tươi từ chối cả 4 hành động; stale/released/thiếu → claim;
  force cần cả hai khóa + cảnh báo; kill switch lan truyền;
  GitHub sập lúc khởi động → observe-only, có bằng chứng sở
  hữu → giữ active; split-brain claim mới thắng; participant
  không claim/release; chu kỳ live bị chặn
  `BLOCKED-NODE-GUARD`; TA write bị từ chối; rule 104 bỏ qua.
- `tests/test_adoption.py` — nhận vị thế DX10 (tuổi/ATR thật),
  khớp sổ theo ticket, vị thế lạ watch-only (review không bao
  giờ đóng), vị thế già gần max_hold watch ngay, neo guard,
  baseline lỗ ngày từ deals, vị thế SL/TP=0 không bị đóng nhầm.
- `tests/test_order_idempotency.py` — trùng trong 20 phút bị
  chặn (log + cảnh báo), ngoài cửa sổ/khác hướng/magic lạ được
  phép; cổng guard ở đặt/đóng lệnh; pending lạ bị hết hạn +
  từ chối; listener 409 backoff + nhường.
- `tests/test_two_node_simulation.py` — mô phỏng hai máy trên
  cùng broker giả + heartbeat store chung: A active → B bị từ
  chối mọi đường lệnh; A dừng sạch → B claim ngay + nhận vị
  thế của A; A chết cứng → B chờ hết tươi rồi claim; lệnh
  trùng bị chặn; không bao giờ cả hai cùng active.

## Kiểm chứng Phase D (VM-side xong; thiết bị chờ checklist)

Quy ước giờ thống nhất (rule 109): mọi thời gian MT5 (bar,
tick, vị thế, deal) được chuyển giờ server EET/EEST → UTC thật
tại biên MT5 ở cả hai đường (Windows native qua
`UtcNormalizingMT5`, Android qua adapter cầu nối); live feed,
`history.db` backfill và backtest kit `config.aw1.yaml` dùng
cùng một quy ước UTC nên log backtest trên điện thoại so được
với hunt Dukascopy. Tín hiệu chỉ trên bar đã đóng, cửa sổ H1
chỉ bar đã đóng, D1 dựng từ H1 theo ngày UTC như backtest,
live có time-exit + đóng broker cho trailing/đảo chiều/
time-exit như backtest.

- `tests/test_phase_d_time.py` — chuyển đổi EET/EEST hai chiều,
  giờ lặp fall-back, hiệu chuẩn tick, wrapper native, bất biến
  tick-tương-lai của feed, cổng awake: epoch server thô lệch
  khỏi cổng hunt ở biên giờ ngủ, epoch UTC khớp.
- `tests/test_phase_d_replay.py` — replay cùng chuỗi bar qua
  native + cầu nối rpyc thật + backtest: TA record từng chu kỳ
  giống hệt nhau hai đường live; lệnh live khớp lệnh backtest
  (bar vào/ra, hướng, giá ra, nguyên nhân, R); review + rule
  104 giống nhau hai đường; lượng hóa độ lệch của ngữ nghĩa
  cũ (trước Phase D).
- `tests/test_phase_d_execution.py` — hợp đồng thực thi qua
  cầu nối giả: order_check pass/fail, retcode done/partial/
  requote/invalid stops/market closed/autotrading disabled,
  đóng partial thử lại phần còn lại, SL/TP gắn kèm kiểm chứng
  readback, listener re-validate độ lệch giá, test-mode 0,01
  lot armed đầu-cuối (khuyến nghị → bấm → khớp → ghi sổ →
  adoption sau restart → đóng sớm → đóng). 0 lệnh thật.
- `tests/test_phase_d_shadow.py` + `phone-ta/shadow_report.py`
  — báo cáo shadow từ decisions log + TA record + log cầu nối
  (+ Aura posts tùy chọn); mẫu tại
  `phone-ta/shadow-report-sample.md`.
- Cầu nối chuyển dữ liệu lớn theo giá trị một lần (rates dạng
  tuple, kết quả/vị thế/deal dạng JSON string) thay vì netref
  từng trường — chu kỳ live qua cầu nối nhanh hơn ~25 lần
  (2,4s → 0,1s/chu kỳ trong replay VM); adapter vẫn đọc được
  cầu nối cũ trả dict/list.
- Checklist thiết bị: `phone-ta/PHASE-D-DEVICE.md` (bước có
  dấu ⏸ CHỜ DUYỆT phải gửi output duyệt trước khi đi tiếp).
