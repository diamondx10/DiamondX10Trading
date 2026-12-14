# Phase D — checklist trên điện thoại (sau khi MT5 cài xong)

Phase D phía VM đã xong: replay parity native↔bridge↔backtest
đã được chứng minh bằng test, hợp đồng thực thi qua cầu nối đã
kiểm, shadow report đã có. Phần còn lại **chỉ làm được trên
điện thoại của ông chủ** (MT5 thật + tài khoản FTMO thật).
Checklist này đi theo thứ tự; bước có dấu **⏸ CHỜ DUYỆT** nghĩa
là: dừng, gửi output cho DiamondX10 xem, chỉ đi tiếp khi được
xác nhận. Không bước nào trong checklist này tự arm lệnh thật
ngoài bước 8, và bước 8 chỉ làm khi mọi tiêu chí ở bước 7 đạt.

Điều kiện bắt đầu: MT5 đã cài trên điện thoại (Wine prefix có
sẵn), `phone-ta/config.json` đã có login MT5 + Telegram +
GitHub token, điện thoại cắm sạc, Termux wake-lock bật.

---

## Bước 0 — Kéo code mới nhất

```bash
cd ~/DiamondX10Trading
git pull
```

Kỳ vọng: pull sạch, không xung đột. Nếu báo lỗi file local bị
sửa (`config.yaml`, `phone-ta/config.json` là file local không
push — git không được đụng), gửi nguyên văn lỗi.

## Bước 1 — Cầu nối MT5 lên

```bash
bash run.sh
```

Kỳ vọng trong log:

- `MT5 bridge OK` (hoặc dòng tương đương báo cầu nối khỏe),
  không còn `Connection refused`.
- TA cycle đầu tiên chạy bằng nguồn MT5 (không phải Twelve
  Data fallback).
- GitHub TA record mới xuất hiện (stamp mới, source phone hoặc
  android-live tùy chế độ).

**⏸ CHỜ DUYỆT:** gửi 30 dòng log cuối của `run.sh`. Nếu vẫn
`Connection refused` hoặc MT5 chưa cài xong (lỗi container
ubuntu đã tồn tại), dừng tại đây — xử lý cài MT5 trước, không
đi tiếp.

## Bước 2 — Backfill dữ liệu FTMO + backtest XA-AW1

```bash
python3 phone-ta/backfill_ftmo.py
bash phone-ta/backtest-aw1.sh
```

Kỳ vọng:

- Backfill in tổng số bar M15/H1/D1 (35 tháng, mỗi khung hàng
  chục nghìn bar) và dòng `XONG`.
- Backtest tạo file `backtest-xauusd-aw1-ftmo.log` ở thư mục
  gốc repo.

**⏸ CHỜ DUYỆT:** gửi file `backtest-xauusd-aw1-ftmo.log`.
DiamondX10 đối chiếu với mốc Dukascopy (113 lệnh / +66,23R,
lưu ý quy ước H1-đã-đóng của Phase D có thể làm lệch nhẹ —
báo cáo Phase D nêu rõ) rồi mới xác nhận đi tiếp. Nếu backtest
báo 0 lệnh hoặc lỗi thiếu bar, gửi log nguyên văn.

## Bước 3 — Kiểm tra live (không chạy thật)

```bash
bash run-live.sh --check-only
```

Kỳ vọng:

- Banner `OBSERVE MODE: order paths GATED OFF` (chưa arm —
  đúng).
- Dòng `check-only: config + health OK. Not starting ...`.
- Không có `account gate refused`, không có
  `bridge authentication failed`.
- Node guard: node claim được active (Windows đang tắt theo
  quyết định của ông chủ nên không có heartbeat lạ còn tươi).

**⏸ CHỜ DUYỆT:** gửi toàn bộ output `--check-only`.

## Bước 4 — Bắt đầu tuần shadow (observe)

```bash
bash run-live.sh
```

Để chạy liên tục trong giờ giao dịch. Mỗi ngày (hoặc khi được
nhắc), gửi:

1. Output shadow report:

   ```bash
   python3 phone-ta/shadow_report.py --from <ngày bắt đầu> --to <ngày mai> --out shadow-report.md
   ```

   rồi gửi file `shadow-report.md`.
2. Nếu shadow report báo divergence vs Aura hoặc guard event
   lạ: kèm `decisions/decisions-log.csv` (phần ngày tương ứng)
   và `logs/android-live.log` (phần đuôi).

Tiêu chí tuần shadow sạch:

- TA record đều mỗi 15 phút trong giờ thị trường (gap > 30
  phút chỉ ở cuối tuần/ngày lễ).
- Would-be recommendation chỉ xuất hiện trong khung giờ thức
  (12:15 SGT–12:00 ET), không có would-be nào ngoài khung.
- Không có `BROKER-CLOSE-FAILED`, không có guard event bất
  thường, cầu nối không restart lặp lại.
- Divergence vs Aura = 0 (nếu đã cấp file Aura posts).

**⏸ CHỜ DUYỆT:** shadow report cuối tuần được duyệt sạch mới
sang bước 5. Tối thiểu 5 ngày giao dịch shadow.

## Bước 5 — Lệnh test-mode 0,01 lot (rule 76)

Chỉ làm khi bước 4 được duyệt. Lệnh test dùng volume cố định
0,01 lot, SL/TP theo ATR như lệnh thường; rủi ro tối đa theo
tiền lệ đã duyệt khoảng **~36 USD** (SL 3×ATR trên 0,01 lot
vàng). Đây là lệnh thật đầu tiên trên tài khoản — làm trong
khung giờ thức, khi ông chủ đang xem điện thoại.

Trình tự:

1. Arm tạm cho test-mode theo đúng bước 8 (hai khóa) — chỉ
   trong buổi test, disarm ngay sau khi xong (bước 9).
2. Khởi động live kèm cờ test-mode (gửi đúng 1 khuyến nghị
   test 0,01 lot lúc khởi động, pending `test: true`):

   ```bash
   DX10_ARM_ORDERS=1 DIAMONDX10_TEST_MODE=1 bash run-live.sh
   ```

   Telegram riêng nhận nút [Place order]/[Ignore] cho lệnh
   test.
3. Bấm **Place order**. Kỳ vọng: listener re-validate (kill
   switch, tài khoản, margin, độ lệch giá ≤ 1%) rồi đặt lệnh;
   MT5 hiện vị thế 0,01 lot có SL/TP gắn kèm.
4. Chụp/gửi: dòng `ORDER-PLACED-VIA-TELEGRAM` trong
   decisions log + vị thế trên MT5 (ticket, giá vào, SL, TP).
5. Đóng vị thế test: chờ khuyến nghị đóng sớm (review) hoặc
   đóng tay trên MT5 nếu review chưa kích hoạt sau 2 chu kỳ —
   ghi rõ cách đóng. Kỳ vọng: vị thế biến mất khỏi MT5,
   decisions log có dòng CLOSE khớp ticket.
6. Disarm ngay (bước 9) và xác nhận banner OBSERVE trở lại.

Tiêu chí hủy buổi test (abort) — dừng ngay, disarm, gửi log:

- Lệnh đặt ra volume khác 0,01 lot, hoặc thiếu SL/TP trên MT5.
- Giá khớp lệch > 1% so với giá khuyến nghị mà listener vẫn
  đặt (revalidation hỏng).
- Vị thế không đóng được bằng đường đóng sớm sau 2 lần thử.
- Bất kỳ cảnh báo nào từ FTMO/MT5 về tài khoản.
- Lỗ của lệnh test vượt 36 USD (SL không hoạt động như kỳ
  vọng).

**⏸ CHỜ DUYỆT:** gửi log + ảnh vị thế trước/sau. DiamondX10
đối chiếu ticket/SL/TP/P&L với decisions log rồi mới xác nhận
bước 5 đạt.

## Bước 6 — Diễn tập chuyển máy (tùy chọn, làm sau)

Windows đang tắt theo quyết định của ông chủ nên bước này
**không bắt buộc** cho lần arm đầu tiên. Khi nào Windows chạy
lại, diễn tập: Android active có vị thế mở → dừng Android sạch
(marker `released`) → Windows claim + adoption nhận vị thế
(ticket khớp, tuổi vị thế đúng) → dừng Windows → Android claim
lại + adoption. Mỗi lần chuyển, kiểm tra: chỉ một máy active,
vị thế không trùng, decisions log có `ADOPT-POSITION`.

**⏸ CHỜ DUYỆT:** gửi log hai phía sau diễn tập.

## Bước 7 — Tiêu chí arm (tất cả phải đạt)

- [ ] Bước 1–3 đạt (cầu nối khỏe, check-only sạch).
- [ ] Backtest FTMO (bước 2) đã được đối chiếu và xác nhận.
- [ ] ≥ 5 ngày giao dịch shadow sạch (bước 4), shadow report
      cuối được duyệt.
- [ ] Lệnh test-mode 0,01 lot (bước 5) đặt + đóng thành công,
      SL/TP khớp, không abort.
- [ ] Kill switch tắt, tài khoản đúng FTMO $10k Challenge,
      số dư khớp kỳ vọng (chưa có lệnh thật nào ngoài lệnh
      test đã đóng).
- [ ] Điện thoại: cắm sạc liên tục, wake-lock bật, nhiệt độ
      pin ổn định < 45°C trong tuần shadow.
- [ ] Windows vẫn tắt (hoặc diễn tập bước 6 đã đạt nếu
      Windows chạy lại).

## Bước 8 — Arm lệnh thật (hai khóa)

Chỉ khi bước 7 đạt toàn bộ và ông chủ chốt arm:

1. Trong `config.yaml` trên điện thoại, đặt:

   ```yaml
   android_live:
     arm_orders: true
   ```

2. Chạy live với biến môi trường khóa thứ hai:

   ```bash
   DX10_ARM_ORDERS=1 bash run-live.sh
   ```

Kỳ vọng: banner `ARMED MODE: ... real order paths ENABLED`,
listener Telegram khởi động cùng live. Từ đây khuyến nghị
lệnh thật được gửi kèm nút bấm; lệnh chỉ đặt khi ông chủ bấm
Place order (trừ rule 104 tự đóng trước kỳ nghỉ dài, đã duyệt
từ trước).

**⏸ CHỜ DUYỆT:** gửi banner + 20 dòng log đầu sau arm.

## Bước 9 — Rollback / disarm

Bất kỳ lúc nào cần dừng lệnh thật ngay:

1. Dừng live: `Ctrl+C` trong Termux (khóa chế độ bị xóa, node
   guard ghi `released`).
2. Bỏ khóa môi trường: chạy lại không có `DX10_ARM_ORDERS=1`
   (chỉ `bash run-live.sh`) → banner OBSERVE trở lại.
3. Muốn khóa cứng lâu dài: đặt lại `arm_orders: false` trong
   `config.yaml`.
4. Vị thế đang mở (nếu có): SL/TP trên MT5 vẫn bảo vệ; đóng
   tay trên MT5 hoặc để SL/TP xử lý — disarm không tự đóng vị
   thế. Báo DiamondX10 ngay để đối chiếu sổ.
5. Kill switch khẩn cấp: bật kill switch (file
   `decisions/kill-switch.json` hoặc lệnh Telegram khi
   listener đang chạy) — chặn mọi lệnh mới, vị thế mở vẫn
   được quản lý đóng.

Sau disarm, gửi shadow report ngắn (ngày disarm) để xác nhận
không còn đường lệnh nào hoạt động.
