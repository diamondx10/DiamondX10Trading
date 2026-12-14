# XA-AW1 — XAUUSD rule cho khung giờ thức, FTMO Challenge Phase 1

Trạng thái: **LIVE từ v77 (mục 108)** — ông chủ duyệt 2026-12-14; rule
nằm trong `config.example.yaml`. Xác nhận trên feed FTMO còn chờ kit
`backtest-xauusd-aw1-ftmo.bat` trên Windows.
Ông chủ order 2026-12-14: tìm rule giao dịch XAUUSD trong khung chiều
Á, sáng Âu, chiều Âu, sáng Mỹ vì ông chủ ngủ qua sáng Á và chiều Mỹ
nên không bấm được lệnh trong hai khung đó.
Báo cáo đầy đủ: `~/workspace/dx10-gold-analysis/hunt-awake-window.md`;
brief đăng ký trước: `hunt-awake-window-brief.md`.

## 1. Khung giờ

Entry chỉ trong **12:15 SGT–12:00 ET** (mùa đông EST: 12:15–01:00 SGT
hôm sau; mùa hè EDT: 12:15–00:00 SGT). Cổng đọc giờ nến tín hiệu
(UTC 4–16 EST / 4–15 EDT); thoát lệnh không bị chặn. Live dùng hai
rule `hour_window` require giao nhau (Asia/Singapore giờ 12–23,0 và
America/New_York giờ 23,0–11) — đã kiểm chứng tương đương tuyệt đối
với cổng backtest trên 105.216 nến M15 của 2024–2026, 0 lệch, và
`validate_soft_rules` chấp nhận cả hai rule.

## 2. Bộ rule (đầy đủ trong `rule.yaml`)

SMA **12/34**, RSI buy **50–70** / sell **30–50**, extremes 85/15,
**ADX ≥ 35**, ATR% ≥ 0,0003, lọc H1 **bật**, 3 rule D1 (countertrend
SMA20, persist ≥ 3 ngày, D1 ADX ≥ 20), **SL 3,0×ATR, TP 2,5×SL, max
hold 72 nến (18 giờ)**, trailing tắt, risk cố định **1,5% = $150/lệnh**.

## 3. Kết quả (engine, Dukascopy 01/2024–11/2026)

113 lệnh, WR 54,9%, **+66,23R**, expectancy **+0,586R**, 20/35 tháng
lãi, tháng tệ nhất −1,09R; R từng năm: 2024 +11,49 / 2025 +22,48 /
2026 +32,26. Engine khớp replica **113/113 lệnh, ΔR tối đa 0,00000**.

Mô phỏng vòng 1 điều khoản đúng ở $150: monthly pass **94,3%**,
**0 breach**, median **90 ngày**, dip tệ nhất **$417** (equity min
$9.583); weekly pass **94,1%**, 0 breach, median 93 ngày, dip $417.
Cohort 2024/2025 pass 100%, 2026 pass 81,8% + 18,2% unresolved (hết
dữ liệu), 0 breach cả ba cohort.

So sánh: FTMO1 không cổng 94,3% / 86 ngày / $524 nhưng phát khuyến
nghị cả lúc ông chủ ngủ; FTMO1 gắn cổng thức nguyên bản 94,3% / 105
ngày / $696. XA-AW1 thắng bản gắn cổng ở mọi mặt và nông hơn yardstick
không cổng $107 dip, đổi lại median chậm hơn 4 ngày.

Nhạy cảm risk (engine): $100 → 94,3% / 166 ngày / $278; $200 → 97,1%
monthly, 94,8% weekly, 0 breach, median 80/71 ngày, dip $557. Mức
$150 vẫn là mức đề xuất; nâng risk là quyết định riêng của ông chủ.

## 4. Còn thiếu trước live

- **FTMO-feed confirmation: pending.** Dữ liệu feed FTMO nằm trên máy
  Windows của ông chủ; kit chạy lại 35 tháng bằng `rule.yaml` này
  trên history.db FTMO như đợt xác nhận FTMO1 ngày 07/12.
- Áp live cần: sửa `config.example.yaml` (params XAUUSD + 2 rule cổng
  giờ), test cổng giờ, ông chủ pull + restart trên Windows. Chưa làm
  bước nào trong các bước này.
