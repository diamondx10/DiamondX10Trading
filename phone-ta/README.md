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

## Giới hạn

- Chỉ phân tích, không đặt lệnh (MT5 Android không có API; lệnh vẫn
  qua Windows). Feed Twelve Data là spot tổng hợp, lệch nhẹ so với
  feed FTMO; bài đăng luôn ghi rõ nguồn điện thoại.
- Chi phí 0: Twelve Data miễn phí 800 lượt gọi/ngày, script dùng
  khoảng 21. Gói miễn phí cấp phép dùng cá nhân.
- `config.json` chứa khóa/token của riêng máy — không bao giờ commit
  lên GitHub (đã có trong .gitignore).

Chi tiết kiến trúc và kiểm chứng: xem SETUP.md.
