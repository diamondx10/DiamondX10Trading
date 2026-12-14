# DX10 Android Live — runbook (Phase B: OBSERVE)

Engine live đầy đủ chạy trong Termux qua cầu nối MT5 có khóa
(Phase A), cùng code với Windows: chu kỳ M15, XA-AW1, rule 39,
review vị thế, rule 104, TA sync + Format B. Phase B chạy ở
**OBSERVE**: mọi đường gửi lệnh bị chặn tại điểm gửi và ghi log
dưới dạng hành động would-be; không khuyến nghị Telegram nào
được gửi. Lệnh thật chỉ bật ở Phase D.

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

**Không chạy Windows live và Android live cùng lúc.** Khóa
một-máy giữa hai máy (heartbeat GitHub) là Phase C; trước đó
ông chủ tự bảo đảm chỉ một máy bật.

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

## Arm lệnh thật (Phase D — chưa dùng)

Hai khóa độc lập, thiếu một là vẫn OBSERVE:

1. `android_live.arm_orders: true` trong `config.yaml` (mặc định
   `false` trong config.example.yaml + config.aw1.yaml).
2. Biến môi trường `DX10_ARM_ORDERS=1` đúng chuỗi "1".

Launcher không bao giờ tự đặt biến môi trường này; arm là hành
động tay có chủ đích sau khi Phase D đạt (replay parity,
`order_check`, lệnh test-mode từ điện thoại, tuần shadow, diễn
tập chuyển máy) và Phase C xong (khóa một-máy + nhận lại vị thế
+ idempotency trước gửi). Khi arm đủ, listener Telegram mới
được khởi động cùng các tiến trình live.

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

- Dừng: Ctrl+C. Khóa chế độ bị xóa; tiến trình con bị dừng theo.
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
