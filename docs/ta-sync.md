# TA sync — live đẩy kết quả TA lên GitHub (mục 83)

Mục đích: trước v45, mọi trạng thái TA của live chỉ nằm trên máy Windows
(decisions logs) — Muse trên VM không thấy được, nên câu hỏi "tối qua có
tín hiệu không" không trả lời được nếu không có log Windows. Từ v45, live
đẩy kết quả TA của mỗi chu kỳ M15 lên GitHub `ta/`, Muse đọc được từ VM.

## File trên GitHub

- `ta/<desk>-latest.json` — ghi đè MỖI chu kỳ live (mỗi 15 phút khi thị
  trường mở; chu kỳ HOLD lặng cũng ghi — đây là cách Muse biết live
  còn chạy).
- `ta/<desk>-YYYYMMDD-HHMM.json` — 1 file cho mỗi SỰ KIỆN quyết định
  (chu kỳ có tin hiệu BUY/SELL, hoặc kết quả RECOMMENDED / TRADED /
  BLOCKED-*). Chu kỳ HOLD lặng KHÔNG tạo file dated (tránh spam).

Hiện chỉ desk `xauusd` chạy live → `ta/xauusd-latest.json`.

Ngôn ngữ (mục 85, v47): mọi chuỗi lý do trong file TA — `ta_reason`,
`reason` (kể cả rationale tổng hợp Yuling) — đều là **tiếng Anh**.
Trước v47 chúng là tiếng Việt không dấu viết cứng trong code
(`synthesis.py`, `live.py`, `strategies/*`), nên tin Telegram bị lẫn
tiếng Việt dù tiêu đề đã là tiếng Anh.

## Schema (JSON, giờ UTC)

```json
{
  "desk": "xauusd",
  "symbol": "XAUUSD",
  "updated_utc": "2026-12-04T07:15:02+00:00",
  "cycle_time_utc": "2026-12-04T07:15:00+00:00",
  "stamp": "20261204-0715",
  "indicators": {
    "sma10": 3640.1, "sma30": 3635.5, "rsi": 61.0,
    "adx": 33.2, "atr_pct": 0.05, "h1_trend": "up"
  },
  "ta_signal": "BUY",
  "ta_reason": "SMA 10 > SMA 30, RSI 61",
  "fa": {"direction": "buy", "confidence": 0.615, "factor": 1.0,
         "blocked": false, "status": "ok"},
  "ai": {"win_prob": 0.52, "blocked": false},
  "gates": {"kill_switch": false, "session": true, "market_closed": false,
            "margin": true, "trade_allowed": null},
  "decision": "RECOMMENDED",
  "reason": "SMA 10 > SMA 30, RSI 61",
  "price": 3648.55, "sl": 3630.0, "tp": 3675.0,
  "volume": 0.01, "risk_usd": 200.0,
  "pending_order_id": "ord-1234abcd"
}
```

- `indicators`: SMA 10/30, RSI, ADX, ATR% từ context của chiến lược;
  `h1_trend`: hướng trend H1 (`up`/`down`/`neutral`, `null` khi không
  tính được).
- `fa`: verdict PTCB mới nhất (hướng + độ tin cậy), `factor` là hệ số
  tổng hợp Yuling (1.0 = giữ nguyên size, 0.5 = nửa size, 0 = chặn),
  `blocked` khi tổng hợp chặn lệnh, `status` là `ok`/`stale`/`missing`.
- `ai`: xác suất thắng của mô hình (mục 65) + có bị chặn không.
- `gates`: 5 gate — `kill_switch` (true = đang bật), `session` (true =
  trong khung giờ mở lệnh mới), `market_closed` (true = không có tick
  mới 30 phút), `margin` (true = đủ ký quỹ ở lần kiểm tra cuối),
  `trade_allowed` luôn `null` (live không kiểm tra — listener kiểm tra
  lúc đặt lệnh, mục 70). `null` = gate chưa được đánh giá ở chu kỳ này.
- `decision`: `RECOMMENDED` (khuyến nghị chờ bấm), `TRADED` (đã đặt
  lệnh — chỉ khi không ở chế độ recommend), `HELD` (chờ), `BLOCKED-*`
  (lý do trong `reason`), `ERROR`.
- `pending_order_id`: có khi `decision` = `RECOMMENDED` (id để listener
  đặt lệnh khi Phu bấm nút).

## Nhịp đẩy + giữ file

- Latest: mỗi chu kỳ (1 PUT + 1 GET sha ≈ 2 request / 15 phút).
- Dated + prune: chỉ khi có sự kiện quyết định (prune xóa file dated
  cũ hơn 7 ngày, không bao giờ xóa latest).
- Đẩy lỗi KHÔNG BAO GIỜ làm hỏng live: log cảnh báo
  (`term.live.ta_sync_warn`) + chạy tiếp, thử lại chu kỳ sau. Không có
  token thì chỉ ghi local mirror, không lỗi, không hỏi.
- Local mirror: `decisions/ta-sync/` trên máy Windows (file này KHÔNG
  push lên repo).

## Token GitHub — NHỚ LUÔN trên máy local (DPAPI)

Cơ chế y hệt mật khẩu MT5 (mục 81): hỏi 1 lần → lưu mã hóa DPAPI →
các lần sau dùng lặng, không hỏi lại.

- Thứ tự: biến môi trường `DIAMONDX10_GITHUB_TOKEN` trước, rồi file
  DPAPI `%APPDATA%\DiamondX10Trading\github_token.bin` (file RIÊNG,
  ciphertext — khác file mật khẩu MT5).
- Dùng chung PAT với verdict push nếu Phu đã lưu (cùng token, cùng
  quyền Contents Read+write, chỉ repo DiamondX10Trading); chưa có thì
  tạo PAT thứ hai giống hệt (fine-grained, 1 phút trên GitHub).
- quickstart hỏi 1 lần sau bước Telegram, tự lưu mã hóa (Windows);
  các lần sau dùng lặng. Enter để bỏ qua — live vẫn chạy, chỉ không
  đẩy TA lên GitHub (local mirror vẫn ghi).
- Không bao giờ in token, không ghi vào config/setx/log/repo.
- Xóa token đã lưu: `python -m diamondx10 forget-github-token`
  (chạy trong `D:\DiamondX\DiamondX10Trading`, PowerShell).
- Lưu ý như mật khẩu MT5: DPAPI gắn với TÀI KHOẢN WINDOWS đang chạy
  quickstart — chạy bằng tài khoản khác (vd "Run as administrator")
  thì file đã lưu không đọc được và sẽ hỏi lại. Luôn chạy quickstart
  bằng cùng 1 tài khoản Windows.

## Muse đọc TA từ GitHub (VM)

Helper verdict-push (token trong vault, không cần duyệt):

```bash
~/workspace/custom-connectors/custom.github-verdict-push/bin/github_push.py get ta/xauusd-latest.json
~/workspace/custom-connectors/custom.github-verdict-push/bin/github_push.py list ta/
```

- `ta/xauusd-latest.json` mới nhất = live còn chạy + TA chu kỳ gần nhất.
- `updated_utc` cũ hơn ~30 phút trong phiên = live có thể đã dừng
  (kiểm tra log Windows).
- File dated `ta/xauusd-YYYYMMDD-HHMM.json` = các sự kiện quyết định
  trong ngày (BUY/SELL / RECOMMENDED / BLOCKED).

## Kích hoạt (sau khi pull v45)

```powershell
cd D:\DiamondX\DiamondX10Trading
git pull
.\quickstart.bat
```

quickstart hỏi token GitHub 1 lần (dán token PAT — dùng chung token
verdict push nếu đã có, không thì tạo PAT thứ hai giống hệt) rồi tự
lưu mã hóa; các lần sau không hỏi lại. Không cần chạy thêm gì — live
đẩy TA từ chu kỳ đầu tiên sau đó. Chế độ TEST không sync (khuyến nghị
thử không phải TA thật).
