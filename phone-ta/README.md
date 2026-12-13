# DX10 Phone TA

Nguồn phân tích TA XAUUSD thứ hai của DiamondX10, chạy trên điện
thoại Android (Termux), song song với hệ chính trên máy Windows.
Cùng logic FTMO1 (SMA 10/34, RSI, ADX, ATR, H1, D1 giờ máy chủ
FTMO), dữ liệu Twelve Data XAU/USD miễn phí, chỉ chạy 4 tiếng buổi
sáng phiên Mỹ: **08:00–12:00 giờ New York, thứ 2–thứ 6**
(21:00–01:00 SGT mùa đông, 20:00–00:00 SGT mùa hè; script tự đổi
DST). Máy Windows giữ nguyên vai trò đặt lệnh; điện thoại đối chiếu
tín hiệu với TA của Windows trên GitHub và cảnh báo khi lệch hoặc
khi TA Windows ngừng cập nhật.

## Chạy (3 lệnh)

Cài Termux + Termux:API từ F-Droid, rồi trong Termux:

```bash
pkg install git
git clone https://github.com/diamondx10/DiamondX10Trading
cd DiamondX10Trading
bash run.sh
```

`run.sh` ở thư mục gốc tự làm hết: cài Python, tạo `config.json`
trong `phone-ta/` và mở để điền 3 giá trị (khóa Twelve Data miễn
phí từ twelvedata.com, token bot từ @BotFather, chat ID), kiểm tra
Telegram, rồi chạy vòng lặp có wake-lock và tự khởi động lại. Chạy
lại lần sau chỉ cần `bash run.sh`. Cập nhật bản mới: `git pull` rồi
chạy lại.

## MT5 trên điện thoại

`run.sh` kiểm tra MT5 trước khi chạy TA: MT5 desktop (bản Wine/
Hangover) đã cài mà chưa chạy thì tự bật; đang chạy rồi thì bỏ qua.
Chưa cài thì báo rõ và gợi ý `bash run.sh --install-mt5` (proot
Ubuntu + Hangover ARM64 + MT5, thử nghiệm, cần ~3-4 GB trống và
20-40 phút; xem màn hình qua Termux:X11 hoặc VNC). App MT5 Android
thì script không mở được (Android chặn mở app chéo) — mở bằng tay
khi cần xem chart.

Đã có MT5 desktop thì cài thêm cầu nối để TA đọc nến feed FTMO thật
từ MT5: `bash run.sh --install-bridge` (Python Windows trong Wine
+ gói MetaTrader5 + máy chủ mt5linux cổng 8001; MT5 phải đăng nhập
tài khoản FTMO). `data_source` trong config.json: `auto` (mặc
định: ưu tiên MT5, lỗi thì tự chuyển Twelve Data), `mt5`, hoặc
`twelvedata`. Bài đăng luôn ghi nguồn thật của chu kỳ đó. Kiểm
chứng cầu nối: `python phone_ta.py --test-mt5`.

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

## Giới hạn

- Chỉ phân tích, không đặt lệnh (MT5 Android không có API; lệnh vẫn
  qua Windows). Feed Twelve Data là spot tổng hợp, lệch nhẹ so với
  feed FTMO; bài đăng luôn ghi rõ nguồn điện thoại.
- Chi phí 0: Twelve Data miễn phí 800 lượt gọi/ngày, script dùng
  khoảng 21. Gói miễn phí cấp phép dùng cá nhân.
- `config.json` chứa khóa/token của riêng máy — không bao giờ commit
  lên GitHub (đã có trong .gitignore).

Chi tiết kiến trúc và kiểm chứng: xem SETUP.md.
