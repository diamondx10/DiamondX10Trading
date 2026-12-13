# DX10 Phone TA — nguồn TA thứ hai trên điện thoại Android

Chạy phân tích TA XAUUSD (cùng logic FTMO1 với máy Windows) ngay trên
điện thoại, chỉ trong **4 tiếng buổi sáng phiên Mỹ: 08:00–12:00 giờ
New York (ET), thứ 2–thứ 6** = 21:00–01:00 SGT mùa đông,
20:00–00:00 SGT mùa hè. Script tự neo giờ ET và tự đổi DST.
Máy Windows giữ nguyên vai trò chính (đặt lệnh); điện thoại là nguồn
phân tích thứ hai: đối chiếu tín hiệu, cảnh báo khi lệch với TA
Windows hoặc khi TA Windows ngừng cập nhật.

## Kiến trúc

```
Twelve Data XAU/USD (M15 + H1, miễn phí)
        │  mỗi chu kỳ M15 đóng nến
        ▼
phone_ta.py (Termux, Python thuần, không thư viện ngoài)
  - Chỉ báo giống hệt live: SMA 10/34, RSI, ADX, ATR, H1
  - D1 gộp từ H1 theo biên ngày giờ máy chủ FTMO (EET/EEST) như MT5
  - Tín hiệu FTMO1 + lý do, SL/TP khi có BUY/SELL
  - Đối chiếu với ta/xauusd-latest.json trên GitHub (TA của Windows)
        │
        ▼
Telegram (bot @DiamondX10_bot) → chat riêng của ông chủ
```

## Chi phí: 0 đồng

- Twelve Data gói Basic miễn phí: 800 lượt gọi/ngày, 8/phút.
  Script dùng khoảng 21 lượt/ngày (16 M15 + 4 H1 + 1 D1). Lưu ý:
  gói miễn phí cấp phép dùng cá nhân — hợp lệ cho phân tích cá nhân.
- Termux miễn phí. Không tốn token AI (toán thuần, không LLM).
- Điện thoại cắm sạc trong 4 tiếng chạy.

## Giới hạn phải biết

- **Chỉ phân tích, không đặt lệnh.** MT5 trên Android không có API
  cho Python; đường lệnh vẫn là Windows + ông chủ bấm [Place order].
- **Feed khác FTMO.** Twelve Data là giá spot tổng hợp, nến lệch nhẹ
  so với feed FTMO trên Windows. Tín hiệu sát ngưỡng có thể khác
  nhau — đó là lý do có cảnh báo lệch, và bài đăng luôn ghi rõ
  "feed điện thoại".
- HyperOS giết app nền rất mạnh. Đã có lớp phòng thủ (mục 4) nhưng
  không bảo đảm 100%; tin nhắn "bắt đầu phiên" mỗi 08:00 ET là
  cách biết điện thoại còn sống.

## Cài đặt (clone từ GitHub)

### 1. Lấy khóa Twelve Data (miễn phí, ~2 phút)
Đăng ký tại twelvedata.com → Dashboard → API key. Không cần thẻ.

### 2. Clone và chạy run.sh
- Cài **Termux và Termux:API từ F-Droid** (bản Play Store đã cũ).
- Trong Termux:
  ```
  pkg install git
  git clone https://github.com/diamondx10/DiamondX10Trading
  cd DiamondX10Trading
  bash run.sh
  ```
  `run.sh` ở thư mục gốc tự làm hết: cài Python + Termux:API + nano,
  tạo `config.json` trong `phone-ta/` và mở sẵn để điền, kiểm tra
  Telegram, rồi chạy vòng lặp có wake-lock và tự khởi động lại.
  Chạy lại lần sau chỉ cần `bash run.sh`. Cập nhật bản mới:
  `git pull` rồi chạy lại.

### 3. Điền config.json (run.sh mở sẵn)
- `twelvedata_api_key`: khóa ở bước 1.
- `telegram_bot_token`: @BotFather → /mybots → API Token.
  **Chỉ nhập vào file trên điện thoại, không gửi qua chat.**
- `telegram_chat_id`: ID chat riêng của ông chủ với bot.
- `mode`: `alert` (chỉ báo khi lệch tín hiệu / TA Windows cũ, mỗi
  đợt lệch báo một lần khi bắt đầu và một lần khi hết), `full`
  (đăng mọi chu kỳ), hoặc `both`.

### 4. Chống HyperOS giết Termux (làm một lần)
1. Cài đặt → Ứng dụng → Termux → Pin → **Không hạn chế**.
2. Cài đặt → Ứng dụng → Quyền → Tự khởi động → **bật cho Termux**.
3. Màn hình đa nhiệm → **khóa (ổ khóa) thẻ Termux**.
4. (Tùy chọn, cần máy tính một lần) tắt Phantom Process Killer:
   `adb shell settings put global settings_enable_monitor_phantom_procs false`

### 5. Chạy
`bash run.sh` là đủ. Script tự chờ tới 08:00 ET, gửi tin "bắt
đầu phiên", chạy mỗi chu kỳ M15 tới 12:00 ET rồi ngủ tới phiên sau.
Cắm sạc suốt phiên. Log ghi ở `phone_ta.log` (tự xoay vòng, tối đa
~3MB). Muốn tự chạy khi khởi động máy: cài Termux:Boot (F-Droid),
đặt `bash ~/DiamondX10Trading/run.sh` vào
`~/.termux/boot/`.

## MT5 trên điện thoại (tùy chọn)

`run.sh` kiểm tra MT5 ở bước 0: MT5 desktop (Wine/Hangover) đã cài
mà chưa chạy thì tự bật; đang chạy thì bỏ qua. Chưa cài thì báo rõ
và gợi ý `bash run.sh --install-mt5`.

Cài MT5 desktop lên Android/ARM: MT5 là chương trình Windows x86-64;
trên điện thoại ARM nó chạy qua Hangover (Wine ARM64, giả lập FEX)
trong proot Ubuntu. Đường chính thức của MetaQuotes cho Linux
(mt5linux.sh + WineHQ) chỉ dành cho máy tính Linux x86-64, không
chạy trên Termux. `bash run.sh --install-mt5` đi đường Hangover:
proot Ubuntu, Hangover 11.4 ARM64, `mt5setup.exe /auto`, màn hình
ảo :55 xem qua Termux:X11 hoặc VNC. Cần ~3-4 GB trống, cắm sạc,
20-40 phút; đây là đường thử nghiệm, chưa kiểm chứng trên máy của
ông chủ. Cài xong, bật MT5 bằng `bash ~/mt5.sh` (run.sh cũng tự
bật). Đăng nhập FTMO trong MT5 là bước tay.

Đọc nến từ MT5 (feed FTMO thật): `bash run.sh --install-bridge`
cài Python Windows 3.11.9 trong cùng Wine prefix, gói MetaTrader5
+ máy chủ mt5linux 0.1.9 (cổng 8001), và client mt5linux phía
Termux. phone_ta.py kết nối cầu nối, lấy M15/H1 bằng
copy_rates_from_pos, đổi giờ máy chủ FTMO (EET/EEST) về UTC rồi
tính như cũ; D1 vẫn gộp từ H1 theo biên ngày giờ máy chủ.
`data_source` trong config.json: `auto` (MT5 trước, lỗi tự chuyển
Twelve Data), `mt5` (chỉ MT5; vẫn dự phòng Twelve Data nếu có
khóa), `twelvedata`. Mỗi chu kỳ ghi rõ nguồn vào bài đăng; cầu nối
chết không làm chết TA. Kiểm chứng: `python phone_ta.py
--test-mt5`. run.sh tự bật cầu nối khi thấy MT5 đã cài.

App MT5 Android: script không mở được từ Termux (Android chặn mở
app chéo), và app không có API cho app khác đọc dữ liệu. Mở bằng
tay khi cần xem chart.

## Kiểm chứng đã làm (v2)

- Chỉ báo khớp tuyệt đối với `quant.py` của live trên cùng dữ liệu
  Dukascopy (SMA/RSI/ATR/ADX bằng nhau tới chữ số cuối).
- D1 gộp từ H1 theo biên ngày giờ máy chủ FTMO (EET/EEST): kiểm tra
  ranh giới ngày đông/hè và loại ngày đang hình thành đều đúng.
- Chu kỳ giả lập đầu-cuối với dữ liệu Twelve Data mẫu: đúng stamp
  chu kỳ, đúng persist D1, cảnh báo lệch/cũ hoạt động theo đợt.
- Chạy offline bằng CSV Dukascopy cho ra đúng bài đăng và cảnh báo
  TA Windows cũ.
