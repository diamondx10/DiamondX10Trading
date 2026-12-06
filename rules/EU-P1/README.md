# EU-P1 — EURUSD

**Trạng thái: ACCEPTED** — Phu duyệt 2026-12-05 20:31 +08; đã áp nguyên văn vào config.example.yaml ở v56 (rule 91), chờ xác nhận Exness (chạy backtest-eurusd-p1-exness.bat trên Windows rồi đối chiếu) trước khi restart live.
Ứng viên tốt nhất của đợt săn per-symbol EURUSD: hạng #1/437.400 tổ hợp trong
screen toàn lưới, đã kiểm chứng bằng engine đủ 35/35 tháng.

Bộ rule: SMA 8/21 + RSI mua 60–80 / bán 30–50 + ADX ≥ 40 + ATR% ≥ 0,001 +
lọc xu hướng H1 BẬT (đúng setting global đang ship, không cần đổi) + KHÔNG
rule D1 + SL 3,5×ATR, TP 1,5×SL (R:R 1,5:1), giữ tối đa 144 nến M15,
trailing TẮT. Risk 3% vốn desk.

## Số liệu ENGINE (Dukascopy, TA-only, per 1000, risk 3%, R:R 1,5:1)

| Năm | n | WR | P&L (risk 3%) | P&L quy về risk 10%* | Tháng lãi | Tháng tệ nhất | Tiêu chí |
|-----|---|----|---------------|----------------------|-----------|---------------|----------|
| 2024 | 15 | 46,7% | +49,58 | +165,27 | 3/12 | −33,41 (tháng 2) | 3/4 |
| 2025 | 53 | 56,6% | +402,79 | +1.342,63 | 8/12 | −111,47 (tháng 5) | 3/4 |
| 2026 (T1–T11) | 28 | 57,1% | +159,97 | +533,23 | 6/11 | −30,16 (tháng 4) | 3/4 |
| **Gộp 35 tháng** | **96** | **55,2%** | **+612,34** | **+2.041,13** | **17/35** | **−111,47** | — |

\* P&L quy về risk 10% = P&L risk 3% × 10/3, giả định P&L tỉ lệ tuyến tính
theo % risk (đúng trong harness này vì lãi/lỗ mỗi lệnh tính theo bội số R
cố định của risk; tháng tệ nhất quy về 10% là −371,57 — sẽ RỚT tiêu chí
worst ≥ −250 nếu chạy ở risk 10%, nhưng rule này chạy ở risk 3% theo bảng).

## Tiêu chí của Phu — đạt / không đạt

- WR ≥ 45%: ĐẠT cả 3 năm (46,7 / 56,6 / 57,1) + gộp 55,2%.
- P&L > 0: ĐẠT cả 3 năm.
- Tháng tệ nhất ≥ −250: ĐẠT cả 3 năm (−33,41 / −111,47 / −30,16).
- ≥ 9 tháng lãi/năm: **KHÔNG ĐẠT năm nào** — 3/12 (2024), 8/12 (2025,
  thiếu đúng 1 tháng), 6/11 (2026). Đây là tiêu chí duy nhất rớt, và là
  giới hạn cấu trúc của ứng viên: chỉ 96 lệnh/35 tháng (~2,7 lệnh/tháng)
  nên nhiều tháng không có lệnh (P&L = 0, không tính là tháng lãi).
  Toàn lưới 437.400 tổ hợp KHÔNG có tổ hợp nào đạt 4/4 ở năm yếu nhất
  (max bars năm yếu nhất = 3/4; max tháng lãi/năm trong toàn lưới:
  8/12 năm 2024, 9/12 năm 2025, 9/11 năm 2026 — không tổ hợp nào đạt
  đồng thời các tiêu chí còn lại).

## Hiệu chuẩn screen vs engine

Replica screen khớp engine gần như tuyệt đối: 34/35 tháng trùng đến từng
cent (cả n, WR, P&L). Tháng lệch duy nhất: 2026-03, engine +10,57 vs
screen +12,07 (Δ −1,50, cùng n=8).

| Gộp | n | WR | P&L | Tháng lãi | Worst |
|-----|---|----|-----|-----------|-------|
| Screen | 96 | 55,21% | +613,84 | 17/35 | −111,47 |
| Engine | 96 | 55,21% | +612,34 | 17/35 | −111,47 |
| Δ (engine − screen) | 0 | 0,00 | −1,50 | 0 | 0,00 |

## So với baseline đang ship (engine, cùng harness)

Baseline ship (SMA 8/21, ADX 20, ATR% 0,0001, SL 1,5, TP 2,0, trailing BẬT):
n=3.931, WR 22,4%, P&L **−85.354,47**, 0/35 tháng lãi, tháng tệ nhất
−3.846,22 — 0/4 tiêu chí cả 3 năm. EU-P1 thắng baseline áp đảo ở mọi mặt
(P&L gộp +612 vs −85.354; WR 55,2% vs 22,4%; worst −111 vs −3.846).

## Biến thể đã kiểm chứng thêm

- **F2 = EU-P1 nhưng tắt lọc H1** (engine đủ 35 tháng): n=103, WR 54,4%,
  P&L +602,30, 17/35 tháng, worst −111,47, cũng 3/4 mỗi năm. Lọc H1 gần
  như trung tính với ứng viên này (+7 lệnh, −10 P&L khi tắt). KHÔNG chọn
  F2 vì `timeframes.trend_enabled` là setting GLOBAL — tắt H1 cho
  EURUSD trong live sẽ tắt cho mọi desk; muốn dùng F2 phải scope H1
  theo desk trước. EU-P1 giữ H1 BẬT nên chép vào config là chạy đúng
  như đã backtest.
- **F3** (RSI bán 25–50, TP 1,25, max hold 72 — họ duy nhất có một năm
  4/4: 2025 đạt 9/12 tháng lãi trên screen): screen gộp n=107, WR 52,3%,
  P&L +241,75, tháng lãi 4/9/5, worst −123,95. Chưa kiểm chứng engine đủ
  35 tháng (chỉ chạy 2 tháng đầu rồi dừng để dồn máy cho F1/F2); số F3
  là số SCREEN, yếu hơn EU-P1 rõ rệt về P&L gộp.

## Ghi chú

- Dữ liệu: Dukascopy BID, không spread, M15 + H1, 1/2024–11/2026
  (72.658 nến M15). Số Exness có thể khác (bài học R2: hình dạng giữ
  nguyên nhưng từng năm lệch đáng kể) — cần backtest Exness xác nhận
  trước khi live, như mọi rule khác.
- Backtest KHÔNG mô phỏng guard drawdown của quỹ và không tính spread
  Exness; n nhỏ (96 lệnh) nên độ tin cậy thống kê hạn chế — đây là ứng
  viên tốt nhất tìm được trong họ trend của engine, không phải rule đạt
  chuẩn của Phu.
- Nguồn: screen `hunt-eurusd-screen.json` (437.400 tổ hợp, lưới đầy đủ
  không cắt bớt), engine `hunt-eurusd-validation-partial-{F1,F2,BASE}.json`
  trong `~/workspace/dx10-gold-analysis/`.
