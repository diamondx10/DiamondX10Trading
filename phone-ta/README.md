# DX10 Phone TA

Nguồn phân tích TA XAUUSD thứ hai của DiamondX10, chạy trên điện
thoại Android (Termux), song song với hệ chính trên máy Windows.
Cùng logic XA-AW1 (SMA 12/34, RSI, ADX, ATR, H1, D1 giờ máy chủ
FTMO, cổng khung giờ thức 12:15 SGT–12:00 ET cho tín hiệu vào
lệnh), dữ liệu lấy thẳng từ MT5 trên máy, chạy như TA trên
Windows: **cả tuần giao dịch, 3 phiên Á/Âu/Mỹ, thứ 2 06:00 đến
thứ 7 06:00 SGT**, mỗi chu kỳ 15 phút (config `"window":
"us_morning"` thu hẹp lại còn 08:00–12:00 ET thứ 2–thứ 6 nếu
muốn tiết kiệm pin). Máy Windows giữ nguyên vai trò đặt lệnh;
điện thoại đối chiếu tín hiệu với TA của Windows trên GitHub và
cảnh báo khi lệch hoặc khi TA Windows ngừng cập nhật. Khi TA
Windows trên GitHub cũ hơn 25 phút (Windows tắt) và config có
GitHub token, điện thoại **tiếp quản**: đẩy bản ghi TA lên
GitHub (cùng định dạng Windows, ghi rõ nguồn điện thoại) và
đăng TA thô Format B lên kênh Aura; Windows chạy lại thì điện
thoại tự nhường.

## Chạy (3 lệnh)

Cài Termux + Termux:API từ F-Droid, rồi trong Termux:

```bash
pkg install git
git clone https://github.com/diamondx10/DiamondX10Trading
cd DiamondX10Trading
bash run.sh
```

`run.sh` ở thư mục gốc tự làm hết trong một lệnh: kiểm tra MT5
(chưa cài thì cài, chưa bật thì bật), cài và bật cầu nối dữ liệu
MT5, cài Python, hỏi thông tin đăng nhập một lần (Telegram
token/chat ID + MT5 login/password/server) và lưu vào
`config.json` trong `phone-ta/` — lần chạy sau tự dùng lại,
không hỏi nữa — rồi kiểm tra đăng nhập Telegram và MT5, và chạy
vòng lặp có wake-lock và tự khởi động lại. Chạy lại lần sau chỉ
cần `bash run.sh`. Cập nhật bản mới: `git pull` rồi chạy lại.

## MT5 trên điện thoại

Dữ liệu TA lấy thẳng từ MT5 trên máy (feed FTMO thật) qua cầu nối
Dữ liệu TA lấy thẳng từ MT5 trên máy (feed FTMO thật) qua cầu nối
rpyc: Python bản Windows chạy trong cùng môi trường Wine với
MT5, phone_ta.py kết nối vào lấy nến M15/H1. `run.sh` tự cài MT5
(proot Ubuntu + Hangover ARM64, khoảng 20-40 phút lần đầu) và cầu
nối (khoảng 10-20 phút) nếu chưa có, rồi tự bật cả hai. MT5 phải
đăng nhập tài khoản FTMO một lần (mở MT5 qua Termux:X11 hoặc VNC,
đăng nhập bằng tay; MT5 nhớ phiên sau đó) thì mới có nến feed
FTMO. `data_source` trong config.json mặc định `mt5`; khóa Twelve
Data là tùy chọn dự phòng khi MT5 trục trặc. Kiểm chứng cầu nối:
`python phone_ta.py --test-mt5`. App MT5 Android không liên quan:
nó không có API và script không mở được app chéo.

## Ba cài đặt HyperOS (làm một lần)

1. Cài đặt → Ứng dụng → Termux → Pin → **Không hạn chế**
2. Cài đặt → Ứng dụng → Quyền → Tự khởi động → **bật cho Termux**
3. Màn hình đa nhiệm → **khóa (ổ khóa) thẻ Termux**

Cắm sạc trong suốt phiên chạy. Muốn tự chạy khi khởi động máy: cài
Termux:Boot (F-Droid) và đặt `bash ~/DiamondX10Trading/run.sh`
vào `~/.termux/boot/`.

## Chế độ gửi Telegram (trong config.json)

- `alert` (mặc định): chỉ báo khi lệch tín hiệu với Windows (một
  lần khi bắt đầu lệch, một lần khi hết) hoặc TA Windows cũ >30 phút
- `full`: đăng bài TA mỗi chu kỳ M15
- `both`: cả hai

## Backtest XA-AW1 trên Android (không cần máy Windows)

Xác nhận XA-AW1 trên feed FTMO chạy thẳng trên điện thoại:

```bash
cd ~/DiamondX10Trading
git pull
bash run.sh            # một lần: tạo bridge_secret + bật MT5/cầu nối
python3 phone-ta/backfill_ftmo.py
bash phone-ta/backtest-aw1.sh
```

- `backfill_ftmo.py` kéo XAUUSD M15+H1+D1 từ 2024-01-01 đến nay qua
  cầu nối MT5 vào `data/history.db` (cùng schema bản Windows, giờ
  nến đổi từ giờ máy chủ FTMO về UTC). Chạy lại chỉ lấy phần còn
  thiếu (chunk 180 ngày, bỏ qua chunk đã đủ dữ liệu). Cần MT5 đã
  đăng nhập FTMO và cầu nối đang chạy.
- `backtest-aw1.sh` chạy 35 tháng (01/2024–11/2026) bằng
  `config.aw1.yaml`, ghi `backtest-xauusd-aw1-ftmo.log` — gửi file
  log này cho Muse so với mốc Dukascopy (113 lệnh / +66,23R).
- Phụ thuộc: `python-yaml` + `rpyc` phía Termux (`install_bridge.sh`
  cài cả hai; `pkg install python-yaml` nếu thiếu).

## Cầu nối MT5 có khóa (Phase A)

Cầu nối rpyc không còn mở tự do: chỉ 14 hàm MT5 engine dùng (+ 2
hàm phụ TA) được phơi ra, và mọi kết nối phải trình `bridge_secret`
(khóa trong `phone-ta/config.json`, quyền 600, không lên GitHub).
`run.sh` tự tạo khóa lần đầu và đồng bộ sang phía MT5; điện thoại
đã có config cũ chỉ cần chạy lại `bash run.sh` một lần. Engine phía
Termux nối qua adapter `src/diamondx10/data/mt5_bridge_adapter.py`
(biến `DX10_MT5_BRIDGE=1`), cùng giao diện module MetaTrader5 như
bản Windows.

## Android live (Phase B — chế độ OBSERVE)

Định hướng chốt 14/12/2026: Android là máy live duy nhất (ông chủ
không chạy Windows chờ bản Android). Phase A đã xong (adapter MT5
qua cầu nối có khóa + bộ backtest FTMO). **Phase B đã xong:**
launcher live trên Termux chạy toàn bộ engine live như Windows —
cùng chu kỳ M15, cùng cổng XA-AW1, cùng TA sync + Format B — nhưng
ở **chế độ OBSERVE**: mọi đường lệnh bị chặn tại điểm gửi, hành
động "sẽ làm" được ghi log, **không có khuyến nghị Telegram nào
để bấm**. Đặt lệnh thật từ điện thoại chỉ bật ở Phase D sau kiểm
chứng parity + lệnh test-mode.

### Hai chế độ, mỗi chế độ một lệnh

- **TA-only** (phone_ta.py, như trước): `bash run.sh`
- **Full-live OBSERVE** (engine live đầy đủ, không đặt lệnh):
  `bash run-live.sh`

Hai chế độ không bao giờ ghi TA cùng lúc: khi live chạy, nó giữ
khóa chế độ (`decisions/android-node-mode.json`) và `run.sh` tự
đứng chờ; phone_ta đang chạy dở cũng tự nhường quyền ghi TA.
Muốn đổi chế độ: dừng tiến trình đang chạy (Ctrl+C), chạy lệnh
của chế độ kia. **Không chạy đồng thời Windows live và Android
live** — khóa một-máy giữa hai máy là Phase C.

### Lần chạy đầu (OBSERVE)

```bash
cd ~/DiamondX10Trading
git pull
bash run.sh              # một lần: cài/đăng nhập MT5 + cầu nối + khóa
# Ctrl+C để dừng TA-only
bash run-live.sh --check-only   # kiểm tra cầu nối + tài khoản, không chạy live
bash run-live.sh                # chạy live OBSERVE
```

`run-live.sh` tự giữ wake-lock, bật MT5 + cầu nối, dừng
phone_ta, rồi chạy launcher `phone-ta/live_android.py`. Launcher
đọc bí mật từ `phone-ta/config.json` (quyền 600, chỉ trên máy),
sinh `config.yaml` bằng đúng logic quickstart của Windows (mật
khẩu MT5 không nằm trong config.yaml — đi qua biến môi trường,
như DPAPI phía Windows), kiểm tra cầu nối + tài khoản (cổng
FTMO `allow_non_demo` như Windows; sai khóa/sai tài khoản là từ
chối khởi động), rồi giám sát các tiến trình live.

### Watchdog

- Tiến trình live chết → tự khởi động lại, giãn cách tăng dần
  (5s → 15s → 45s → 120s). Trước mỗi lần khởi động lại, launcher
  kiểm tra cầu nối; cầu nối chết thì tự bật lại MT5/cầu nối.
- Khởi động lại ≥3 lần trong 10 phút → gửi cảnh báo Telegram
  riêng cho ông chủ (chỉ cảnh báo vận hành, không có nút bấm).
- Log: `logs/android-live.log` (tự xoay vòng 5MB). Hành động
  would-be của OBSERVE nằm trong `decisions/decisions-log.csv`
  với tiền tố `OBSERVE-`.

### OBSERVE làm gì / không làm gì

Làm đầy đủ: tính tín hiệu XA-AW1 mỗi M15, mọi cổng (FA rule 39,
kill switch, giới hạn quỹ, cổng tài khoản, margin check), tính
lệnh pending "sẽ gửi" (giá/SL/TP/khối lượng), review vị thế mở,
đánh giá rule 104, ghi TA sync + đăng Format B lên Aura như
Windows. Không làm: không `order_send`, không đóng lệnh, không
gửi khuyến nghị [Place order], không tạo pending order, không
chạy listener Telegram (không ai bấm được lệnh từ node chưa
kiểm chứng).

### Dừng / kill switch

- Dừng live: Ctrl+C trong Termux (hoặc đóng phiên). Khóa chế độ
  tự hết hiệu lực sau 3 phút không heartbeat, `run.sh` chạy lại
  bình thường.
- Kill switch khẩn cấp: như Windows — file
  `decisions/kill-switch.json` (bật qua lệnh Telegram chỉ hoạt
  động khi listener chạy ở Phase D; ở OBSERVE sửa file trực tiếp
  nếu cần, engine vẫn tôn trọng).

### Kích hoạt lệnh thật (Phase D — CHƯA dùng)

Mở lệnh thật cần **cả hai** khóa: `android_live.arm_orders: true`
trong config.yaml **và** biến môi trường `DX10_ARM_ORDERS=1`.
Thiếu một trong hai là vẫn OBSERVE (launcher ghi cảnh báo).
Chỉ bật sau khi Phase D đạt: replay parity, `order_check`,
lệnh test-mode 0,01 lot từ điện thoại, tuần shadow, diễn tập
chuyển máy. Phase C (khóa một-máy Windows↔Android + nhận lại vị
thế khi khởi động) phải xong trước Phase D.

Chi tiết runbook: `phone-ta/ANDROID-LIVE.md`.

## Giới hạn

- Chưa đặt lệnh live từ điện thoại (Phase B là OBSERVE; xem mục
  trên). Feed Twelve Data là spot tổng hợp, lệch nhẹ so với feed
  FTMO; bài đăng luôn ghi rõ nguồn điện thoại.
- Chi phí 0: Twelve Data miễn phí 800 lượt gọi/ngày, script dùng
  khoảng 21. Gói miễn phí cấp phép dùng cá nhân.
- `config.json` chứa khóa/token của riêng máy — không bao giờ commit
  lên GitHub (đã có trong .gitignore).

Chi tiết kiến trúc và kiểm chứng: xem SETUP.md.
