# XA-M1 — XAUUSD (khung sáng Mỹ 08:00–12:00 ET)

**Trạng thái: CANDIDATE** — săn theo lệnh Phu 2026-12-06 ("săn một rule mới
trong khung sáng, để nâng tỷ lệ thắng lên"). Chưa áp vào config; chờ Phu
duyệt + xác nhận Exness như mọi rule khác.

Chỉ mở lệnh mới trong khung **08:00–12:00 giờ New York** (cổng
`hour_window`, DST-exact: EST = 13–16 UTC, EDT = 12–15 UTC); lệnh đã mở
thoát SL/TP/time-exit bất cứ lúc nào như live.

Bộ rule: SMA 12/34 + RSI mua 50–70 / bán 25–50 + cực trị 85/15 +
ADX ≥ 35 + ATR% ≥ 0,0003 + lọc xu hướng H1 BẬT (setting global đang ship)
+ **cả ba rule D1**: countertrend (SMA20) + persist ≥ 3 ngày + ADX D1 ≥ 20.
SL 3,5×ATR, TP 1,25× khoảng cách SL (R:R 1,25:1), giữ tối đa 72 nến M15,
trailing TẮT. Risk 10% vốn desk.

## Số liệu ENGINE (Dukascopy, per 1000, risk 10%, chỉ vào lệnh trong khung sáng)

| Năm | n | WR | P&L | Tháng lãi | Tháng tệ nhất | Tiêu chí |
|-----|---|----|-----|-----------|---------------|----------|
| 2024 | 19 | 63,2% | +491,62 | 7/12 | −107,40 (tháng 9) | 3/4 |
| 2025 | 22 | 59,1% | +569,55 | 6/12 | −104,97 (tháng 11) | 3/4 |
| 2026 (T1–T11) | 24 | 70,8% | +921,23 | 5/11 | −102,60 (tháng 4) | 3/4 |
| **Gộp 35 tháng** | **65** | **64,6%** | **+1.982,40** | **18/35** | **−107,40** | — |

## So với baseline R2 + cổng khung sáng (engine, cùng harness)

| Gộp | n | WR | P&L | Tháng lãi | Worst | Tiêu chí từng năm |
|-----|---|----|-----|-----------|-------|--------------------|
| R2 gated | 154 | 50,0% | +1.678,50 | 19/35 | −457,84 | 2/4 · 2/4 · 3/4 |
| **XA-M1** | **65** | **64,6%** | **+1.982,40** | 18/35 | **−107,40** | **3/4 · 3/4 · 3/4** |

XA-M1 thắng baseline ở WR (+14,6 điểm %), P&L gộp (+303,90), tháng tệ
nhất (−107 so với −458) và tiêu chí từng năm; chỉ thua số tháng lãi tuyệt
đối (18 so với 19) vì ít lệnh hơn hẳn (65 so với 154) — tiêu chí ≥9 tháng
lãi/năm vẫn là tiêu chí duy nhất rớt ở cả 3 năm, và là giới hạn cấu trúc
của khung sáng: toàn lưới 490.000 tổ hợp KHÔNG có tổ hợp nào đạt 4/4 ở
mọi năm (max min-year = 3/4). Đổi lại, 2024 của XA-M1 dương mạnh
(+491,62) trong khi R2 gated chỉ +138,45 và R2 không cổng là −428,18.

## Vùng lân cận (neighbourhood) — cao nguyên, không phải đỉnh nhọn

- Đổi cặp SMA (9,25), (10,30), (11,34), (12,30), (12,25), (10,34),
  (9,34), (11,30), (10,25): WR gộp 55,7–62,5%, P&L +1.664…+2.088 (replica).
- Đổi dải RSI mua/bán ±5: WR 59,1–62,5%, P&L luôn dương 4 con số.
- ADX 30 → n=96, WR 57,3%, +2.394,86 (replica); ADX 40 → WR 62,8%, n=43;
  ADX 45–50 sụp (n=29/16, 50 cho P&L âm).
- ATR% 0,0002–0,001 cho kết quả gần như không đổi (ngưỡng không binding
  với vàng trong khung sáng); cực trị 80/20 hay 90/10 không đổi kết quả.
- Tắt lọc H1: WR 57,1%, +1.608,21 — H1 giúp thêm, giữ BẬT.

## Biến thể đã kiểm chứng bằng ENGINE

| Biến thể | n | WR | P&L | Tháng lãi | Worst | Ghi chú |
|----------|---|----|-----|-----------|-------|---------|
| **XA-M1 (SL 3,5 / TP 1,25)** | 65 | **64,6%** | +1.982,40 | 18/35 | −107,40 | bản chính, WR cao nhất |
| SL 3,0 / TP 1,5 (cùng bộ lọc) | 64 | 62,5% | +2.191,19 | 16/35 | −108,63 | P&L cao hơn, WR thấp hơn |
| d1_adx_min 15 (thay 20) | 79 | 62,0% | +2.611,10 | 18/35 | −121,08 | nhiều lệnh hơn, P&L cao hơn |
| Bỏ rule d1_adx_min | 96 | 62,5% | +2.795,49 | 21/35 | **−330,91** | P&L + tháng tốt nhất nhưng rớt rào worst ≥ −250 năm 2024 (2/4) — rule ADX D1 chính là cái cắt đuôi lỗ này |
| Trailing BẬT (bản SL 3,0) | 65 | 61,5% | +1.245,52 | 15/35 | −116,76 | trailing làm xấu đi rõ — giữ TẮT |

## Hiệu chuẩn replica vs engine

Replica screen khớp engine TUYỆT ĐỐI trên mọi ứng viên đã đối chiếu:
cả 2 baseline gated (35/35 tháng, từng tháng khớp n + P&L) và cả 5 biến
thể XA-M1 ở trên (gộp khớp đến từng cent). Tổng: 490.000 tổ hợp screen ×
2 symbol, finalist luôn chạy lại engine đủ 35 tháng.

## Ghi chú

- Dữ liệu: Dukascopy BID, không spread, M15 + H1, 1/2024–11/2026. Số
  Exness có thể khác — cần backtest Exness xác nhận trước khi live.
- n nhỏ (65 lệnh/35 tháng, ~1,9 lệnh/tháng): khoảng tin cậy WR 64,6%
  còn rộng (sai số chuẩn ≈ ±5,9 điểm %). Đây là ứng viên tốt nhất của
  họ trend trong khung sáng theo đúng thứ tự ưu tiên của Phu (WR trước,
  P&L và độ đều tháng sau), không phải rule đạt chuẩn 4/4.
- Cổng giờ trong rule.yaml ghi list EST [13,14,15,16]; khi áp live phải
  đổi sang [12,13,14,15] vào ngày Mỹ vào DST (14/03/2027) hoặc dùng cơ
  chế gate neo giờ ET — backtest dùng split DST-exact.
- Nguồn: `hunt-morning-screen-XAUUSD.jsonl` (490.000 tổ hợp),
  `hunt-morning-refine-XAUUSD.json`, engine
  `hunt-morning-validate-XA-M1-*.json`, báo cáo tổng
  `~/workspace/dx10-gold-analysis/hunt-morning-window.md`.
