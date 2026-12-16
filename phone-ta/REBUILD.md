# Dựng lại nút giao dịch Android DX10 từ máy trắng

Mục đích: sau khi điện thoại bị xóa sạch (mở khóa bootloader, đổi máy, hỏng máy), chạy lại toàn bộ quy trình bằng một lệnh và kiểm chứng từng giai đoạn. Toàn bộ mã nằm trên GitHub; thứ duy nhất không nằm trên GitHub là `phone-ta/config.json` (bí mật) — sao lưu riêng, chép lại bằng tay.

## Điểm bắt đầu

1. Cài Termux và Termux:API từ F-Droid. Mở Termux, cấp quyền lưu trữ nếu được hỏi.
2. Sao chép kho mã:

```
pkg install -y git
```

```
git clone https://github.com/diamondx10/DiamondX10Trading.git ~/DiamondX10Trading
```

3. Chép `config.json` từ bản sao lưu vào `~/DiamondX10Trading/phone-ta/config.json`.
4. Chạy bootstrap:

```
cd ~/DiamondX10Trading && bash phone-ta/bootstrap.sh
```

## Các giai đoạn bootstrap tự làm

- Giai đoạn 0: gói Termux nền (git, python, xdotool, termux-api...).
- Giai đoạn 1: proot Ubuntu, Hangover 11.4, shim execmod, MT5 desktop (`install_mt5.sh`). Shim bắt buộc: Android chặn execmod khiến Wine chết nếu thiếu.
- Giai đoạn 2: Python Windows trong Wine, MetaTrader5 5.0.5735, rpyc, bridge cổng 18812 (`install_bridge.sh`). Gói MetaTrader5 phải ghim dưới numpy 2.
- Giai đoạn 3: biên dịch EA DX10Exec (`ea_compile.sh`), gắn EA bằng GUI (`ea_attach_gui.sh`), bật AutoTrading (`autotrading_on.sh`).
- Giai đoạn 4: cấu hình, agent_loop nhận task từ GitHub mỗi 5 phút.
- Giai đoạn 5: kiểm chứng (`verify_stack.sh`) rồi arm engine.

## Bước tay duy nhất

Đăng nhập MT5 vào FTMO-Server trong giao diện MT5 (xem qua VNC hoặc Termux:X11). Nếu danh sách máy chủ không có FTMO, dùng trình Open an Account để đăng ký máy chủ trước — đây là nguyên nhân gốc của vòng lặp đăng nhập thất bại ngày 2026-12-15.

## Bài học đã trả giá (đừng học lại)

- API giao dịch Python của MT5 hỏng trên ngăn xếp FEX/WowBox64 (lỗi -2 mọi lệnh order_check/order_send). EA DX10Exec là đường lệnh duy nhất; bridge tự chuyển sang EA.
- Gắn EA bằng file .chr hoặc StartUp /config không nạp được EA. Chỉ GUI: mở cây Navigator (13,401), chuột phải DX10Exec (86,473), Attach to Chart (155,487), OK (917,648), màn hình 1600x900.
- Journal ghi "loaded successfully" khi hộp thoại còn mở; EA chỉ chạy sau OK. Kiểm chứng bằng dx10_alive.txt tươi dưới 30 giây.
- Sau mỗi lần khởi động lại terminal, EA thường cần gắn lại bằng GUI; cây Navigator thu gọn sau khởi động lại nên phải mở cây trước.
- Biên dịch EA: exe gọi bằng đường Unix, nguồn tại C:\DX10Exec.mq5, /compile và /log dạng Windows; dừng bridge trước khi biên dịch.
- wineserver theo phiên proot: dừng bridge trước khi mở wine client mới. IPC Python MT5 từ phiên lạ cần initialize kèm đường dẫn terminal64.exe.
- MT5 config ini mã UTF-16LE. Log MT5 cũng UTF-16LE.
- Giữ điện thoại cắm sạc: Android giết phiên Termux khi rút sạc. Với root, ngưỡng sạc 85% giữ máy cắm thường trực mà không chai pin.
- Engine khởi động trực tiếp bằng python3 -u phone-ta/live_android.py; không dùng run-live.sh (từng chết lặng không rõ nguyên nhân).
- EA cần JSON có khoảng trắng sau dấu hai chấm được chấp nhận (đã sửa v175/v176); parser cũ im lặng bỏ mọi lệnh.

## Kiểm chứng hoàn tất

Bootstrap in BOOTSTRAP OK khi: bridge mở cổng, diag cho tài khoản FTMO và giá thật, EA order_check retcode 0, heartbeat EA tươi, engine và listener sống, TA tổng hợp lên Aura. Kiểm chứng cuối cùng của toàn hệ thống vẫn là lệnh thăm dò đầu tiên đặt và đóng qua nút bấm Telegram của ông chủ.
