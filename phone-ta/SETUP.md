# DX10 Phone TA — nguồn TA thứ hai trên điện thoại Android

Chạy phân tích TA XAUUSD (cùng logic XA-AW1 với máy Windows) ngay trên
điện thoại, như TA trên Windows: **cả tuần giao dịch, 3 phiên
Á/Âu/Mỹ, thứ 2 06:00 đến thứ 7 06:00 SGT**, mỗi chu kỳ 15 phút.
Config `"window": "us_morning"` thu hẹp lại còn 08:00–12:00 giờ
New York (ET) thứ 2–thứ 6 nếu muốn tiết kiệm pin.
Máy Windows giữ nguyên vai trò chính (đặt lệnh); điện thoại là nguồn
phân tích thứ hai: đối chiếu tín hiệu, cảnh báo khi lệch với TA
Windows hoặc khi TA Windows ngừng cập nhật.

## Kiến trúc

```
Twelve Data XAU/USD (M15 + H1, miễn phí)
        │  mỗi chu kỳ M15 đóng nến
        ▼
phone_ta.py (Termux, Python thuần, không thư viện ngoài)
  - Chỉ báo giống hệt live: SMA 12/34, RSI, ADX, ATR, H1
  - D1 gộp từ H1 theo biên ngày giờ máy chủ FTMO (EET/EEST) như MT5
  - Tín hiệu XA-AW1 + lý do (ngoài khung giờ thức 12:15 SGT–12:00 ET
    thì HOLD), SL/TP khi có BUY/SELL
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

- **Chưa đặt lệnh live từ điện thoại.** App MT5 Android
  không có API; đường lệnh của chương trình parity đi qua MT5
  desktop trong Wine + cầu nối rpyc có khóa (adapter đã xong và có
  test hợp đồng, gồm cả `order_send`). Launcher OBSERVE (Phase
  B) và khóa một-máy + nhận vị thế + chống trùng lệnh (Phase
  C) đã xong; lệnh thật chỉ bật sau Phase D (kiểm chứng
  parity + lệnh test-mode + tuần shadow). Hiện điện thoại
  phân tích TA, chạy backtest xác nhận XA-AW1 trên feed FTMO
  và chạy engine live ở chế độ OBSERVE.
- **Feed khác FTMO.** Twelve Data là giá spot tổng hợp, nến lệch nhẹ
  so với feed FTMO trên Windows. Tín hiệu sát ngưỡng có thể khác
  nhau — đó là lý do có cảnh báo lệch, và bài đăng luôn ghi rõ
  "feed điện thoại".
- HyperOS giết app nền rất mạnh. Đã có lớp phòng thủ (mục 4) nhưng
  không bảo đảm 100%; tin nhắn "bắt đầu chạy" mỗi đầu tuần giao
  dịch (thứ 2 06:00 SGT) là cách biết điện thoại còn sống.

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
  `run.sh` ở thư mục gốc tự làm hết: kiểm tra MT5 (chưa cài thì
cài, chưa bật thì bật), cài và bật cầu nối dữ liệu MT5, cài Python
+ Termux:API + nano, tạo `config.json` trong `phone-ta/` và mở
sẵn để điền 2 giá trị Telegram, kiểm tra Telegram, rồi chạy vòng
lặp có wake-lock và tự khởi động lại. Chạy lại lần sau chỉ cần
`bash run.sh`. Cập nhật bản mới: `git pull` rồi chạy lại.

### 3. Đăng nhập lần đầu (run.sh hỏi và lưu vào config.json)
Lần đầu chạy, run.sh hỏi lần lượt và lưu vào `config.json` (quyền
600, chỉ trên điện thoại, không lên GitHub); những lần sau tự dùng
lại, không hỏi nữa:
- Telegram bot token (@BotFather → /mybots → API Token) và chat ID.
  **Chỉ nhập trên điện thoại, không gửi qua chat.**
- MT5 login (số tài khoản FTMO), password (gõ ẩn), server
  (mặc định FTMO-Server). Script tự đăng nhập MT5 mỗi lần chạy;
  mật khẩu nằm trong config.json trên điện thoại — ai cầm được
  điện thoại đã mở khóa đều đọc được, ông chủ cân nhắc khóa máy.
- Twelve Data key: tùy chọn, dự phòng khi MT5 trục trặc.
- GitHub token: tùy chọn nhưng cần để điện thoại **tiếp quản TA**
  khi Windows tắt (đẩy `ta/xauusd-latest.json` lên GitHub + đăng
  TA thô Format B lên kênh Aura thay Windows). Tạo token: GitHub →
  Settings → Developer settings → Fine-grained tokens → Generate
  new token; Repository access = Only select repositories →
  DiamondX10Trading; Permissions → Contents = Read and write; hạn
  90 ngày. Dán token vào câu hỏi của run.sh (chỉ trên điện thoại).
  Cách tiếp quản: TA Windows trên GitHub cũ hơn 25 phút (hoặc bản
  ghi hiện tại là của điện thoại) thì điện thoại ghi; Windows chạy
  lại và ghi bản mới thì điện thoại tự nhường ngay chu kỳ sau.
  Bản ghi của điện thoại ghi rõ `"source": "phone"`, không có lệnh
  (decision HELD) — đặt lệnh vẫn là việc của máy Windows.
- `data_source`: mặc định `mt5`; `auto` = MT5 trước, lỗi thì
  Twelve Data; `twelvedata` = chỉ Twelve Data.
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
`bash run.sh` là đủ. Script chạy như TA trên Windows: cả tuần giao
dịch (thứ 2 06:00 đến thứ 7 06:00 SGT), mỗi chu kỳ M15, cuối tuần
tự ngủ. Cắm sạc khi chạy. Log ghi ở `phone_ta.log` (tự xoay vòng, tối đa
~3MB). Muốn tự chạy khi khởi động máy: cài Termux:Boot (F-Droid),
đặt `bash ~/DiamondX10Trading/run.sh` vào
`~/.termux/boot/`.

## MT5 trên điện thoại — nguồn dữ liệu chính

Dữ liệu TA lấy từ MT5 trên máy (feed FTMO thật). `run.sh` tự lo
toàn bộ: MT5 chưa cài thì cài (proot Ubuntu + Hangover ARM64,
20-40 phút lần đầu), cầu nối chưa cài thì cài (10-20 phút), chưa
bật thì bật cả hai và chờ cổng cầu nối lên.

Cài MT5 desktop lên Android/ARM: MT5 là chương trình Windows x86-64;
trên điện thoại ARM nó chạy qua Hangover (Wine ARM64, giả lập FEX)
trong proot Ubuntu. Đường chính thức của MetaQuotes cho Linux
(mt5linux.sh + WineHQ) chỉ dành cho máy tính Linux x86-64, không
chạy trên Termux. `run.sh` đi đường Hangover: proot Ubuntu,
Hangover 11.4 ARM64, `mt5setup.exe /auto`, màn hình ảo :55 xem
qua Termux:X11 hoặc VNC. Cần ~3-4 GB trống, cắm sạc; đây là đường
thử nghiệm, chưa kiểm chứng trên máy của ông chủ. Cài xong, bật
MT5 bằng `bash ~/mt5.sh` (run.sh cũng tự bật). Đăng nhập FTMO
trong MT5 là bước tay một lần (MT5 nhớ phiên sau đó).

Đọc nến từ MT5 (feed FTMO thật): run.sh tự cài cầu nối — Python
Windows 3.11.9 trong cùng Wine prefix, gói MetaTrader5 + rpyc
(cổng 18812), và rpyc phía Termux.
phone_ta.py kết nối cầu nối, lấy M15/H1 bằng copy_rates_from_pos,
đổi giờ máy chủ FTMO (EET/EEST) về UTC rồi tính như cũ; D1 vẫn
gộp từ H1 theo biên ngày giờ máy chủ. `data_source` trong
config.json mặc định `mt5` (khóa Twelve Data tùy chọn, chỉ dùng
dự phòng khi MT5 trục trặc; `auto` = MT5 trước rồi dự phòng;
`twelvedata` = chỉ Twelve Data). Mỗi chu kỳ ghi rõ nguồn vào bài
đăng; cầu nối chết không làm chết TA — chu kỳ sau tự thử lại.
Kiểm chứng: `python phone_ta.py --test-mt5`.

App MT5 Android: script không mở được từ Termux (Android chặn mở
app chéo), và app không có API cho app khác đọc dữ liệu. Mở bằng
tay khi cần xem chart.

### Cầu nối có khóa (bridge_secret, Phase A)

Từ Phase A, cầu nối rpyc chỉ phơi 14 hàm MT5 engine dùng (+ 2 hàm
phụ TA) và bắt buộc xác thực bằng khóa dùng chung `bridge_secret`
trong `config.json` (quyền 600, không commit). `run.sh` tự tạo
khóa nếu config chưa có và ghi bản sao `bridge_secret.txt` vào
Wine prefix cạnh `bridge_server.py`; `install_bridge.sh` cũng
đồng bộ khóa khi cài lại cầu nối. Điện thoại đã chạy bản cũ: chỉ
cần `git pull` + `bash run.sh` một lần — khóa được tạo và đồng bộ
tự động, cầu nối tự khởi động lại ở vòng lặp kế. Cầu nối từ chối
khởi động nếu không tìm thấy khóa (không bao giờ chạy mở). Muốn
đổi khóa: sửa `bridge_secret` trong config.json rồi chạy lại
`bash run.sh` (khóa mới đồng bộ sang phía MT5; cầu nối đang chạy
phải khởi động lại mới nhận khóa mới — tắt/mở lại MT5 bằng
`bash ~/mt5bridge.sh` sau khi dừng tiến trình cầu nối cũ, hoặc
khởi động lại điện thoại).

## Backtest xác nhận XA-AW1 trên Android

Ông chủ không chạy Windows; xác nhận XA-AW1 trên feed FTMO chạy
trên điện thoại:

```bash
cd ~/DiamondX10Trading
git pull
bash run.sh                         # một lần: khóa + MT5 + cầu nối
python3 phone-ta/backfill_ftmo.py   # kéo nến FTMO vào data/history.db
bash phone-ta/backtest-aw1.sh       # 35 tháng -> backtest-xauusd-aw1-ftmo.log
```

- `backfill_ftmo.py`: XAUUSD M15+H1+D1 từ 2024-01-01 đến nay qua
  cầu nối, chunk 180 ngày, giờ máy chủ FTMO (EET/EEST) đổi về UTC
  trước khi ghi (kho lịch sử lưu epoch UTC). Chạy lại an toàn:
  chunk đã đủ dữ liệu bị bỏ qua, ghi đè theo khóa chính nên không
  nhân đôi nến. Tùy chọn: `--from YYYY-MM-DD`, `--to`, `--db`,
  `--timeframes M15,H1,D1`. Không trộn `history.db` tạo trên
  Windows (bản Windows lưu giờ máy chủ thô) với bản Android.
- `backtest-aw1.sh`: bản Android của `backtest-xauusd-aw1-ftmo.bat`
  — cùng guard, cùng tiêu đề log (dòng nguồn ghi cầu nối điện
  thoại), 35 vòng tháng `python -m diamondx10 backtest --desk
  xauusd --source history --config config.aw1.yaml`. Gửi
  `backtest-xauusd-aw1-ftmo.log` cho Muse so với mốc Dukascopy
  113 lệnh / +66,23R.
- Phụ thuộc Termux: Python + `python-yaml` + `rpyc`
  (`pkg install python-yaml`; rpyc do `install_bridge.sh` cài).
  Engine backtest chỉ cần thư viện chuẩn + PyYAML.

## Chương trình Android live đầy đủ — trạng thái

Chốt 14/12/2026: Android là máy live duy nhất; Windows và Android
chạy giống nhau, ông chủ bật một trong hai, Android cũng vào lệnh
được. **Phase A đã xong:** adapter MT5 qua cầu nối
(`src/diamondx10/data/mt5_bridge_adapter.py`, bật bằng
`DX10_MT5_BRIDGE=1`), cầu nối whitelist có khóa, bộ backtest FTMO
trên Android, test hợp đồng/parity/backfill/kit. **Phase B đã
xong:** launcher live Termux (`bash run-live.sh`, kiểm tra bằng
`bash run-live.sh --check-only`) chạy engine đầy đủ ở chế độ
OBSERVE — tính tín hiệu, review, rule 104 và ghi log "would-be"
nhưng không gửi lệnh thật, không gửi khuyến nghị bấm được; arm
lệnh thật cần hai khóa (config + biến môi trường) và chỉ bật ở
Phase D. **Phase C đã xong:** khóa một-máy Windows↔Android
bằng heartbeat GitHub `ta/node-heartbeat.json` (node không
active bị từ chối listener/lệnh/TA/rule 104; dừng sạch ghi
marker `released`; kill switch lan truyền qua heartbeat;
force cần hai khóa + cảnh báo Telegram), nhận lại vị thế khi
trở thành active (vị thế DX10 vào sổ với tuổi thật, vị thế lạ
watch-only, neo guard + baseline lỗ ngày từ deals), chống đặt
lệnh trùng 20 phút, pending mang node_id (máy kia không thực
thi được), listener xử lý Telegram 409. Runbook Android live +
quy trình chuyển máy: `phone-ta/ANDROID-LIVE.md`. **Phase D
phía VM đã xong:** replay parity native↔cầu nối↔backtest đạt,
quy ước giờ UTC thống nhất (rule 109), hợp đồng thực thi qua
cầu nối (order_check/retcode/partial-fill) + test-mode 0,01
lot đầu-cuối trên cầu nối giả, shadow report
(`phone-ta/shadow_report.py`). Còn lại phía thiết bị theo
`phone-ta/PHASE-D-DEVICE.md`: backfill + backtest FTMO đối
chiếu, tuần shadow, lệnh test-mode 0,01 lot từ điện thoại,
diễn tập chuyển máy (tùy chọn khi Windows tắt). Lệnh live từ
điện thoại chỉ bật khi checklist thiết bị đạt và arm đủ hai
khóa.

## Kiểm chứng đã làm (v2)

- Chỉ báo khớp tuyệt đối với `quant.py` của live trên cùng dữ liệu
  Dukascopy (SMA/RSI/ATR/ADX bằng nhau tới chữ số cuối).
- D1 gộp từ H1 theo biên ngày giờ máy chủ FTMO (EET/EEST): kiểm tra
  ranh giới ngày đông/hè và loại ngày đang hình thành đều đúng.
- Chu kỳ giả lập đầu-cuối với dữ liệu Twelve Data mẫu: đúng stamp
  chu kỳ, đúng persist D1, cảnh báo lệch/cũ hoạt động theo đợt.
- Chạy offline bằng CSV Dukascopy cho ra đúng bài đăng và cảnh báo
  TA Windows cũ.
