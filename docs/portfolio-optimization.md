# Portfolio Optimization — tối ưu hóa phân bổ vốn (quy tắc 71)

Bước Aladdin đầu tiên của DiamondX: từ "mỗi desk 2.500 USD cố định"
sang phân bổ vốn theo rủi ro / lợi nhuận kỳ vọng của từng symbol.

> **CHỈ ĐỀ XUẤT — không đặt lệnh, không sửa vị thế, không chặn lệnh.**
> Kết quả là báo cáo + lệnh ĐỀ XUẤT. Phu / Yuling duyệt rồi mới đặt
> lệnh bằng tay hoặc qua nút Telegram như cũ.

## Chạy

```powershell
# Chạy thử khi chưa có backfill (dữ liệu giả lập có hạt giống)
python -m diamondx10 portfolio-optimize --demo

# Chạy thật trên lịch sử đã backfill (cần tối thiểu 100 kỳ M15 chung)
python -m diamondx10 portfolio-optimize

# Chỉ 1 phương pháp, giới hạn 30 ngày lịch sử gần nhất, ghi JSON
python -m diamondx10 portfolio-optimize --method risk_parity --days 30 --out decisions/optimization-2026-11-30.json
```

Thoát 0 khi tối ưu được ít nhất 1 phương pháp; thoát 1 (không
traceback) khi lỗi cấu hình hoặc thiếu lịch sử giá — chạy `backfill`
trước (`python -m diamondx10 backfill --all-timeframes`) hoặc dùng
`--demo` để chạy thử.

## Phương pháp

Tất cả chạy trên hiệp phương sai M15 từ `portfolio_risk`
(`log_returns_from_store` inner-join trên timestamp chung, rồi
`covariance_matrix`), quy về ngày bằng ×96 — cùng xấp xỉ sqrt(96)
như Monte Carlo: crypto 24/7 gần đúng, FX / cổ phiếu Mỹ không giao
dịch 24/7 nên đánh giá cao biến động ngày của chúng. Kết quả là đề
xuất báo cáo, không phải dự báo chính xác.

| Phương pháp | Mục tiêu | Cách giải (stdlib, không scipy) |
|---|---|---|
| `min_variance` | Giảm phương sai danh mục | Projected gradient descent + Armijo (bài toán lồi → tối ưu toàn cục) |
| `max_sharpe` | Tăng tỉ lệ Sharpe | Projected gradient ascent + khởi động lại từ 3 điểm (đều, min-variance, tiếp tuyến vô ràng buộc); lợi nhuận kỳ vọng ≤ lãi suất phi rủi ro thì rơi về min-variance kèm cảnh báo |
| `risk_parity` | Đóng góp rủi ro bằng nhau mỗi symbol | Coordinate descent nhân (Spinu/Griveau-Billion) + chiếu lại ràng buộc mỗi vòng; trần dính thì chỉ gần bằng, báo cáo độ lệch |

Lợi nhuận kỳ vọng (chỉ dùng cho max-Sharpe): trung bình lịch sử có
co lại về trung bình chung (`return_shrinkage`, mặc định 0.5) để
tránh ước lượng nhiễu. Hiệp phương sai có co lại về đường chéo
(`cov_shrinkage`, mặc định 0.10) để ổn định hơn khi lịch sử ngắn.

## Ràng buộc (YAML mục `optimization:`)

```yaml
optimization:
  methods: [min_variance, max_sharpe, risk_parity]
  max_weight_symbol: 0.35   # tối đa 35% vốn vào 1 symbol
  max_weight_desk: 0.60     # tối đa 60% vốn vào 1 desk
  min_weight_symbol: 0.0    # 0 = được bỏ symbol
  max_turnover: 0.50        # 1 lần tái cân bằng chỉ đổi tối đa 50% vốn
  risk_free_rate_annual: 0.04
  return_shrinkage: 0.5
  cov_shrinkage: 0.10
  min_history_bars: 100
```

- Trọng số long-only, tổng = 1 — chiều BUY/SELL do tín hiệu quyết,
  optimizer chỉ chia vốn.
- Turnover = ½ × tổng |w_mới − w_hiện tại|. Vượt `max_turnover` thì
  thu nhỏ bước đi về phía hiện tại rồi chiếu lại ràng buộc.
- Cấu hình sai thì báo lỗi LOUD (không lặng lẽ dùng mặc định).

## Báo cáo

Mỗi phương pháp trong báo cáo gồm: trọng số mục tiêu, đóng góp rủi
ro (Euler) từng symbol, biến động / lợi nhuận kỳ vọng / Sharpe
(năm, ×252 ngày), VaR 95% 1 ngày (tham số), turnover so với hiện
tại, ràng buộc nào đang dính, và danh sách lệnh ĐỀ XUẤT
(`BUY/SELL symbol ±USD (w hiện tại → w mục tiêu), ~lot theo giá
hiện tại`). Trọng số hiện tại tính theo tỉ lệ notional GROSS của
vị thế đang mở; không có vị thế thì coi như toàn bộ tiền mặt.

## Honest limits

- Tối ưu trên hiệp phương sai lịch sử — quá khứ không đảm bảo
  tương lai; tương quan tăng vọt lúc stress (xem stress test ở
  `portfolio-risk`).
- max-Sharpe nhạy với ước lượng lợi nhuận kỳ vọng — đã co lại
  (shrinkage) nhưng vẫn nhiễu; đừng dùng một mình để ra quyết định.
- Chưa có: "views" của Yuling (lợi nhuận kỳ vọng nhập tay), trần
  tương quan chéo desk, nút Duyệt trên web UI, tái cân bằng tự động
  theo lịch — tất cả để bản sau, và tái cân bằng tự động thì cần
  Phu duyệt riêng.
- `--demo` dùng biến động + tương quan cố định có hạt giống — chỉ
  để chạy thử đường chạy, không phải số thật.
