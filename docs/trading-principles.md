# Nguyên tắc giao dịch DiamondX10

> Bản chuẩn duy nhất về nguyên tắc giao dịch của tool quant DiamondX10.
> Ngày chốt bản này: 2026-11-26. Trạng thái: **demo-only** (Exness demo + MT5),
> không bao giờ giao dịch tiền thật.
>
> Quy ước ghi trạng thái từng nguyên tắc:
> - **[ĐÃ CÓ]** — đã cài trong code và đang chạy.
> - **[ĐÃ CHỐT]** — đã chốt (người phụ trách desk + Yuling + Phu) nhưng code
>   **chưa** cài theo; khi code xong thì đổi thành [ĐÃ CÓ].
> - **[NGHIÊN CỨU]** — đã viết trong bài nghiên cứu, code **chưa** làm theo.
> - **[CẦN CHỐT]** — chưa có quy tắc, cần Yuling chốt rồi LJ/Kel cài đặt.
>
> Mọi thay đổi nguyên tắc phải sửa cả file này **và** code tương ứng,
> kèm test. Không sửa code mà không sửa file này, và ngược lại.

---

## 1. Triết lý

1. **[ĐÃ CÓ] Theo xu hướng, không đoán đỉnh/đáy.** Tool chỉ giao dịch
   thuận xu hướng. Không có chiến lược bắt đáy, bắt đỉnh hay giao dịch
   ngược xu hướng trong code.
2. **[ĐÃ CÓ] Kỷ luật hệ thống, không cảm tính.** Tín hiệu do code sinh ra
   từ dữ liệu, không có can thiệp tay vào tín hiệu lúc chạy. Người chỉ
   quyết định **trước** giờ chạy: duyệt chiến lược, duyệt cấu hình rủi ro.
3. **[ĐÃ CÓ] Quản lý rủi ro đặt trước lợi nhuận.** Không có lệnh nào được
   gửi khi chưa tính xong khối lượng theo mức lỗ cho phép và stop loss.

## 2. Tín hiệu vào lệnh

4. **[ĐÃ CÓ] Quy tắc tín hiệu duy nhất hiện nay — giao cắt SMA + lọc RSI,
   stop/take-profit theo ATR** (`src/diamondx10/strategies/base.py`,
   `signals.py`):
   - Lấy 60 nến M15 gần nhất từ `MT5Feed` (chế độ demo: `SimulatedFeed`).
   - SMA5 > SMA20 và 50 < RSI(14) < 70 → **BUY**. SMA5 < SMA20 và
     30 < RSI(14) < 50 → **SELL**. RSI > 80 hoặc < 20 (cực đoan),
     SMA5 == SMA20 hoặc chưa đủ dữ liệu → **HOLD**, không đặt lệnh.
     BUY/SELL kèm levels `{entry, sl, tp, atr}`: SL = entry ± 1,5 × ATR(14)
     (crypto 2,0 ×), TP = entry ± 2 × khoảng cách SL (xem mục 5, 9, 11, 13).
   - Cả 4 desk (Forex — Yuling, XAUUSD — Yumi, Crypto — Rich,
     chứng khoán Mỹ — Kathy) dùng **chung một quy tắc này**, chỉ khác
     symbol và người phụ trách. **[ĐÃ CHỐT — Phu duyệt 2026-11-27]**
     Quy tắc chung này được nâng lên bản có lọc RSI + stop theo ATR
     (mục 5, 9, 11, 13) và giữ dùng chung cho cả 4 desk ở Phase 0;
     tách riêng theo symbol sau chỉ khi backtest cho thấy cần
     (xem `docs/phase0-desk-rules.md`).
   - Danh mục symbol đã chốt 2026-11-26 (xem `docs/trading-foundation.md`):
     Forex EURUSD; XAUUSD; Crypto BTCUSD, BNBUSD, ETHUSD; chứng khoán Mỹ
     AMD, INTC, NVDA. **Đa symbol đã làm xong 2026-11-26:**
     `mt5-dry-run` / `mt5-trade` chạy lần lượt mọi symbol của desk
     (`__main__._desk_symbols`), vốn desk chia đều cho từng symbol.
     `--symbol` vẫn dùng được để chạy riêng một mã.
   - **Phase B (2026-11-27):** cơ chế tham số riêng theo symbol đã có
     (`strategy.per_symbol`, `strategies/registry.py`
     `resolve_strategy_params`, xem `docs/strategy-engine.md` §2):
     mặc định vẫn dùng chung một quy tắc; override chỉ tinh chỉnh con
     số (vd hệ số ATR, ngưỡng RSI), không thay quy tắc, và giá trị lạ
     thì báo lỗi thay vì lặng lẽ áp dụng. Backtest/signal đã nối
     per-symbol; luồng live `mt5-*` nối ở bước tích hợp sau.
5. **[ĐÃ CÓ] Lọc RSI.** Bài nghiên cứu Forex của Yuling
   (`research/forex-yuling.md`) viết: chỉ xem xét mua khi RSI không quá
   mua. Ngưỡng đã chốt, áp chung cho cả 4 desk: BUY chỉ khi
   50 < RSI(14) < 70; SELL chỉ khi 30 < RSI(14) < 50. RSI > 80 hoặc < 20
   (cực đoan) thì không mở lệnh mới. **Phase 2:** `rsi()` đã nối vào tín
   hiệu trong `src/diamondx10/strategies/base.py` (SMA + RSI), có test
   trong `tests/test_strategies.py`.
6. **[ĐÃ CÓ — một phần, Phase 4] Lọc theo biến động / phiên / tin tức.**
   **Mặc định không lọc phiên**, chỉ lọc tin. **BỎ ngày 2026-12-03
   (mục 79):** giới hạn tối đa 1 lệnh mới / symbol / ngày đã bỏ theo
   lệnh Phu — live không còn chặn `BLOCKED-DAILY-LIMIT`, hàm đếm
   `decisions.count_trades_today` đã gỡ. **Phase 4:** cơ chế lọc tin đã cài
   (`risk.in_no_trade_window` với danh sách `no_trade_events` trong
   config, mặc định rỗng — Phu/Kathy bổ sung CPI/FOMC/NFP/lịch earnings
   sau; chặn thì log `BLOCKED-NO-TRADE-WINDOW`), chạy trong
   luồng `mt5-trade` trước khi xem tín hiệu. ATR và volatility đã có sẵn
   trong `models/quant.py`; quy tắc "không giao dịch khi biến động quá
   thấp/quá cao" vẫn là mục theo dõi, chưa có ngưỡng cụ thể.

## 3. Quản lý rủi ro và vốn

7. **[ĐÃ CÓ] Vốn chia desk độc lập** (`config.example.yaml`, `portfolio.py`):
   4 desk giao dịch × 2.500 USD = 10.000 USD (tăng từ 2.000 USD ngày
   2026-11-26 theo quyết định của nhóm). LJ và Kel xây nền tảng,
   **không** giao dịch trong 10.000 USD này.
8. **[ĐÃ CÓ] Rủi ro theo từng symbol, mức chung 1%/lệnh**
   (`risk.max_risk_per_trade_pct: 1.0`, `risk.per_symbol_pct`):
   mức chung là 1% vốn của symbol. Chỉ 3 symbol cần cao hơn mới đặt
   được 0,01 lot ở stop 5% nên mới có trong bảng riêng — tính theo giá
   tham chiếu EURUSD 1,16 / XAUUSD 5.000 / BTCUSD 120.000:
   EURUSD 3% (lỗ tối đa 75 USD), XAUUSD 10% (250 USD), BTCUSD 8%
   (67 USD). Còn lại giữ 1% (ETH/BNB 8 USD, mỗi mã chứng khoán 5 USD).
   Trước đó nhóm đã thử một con số chung 10% cho mọi lệnh (2026-11-26)
   rồi bỏ, vì nó bắt cả những mã không cần phải chịu rủi ro cao.
   **Kỷ luật đi kèm:** bảng này là quyết định cố định trong config, không
   tự tăng theo giá. Nếu giá chạy vượt giá tham chiếu (vàng trên 5.000 USD,
   BTC trên ~150.000 USD) thì symbol đó lại về volume 0 — tool báo volume 0
   chứ không tự tăng rủi ro, lúc đó nhóm quyết lại số.
   **Tồn dư cần nhóm biết:** một lệnh vàng thua là lỗ 250 USD = 10% vốn
   desk = đúng giới hạn drawdown tối đa (quy tắc 12). Desk crypto an toàn
   hơn: cả 3 coin cùng chạm stop mới lỗ 3,3% vốn desk.
   **Vốn desk chia đều cho các symbol của desk khi tính size**
   (`__main__.split_desk_capital`): crypto 3 coin → 833 USD/coin,
   chứng khoán 5 mã → 500 USD/mã.
   **[ĐÃ CHỐT — Phu duyệt 2026-11-27] Bảng rủi ro giữ nguyên, KHÔNG hạ
   rủi ro desk vàng lúc này.** Việc hạ xuống 2–3% cần số ATR thật từ MT5
   demo trước (xem `docs/phase0-desk-rules.md`, mục theo dõi).
9. **[ĐÃ CÓ] Stop loss bắt buộc, tính theo ATR**
   (thay cho mức 5% cố định, xem mục 11): SL = giá vào ± 1,5 × ATR(14),
   riêng crypto 2,0 × ATR(14). Lệnh nào không có stop loss thì không gửi
   (`execution.place_demo_order` từ chối khi `sl` thiếu). Mức 5% cũ
   (`risk.default_stop_loss_pct: 5.0`, chốt ngày 2026-11-26) **đã bị thay
   thế ngày 2026-11-27**; **Phase 2:** code đã chuyển sang ATR
   (`strategies/base.py` `levels_for_entry`, `mt5-trade` dùng SL/TP này),
   có test trong `tests/test_strategies.py`.
   **Hệ quả:** stop càng rộng thì khối lượng tính ra càng nhỏ (mục 10).
   Đòn bẩy **không** sửa được điểm này: đòn bẩy chỉ giảm tiền ký quỹ
   cần có, còn khoản lỗ khi chạm stop vẫn = khối lượng × khoảng cách stop,
   và khối lượng vẫn tính theo quy tắc rủi ro theo từng symbol.
   **[ĐÃ CÓ — Phase 4]** Tool không giả định mức đòn bẩy nào khi tính
   size; trước khi gửi lệnh, tool kiểm tra ký quỹ khả dụng và từ chối
   nếu không đủ (`execution.check_margin` dùng `mt5.order_check`, gọi
   trong `place_demo_order` sau chặn demo-only và trước `order_send`;
   không đủ thì log `BLOCKED-MARGIN`; ở chế độ mô phỏng thì bỏ qua và
   ghi rõ vào log). Trước đây tool chưa kiểm tra ký quỹ — MT5 là bên
   duy nhất từ chối lệnh khi ký quỹ không đủ.
10. **[ĐÃ CÓ] Khối lượng tính ngược từ mức lỗ cho phép**
    (`risk.position_size`, `execution.position_size_lots`):
    `khối lượng = (vốn desk × 1%) / |giá vào − stop loss|`, rồi đổi sang
    lot MT5 theo contract size (Forex 100.000, XAUUSD 100, Crypto 1,
    chứng khoán Mỹ 1), làm tròn **xuống** bước 0,01 lot.
    Tính ra dưới 0,01 lot → volume = 0, **không đặt lệnh**. Đây là giới
    hạn thật của vốn nhỏ, không phải lỗi code (xem `docs/mt5-demo.md` §5).
    Với rủi ro theo từng symbol hiện tại, mọi symbol trong danh mục đều
    tính ra từ 0,01 lot trở lên ở stop 5% (đã kiểm chứng bằng test
    `test_per_symbol_risk_all_symbols_min_lot`).
11. **[ĐÃ CÓ] Cắt lỗ theo ATR.** Bài nghiên cứu
    Forex viết "cắt lỗ theo ATR" — nay đã chốt thành quy tắc: SL =
    1,5 × ATR(14), crypto 2,0 × ATR(14) (xem mục 9). **Phase 2:** `atr()`
    đã nối vào tính stop loss trong `strategies/base.py`, có test trong
    `tests/test_strategies.py`.
12. **[ĐÃ CÓ — Phase 4] Giới hạn drawdown tối đa 10% theo toàn quỹ**
    (`risk.max_drawdown_pct: 10.0` = 1.000 USD trên vốn 10.000 USD),
    cộng **cảnh báo từng desk ở 5%** (125 USD). Chạm giới hạn quỹ → tool
    chặn lệnh mới toàn bộ; chạm cảnh báo desk → chỉ chặn lệnh mới của desk
    đó; lệnh đang mở chỉ được quản lý, không bị đóng ép. **Phase 4:**
    `risk.DrawdownGuard` nối vào luồng `mt5-trade`/`mt5-dry-run` (dựa trên
    `risk.check_drawdown()`), chặn thì log `BLOCKED-DRAWDOWN-FUND` /
    `BLOCKED-DRAWDOWN-DESK`; đường cong vốn của quỹ và từng desk lưu ở
    `decisions/equity-state.json` (file runtime, không commit).

## 4. Thoát lệnh và chốt lời

13. **[ĐÃ CÓ] Chốt lời = 2 × khoảng cách stop loss**
    (tỉ lệ lời:lỗ 2:1): TP = giá vào ± 2 × (khoảng cách SL theo ATR).
    Mức TP 5% cố định (`risk.default_take_profit_pct: 5.0`, chốt ngày
    2026-11-26) **đã bị thay thế ngày 2026-11-27** cùng với SL 5%.
    `execution.place_demo_order` vẫn gửi `tp` lên MT5 như trước.
    **Phase 2:** TP theo ATR đã cài trong `strategies/base.py`
    (`levels_for_entry`, `tp_mult` 2.0), có test trong
    `tests/test_strategies.py`.
    Trailing stop xem quy tắc 14.
14. **[ĐÃ CÓ] Quy tắc thoát lệnh ngoài stop loss / take profit.**
    **Trailing stop:** khi giá chạy có lợi được 1 × khoảng cách SL thì
    dời SL về giá hòa vốn, sau đó trailing SL cách giá hiện tại 1,5 × ATR
    (crypto 2,0 × ATR). **Thoát khi đảo chiều:** tín hiệu ngược đầy đủ
    (SMA cắt ngược + RSI xác nhận) thì đóng lệnh đang mở ở giá thị trường.
    **Phase 2:** trailing stop và thoát khi đảo chiều đã cài dạng hàm
    thuần trong `strategies/base.py` (`trailing_stop`,
    `reversal_exit`), có test trong `tests/test_strategies.py`.
    **Quản lý vị thế đang mở:** theo dõi từ decisions log (Phase 4/5);
    `portfolio.positions` tồn tại nhưng chưa được cập nhật trong luồng chạy.

## 5. Kỷ luật vận hành và ghi chép

15. **[ĐÃ CÓ] Mọi quyết định đều có log và được thông báo**
    (`decisions.py`, `decisions/decisions-log.csv`): ngày, desk, symbol,
    action, lý do, người phụ trách. Cả dry-run cũng ghi log.
    Không có lệnh "không lý do".
16. **[ĐÃ CÓ] Phân công rõ ràng** (`docs/workflow.md`, `docs/architecture.md`,
    `docs/trading-foundation.md` §2–§3):
    Yuling nghiên cứu lý thuyết giao dịch và làm **khung phân tích cơ bản
    chung + vĩ mô + cơ bản Forex**; **mỗi desk tự làm cơ bản mảng mình**
    (Kathy — chứng khoán, Yumi — vàng/châu Á, Rich — crypto), Yuling duyệt
    cuối về lý thuyết. Phân tích kỹ thuật: Yuling — Forex, Kathy — chứng
    khoán, Yumi — vàng, Rich — crypto. LJ (data scientist) cài model /
    chiến lược; Kel (data analysis) lo dữ liệu, pipeline, hạ tầng;
    ai phụ trách mảng nào viết bài nghiên cứu/nhận định mảng đó.
17. **[ĐÃ CÓ] Dữ liệu thời gian thực; mô phỏng chỉ để demo/test.**
    Nghiên cứu và giao dịch dùng dữ liệu thật qua `DataFeed`; dữ liệu mô
    phỏng không dùng để ra quyết định thật.
18. **[ĐÃ CÓ] Dry-run trước, đặt lệnh sau.** Lệnh `mt5-dry-run` chỉ in tín
    hiệu, không gửi lệnh. Chỉ khi dry-run đúng mới chạy `mt5-trade`.
    Tín hiệu HOLD thì không đặt lệnh.

## 6. An toàn — chỉ demo

19. **[ĐÃ CÓ] Chặn DEMO-ONLY** (`execution.check_demo_only`, có test trong
    `tests/test_mt5.py`): từ chối ngay khi config ghi `demo_only: false`,
    `provider: live/real`, hoặc tài khoản MT5 đang đăng nhập không phải
    demo (trade_mode REAL, server chứa "Real", hoặc không đọc được thông
    tin tài khoản). **Từ mục 95 (2026-12-07): quy tắc này đọc là "demo-only
    TRỪ KHI hồ sơ broker ĐANG DÙNG opt-in rõ ràng bằng `allow_non_demo: true`
    — hiện chỉ ship cho hồ sơ ftmo"; mọi lần chấp nhận qua ngoại lệ đều in
    cảnh báo LOUD + ghi decisions log.**
20. **[ĐÃ CÓ] Mật khẩu không bao giờ vào repo.** Mật khẩu demo chỉ qua biến
    môi trường `MT5_PASSWORD` lúc chạy (hoặc `config.yaml` local đã
    gitignore). `quickstart.py` hỏi mật khẩu lúc chạy và chỉ giữ trong
    bộ nhớ của tiến trình đó.

## 7. Bối cảnh, kiểm định và tin tức — merge từ repo DiamondX10 cũ + ThaoResearch (2026-11-27)

> Các quy tắc dưới đây lấy từ 2 repo cũ của nhóm (xem
> `docs/merge-diamondx10-2026-11-27.md` để biết từng mục lấy từ đâu,
> cái gì không lấy và vì sao). Nguyên tắc chung: **chỉ reflect những gì
> khớp với quy tắc nhóm đã chốt**; chỗ nào mâu thuẫn thì ghi [NGHIÊN CỨU]
> hoặc [CẦN CHỐT] để Phu quyết, không tự đổi quy tắc.

21. **[ĐÃ CÓ] Nhận diện regime (ADX) chỉ là bối cảnh, không chặn tín hiệu**
    (`models/quant.py` `detect_regime`, `signals.py` thêm khóa `"regime"`):
    ADX ≥ 25 TRENDING, 15–25 TRANSITIONAL, < 15 RANGING (ngưỡng của repo
    DiamondX10 cũ, `regime_detector.py`); hướng theo SMA20 so với SMA50;
    biến động theo phân vị ATR (cao ≥ 80, thấp ≤ 20, lookback 100).
    Regime chỉ in kèm tín hiệu để Yuling/Kathy đọc thêm — **không chặn
    hay đổi tín hiệu**. Dùng regime để chặn/giảm lệnh cần Phu duyệt riêng.
22. **[ĐÃ CÓ] Macro edge chỉ là bối cảnh, không đổi tín hiệu**
    (`models/macro.py` `macro_edge`, `report.py` in khi config có mục
    `macro`): tương quan kỳ vọng DXY/US10Y/VIX/SPX với XAUUSD
    (−0,70/−0,60/+0,40/−0,10) và EURUSD (−0,90/−0,30/−0,30/+0,20),
    trọng số 0,35/0,25/0,25/0,15, điểm số −1..1. Snapshot vĩ mô do
    Yuling cung cấp trong config (chưa có thì báo cáo không in mục này).
    **Khác biệt so với bản gốc:** bản gốc nhân thêm −1 cho VIX, làm đảo
    dấu edge vàng so với chính bảng tương quan của nó — ở đây bỏ phép
    nhân đó. Nguồn dữ liệu vĩ mô live (yfinance hay nhập tay) chưa chốt
    — Phu quyết (xem `docs/merge-diamondx10-2026-11-27.md`).
23. **[ĐÃ CÓ — chỉ dùng trong backtest] Chiến lược breakout Donchian 20
    là ứng viên so sánh** (`strategies/breakout.py`, chạy qua
    `backtest --strategy donchian` hoặc
    `run_backtest(..., strategy_name="donchian")`): đóng cửa phá trên
    đỉnh / dưới đáy Donchian 20 nến trước → BUY/SELL; trong kênh thì
    HOLD; ATR/giá < 0,3% thì HOLD (biến động quá thấp, không mở breakout).
    SL/TP theo ATR, trailing stop, thoát khi đảo chiều: dùng lại hàm của
    lớp cơ sở như chiến lược chung (mục 9, 13, 14). Không có xác nhận
    khối lượng (bar của tool không có volume) và không xác nhận retest.
    **Chưa dùng cho đường live** — cần Phu duyệt + bằng chứng
    walk-forward (mục 24). Nguồn: repo DiamondX10 cũ (`breakout.py`).
    **Phase B (2026-11-27):** Donchian đã vào registry chiến lược
    (`strategies/registry.py`, `backtest_only: True`) và chạy được qua
    walk-forward + so sánh chiến lược (`backtest.py`
    `compare_strategies`, chỉ tính OOS).
24. **[ĐÃ CÓ] Kiểm định walk-forward cho chiến lược**
    (`backtest.py` `run_walk_forward`, `backtest --walk-forward`): nhiều
    cửa sổ train/test trượt liên tiếp (mặc định CLI train 30 / test 10 /
    bước 10 bar cho demo; kiểm định thật dùng
    `--days 120 --train-bars 60 --test-bars 20`); mỗi cửa sổ chạy lại từ
    đầu, chỉ đoạn test (out-of-sample) gộp vào kết quả tổng hợp, đường
    equity OOS nối bằng cách cộng dồn biến động từng cửa sổ. Ý tưởng từ
    repo DiamondX10 cũ (`walk_forward.py`) nhưng **chạy trên engine
    backtest của tool này** — không copy code gốc (lot cố định 0,01, SL
    tính từ biên độ bar thay vì ATR, P&L nhân ×100000 sai với vàng).
    **Phase B (2026-11-27):** walk-forward chạy được với mọi chiến lược
    trong registry + tham số per-symbol; thêm so sánh chiến lược
    (`compare_strategies`, bảng chỉ dùng OOS) và sweep tham số
    (`sweep_params`, chỉ xếp hạng theo OOS, báo cả train/test để lộ
    overfitting — công cụ nghiên cứu, không tự áp tham số thắng vào
    config). Xem `docs/strategy-engine.md` §3–§5.
25. **[ĐÃ CÓ] VaR95/CVaR95 trong báo cáo backtest**
    (`risk.py` `value_at_risk`/`expected_shortfall`, `backtest.py`
    `compute_metrics` thêm `var_95_pct`/`cvar_95_pct`; None khi lịch sử
    < 20 returns): VaR lịch sử theo quantile nội suy tuyến tính, CVaR là
    trung bình các khoản lỗ vượt VaR. Chỉ là **chỉ số báo cáo** — giới
    hạn chặn lệnh vẫn là drawdown 10% (mục 12). **Khác biệt so với bản
    gốc:** khi lịch sử không có khoản lỗ nào thì VaR = 0 (bản gốc dùng
    `abs()` nên trả số dương gây hiểu lầm). Stress test của bản gốc quá
    yếu (`base_vol × shock × 10`) nên không lấy. Nguồn: repo DiamondX10
    cũ (`portfolio_risk.py`).
26. **[ĐÃ CÓ] Lấy tin thị trường theo desk, phân tầng độ tin cậy**
    (`data/news.py`, lệnh `news [--desk] [--days]`, xem
    `docs/market-news.md`): feed RSS công khai (không cần credential),
    retry 3 + backoff 2^n, tối đa 50 bài/nguồn; lọc keyword word-boundary
    + blacklist + từ khóa khẩn + độ tuổi tin (mặc định 2 ngày); dedup
    MD5 + SQLite `data/news-history.db` (file runtime, đã gitignore).
    **Phân tầng độ tin cậy (mới — repo gốc không có):** tier 1 CHÍNH
    THỐNG (Fed/ECB/SEC... — đọc tay, không có feed), tier 2 BÁO CHÍ
    (feed RSS Bloomberg/FT/WSJ... và Google News), tier 3 RÒ RỈ
    (x.com — Rich tìm tay, **luôn đánh dấu CHƯA XÁC MINH, không làm căn
    cứ duy nhất cho quyết định giao dịch**). Tin chỉ là bối cảnh, không
    đổi tín hiệu hay tự đặt lệnh. **Không trích "giá" từ tiêu đề báo**
    (repo gốc làm vậy) — giá chỉ lấy từ MT5. Nguồn pattern: ThaoResearch
    (`core/crawler.py`, `core/filter_engine.py`, `utils/database.py`,
    `models/article.py`).
27. **[NGHIÊN CỨU] Kelly 25% + risk parity** (từ repo DiamondX10 cũ,
    `rules/_reviewed/risk`): Kelly fraction 25%, vị thế tối đa 5%, đòn
    bẩy 3×, phân bổ risk parity theo desk. Chưa áp dụng — mâu thuẫn với
    bảng rủi ro cố định theo symbol (mục 8). Cần Phu quyết.
28. **[CẦN CHỐT] Chốt lời từng phần TP1/TP2** (từ repo DiamondX10 cũ:
    TP1 2,0×ATR, TP2 3,0×ATR) so với TP duy nhất 2×SL hiện tại (mục 13).
    Cần Yuling/Phu quyết.
29. **[ĐÃ CÓ] Kho nến OHLC local + backfill/export từ MT5**
    (`data/history.py` `HistoryStore`, lệnh `backfill` /
    `export-bars`, xem `docs/history-store.md`): nến thật từ MT5 demo
    lưu vào SQLite `data/history.db` (file runtime, đã gitignore),
    bảng `bars` khóa chính (symbol, timeframe, time) nên backfill lặp
    không nhân đôi bar; khung hỗ trợ M1/M5/M15/H1/D1 (mặc định M15,
    90 ngày theo mục `history:` trong config). `export-bars` xuất 1
    file CSV/symbol `{SYMBOL}_{TIMEFRAME}.csv`, cột
    `time,open,high,low,close,volume`, `time` ISO UTC; mặc định lấy từ
    kho (`--from store`, thiếu thì kéo 1 lần từ MT5 live), `--from mt5`
    luôn kéo live, `--from simulated` chỉ khi user truyền rõ và output
    luôn ghi rõ nguồn simulated (không phải giá thật). Backfill/export
    chỉ đọc dữ liệu, không đặt lệnh; trên máy không có MT5 thì báo lỗi
    sạch, không traceback. Mục đích: backtest/đo ATR thật trên dữ liệu
    thật thay cho `SimulatedFeed` (mục 17).
30. **[ĐÃ CÓ — Phase B, 2026-11-27] Registry chiến lược + tham số riêng
    theo symbol + so sánh chiến lược + sweep chống overfitting**
    (`strategies/registry.py`, `backtest.py` `compare_strategies` /
    `sweep_params`, xem `docs/strategy-engine.md`): mọi chiến lược đăng
    ký theo tên (`default` dùng live, `donchian` chỉ backtest);
    `strategy.per_symbol` chỉ tinh chỉnh con số (mặc định < chung <
    desk < symbol), giá trị lạ báo lỗi, giá trị mặc định đã chốt không
    đổi; so sánh chiến lược chỉ tính OOS; sweep chỉ xếp hạng theo OOS,
    báo cả train/test, không tự áp tham số thắng vào config.
31. **[ĐÃ CÓ — Phase D, 2026-11-27] Vòng lặp live M15 + cảnh báo Telegram**
    (`live.py` `process_symbol` / `run_live_cycle` / `run_live_loop`,
    `telegram.py`, lệnh `live`, xem `docs/live-loop.md`): mỗi chu kỳ 15
    phút chạy lần lượt mọi symbol của 1 desk, qua đúng trình tự gate như
    `mt5-trade` (đối chiếu vị thế mở → chặn drawdown → chặn no-trade
    window → tín hiệu → SL/TP ATR + sizing →
    `place_demo_order` với chặn demo-only + margin check); `mt5-trade`
    và vòng lặp dùng **chung** `process_symbol()` nên kết quả giống nhau.
    `live --once` chạy 1 chu kỳ rồi thoát (Task Scheduler/cron mỗi 15
    phút); không `--once` thì lặp tới biên nến M15 tiếp theo tới khi
    Ctrl+C. Lỗi 1 symbol không crash chu kỳ; lỗi lấy feed thì ghi log +
    bỏ symbol/chu kỳ đó; trên máy không có MT5 thì báo lỗi sạch, không
    traceback. **Cảnh báo Telegram — khuyến nghị mua/bán:** khi tín hiệu
    BUY/SELL đạt chuẩn và lệnh DEMO đã đặt, tool gửi 1 tin khuyến nghị
    tới chat Telegram đã cấu hình (`telegram.py` `format_signal_alert`):
    desk + người phụ trách, entry, SL, TP, khối lượng, rủi ro tối đa
    (USD), tỉ lệ R:R, số ticket, thời gian UTC, lý do (SMA/RSI/ATR) —
    luôn đánh dấu DEMO. Lệnh bị chặn (BLOCKED-*) cũng gửi 1 tin kèm lý
    do đầy đủ (kèm entry/SL/TP nếu tín hiệu đã có). HOLD thì không gửi;
    lỗi kỹ thuật chỉ ghi log. Khuyến nghị gửi từ cả vòng `live` lẫn lệnh
    1 lần `mt5-trade` (dùng chung `process_symbol`); `mt5-dry-run`
    không gửi. Mọi khuyến nghị đều ghi vào `decisions/decisions-log.csv`
    **trước** khi gửi Telegram. Kiểm tra kết nối bằng lệnh
    `telegram-test` (báo rõ thiếu enabled/token/chat_id rồi gửi 1 tin
    thử). **Tin tức không gửi tự động** — tin chạy tay trước phiên (mục
    26). Telegram mặc định **tắt** (`telegram.enabled: false`); token chỉ
    qua biến môi trường (`telegram.bot_token_env`, mặc định
    `DIAMONDX10_TELEGRAM_TOKEN`), chat nhận tin ở `telegram.chat_id`
    trong `config.yaml` local; `quickstart.py --live` hỏi token +
    chat_id và tự ghi `enabled: true` + `chat_id` vào config local.
    Gửi lỗi thì chỉ cảnh báo, không bao giờ crash vòng lặp. Vòng lặp
    không đổi quy tắc: không tự đổi tham số, không dùng Donchian/regime/
    macro để chặn tín hiệu (mục 21–23).
32. **[ĐÃ CÓ — Phase C, 2026-11-27] Backtest / walk-forward trên dữ liệu
    thật từ kho lịch sử** (`backtest.py` `run_backtest_from_history` /
    `run_walk_forward_from_history`, `data/csv_import.py`
    `import_csv_bars`, xem `docs/real-data-backtest.md`): đọc bar từ
    `HistoryStore` (mặc định theo `history.db_path` trong config) rồi
    chạy lại đúng engine `run_backtest` / `run_walk_forward` với
    `bars_by_symbol` — mỗi symbol 1 chuỗi bar riêng (khác dữ liệu mô
    phỏng theo desk), đường equity cấp desk nối theo trục thời gian,
    walk-forward lấy số cửa sổ theo symbol ngắn nhất; kho trống /
    symbol thiếu bar thì `ValueError` nêu rõ số bar hiện có và số tối
    thiểu cần (backtest: 40 bar; walk-forward: `train_bars +
    test_bars` bar/symbol). `import_csv_bars` đọc đúng định dạng CSV
    của `export-bars` (cột `time,open,high,low,close,volume`, time ISO
    UTC), bar trùng thì bỏ qua không nhân đôi, file sai cột / time /
    OHLC thì `ValueError` nêu số dòng, không ghi nửa chừng.
    `compare_strategies` / `sweep_params` cũng nhận `bars_by_symbol`
    để so sánh / quét trên dữ liệu thật. CLI `--source history` đã nối
    ở bước tích hợp sau Phase C (xem `__main__.py`).
    Giới hạn: dữ liệu thật vẫn cần đủ dài, chứng khoán chỉ có bar
    trong phiên Mỹ, chỉ OOS mới có ý nghĩa.
33. **[ĐÃ CÓ — Phase F, 2026-11-27] Giới hạn rủi ro toàn quỹ**
    (`risk.py` `check_fund_limits`, `fund_limits_from_config`, xem
    `docs/fund-risk-ops.md` §1): code đã cài và nối vào luồng live
    (`live.process_symbol` gate 2c, trước khi mở lệnh mới; bị chặn thì
    log decision + audit `FUND_LIMIT_BLOCKED`, không crash). **Các con
    số giới hạn [CẦN CHỐT] — chưa được Phu duyệt, chỉ là giá trị mặc
    định thận trọng đề xuất:** (a) lỗ trong ngày toàn quỹ ≥ **3% vốn
    quỹ** (300 USD trên vốn 10.000 USD) thì chặn mở lệnh mới toàn quỹ
    đến hết ngày; lỗ tính bằng tổng P&L đã thực hiện của các lệnh đóng
    trong ngày, đọc từ dòng `CLOSE` trong decisions log; chạm mức là
    chặn; (b) tối đa **10 vị thế mở** toàn quỹ (1/symbol); (c) tối đa
    **2 vị thế mở** mỗi desk (chỉ chặn desk đó). Cấu hình ở mục `risk:`
    trong config (`fund_daily_loss_pct`, `max_open_positions_fund`,
    `max_open_positions_desk`). Giới hạn này **không thay thế**
    drawdown 10% (mục 12): drawdown tính từ đỉnh vốn, lỗ ngày tính từ
    0h00 hôm nay.
34. **[ĐÃ CÓ — Phase F, 2026-11-27] Kill switch — nút dừng khẩn cấp**
    (`killswitch.py`, lệnh `kill-switch on|off|status`, xem
    `docs/fund-risk-ops.md` §2): trạng thái lưu file JSON
    `decisions/kill-switch.json` (file runtime, đã gitignore; chưa có
    file = chưa bật). Khi bật, **không mở lệnh mới nào** — cả vòng
    `live` lẫn `mt5-trade` (dùng chung `process_symbol`, trả
    `BLOCKED-KILL-SWITCH`); **vị thế đang mở vẫn được đối chiếu và
    đóng theo SL/TP đã có** (lựa chọn có chủ ý: dừng mở mới, không bỏ
    mặc vị thế đang mở). Bật/tắt ghi audit `KILL_SWITCH_ON/OFF`
    (kèm lý do + người bật/tắt). Bất cứ ai chạy được lệnh trên máy
    live đều bật được; thực tế chỉ Phu (hoặc người Phu chỉ định) bật/
    tắt và luôn ghi `--reason` + `--by`.
35. **[ĐÃ CÓ — Phase F, 2026-11-27] Audit log + báo cáo ngày tự động**
    (`audit.py`, `report.py`, lệnh `audit` và `report --save`, xem
    `docs/fund-risk-ops.md` §3–§4): audit log append-only
    `decisions/audit-log.jsonl` (file runtime, đã gitignore), mỗi dòng
    1 JSON `{ts, actor, event, details}`; sự kiện ghi:
    `KILL_SWITCH_ON/OFF`, `FUND_LIMIT_BLOCKED`, `LIVE_CYCLE_STARTED`
    (mỗi chu kỳ), `LIVE_CYCLE_STOPPED` (chỉ khi chu kỳ có giao dịch,
    có lệnh bị chặn, hoặc kill switch đang bật — tránh spam chu kỳ
    HOLD), `REPORT_GENERATED`. Lệnh `audit [--lines N]` in N dòng gần
    nhất, mới nhất lên đầu. Lệnh `report --save PATH` ghi báo cáo ra
    file thay vì in stdout (tự tạo thư mục cha) và thêm 3 mục: trạng
    thái kill switch, giới hạn quỹ (giá trị cấu hình + trạng thái hiện
    tại), 5 dòng audit gần nhất. Lịch chạy tự động (Task Scheduler /
    cron sau phiên) do Phu tạo trên máy live — tool không tự tạo.
36. **[ĐÃ CÓ — Phase E, 2026-11-27] Dashboard web chỉ đọc**
    (`dashboard.py` `build_dashboard_data` / `render_dashboard` /
    `create_server` / `start_dashboard`, xem `docs/dashboard.md`):
    entry point riêng `python -m diamondx10.dashboard` (stdlib
    `http.server`, không framework, không nối CLI), trang duy nhất
    `/` tự làm mới mỗi 60 giây bằng meta refresh; **chỉ đọc — không
    đặt lệnh, không ghi equity-state.json / decisions-log.csv / kho
    lịch sử, không gọi MT5, không tự chạy tín hiệu hay backtest khi
    load trang** (chỉ hiển thị dữ liệu đã có); các mục: vị thế đang
    mở (P&L chưa thực hiện ước tính theo giá đóng nến mới nhất trong
    kho local, không có giá thì "chưa có giá"), vốn hiện tại từng
    desk + toàn quỹ và P&L đã thực hiện theo ngày rút từ dòng CLOSE
    trong log (không bịa đường cong vốn theo ngày vì đường cong
    trong state không kèm ngày), 10 tín hiệu/lệnh gần nhất từ log,
    kết quả backtest gần nhất đọc từ `results/backtest-latest.json`
    (CLI backtest hiện chưa tự lưu file), rủi ro từng desk
    (drawdown so với giới hạn 10% quỹ / cảnh báo 5% desk, số lệnh
    mới + số lần bị chặn hôm nay từ log). Mục thiếu dữ liệu hiện
    "chưa có dữ liệu", file thiếu/hỏng thì trang vẫn trả 200.
    **Chưa có auth nên chỉ bind `127.0.0.1`, KHÔNG bind `0.0.0.0`.**
37. **[ĐÃ CÓ — 2026-11-27] Mẫu hình nến + hỗ trợ/kháng cự offline
    (PTKT)** (`patterns.py` `detect_patterns` / `pattern_summary`,
    xem `docs/analysis-workflow.md`): trên nến OHLC phát hiện
    engulfing tăng/giảm, hammer, shooting star, doji, morning star,
    evening star; pivot swing (N=5 nến mỗi bên) → mức hỗ trợ/kháng cự;
    double top/bottom (2 pivot cách nhau ≥5 nến, giá chênh ≤1%);
    breakout lên trên swing high gần nhất / xuống dưới swing low gần
    nhất. `detect_patterns` trả list `{name, direction, strength 0..1,
    bar_index, time, detail}`; `pattern_summary` trả text ngắn + điểm
    ròng −1..1 (tăng dương). Kết quả gắn vào `generate_signals` qua
    key `"patterns"` / `"pattern_score"` — **chỉ làm bối cảnh, không
    đổi action** (cùng cách đối xử với `"regime"` mục 21).
38. **[ĐÃ CÓ — 2026-11-27] Phân tích cơ bản qua briefing + verdict
    (PTCB)** (`briefing.py` `build_briefing` / `cmd_briefing`,
    `synthesis.py` `validate_verdict` / `save_verdict`, lệnh
    `briefing` / `verdict`, xem `docs/analysis-workflow.md`): trước
    phiên, tool gom giá + tín hiệu kỹ thuật + tin thị trường
    (`run_news`, phân tầng tin cậy mục 26) + macro (nếu có) thành 1
    briefing md+json cho từng desk, ghi rõ người phân tích (forex —
    Yuling Pan, xauusd — Yumi, crypto — Rich, us_securities — Kathy).
    Briefing là **file bàn giao**: Phu gửi file cho Muse trong chat,
    Muse đóng vai nhà phân tích của desk đó và trả về verdict JSON;
    tool không gọi API nào tới Muse (không có API đó). Lệnh `verdict`
    kiểm tra chặt verdict (desk phải có, direction chỉ buy/sell/
    neutral, confidence 0..1, thiếu trường → lỗi sạch) rồi gộp theo
    desk, giữ bản mới nhất mỗi desk, vào
    `decisions/fundamental-verdicts.json` (file runtime, đã gitignore).
    Không có mục `news:` trong config thì `briefing` báo lỗi sạch
    (copy từ `config.example.yaml`).
39. **[ĐÃ CHỐT — Phu duyệt 2026-11-27] Ma trận tổng hợp Yuling (PTKT + PTCB)**
    (`synthesis.py` `synthesize`, lệnh `synthesize`, mục `synthesis:`
    trong `config.example.yaml`, xem `docs/analysis-workflow.md`):
    Yuling là người tổng hợp cuối. Giá trị mặc định đã chốt (chỉnh được trong
    config): PTKT BUY + PTCB buy tin cậy ≥0,6 → MUA size 1,0; tin cậy
    thấp → MUA size 0,5; PTCB neutral → MUA size 0,5; PTCB sell tin
    cậy ≥0,6 → KHÔNG MUA (chặn) size 0; tin cậy thấp → MUA size 0,5
    (cảnh báo). PTKT SELL đối xứng. PTKT HOLD + PTCB bất kỳ → CHỜ
    (mục 40). Verdict thiếu hoặc cũ hơn `verdict_max_age_hours`
    (24 giờ) thì coi như chưa có PTCB mới: size 0,5 kèm cảnh
    báo; `require_fa: false` — thiếu/cũ không chặn (size 0 chỉ khi
    `require_fa: true`).
40. **[ĐÃ CHỐT — 2026-11-27] PTCB một mình không bao giờ tạo lệnh
    vào.** PTKT HOLD thì CHỜ dù PTCB mạnh đến đâu (mục 39). Trong vòng
    live, cổng PTCB chỉ có quyền **chặn**: khi PTCB mâu thuẫn mạnh với
    PTKT (tin cậy ≥ ngưỡng) thì lệnh không được đặt, trả
    `BLOCKED-FA-CONFLICT`, ghi log và gửi cảnh báo chặn Telegram;
    thiếu verdict hoặc verdict cũ thì vòng live vẫn chạy như cũ, chỉ
    ghi rõ `FA: chua co` / `FA: cu` vào kết quả (xem
    `docs/live-loop.md` §5).

41. **[ĐÃ CÓ — 2026-11-27] Chế độ khuyến nghị + nút đặt lệnh Telegram**
    (`pending.py` `PendingOrderStore`, `live.py` bước 7 trong
    `process_symbol`, `listener.py` `run_listener`, lệnh `live` /
    `mt5-trade --recommend-only` + `telegram-listen`, xem
    `docs/live-loop.md` §6): khi `trading.require_confirmation: true`
    (hoặc có `--recommend-only`), tín hiệu BUY/SELL qua hết các cổng
    thì tool KHÔNG đặt lệnh mà tạo lệnh chờ trong
    `decisions/pending-orders.json`, ghi log `RECOMMENDED`, gửi khuyến
    nghị Telegram kèm nút "Place order" / "Ignore". Chỉ khi bấm nút "Place
    order" thì listener mới đặt lệnh DEMO theo đúng thông số đã lưu.
    Chế độ tự động (mặc định) không đổi: lệnh đặt ngay, cảnh báo không
    nút. Dry-run không bao giờ tạo lệnh chờ.
42. **[ĐÃ CHỐT — 2026-11-27] Mô hình bảo mật nút đặt lệnh.**
    Chỉ chat có `telegram.chat_id` trong config mới bấm nút được; chat
    khác bị từ chối ("No permission"). Nút chỉ mang mã lệnh ngắn
    (`ord:<id>` / `skip:<id>`), thông số lệnh luôn lấy từ kho lệnh chờ
    local, không tin dữ liệu từ Telegram. Lệnh chờ chỉ dùng 1 lần.
    Lúc đặt lệnh, kill switch, tài khoản DEMO, ký quỹ và độ lệch giá
    được kiểm tra lại (không dùng kết quả kiểm tra lúc gửi khuyến nghị).
43. **[ĐÃ CHỐT — Phu duyệt 2026-11-27] Hạn lệnh chờ 15 phút + độ lệch giá 1,0%.**
    Lệnh chờ hết hạn sau `telegram.pending_order_ttl_min` (15 phút);
    quá hạn thì nút hết tác dụng. Lúc bấm nút, giá thị trường lệch
    khỏi giá khuyến nghị quá `telegram.max_entry_deviation_pct` (1,0%)
    thì listener tự chối đặt lệnh. Hai số này chỉnh được trong config.
44. **[ĐÃ CHỐT — sua doi 2026-11-27] Giao dien Telegram theo ngon
    ngu da chon (tieng Viet mac dinh hoac tieng Anh); khong con
    tieng Anh bat buoc nhu ban chot 2026-11-27 truoc do.** Muc
    `language:` o cap cao nhat cua `config.yaml` quyet dinh ngon ngu
    (`vi` mac dinh, `en` neu chon — xem quy tac 51): tin khuyen nghi
    (`BUY/SELL RECOMMENDATION (DEMO)` / ban tieng Viet tuong duong),
    tin chan (`ORDER BLOCKED`), tin thu, nut bam
    (`Place <HƯỚNG> <SYMBOL> <lot> lot` / `Ignore` va ban tieng Viet),
    cau tra loi callback (`Order placed`, `No permission`,
    `Order expired`, `Order not found`, `Kill switch is ON`,
    `Not a demo account`, `Insufficient margin`,
    `Price moved too far from recommendation`, `Order failed: ...`,
    `Ignored`) va tin nhan da sua (`ORDER PLACED — ticket #X`,
    `Ignored.`, `Order could not be placed: ...`) deu theo ngon ngu
    da chon. **[SUPERSEDED 2026-11-28 — xem quy tac 51, 67]:** cau
    'CLI/console/log van tieng Viet khong dau' khong con dung cho
    terminal (bay gio dich theo `language:`); chi noi dung log van
    tieng Viet khong dau. Ly do noi bo cua kho lenh cho
    (`pending.py`: `khong tim thay lenh` / `lenh da het han` / `lenh
    da duoc xu ly`) giu nguyen tieng Viet khong dau, chi dich sang
    ngon ngu da chon tai bien Telegram (`listener.py`).
45. **[ĐÃ CÓ — 2026-11-27] Tu dong hoa trinh duyet cho khau ban giao
    PTCB** (`muse_browser.py` `send_briefing`, lenh `muse-send` /
    `briefing --send`, xem `docs/muse-browser.md`): dx10 dieu khien
    cua so Chromium qua Playwright de gui file briefing vao chat
    Muse (muse.ai), thay cho viec Phu gui file bang tay (muc 38).
    Playwright la phu thuoc tu chon (opt-in): cai bang lenh
    `muse-setup` (`pip install playwright` + `playwright install
    chromium`), KHONG nam trong luong mac dinh cua `quickstart.py`.
    dx10 la CLI khong co GUI — "mo trinh duyet" nghia la dx10 khoi
    dong va dieu khien 1 cua so Chromium rieng o che do headed
    (`muse.headless: false`) de user nhin thay; dang nhap Muse lam
    bang tay 1 lan trong cua so do, phien dang nhap luu local o
    `muse.profile_dir` (mac dinh `data/muse-profile`, file runtime
    da gitignore). Tool khong hoi, khong nhan, khong luu mat khau
    Muse; khong co token hay chat ID trong config (muc `muse:` chi
    co `chat_url`, `profile_dir`, `headless`, `wait_min`).
46. **[ĐÃ CHỐT — 2026-11-27] Trich xuat verdict tu dong chi la
    best-effort; hong thi nap tay, khong bao gio luu verdict chua
    kiem tra** (`muse_browser.py` `wait_for_verdict`, xem
    `docs/muse-browser.md` §4): sau khi gui briefing, tool dinh ky
    doc tin nhan tro ly moi trong chat, lay khoi ```json cuoi cung,
    kiem tra bang `synthesis.validate_verdict` (cung ham kiem tra
    nhu lenh `verdict --file`) roi moi luu vao
    `decisions/fundamental-verdicts.json`. Doc DOM la best-effort:
    neu muse.ai doi giao dien thi viec doc (hoac gui) co the hong
    ma khong bao truoc. Moi truong hop that bai — gui loi, het gio
    doi (`muse.wait_min`, mac dinh 10 phut), verdict khong hop le —
    thi lenh thoat 1 va fallback la nap tay bang `verdict --file`;
    verdict khong hop le bi loai, khong ghi vao file. Ma thoat 0
    chi khi verdict da luu, hoac `--no-wait` va file da gui thanh cong.
47. **[ĐÃ CÓ — 2026-11-27] Web UI quan ly giao dich — React + FastAPI,
    chi chay localhost** (`webui/` + `src/diamondx10/webapi.py`, xem
    `docs/web-ui.md`): giao dien web chay tren
    `http://127.0.0.1:8000`, frontend React + Vite + TypeScript build
    ra `src/diamondx10/static/` va duoc FastAPI phuc vu o `/`, API
    JSON o `/api/*`. Chay bang `python -m diamondx10.webapi
    [--port 8000] [--host 127.0.0.1]`. Mac dinh chi bind 127.0.0.1
    (localhost), khong co auth — cung ranh gioi bao mat nhu dashboard
    chi doc (`dashboard.py`): khong mo port ra ngoai, khong bind
    0.0.0.0. Backend quan ly vong live va `telegram-listen` duoi dang
    tien trinh con (subprocess), bat/tat duoc tu UI.
48. **[ĐÃ CHỐT — 2026-11-27] Hanh dong tu UI dung lai dung ham kiem tra
    cua backend — khong co duong tat.** Dat lenh tu UI
    (`POST /api/pending/{id}/place`) chay dung cac buoc kiem tra nhu
    nut Telegram (`listener.py`): kill switch TAT, tai khoan DEMO, du
    ky quy, gia thi truong lech khoi gia khuyen nghi <= 1,0% (quy tac
    43). Kill switch la cung 1 file CLI dung
    (`decisions/kill-switch.json`, `killswitch.py`): bat/tat tu UI hay
    tu CLI deu co hieu luc ngay cho ca hai. UI khong tu dat lenh live,
    khong bo qua cong nao — no chi la mat truoc cua cung backend CLI.
49. **[ĐÃ CÓ — 2026-11-27] Chu ky PTCB tu dong qua `muse-auto` +
    Task Scheduler** (`muse_auto.py` `cmd_muse_auto`, lenh
    `muse-auto`, xem `docs/muse-browser.md` §8): moi desk chay dung
    1 duong — tao briefing bang `build_briefing` (chung code voi
    lenh `briefing`), gui bang `send_briefing`, doi verdict bang
    `wait_for_verdict` (toi da `muse.wait_min`, mac dinh 10 phut),
    khong lap lai logic gui/doi. Chay dinh ky mac dinh **headless**
    (Task Scheduler khong co desktop tuong tac); dang nhap lan dau
    van lam bang tay headed 1 lan (muc 45) — cung profile luu san
    chay duoc ca headed lan headless. Ma thoat: **0 khi tat ca
    briefing da gui** — thieu verdict / het gio doi chi la CANH BAO,
    vong live van dung verdict cu, khong bao gio bi chan vi thieu
    verdict moi; **1 khi bat ky lenh gui nao that bai** (loi trinh
    duyet, chua dang nhap, khong tim thay composer, khong tao duoc
    briefing). Het phien dang nhap (khong tim thay composer — co
    `session_expired` trong ket qua gui) thi gui them canh bao
    Telegram theo ngon ngu da chon (quy tac 44, 51) de Phu dang nhap
    lai bang tay; loi Telegram la best-effort, khong bao gio che mat
    loi goc.
    Sau moi lan chay ghi `decisions/fa-cycle-state.json`
    (`started_utc` + tung desk `{sent, verdict_stored, reason}`,
    khong chua token hay du lieu phien, file runtime da gitignore)
    de web UI hien thi trang thai lan chay cuoi. Khong bao gio luu
    verdict chua kiem tra (muc 46).
50. **[ĐÃ CÓ — 2026-11-27] Symbol tren server Exness Trial co hau to
    "m"; ten chuan giu noi bo, chi bien MT5 moi dich**
    (`data/mt5_feed.py` `resolve_mt5_symbol` / `build_symbol_map`,
    `mt5.symbol_suffix` trong `config.example.yaml`, xem
    `docs/mt5-demo.md` §4b): server Trial them "m" vao moi symbol
    (EURUSD -> EURUSDm), server Real thi khong; hau to suy ra tu ten
    server ("Trial" -> "m", "Real" -> "", khong ro -> ""), mac dinh
    `mt5.symbol_suffix: "auto"`, ghi de bang `"m"` hoac `""`. Ten
    chuan (EURUSD...) giu nguyen trong config, decisions log, tong
    hop, briefing, Telegram va bao cao; chi cac loi goi MT5 moi dung
    ten broker. Bang anh xa chuan -> broker lap sau khi dang nhap,
    thu `[ten co hau to, ten chuan]` qua `symbol_info`, ten nao co
    tren server thi dung; ca hai ten deu khong co thi bao loi neu ro
    ca hai ten da thu + server.
51. **[ĐÃ CÓ — 2026-11-27] Giao dien song ngu Anh/Viet, co lua chon
    cua user — mac dinh tieng Viet** (`i18n.py` `get_language` /
    bo dich, `webapi.py` `GET/POST /api/language`, xem
    `docs/web-ui.md` §7): moi giao dien deu ho tro tieng Anh VA
    tieng Viet, user chon 1 lan bang nut doi ngon ngu tren web UI
    (hoac sua truc tiep khoa `language:` o cap cao nhat cua
    `config.yaml` local, gia tri `vi` | `en`, mac dinh `vi` khi
    thieu/sai). Lua chon chay theo ca 3 noi: **web UI** (nhan, tab),
    **Telegram** (tin khuyen nghi/chan/thu, nut bam, cau tra loi
    callback — quy tac 44), **briefing** (noi dung briefing tao ra
    bang ngon ngu da chon — xem `docs/analysis-workflow.md`).
    Web UI doc lai config moi request nen doi ngon ngu co hieu luc
    ngay, khong can khoi dong lai server; tab Muse tao/gui briefing
    cung doc config luc goi nen dung ngon ngu hien tai. **Khong
    dich:** noi dung bai bao goc trong kho tin giu nguyen ngon ngu
    goc; **nhan tieng Viet tren web UI co dau day du; output
    terminal theo ngon ngu da chon (quy tac 67).**
    **[SUPERSEDED 2026-11-28 — quy tac 67]:** cau cu
    'CLI/console/log van tieng Viet khong dau' khong con dung cho
    terminal — CLI/console bay gio dich theo `language:` (vi co dau
    day du / en); chi NOI DUNG LOG (decisions-log.csv, ly do noi bo)
    van tieng Viet khong dau.
    **[SUPERSEDED 2026-11-29 — quy tac 68]:** toan bo quy tac nay
    khong con dung — mac dinh bay gio la tieng Anh; tieng Viet chi
    co tren web UI (nut VI | EN); Telegram + briefing + terminal
    LUON tieng Anh; xem quy tac 68.
52. **[ĐÃ CÓ — 2026-11-27] Trang chu web UI hien tin doi da phan
    tich, kem nhan dinh theo tung desk** (`webapi.py`
    `GET /api/team-news`, xem `docs/web-ui.md` §7): 1 endpoint gop
    tra `{items, verdicts, briefings}` — `items`: bai tin moi nhat
    moi desk tu kho tin (`data/news.py` `NewsStore`: `title`,
    `source`, `tier` 1/2/3, `desk`, `analyst`, `time`,
    `briefing_url` tro toi briefing moi nhat cua desk do, null neu
    chua co); `verdicts`: nhan dinh PTCB moi nhat moi desk
    (`{direction, confidence}` hoac null neu chua co, tu kho
    `decisions/fundamental-verdicts.json`); `briefings`: file
    briefing moi nhat moi desk (`{desk, file, time}`). Thieu du lieu
    thi tra list rong / null, khong bao gio traceback.
53. **[ĐÃ CÓ — 2026-11-27] Bai dang phan tich: moi bai deu mang 1
    ket luan; BUY/SELL thi gui tom tat qua Telegram, NEUTRAL thi
    khong gui** (`posts.py` `PostStore`, `telegram.py`
    `format_post_summary`, xem `docs/web-ui.md` §8,
    `docs/analysis-workflow.md` §3): moi bai dang tren feed trang
    chu deu co `action` BUY | SELL | NEUTRAL — khong co bai dang
    nao khong co ket luan. Bai BUY/SELL moi duoc dang thi gui 1 tin
    tom tat qua Telegram (chi khi `telegram.enabled: true`): tieu
    de + symbol + ket luan, desk + analyst, entry/SL/TP (neu co),
    do tin cay, tom tat; tin chi la thong tin — khong nut dat lenh,
    khong tao lenh cho. Bai NEUTRAL khong gui gi. Gui loi chi in
    canh bao, khong bao gio lam hong viec dang bai. Vong live
    KHONG dang bai va KHONG gui tom tat bai dang — 2 duong Telegram
    (khuyen nghi live, tom tat bai phan tich) tach biet, khong co
    double-send (xem `docs/live-loop.md` §4).
55. **[ĐÃ CÓ — 2026-11-27] Dang nhap web UI bang OTP Telegram:
    ma 6 so, hieu luc 60 giay, phien chi trong bo nho, tat server
    la dang xuat** (`src/diamondx10/webauth.py`,
    `src/diamondx10/webapi.py` `/api/auth/*`, xem `docs/web-ui.md`
    §9): mo web UI gap man hinh dang nhap truoc; ma OTP 6 so
    (`secrets`, co so 0 o dau) gui qua Telegram bot ve chat da cau
    hinh, hieu luc 60 giay, dung 1 lan, nhap sai toi da 5 lan thi
    ma bi huy, gui lai thi ma cu het hieu luc, gui qua nhanh thi
    chan ~15 giay (429 + `retry_after`). Telegram chua cau hinh
    hoac gui loi thi in ma ra stdout cua terminal chay server
    (fallback "terminal") de giao dien khong bi khoa. Phien la
    cookie httpOnly `dx10_session` (SameSite=Lax, Path=/,
    Max-Age 30 ngay) + token luu trong dict bo nho server
    (`secrets.token_urlsafe(32)`); khoi dong lai server thi het
    phien — tat server/host la dang xuat; ngoai ra co nut Dang xuat
    o header (huy phien server + xoa cookie). Moi `/api/*` (tru
    `/api/auth/request-otp`, `/api/auth/verify-otp`,
    `/api/auth/status`) doi cookie hop le, khong thi 401 JSON;
    trang tinh van mo duoc de hien man hinh dang nhap. OTP va
    token khong bao gio ghi file/log hay tra ve trong response.
56. **[ĐÃ CÓ — 2026-11-27] Tab Quan ly tren web: nut bat dau
    chay + xem log terminal truc tiep** (`webui/src/components/
    Manager.tsx`, `LogViewer.tsx`, `src/diamondx10/procman.py`,
    `src/diamondx10/webapi.py` `/api/logs`, `/api/diagnostics`,
    `/api/telegram-test`, xem `docs/web-ui.md` §9): sau khi dang
    nhap, tab Quan ly la trang chinh — the trang thai (MT5, Live,
    Listener, Telegram, kill switch, von quy) + nut Bat/Tat Live
    che do recommend, Bat/Tat Telegram listener, Chay kiem tra he
    thong (`test_run.py` che do an toan, khong dat lenh), Gui tin
    Telegram thu, bat/tat kill switch. Khung terminal trong tab
    Quan ly hien log cua tien trinh duoc quan ly (live / listener
    / diagnostics): stdout+stderr gom theo dong vao vong dem bo
    nho (~500 dong / tien trinh, khong ghi file), poll
    `GET /api/logs?process=...&after=...` moi ~2 giay, hien ~200
    dong moi nhat + dong trang thai (dang chay / da dung, gio bat
    dau, ma thoat). Khong co thanh tien do phan tich buoc o v1 —
    dong log tho la nguon that.
57. **[ĐÃ CÓ — 2026-11-27] Nut Khoi dong tat ca (START ALL) tren
    tab Quan ly + ly do Manager dich theo ngon ngu**
    (`webui/src/components/Manager.tsx`, `webui/src/api.ts`,
    `src/diamondx10/webapi.py` `/api/start-all`,
    `src/diamondx10/procman.py`, `src/diamondx10/i18n.py`,
    xem `docs/web-ui.md` §9): nut **Khoi dong tat ca (Live +
    Listener)** o dau muc Dieu khien goi `POST /api/start-all`
    — khoi dong ca vong Live (che do recommend, desk forex) va
    Telegram listener trong 1 lan bam, qua dung helper
    `_start_proc` nhu nut rieng; moi thanh phan khoi dong doc
    lap (1 cai loi thi cai kia van thu), tra ve
    `{"live": {"ok","reason"}, "listener": {"ok","reason"}}`,
    giao dien hien ca hai ly do. Goi lai khi da chay la
    idempotent: thanh phan da chay tra `ok: true` (ly do "dang
    chay"), khong khoi dong lai, van 200. Moi ly do tra ve cho
    tab Quan ly (khoi dong / da chay / loi spawn / thoat ngay,
    che do live sai, log sai ten tien trinh, kill switch sai
    truong, telegram-test) deu dich theo ngon ngu dang chon
    (VI | EN, theo `language:` trong config, mac dinh `vi`):
    tieng Viet co dau day du, tieng Anh dich het, khong con
    manh tieng Viet khong dau trong ban tieng Anh; ten tien
    trinh hien thi cung duoc dich qua
    `i18n.proc_display_name`, chi tiet ky thuat giu nguyen
    dang goc.
58. **[ĐÃ CÓ — 2026-11-27] Tin tuc len feed trang chu + phan tich
    tac dong tung tin + chuan kich hoat Telegram** (`src/diamondx10/
    newsfeed.py`, `src/diamondx10/webapi.py` `GET /api/news-cards`,
    `webui/src/components/Feed.tsx`, `webui/src/api.ts`,
    xem `docs/web-ui.md` §7–8, `docs/live-loop.md` §4): the tin
    (news card) luu o `decisions/news-cards.json` (file runtime, da
    gitignore) — 1 bai bao chi co 1 the (dedupe theo id); moi the co
    `impact` la nhan dinh tac dong cua Muse cho chinh tin do
    (direction buy/sell/neutral, confidence, affected_symbol,
    summary) hoac `null` khi chua co phan tich. Feed trang chu
    tron bai dang phan tich va the tin vao 1 dong thoi gian, moi
    nhat len dau (tron theo `created_utc`); the tin hien tieu de
    (link ra nguon, mo tab moi), nguon, thoi gian tuong doi, nhan
    tier (1 chinh thong / 2 bao chi / 3 ro ri — chua xac minh),
    desk + analyst, va phan tich tac dong nhu 1 comment ben duoi
    (huong + symbol chiu tac dong + do tin cay + tom tat cach tin
    tac dong); chua co impact thi hien "dang cho phan tich tac
    dong". Muc "Tin team da phan tich" rieng biet o trang chu da
    bo — khong con 2 danh sach tin canh tranh nhau (endpoint cu
    `GET /api/team-news` van con de tuong thich). **Chuan kich
    hoat Telegram (da chot 2026-11-27):** 1 tin chi kich hoat
    khuyen nghi Telegram khi verdict tac dong cua no la buy/sell
    voi do tin cay >= 0.6, tin thuoc tier 1 hoac 2, VA tong hop
    Yuling cua desk dong thuan (quy tac 40: PTCB mot minh khong
    tao lenh); tin tier 3 (ro ri) KHONG BAO GIO kich hoat
    Telegram mot minh. Telegram chi gui qua duong dang bai hien
    co (`synthesize --publish` / `POST /api/publish`) — module
    the tin khong goi Telegram truc tiep.
59. **[ĐÃ CÓ — 2026-11-27] Che do TEST cho tin tuc (news.test_mode)**
    (`src/diamondx10/newsfeed.py` `is_test_mode` / `news_qualifies`,
    `src/diamondx10/posts.py`, `src/diamondx10/webapi.py`
    `GET|POST /api/news-test-mode`, `webui/src/components/Manager.tsx`,
    xem `docs/web-ui.md` §7–9): co `news.test_mode` trong config
    (mac dinh false; bat tam 1 lan ma khong doi config:
    `synthesize --publish --test-mode`). Bat len thi MOI tin co
    verdict tac dong buy/sell deu duoc dang bai + gui khuyen nghi
    Telegram, bo qua nguong tin cay 0.6 / dong thuan tong hop /
    loai tier — bai test luon ghi `"test_mode": true` len bai dang
    (feed hien badge [TEST]) va tin Telegram luon co tien to
    "[TEST] ", khong bao gio nham voi khuyen nghi that. Toggle o
    tab Quan ly (GET gia tri hien tai, POST de doi, luu vao
    config.yaml local theo kieu sua theo dong nhu endpoint
    language; config.yaml thieu thi 404, khong tu tao file).
60. **[ĐÃ CÓ — 2026-11-27] Tu dong lay tin dinh ky (auto-fetch)**
    (`src/diamondx10/webapi.py` `_fetch_news_once` /
    `_auto_fetch_loop` / `GET|POST /api/news-auto-fetch`,
    `POST /api/news-fetch`, `webui/src/components/News.tsx`,
    xem `docs/web-ui.md` §7): co `news.auto_fetch_enabled`
    (mac dinh false) + `news.auto_fetch_interval_min` (mac dinh 5,
    kep 1–60 phut). Vong nen (daemon thread trong server, khong
    phu thuoc trinh duyet — dong trinh duyet van lay tin) doc
    config moi luot: bat thi lay tin ngay 1 luot roi cu moi
    interval lai lay (dung chung ham lay tin + dang the voi nut
    "Tai tin ngay"); tat thi cho 5 giay roi doc lai config.
    Trang thai hien o tab Tin tuc: bat/tat, khoang thoi gian,
    lan lay gan nhat, lan lay tiep theo. Lay tin chi lay + dang
    the (dedupe MD5 + dedupe id — lay lai cung tin khong tao the
    trung); the moi o trang thai "dang cho phan tich" den khi
    verdict ve qua chu ky briefing/verdict (muse-auto). Vong tu
    dong KHONG BAO GIO gui Telegram va khong tu kich hoat gui
    briefing cho Muse — Telegram chi di qua duong dang bai /
    verdict hien co (chuan 0.6, quy tac 58; che do TEST thi moi
    tin deu danh dau [TEST], quy tac 59).
61. **[ĐÃ CÓ — 2026-11-27] Tham so TA rieng theo symbol
    (bang `strategy.per_symbol`)** (`strategies/registry.py`
    `resolve_strategy_params`, `strategies/base.py` gate
    ADX/ATR%, xem `docs/per-symbol-ta.md`): quy tac tin hieu
    chung (muc 4) khong doi — chi tinh chinh con so theo
    symbol, thu tu uu tien mac dinh < chung < desk < symbol.
    Bang da chot trong `config.example.yaml`: EURUSD SMA 8/21
    + ADX >= 20; XAUUSD SMA 10/30, RSI 55–75/25–45, cuc doan
    85/15, SL 2,0 x ATR, TP 1,5 x, ADX >= 30; BTCUSD SMA 9/21,
    RSI 55–75/25–45, cuc doan 85/15, SL 2,0 x ATR, ADX >= 25;
    ETHUSD giong BTC nhung TP 1,5 x; BNBUSD SMA 10/30,
    ADX >= 20; AMD SMA 8/21, RSI 55–75/25–45, cuc doan 85/15,
    ADX >= 20; NVDA SMA 9/21, RSI 55–75/25–45, cuc doan 85/15,
    SL 2,0 x ATR, ADX >= 25; INTC SMA 10/30, chi mua duoi RSI
    65 / chi ban tren RSI 35, SL 2,0 x ATR, TP 1,5 x,
    ADX >= 20. (CDNS/SNPS ra khoi danh muc 2026-11-29 — khong co tren Exness-MT5Trial6.)
    Hai gate moi theo tham so, ap truoc khi tra BUY/SELL:
    `adx_min` > 0 thi ADX(14) < `adx_min` → HOLD; `min_atr_pct`
    > 0 thi ATR(14)/gia < `min_atr_pct` → HOLD; gia tri 0
    nghia la gate tat (hanh vi cu); ADX khong tinh duoc thi
    gate cho qua. **Honest limit:** bang nay la diem xuat
    phat theo tai lieu / thuc hanh, KHONG phai bang chung sinh
    loi; nguong `min_atr_pct` va gate ADX lay tu khoang dien
    hinh da cong bo, chua kiem chung tren chinh symbol cua
    dx10. Kiem chung that can backfill MT5 tren Windows +
    walk-forward compare/sweep xep hang OOS, ~50–100 lenh/
    symbol; neu walk-forward cho thay mac dinh chung thang
    ghi de rieng symbol thi GIU MAC DINH.
62. **[ĐÃ CÓ — 2026-11-27] Mo hinh quy tac cung / quy tac mem
    cho TA** (`strategies/soft_rules.py`, xem
    `docs/per-symbol-ta.md` §3–§4): **quy tac cung (hard
    rules)** — rui ro/von/drawdown, kill switch/demo-only/
    gioi han lenh, `no_trade_events`, PTCB/tong hop Yuling,
    lenh cho Telegram (danh sach khoa day du trong
    `HARD_RULE_KEYS`) — khong bao gio ghi de duoc tu muc
    `strategy:`; gap khoa cung o bat ky cap nao duoi
    `strategy:` thi bao loi LOUD ngay luc load config va luc
    resolve, neu ro ten khoa. **Quy tac mem (soft rules)** —
    danh sach `strategy.soft_rules`, moi rule co `name` duy
    nhat, `scope` tuy chon (bo qua = moi symbol, hoac
    `{desk: ...}`, hoac `{symbol: ...}`), `condition` v1
    (`rsi_range`, `sma_cross`, `adx_min`/`adx_max`,
    `atr_pct_min`/`atr_pct_max`, `pattern`), `effect`
    `block` / `require` / `{type: scale, factor: 0<x<=1}`.
    Soft rule chi duoc: chan tin hieu BUY/SELL thanh HOLD,
    hoac giam size (khong bao gio tang size, khong doi % rui
    ro, khong bo qua bat ky gate cung nao, khong tao lenh khi
    PTKT la HOLD). Danh gia o 1 diem duy nhat
    (`Strategy.signal` qua `_apply_soft_rules` — Donchian
    dung chung) nen live, backtest, compare/sweep va signals
    deu thay soft rule; size sau scale nam trong
    `levels["size_scale"]`, live nhan volume theo do (lam
    tron xuong buoc 0,01 lot; volume truyen tay khong bi
    scale), backtest nhan units theo do. Rule go sai bao loi
    LOUD luc resolve (loai condition khong biet, vuot khoang,
    trung ten, scope sai, `factor` ngoai (0, 1], khoa khong
    biet, khoa cung lan trong rule) — khong bao gio lang le
    khong lam gi. **Khong co** condition cua so thoi gian /
    phien o v1 (bar time khong phai moc dang tin cay chung);
    loc phien / earnings blackout van dung co che cung
    `no_trade_events`.
63. **[ĐÃ CÓ — 2026-11-27] Vong hoc TA: ghi lai — cham diem —
    xem xet — de xuat — kiem dinh OOS, khong bao gio tu ap**
    (`src/diamondx10/outcomes.py`, `evaluator.py`, `ta_review.py`,
    lenh `evaluate-signals` / `ta-review`, xem
    `docs/ta-learning-loop.md`): moi khuyen nghi BUY/SELL vuot
    qua moi gate (TRADED hoac RECOMMENDED) duoc ghi 1 dong JSON
    vao `decisions/signal-outcomes.jsonl` kem day du boi canh
    (RSI/SMA/ATR/regime/ADX/mau hinh/tham so da resolve/soft rule
    da kich hoat/PTCB/`params_hash`); `evaluate-signals` cham
    tung ban ghi bang nen M15 that trong kho lich su (khong goi
    MT5 live, khong dung gia mo phong): TP cham truoc la win, SL
    cham truoc la loss, het `learning.outcome_window_bars` nen
    (mac dinh 96 nen M15 = 24 gio) ma khong cham cai nao la timeout
    (cham bang loi/nhuan luc dong cua so), kem `bars_held` / MFE /
    MAE / `ret`, ghi vao
    `decisions/signal-outcomes-evaluated.jsonl`; `ta-review` tong
    ket theo symbol / chien luoc / soft rule / PTCB / regime, lat
    cat nao duoi `learning.min_sample_for_proposal` mau (mac dinh
    20) thi bao "chua du mau" va khong de xuat gi, de xuat ghi vao
    `decisions/ta-tuning-proposals-<YYYYMMDD-HHMM>.yaml` voi
    `validated: false` cho den khi thang walk-forward OOS; de xuat
    chi ap bang `ta-review --apply <file>` co xac nhan go chu
    "APPLY" cua Phu — vong hoc khong tu doi bat ky tham so nao.
    **Kiem chung end-to-end:** `tests/test_learning_loop_e2e.py`
    (4 ban ghi gia: win + loss + timeout, de xuat `validated:
    false` khi chua co lich su OOS).
64. **[ĐÃ CÓ — 2026-11-27] Phan tich ky thuat da khung thoi gian
    (HTF trend + M15 entry)** (`src/diamondx10/multitimeframe.py`,
    `src/diamondx10/data/multitimeframe.py`, xem
    `docs/multi-timeframe-ta.md`): stack v1 xu huong H1 + entry M15
    (timing M5 NGOAI v1, H4 NGOAI v1); khung cao hon dat huong cho
    phep — tin hieu M15 nguoc xu huong H1 manh (SMA nhanh > SMA cham
    + ADX(14) >= `timeframes.htf_adx_min`, mac dinh 20) thanh HOLD
    (levels None, ghi chu HTF trong reason); trend trung lap thi cho
    phep; ADX H1 thap / thieu du lieu H1 thi loc KHONG ap dung — tin
    hieu M15 chay tiep kem ghi chu, khong bao gio crash chu ky. Do
    dai SMA cua trend lay tu tham so per-symbol da resolve (ghi de
    qua `strategy.per_symbol` nhu cu, khong co he ghi de rieng).
    Boi canh HTF (`timeframe/direction/adx/trusted/agreement`) ghi
    vao outcome log de `ta-review` lat cat theo dong thuan HTF.
    Backtest/compare/sweep doc bar trend tu kho lich su khi co;
    thieu bar trend thi chay M15-only kem canh bao. Thieu muc
    `timeframes:` trong config thi M15-only nhu cu. **Honest limit:**
    loc giam so lenh va co the bo lo dao chieu dung — chua kiem chung
    tren thi truong that; can walk-forward theo tung symbol (co loc /
    khong loc, OOS) truoc khi tin, neu khong cai thien expectancy thi
    tat loc.
65. **[ĐÃ CÓ — 2026-11-28] Mo hinh AI outcome offline — chinh tham
    so TA tu log, khong tao tin hieu** (`src/diamondx10/ai/`,
    `src/diamondx10/ai/live_hook.py`, lenh `ai-setup` / `ai-train` /
    `ai-tune`, xem `docs/ai-ta-model.md`): mo hinh GRU PyTorch thuan
    (2 lop, hidden 64, dropout 0.2, head 3 logits) hoc P(ket qua lenh
    | context thi truong, tham so TA) — dau ra P(tp_first) /
    P(sl_first) / P(timeout), KHONG co head du doan huong rieng;
    input 61 cot = 48 feature context (v4, co boi canh H1 + macro
    cross-asset + regime + phien) + 13 tham so TA, cua so
    32 bar M15; nhan TP/SL-first tren 96 bar M15 sau diem vao. Vong
    chinh: `ai-tune` lay mau counterfactual (bien doi mot tham so mot
    luc) -> xep hang ung vien theo win rate du doan -> kiem dinh OOS
    walk-forward that -> de xuat ghi ra YAML dang
    strategy.per_symbol / soft_rules bang ham write_proposals cua
    ta-review; de xuat chi ap bang `ta-review --apply <file>` (go chu
    APPLY) — KHONG BAO GIO tu ap. File mo hinh moi chi thay file live
    khi win rate OOS thang ca baseline quy tac va mo hinh live hien
    co. Tich hop live: du doan chi la BOI CANH mac dinh
    (`ai_win_prob` / `ai_probs` / `ai_model_version` gan vao tin
    hieu + outcome log); chan lenh theo AI chi khi Phu bat tay
    `ai.block_on_low_win_prob: true` trong config (BAT tu v33,
    nguong `ai.min_win_prob` 0.50 — xem muc 73) — chan dat SAU moi gate
    cung, truoc khi dat lenh, thanh BLOCKED-AI-LOW-WIN-PROB. AI
    khong bao gio vuot gate cung, dat lenh, doi size/risk, hay ghi
    de ma tran TA+FA (muc 39-40, 61-63). Thieu / het han (qua
    `ai.max_age_days`, mac dinh 90 ngay) / hong mo hinh, chua cai
    torch, khong du bar (can 81 bar M15) thi live chay tiep khong
    co AI, chi canh bao 1 lan, khong bao gio crash. Train la tac vu
    offline theo lich (de xuat hang tuan, Chu nhat 22:00 ICT),
    KHONG phai theo tung nen; mo hinh live chi doc file .pt da
    train. **Honest limit:** mang neural khong dam bao khuyen nghi
    tot hon — OOS la bang chung duy nhat; mau nho thi overfit
    (chua du mau thi khong de xuat); AI chinh mo hinh TA tu du lieu
    log, khong thay the mo hinh TA hay cac gate cung. Chua kiem
    chung tren thi truong that (can may Windows co MT5 demo).
66. **[ĐÃ CÓ — 2026-11-28] Rui ro danh muc — VaR co tinh tuong quan
    + Monte Carlo + stress test** (`src/diamondx10/portfolio_risk.py`,
    lenh `portfolio-risk`, xem `docs/portfolio-risk.md`): VaR 1 ngay co
    tinh tuong quan giua cac vi the mo (tham so z 1.645/2.33 + lich su +
    Monte Carlo Cholesky 10.000 path, seed co dinh, chan troi 1 ngay qua
    scale sqrt(96) tu return M15); component VaR phan bo Euler theo
    symbol/desk (cong dung bang VaR danh muc); stress scenario dinh
    nghia bang YAML (`risk.stress_scenarios`, 7 kich ban mac dinh +
    ngay te nhat lich su); gioi han VaR `risk.portfolio_var_limit_pct`
    mac dinh 2.0% von quy (200 USD tren 10.000 USD) — vuot thi bao cao
    + canh bao Telegram (co `--alert`), KHONG phai cong chan trong vong
    live. Chi bao cao + canh bao o v1. **Honest limit:** VaR khong phai
    bao dam; Monte Carlo chuan danh gia thap duoi beo (nhat la crypto);
    tuong quan tang vot khi khung hoang (stress scenario bu cho); scale
    sqrt(96) phong dai vol ngay cua FX/co phieu; so tren du lieu mo
    phong khong co y nghia — can backfill >=90 ngay that moi tin. Chua
    kiem chung tren thi truong that (can may Windows co MT5 demo).
67. **[ĐÃ CÓ — 2026-11-28; SỬA ĐỔI 2026-11-29 — quy tac 68]
    Output terminal LUON tieng Anh** (`i18n.py` `term()` /
    `tprint()` + khoa `term.*`, xem `docs/live-loop.md` §4,
    `docs/web-ui.md` §7): moi dong in ra terminal cua live / CLI /
    listener / muse-auto / quickstart / test_run / bao cao ngay deu
    bang tieng Anh — `__main__.py` ep cfg["language"] = "en" sau khi
    load config; co `--lang vi|en` da bi bo. Muc `language:` o cap
    cao nhat cua `config.yaml` bay gio chi la ngon ngu cua web UI
    (mac dinh `en`, doi bang nut VI | EN). Ma trang thai khong dich
    va giong nhau o ca 2 ngon ngu:
    `TRADED` / `RECOMMENDED` / `BLOCKED-*` / `CLOSE` trong decisions
    log + bao cao, `PASS` / `FAIL` / `SKIP` trong log test_run. So
    khoa that (cap nhat v23): `term.*` 433 khoa / ngon ngu (live 38,
    cli 120, listener 20, muse 53, quickstart 98, testrun 69,
    report 35); tong khoa i18n 522 / ngon ngu. **Honest limit:** chi
    template term.* duoc dich — noi dung du lieu van giu nguyen ngon
    ngu goc:
    dict tin hieu in nguyen (`Signal:` / `Tín hiệu:`) mang ly do
    chien luoc + chi tiet pattern tieng Viet khong dau, ly do cung
    trong live.py (`Kill switch dang bat ...`) chen vao template
    BLOCKED: da dich, va canh bao AI 1 lan trong ai/live_hook.py
    (`Canh bao AI ...`) in thang bang print. Sua cac cho nay can
    them khoa term.* cho ly do chien luoc + live_hook + live.py —
    chua lam (test khang dinh hanh vi hien tai trong
    tests/test_terminal_i18n.py). Chua kiem chung tren may Windows
    co MT5 demo.

68. **[ĐÃ CÓ — 2026-11-29] Chinh sach ngon ngu: tieng Anh mac dinh
    cho moi thu; tieng Viet chi co tren web UI** (thay the quy tac
    51 ve lua chon ngon ngu + sua doi quy tac 67): mac dinh la
    tieng Anh cho tat ca giao dien, ke ca tin nhan den Telegram.
    Tieng Viet chi xuat hien tren web UI, co dau day du, khi user
    gat nut VI | EN (luu vao khoa `language:` o cap cao nhat cua
    `config.yaml` local, mac dinh `en` khi thieu/sai; `GET/POST
    /api/language`). Output cua tool LUON tieng Anh bat ke web UI
    dang de ngon ngu nao: terminal / CLI / listener / muse-auto /
    quickstart / test_run / bao cao ngay (`__main__.py` ep
    cfg["language"] = "en" sau khi load config; co `--lang` da bi
    bo), tin Telegram (khuyen nghi / chan / thu / OTP / canh bao
    het phien Muse — ke ca OTP dang nhap web UI, vi kenh nhan la
    Telegram), briefing gui Muse. Ly do Manager (tab Quan ly) +
    nhan web UI van dich theo nut VI | EN. **Khong dich:** noi dung
    du lieu goc — dict tin hieu, ly do chien luoc, ly do tong hop
    Yuling, noi dung bai bao — giu nguyen ngon ngu goc (xem honest
    limit o quy tac 67).

69. **[ĐÃ CÓ — 2026-11-29] Chi khuyen nghi trong gio giao dich duoc
    — gate thi truong dong theo tuoi tick** (live.py
    `process_symbol` gate 1b, hang so
    `MARKET_CLOSED_TICK_STALE_SECONDS = 1800`): neu khong co tick
    moi nao cua symbol trong 30 phut thi coi nhu thi truong dong
    (cuoi tuan / ngay le / feed dung) — tra HELD lang le nhu HOLD:
    khong ghi decisions log, khong gui Telegram, khong ghi audit
    (tranh spam moi 15 phut suot cuoi tuan). Kiem tra bang tuoi cua
    tick moi nhat `symbol_info_tick().time` (epoch UTC), khong dung
    bang lich co dinh vi moi symbol co gio rieng: crypto chay 24/7
    nen tick luon tuoi va khong bi chan; forex / vang nghi cuoi tuan
    (mo lai Chu nhat 22:00 UTC = Thu hai 05:00 ICT); chung khoan My
    chi mo phien New York. Best-effort: khong doc duoc tick (feed
    gia / tick khong co time) thi khong chan — lenh that van bi MT5
    tu choi retcode 10018 MARKET_CLOSED neu thi truong dong. Ly do
    ra doi: 2026-11-29 live van khuyen nghi EURUSD SELL luc 15:10
    UTC Chu nhat tu nen thu Sau da cu, Phu bam [Place order] khong
    bao gio dat duoc.

70. **[ĐÃ CÓ — 2026-11-29] Chan som khi AutoTrading tat tren
    terminal MT5** (listener.py `place_pending_order` buoc 2c +
    canh bao luc khoi dong `run_listener`): nut "Algo Trading" tren
    terminal TAT thi MT5 tu choi moi lenh qua API voi retcode 10027
    (TRADE_RETCODE_CLIENT_DISABLES_AT) — listener kiem tra
    `terminal_info().trade_allowed` truoc khi dat lenh va tu choi
    voi ly do ro rang huong dan bat Algo Trading (Tools → Options →
    Expert Advisors → Allow automated trading); luc khoi dong
    listener cung in canh bao neu thay tat. Code khong the tu bat
    nut nay — Phu phai bat bang tay tren terminal. Best-effort:
    terminal gia / khong co trade_allowed thi bo qua. Ly do ra doi:
    2026-11-29 lan bam [Place order] that thu hai (lenh 64fda9e5)
    that bai voi retcode 10027 — khong phai do cuoi tuan, ma do nut
    Algo Trading dang tat.

71. **[ĐÃ CÓ — 2026-11-30] Toi uu hoa phan bo von — CHI DE XUAT**
    (optimizer.py, `portfolio-optimize`, xem
    docs/portfolio-optimization.md): tren hiep phuong sai M15 tu
    portfolio_risk (quy ve ngay bang x96, cung xap xi sqrt(96) nhu
    Monte Carlo), 3 phuong phap — min_variance (giam phuong sai),
    max_sharpe (tang Sharpe; loi nhuan ky vong <= lai suat phi rui
    ro thi roi ve min_variance), risk_parity (dong gop rui ro bang
    nhau; tran dinh thi chi gan bang, bao cao do lech). Rang buoc
    YAML muc `optimization:` (mac dinh: toi da 35% / symbol, 60% /
    desk, toi thieu 0%, turnover toi da 50% / lan, lai suat phi rui
    ro 4%/nam, co loi nhuan 0.5, co hiep phuong sai 0.10, can toi
    thieu 100 ky M15 chung). Trong so long-only, tong = 1 — chieu
    BUY/SELL do tin hieu quyet, optimizer chi chia von. Ket qua la
    bao cao + lenh DE XUAT (delta USD + lot goi y theo gia hien
    tai), KHONG tu dat lenh, KHONG sua vi the, KHONG chan lenh.
    Thieu lich su thi bao loi (chay backfill truoc); `--demo` dung
    loi nhuan gia lap co hat giong de chay thu. Chua co: "views"
    cua Yuling (loi nhuan ky vong nhap tay), tran tuong quan cheo
    desk, tich hop nut Duyet len web UI — de ban sau.

72. **[ĐÃ CHỐT — 2026-11-30, Phu duyệt; ĐỔI 4 năm → 2 năm →
    1 năm cùng ngày, Phu: "1 năm gần nhất thôi"] Cửa sổ dữ liệu
    1 năm + log kiểm định sau backfill** (history_validation.py,
    `backfill` / `validate-history`): dữ liệu huấn luyện + kiểm
    định dùng **1 năm gần nhất (365 ngày)**
    (`history.backfill_days` mặc định 365; `backfill --days N`
    vẫn ghi đè khi cần). Lý do đổi: M15 4 năm vượt trần 100.000
    bar của terminal đối với crypto (BTC/ETH M15 chỉ về tới
    01/2024) và BNB thủng ~418 ngày; 1 năm vừa dưới trần
    (M15 crypto ~35.000 bar). Sau mỗi lần backfill, tool ghi log kiểm
    định `logs/backfill-validation.md` (tên cố định, lần chạy sau
    ghi đè): độ phủ + chất lượng dữ liệu theo từng symbol / khung
    nến (số bar, khoảng thời gian, slot thiếu, khoảng trống dài
    nhất, bar lỗi/trùng, biến động + lợi nhuận log) kèm verdict
    READY / CHECK từng chuỗi và lệnh tiếp theo
    (`backtest --days 365`, `ai-train --all --days 365`,
    `portfolio-optimize`). Phu gửi lại file log thì Muse điều
    chỉnh tham số TA theo symbol, cửa sổ huấn luyện AI và size
    rủi ro theo số liệu thật trong file. Ghi log là best-effort
    (lỗi chỉ cảnh báo, không đổi exit code của backfill).
    `validate-history` chạy lại kiểm định trên kho hiện có mà
    không cần MT5. Ngưỡng READY scale theo cửa sổ (gốc 1460 ngày:
    M15 ≥ 20.000 bar, H1 ≥ 5.000, D1 ≥ 800; ở 365 ngày: M15 ≥
    5.000, H1 ≥ 1.250, D1 ≥ 200), không bar lỗi/trùng, khoảng trống dài nhất ≤ 96h
    (forex/cổ phiếu, nghỉ cuối tuần + lễ) hoặc ≤ 24h (crypto
    24/7), và đạt ≥ 50% cửa sổ yêu cầu.
73. **[ĐÃ CÓ — 2026-11-30, v26] Huấn luyện AI v2 — train thật sự, feature v2, xác suất hiệu chuẩn** (ai/train.py, ai/features.py, ai/model.py, ai/live_hook.py): chẩn đoán từ 5 báo cáo train thật đầu tiên trên dữ liệu 1 năm (2026-11-30): cả 5 symbol đều dừng ở epoch 6/50 (best val loss ở epoch 1 — mô hình chưa học gì thêm sau epoch đầu) và val loss tốt nhất (1,17–1,55) đều xấu hơn cả đoán bừa đều (ln 3 ≈ 1,10), nghĩa là mô hình tự tin sai. Sửa: (a) label smoothing 0.1 + cosine LR + early stopping patience 5 → 10 để mô hình train qua epoch 1; (b) feature v2 (FEATURE_VERSION 1 → 2, 40 cột context + 13 cột tham số = 53): thêm `range_pct_rank`, `range_pos`, `vol_ratio`, `ret_50`, `sma_slow_slope`, tính từ cửa sổ 50 bar sẵn có, không thêm dữ liệu mới; (c) temperature scaling: fit nhiệt độ T trên fold val sau train, lưu vào sidecar + report, live áp dụng trước khi so với ngưỡng chặn — xác suất P(tp_first) mới đáng tin để chặn lệnh; (d) báo cáo OOS thêm baseline "quy tắc + chặn AI" (lệnh quy tắc nào có P(tp_first) hiệu chuẩn ≥ `ai.min_win_prob` mới tính) — đo đúng hành vi live khi bật chặn, để quyết có nên bật `ai.block_on_low_win_prob` không. Lưu ý: feature v2 làm file `.pt` v1 hết hạn (live chạy tiếp không có AI, an toàn) — sau khi pull phải train lại tất cả symbol (`ai-train --all --days 365`) rồi so báo cáo mới với v1 theo: epochs_run, best_val_loss, temperature, win rate chặn AI. Vẫn giữ nguyên kỷ luật cũ: mô hình chỉ là cố vấn + chặn opt-in, không tạo tín hiệu, không tự áp tham số. **Bổ sung 2026-11-30 (v26, Phu duyệt): AI chỉ tập trung EURUSD + XAUUSD** (`ai.symbols` trong config, mặc định 2 symbol này): `ai-train` / `ai-tune` với `--all` chỉ chạy các symbol trong danh sách; live chỉ dự đoán AI cho các symbol trong danh sách (symbol khác chạy quy tắc thuần, không AI, không cảnh báo). `--symbol` riêng vẫn train/tune bất kỳ symbol nào. **ai-train luôn chạy tối thiểu 10 epoch** (`min_epochs`) trước khi early stopping được phép dừng — để không lặp lại lỗi v1 dừng ở epoch 6/50; `--epochs` (mặc định 50) vẫn là trần trên. Sau khi pull v26, train lại chỉ 2 symbol focus (`ai-train --all --days 365`). **Bổ sung 2026-11-30 (v27, bài học từ báo cáo v2): v2 train lâu hơn (11 thay vì 6 epoch) nhưng OOS TỆ HƠN cả 2 symbol** (EURUSD WR 41,0% → 33,3%, kỳ vọng +0,23R → ~0R; XAUUSD 46,2% → 37,0%, +0,16R → −0,08R) — val dừng cải thiện từ epoch 1 nên train thêm chỉ học vẹt noise; early stopping sớm ở v1 hóa ra là regularizer tốt nhất. **v3 quay lại động lực train v1** (patience 5, không sàn epoch, plain CE, bỏ cosine LR), giữ feature v2 + temperature scaling. Model v2 KHÔNG promote ở cả 2 symbol nên live vẫn chạy model v1, không ảnh hưởng. **Giá trị còn lại của model là làm bộ lọc, không phải dự đoán độc lập:** chặn AI 0.30 cho XAUUSD 39,7% thắng quy tắc 38,5% (kỳ vọng/lệnh −0,01R so với −0,04R, nhưng ít lệnh hơn: 6.237 so với 11.799 — tổng R thấp hơn), còn EURUSD chặn chỉ còn 35,2% thua quy tắc 37,4%. Vì vậy v3: (a) báo cáo OOS quét 4 ngưỡng chặn (0.20/0.30/0.40/0.50) để chọn ngưỡng theo từng symbol bằng bằng chứng; (b) chặn theo từng symbol (`ai.block_symbols`, mặc định `[XAUUSD]`, vẫn cần bật `block_on_low_win_prob` mới chặn); (c) gate promote tính cả đường chặn — model yếu độc lập nhưng lọc tốt vẫn được deploy khi đường dùng tốt nhất của nó thắng cả quy tắc lẫn model live. **Bổ sung 2026-11-30 (v28, Phu duyệt): thu hẹp focus chỉ còn XAUUSD** — EURUSD ra khỏi danh sách AI (model v1 EURUSD +0,23R nhưng v2 rớt về ~0R và chặn hại; XAUUSD là symbol duy nhất model thắng rõ quy tắc ở cả v1 lẫn đường chặn v2). `ai-train` / `ai-tune` `--all` và live AI từ nay chỉ chạy XAUUSD; EURUSD chạy quy tắc thuần. File `EURUSD.pt` cũ trên máy Windows vẫn nằm đó nhưng live bỏ qua, không cần xóa. **Bổ sung 2026-11-30 (v29, kết quả train v3): v3 về 6 epoch nhưng OOS KHÔNG phục hồi v1** (XAUUSD accuracy 41,9% so với v1 47,4%, WR 37,3% so với 46,2%, kỳ vọng −0,07R so với +0,16R; val loss 1,29 nhỉnh hơn v1 1,31 — val không còn là chỉ báo đáng tin cho OOS) — vì v3 chỉ khác v1 ở feature (53 so với 48 cột) nên **feature v2 là nghi phạm chính**. **v4 là ablation: quay lại feature v1** (35 cột context, `FEATURE_VERSION = 1`, file `.pt` v1 live hiện tại vẫn hợp lệ, không hết hạn), giữ nguyên temperature scaling + sweep + chặn theo symbol + gate của v3. Train lại XAUUSD (~6 phút): nếu WR về ~46% thì feature v2 đúng là thủ phạm, giữ feature v1; nếu vẫn ~37% thì 46,2% của v1 một phần là may rủi của quá trình train và model độc lập thực sự chỉ ở ~37% — khi đó giá trị nằm ở bộ lọc (sweep v3: ngưỡng 0.50 cho WR 50,2%, kỳ vọng +0,26R/lệnh, 1.427 lệnh — tốt nhất từ trước tới nay, nhưng là ngưỡng tốt nhất trong 4 nên có phần lạc quan, và tổng R thấp hơn quy tắc). **Bổ sung 2026-11-30 (v29, Phu duyệt): cửa sổ chấm điểm TP/SL 20 → 96 bar M15 (24 giờ)** — lệnh chạy đến TP/SL như lệnh thật, timeout chỉ còn khi đi ngang cả ngày (`learning.outcome_window_bars` trong config, fallback 96; evaluator dùng chung cửa sổ nên train + chấm điểm nhất quán). Hệ quả: nhãn cũ (20 bar) không còn so được — **gate promote giờ nhận biết cửa sổ**: report + sidecar lưu `outcome_window_bars`; file live cũ (cửa sổ 20, hoặc không lưu cửa sổ thì coi như 20) không được so trực tiếp nữa, gate chỉ so với quy tắc cùng cửa sổ mới cho lần train đầu sau đổi; lần train sau (cùng 96) so lại bình thường. **Bổ sung 2026-12-01 (v31, baseline 96-bar thật + H1-context, Phu chọn "retrain 96 bar trước, H1 để sau"):** sau khi Phu fix config lên 96 bar và chạy lại `ai-train`, XAUUSD OOS: model WR **40,3%** (+0,01R) thua quy tắc **41,8%** (+0,05R); bộ lọc AI phẳng ở mọi ngưỡng (41,2–41,9%); accuracy 49,3% thấp hơn cả baseline "luôn SL" (58,7%); temperature cải thiện mạnh (1,75 so với 3,55) nhưng ranking đã mất. Kết luận: lợi thế của model nằm ở chân trời ngắn (5 giờ) — qua 24 giờ, kết quả bị chi phối bởi drift cả ngày chứ không phải chất lượng điểm vào M15; quy tắc lại cải thiện khi cửa sổ dài hơn (38,5% → 41,8%). Vì vậy v31 thêm **2 cột bối cảnh H1** (`htf_direction`, `htf_adx_scaled` — `FEATURE_VERSION` 1 → 3, 37 cột context, 50 cột tổng): train/tune resample H1 từ bar M15 (`multitimeframe.resample_h1`), live dùng bar H1 thật từ MT5 (đã lấy sẵn cho lọc trend), thiếu bar H1 thì hook suy giảm về không AI; file `.pt` v1 (20-bar) hết hạn, phải train lại XAUUSD sau khi pull v31. Gate so sánh: model H1 mới phải thắng quy tắc 41,8% trên nhãn 96-bar mới được promote (so sánh với live cũ bị bỏ qua vì khác cửa sổ, như v29). **Bổ sung 2026-12-01 (v32, gold macro + TA, Phu lệnh trực tiếp "dốc toàn lực, kết hợp phân tích cơ bản về vàng + phân tích kỹ thuật"): model thêm **11 cột context** (`FEATURE_VERSION` 3 → 4, 48 cột context, 61 cột tổng): (a) 6 cột macro cross-asset — log-return 1/5/20 bar của 2 peer theo bảng `PEER_SYMBOLS` (XAUUSD→EURUSD+BTCUSD: EURUSD là proxy sức mạnh USD — DXY ~57% là EUR, vàng chạy ngược USD + lợi suất thực là driver FA mạnh nhất của vàng; BTCUSD là proxy tâm lý rủi ro; các symbol khác →EURUSD+BTCUSD), giá peer align theo timestamp, forward-fill, không lookahead; (b) 3 cột regime vàng trong cửa sổ 50 bar sẵn có — `range_pos_50`, `atr_pct_rank_50`, `sma50_slope`; (c) 2 cột phiên `hour_sin`/`hour_cos` theo giờ UTC (hiệu ứng phiên London/New York). Thiếu bar peer thì train lỗi rõ tên peer + lệnh backfill, live suy giảm về không AI — không điền giá trị giả. Giới hạn trung thực: lợi suất thực / DXY / CPI / Fed / COT không có trên MT5 nên không thành feature per-bar được — model chỉ dùng proxy giá EURUSD + BTCUSD; FA tin tức vẫn đi qua briefing → verdict Muse → tổng hợp Yuling (mục 39/40), không đưa text tin tức vào GRU. Lưu ý: v31 chưa từng retrain riêng nên v32 gộp H1 + macro trong một lần retrain — nếu thắng thì không tách được công của H1 hay macro, gate promotion vẫn bảo vệ live. File `.pt` v1 hết hạn, phải train lại XAUUSD sau khi pull v32 (`ai-train --all --days 365`); gate vẫn 41,8% trên nhãn 96-bar (so sánh với live cũ bị bỏ qua vì khác cửa sổ). **Bổ sung 2026-12-01 (v33, Phu duyệt "Bật chặn AI 0.50 cho XAUUSD"):** bật chặn AI cho XAUUSD ở ngưỡng 0.50 (`block_on_low_win_prob: true`, `min_win_prob: 0.50`, `block_symbols: [XAUUSD]` trong config.example.yaml — pin bằng test). Bằng chứng v32 (nhãn 96-bar): sweep tăng đều theo ngưỡng (0.20→41,8%, 0.30→44,9%, 0.40→48,2%, **0.50→52,8%**, +0,32R/lệnh, 3.422/11.563 lệnh quy tắc) so với model độc lập 47,8% (+0,19R) và quy tắc 41,9% (+0,05R) — ngưỡng 0.50 giữ ~30% lệnh, chất lượng cao nhất nhưng số lượng ít nhất; tổng R trên cửa sổ OOS chồng nhau thấp hơn quy tắc nên P&L live thật mới là phán quyết cuối. Kích hoạt cần 3 bước sau pull: `quickstart.bat` một lần (regenerate config.yaml từ example — không chạy thì local config vẫn 0.30/tắt), restart live (model + config load một lần khi process chạy). Báo cáo `ai-train` sau này dùng ngưỡng 0.50 cho baseline "quy tắc + chặn AI" (đọc từ config) nên số chặn trong báo cáo mới sẽ là 0.50, không còn 0.30. **Hiệu chỉnh 2026-12-03 (v34): kỳ vọng/lệnh XAUUSD trong mục này đã sửa theo R:R thật 1,5:1 (SL 2,0×ATR, TP 3,0×ATR); các số cũ tính theo 2:1 nên cao hơn thực tế.**

74. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt; CHỜ xác nhận Exness] Phương pháp XAUUSD C1-TIME72-SL3** (`strategy.per_symbol` XAUUSD + soft rule `xauusd-session-gate` trong config.example.yaml): entry M15 SMA 10/30, RSI mua 55–75 / bán 25–45, cực trị 85/15, ADX(14)≥30, ATR%≥0,03%, lọc trend H1, chỉ mở lệnh mới 7–11h + 17–20h UTC; SL 3,0×ATR, TP 1,5× khoảng cách SL (R:R 1,5:1), trailing TẮT (`trailing_enabled: 0`), đóng lệnh sau tối đa 72 bar (18 giờ, `max_hold_bars: 72`); risk 10%/lệnh. Bằng chứng Dukascopy 12 tháng 12/2025–11/2026 (vốn 1000 USDT/tháng, backtest thực thi có phí): n=194, WR 45,9%, P&L +2.336 USDT, 9/12 tháng lãi, tháng tệ nhất −356 (vượt rào −250 — Phu chấp nhận khi giữ risk 10%). Trạng thái: **CHƯA xác nhận trên dữ liệu Exness** — chưa phải phương pháp đạt chuẩn; chỉ apply vào config để Phu chạy backtest xác nhận trên Windows, chưa dùng cho live. Code hỗ trợ: `trailing_enabled` + `max_hold_bars` (v34), condition `hour_window` (v34).

75. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt; phuong an A] Vốn live tính theo số dư demo MT5 thật** (`capital.use_demo_balance: true` trong config.example.yaml, mặc định bật): live lấy `account_info().balance` lúc chạy, chia đều cho các desk ĐANG CHẠY LIVE (`capital.active_desks`) — hiện chỉ có desk xauusd chạy live (Phu đính chính 2026-12-03: "chỉ có 1 desk là xauusd thôi nên không chia 4 nữa") nên vốn desk vàng = TOÀN BỘ số dư demo (2.000 USD), risk % theo bảng `per_symbol_pct` KHÔNG đổi (XAUUSD 10% → 200 USD/lệnh thay vì 250). Bật thêm desk thì thêm tên vào `active_desks`, số dư tự chia lại — không hardcode số desk. Quyết định A/B/C mở từ 2026-11-26 (A = theo số dư thật, B = giữ 500/desk + thắt stop, C = làm tròn lên 0,01 lot) — Phu chốt **A** ngày 2026-12-03. Áp dụng cho live path (live.py + `mt5-trade`): size lệnh, guard drawdown (giới hạn quỹ 10% = 200 USD và cảnh báo desk 5% = 100 USD tính trên số dư demo — không còn cho phép mất 1.000 USD trên tài khoản 2.000), giới hạn quỹ Phase F (lỗ ngày 3% = 60 USD tính trên số dư demo), kiểm tra margin. Backtest + optimizer GIỮ NGUYÊN vốn mô phỏng 10.000 USD (2.500/desk) — cơ sở mô phỏng/backtest không đổi. Không đọc được số dư (MT5 chưa nối, account None): live GIỮ (hold) cả chu kỳ, không phát khuyến nghị, ghi log + cảnh báo rõ, thử lại chu kỳ sau — KHÔNG BAO GIỜ âm thầm rơi về vốn mô phỏng. Size tính ra dưới 0,01 lot: bỏ qua tín hiệu + ghi log (hành vi cũ cho size=0); KHÔNG tự làm tròn lên 0,01 (phương án C chưa duyệt). Ngưỡng ATR khiến size XAUUSD dưới 0,01 lot giờ là ATR > ~66,7 (chỉ khi biến động cực mạnh như crash tháng 1). Guard lưu trong `decisions/equity-state.json`: state cũ neo trên cơ sở vốn khác quá 5% thì xây lại guard mới từ số dư hiện tại (lệch nhỏ do lãi/lỗ thực hiện thì giữ state cũ).

76. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] `quickstart.bat test` — chế độ TEST gửi lệnh thử** (v37): chạy `quickstart.bat test` (arg `test` qua `%*` vào quickstart.py, đặt biến môi trường `DIAMONDX10_TEST_MODE=1` cho cả cây tiến trình con — web UI → live/listener) thì live gửi NGAY 1 khuyến nghị THỬ cho XAUUSD, 0,01 lot, hướng theo tín hiệu TA hiện tại nếu tính được, không thì BUY, SL/TP theo ATR như lệnh thường — DÙ KHÔNG tín hiệu nào vượt qua các cửa tiêu chuẩn. `quickstart.bat` thường (không `test`): hành vi cũ — chỉ tín hiệu vượt qua mọi cửa mới có khuyến nghị. TEST MODE chỉ bypass các CỬA TÍN HIỆU (TA + FA synthesis + AI block + cổng phiên); TUYỆT ĐỐI KHÔNG bypass các cửa an toàn: demo-only, kill switch, margin, terminal `trade_allowed` (nút Algo Trading), lệch giá vào ≤1%, TTL 15 phút, single-use, chỉ chat_id được ủy quyền. Lệnh thử vẫn đi qua Telegram: pending order lưu vào `decisions/pending-orders.json` với cờ `test: true`, tin Telegram ghi rõ "TEST ORDER", Phu bấm [Place order] thì listener mới đặt qua đúng đường đặt lệnh thường — KHÔNG đặt lệnh thẳng không qua tap. Chỉ gửi tối đa 1 lệnh thử đang chờ (đã có lệnh thử pending thì không gửi thêm). Lệnh thử không ghi outcome log (không qua cửa tín hiệu, không đưa vào vòng học TA). Kích hoạt: `quickstart.bat test` rồi START ALL như thường; hoặc trực tiếp `python -m diamondx10 live --test-mode`.

77. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] START ALL + Start Live khởi động desk active đầu tiên** (v38): một tiến trình live chỉ chạy MỘT desk, mà START ALL (`POST /api/start-all`) và nút Start Live trước đây ghi cứng `--desk forex` nên Phu bấm START ALL ngày 2026-12-03 thực ra chạy live EURUSD, không phải vàng — phát hiện khi kiểm chứng v37. Từ v38, backend lấy desk từ `capital.active_desks` (helper `_default_live_desk()` trong webapi.py dùng chung `active_live_desks()` của live.py, mục 75): START ALL khởi động live với desk active đầu tiên (hiện chỉ `["xauusd"]` nên là xauusd, chế độ recommend), `/api/live/start` không truyền desk thì cũng dùng desk đó; truyền desk tường minh thì vẫn tôn trọng desk đó. Frontend đổi theo: nút Start Live ở tab Tổng quan + tab Quản lý và default `startLive()` trong `webui/src/api.ts` đều là `xauusd`. Nguồn đúng duy nhất là `capital.active_desks` trong config — bật thêm desk thì chỉ sửa config, không sửa code. Sau khi pull v38: `git pull` → `quickstart.bat` một lần (regen config.yaml có `active_desks`) → STOP live cũ (đang chạy forex) → START ALL lại để live vàng chạy. Bundle React build lại (`npm run build` ra `src/diamondx10/static/`) và được push cùng v38 nên UI của Phu nhận thay đổi sau khi restart webapi.

78. **[ĐÃ CHỐT — 2026-12-03] Listener đọc lại pending store mỗi callback (fix lỗi "Order not found")** (v39): Phu bấm [Place order] cho lệnh thử 35fc61f7 ngày 2026-12-03 lúc 09:47 UTC thì Telegram báo "Order could not be processed: Order not found" dù lệnh còn trong TTL 15 phút. Nguyên nhân gốc: `PendingOrderStore` load file `decisions/pending-orders.json` MỘT LẦN vào bộ nhớ lúc khởi động, mà live và listener là 2 process riêng — lệnh live tạo sau khi listener đã chạy thì listener không thấy, `resolve()` trả "khong tim thay lenh". Lỗi này ảnh hưởng MỌI khuyến nghị (không riêng lệnh thử): bất kỳ lệnh nào live tạo sau khi listener khởi động đều bấm không được — đây là lý do vòng live đầy đủ chưa bao giờ chạy sạch end-to-end. Từ v39, `PendingOrderStore.reload()` đọc lại file trước mỗi thao tác đọc/sửa (`resolve()`, `get()`, `pending_test_order()`, `create()`, `mark_placed()`, `mark_cancelled()`, `prune_expired()`); ghi file vẫn atomic (tmp + os.replace), TTL 15 phút, single-use, mọi cửa an toàn của listener giữ nguyên. `mark_*`/`create` reload trước khi sửa + lưu nên không ghi đè mất lệnh process kia vừa tạo/đổi — nếu không, listener đánh dấu placed xong live tạo lệnh mới sẽ xóa mất trạng thái placed đó khỏi file và lệnh bị bấm lại lần nữa. Lưu ý còn lại: 2 process ghi cùng lúc vẫn có cửa sổ đua hẹp (reload → sửa → lưu); khóa file liên process chưa làm, không cần cho tần suất 1 lệnh/15 phút.

79. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] Bỏ giới hạn 1 lệnh mới/symbol/ngày** (v40): Phu bị chặn đúng cửa này ngày 2026-12-03 lúc 18:19 +08 — live báo `ORDER BLOCKED (BLOCKED-DAILY-LIMIT)` cho XAUUSD vì 1 lệnh vàng đã được đặt hôm đó — Phu lệnh "hayz bỏ giới hạn 1 lệnh 1 ngày". Từ v40, cửa daily limit (bước 4 trong `live.process_symbol`) GỠ HOÀN TOÀN: không chặn, không log `BLOCKED-DAILY-LIMIT` nữa; hàm đếm `decisions.count_trades_today` đã gỡ (chỉ phục vụ cửa này); các khóa YAML liên quan (`max_daily_trades`, `daily_trade_limit`, `max_trades_per_day`, `max_trades_per_symbol_per_day`) gỡ khỏi `HARD_RULE_KEYS` trong `strategies/soft_rules.py`. Mọi cửa khác GIỮ NGUYÊN: kill switch, demo-only, margin, drawdown quỹ 10% / cảnh báo desk 5%, giới hạn quỹ Phase F (lỗ ngày 3%, tối đa 10 vị thế mở toàn quỹ / 2 mỗi desk), no-trade windows, market-closed gate, FA gate, AI block, cổng phiên — các cửa này vẫn chặn số lệnh khi cần (đặc biệt giới hạn số vị thế mở vẫn chặn mở lệnh mới khi đã đủ vị thế). Key i18n `term.live.blocked_daily` giữ nguyên trong `i18n.py` (không dùng nữa, tránh churn pin đếm term 441/531). Một symbol giờ có thể mở nhiều lệnh trong ngày nếu tín hiệu + các cửa còn lại đều qua.

80. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] Verdict PTCB tự động qua GitHub** (v41): Phu lệnh tối 2026-12-03 — verdict không nạp tay nữa mà chạy tự động: (a) **Kho verdict trên GitHub** `verdicts/xauusd-YYYYMMDD-HHMM.json` (giờ UTC) + `verdicts/xauusd-latest.json` (luôn là bản mới nhất); (b) **Máy tạo verdict trên VM** (`gen-verdict.py` trong `~/workspace/dx10-gold-analysis/`, không nằm trong repo): mỗi lượt lấy tin vàng mới bằng module tin của dx10 + giá spot vàng live từ API công khai, chấm bằng bộ chấm điểm xác định (tier 1 ×2, tier 2 ×1, tier 3 ×0,5; từ khóa diều hâu/bồ câu; dải trung lập ở giữa; độ tin cậy theo |điểm|, tối đa 0,9), kiểm tra bằng `validate_verdict` rồi push 2 file lên GitHub bằng token GitHub (Contents API qua helper `custom.github-verdict-push`, mỗi file 1 commit, không cần bấm duyệt — đổi từ `push_files` ở v44 vì `push_files` cần Phu bấm duyệt mỗi lượt và không duyệt trước được; đêm 2026-12-03 cả 6 lượt đẩy tối đều timeout chờ bấm duyệt nên verdict BUY 0,667 không tới được live; token KHÔNG hết hạn (Phu xác nhận 2026-12-04) — không cần gia hạn) — hiệu chuẩn trên 37 tin tối 2026-12-03 ra trung lập 0,55, khớp verdict Muse cùng tối; (c) **Máy Windows tự kéo**: lệnh `verdict-pull` (git pull trong repo, lỗi thì dùng file local + cảnh báo, chọn file mới nhất — ưu tiên latest, rồi file dated mới nhất hôm nay, rồi mới nhất nói chung — validate rồi nạp qua đúng đường lưu của `verdict --file`) và `verdict-watch` (vòng lặp theo giờ thị trường XAUUSD, 239 lượt/tuần, DST tự động — pre-open Chủ nhật 17:30 ET, trong phiên Chủ nhật 18:30 ET đến Thứ sáu 16:30 ET mỗi 30 phút, post-close Thứ sáu 17:30 ET; ngoài slot ngủ yên tới slot kế tiếp; lịch đổi 15→30 phút theo lệnh Phu 2026-12-03, v42; thêm 2 slot sau phiên theo lệnh Phu 2026-12-03, v43; đồng bộ giờ thị trường theo lệnh Phu 2026-12-04, v52, mục 88), khởi động cùng live/listener khi bấm START ALL (tab Quản lý), log xem ở `/api/logs?process=verdict-watch`; (d) **Giữ file dated 7 ngày** (generator tự xóa file cũ hơn 7 ngày trên GitHub, không bao giờ xóa latest). Fallback giữ nguyên theo mục 39/40: không kéo được verdict mới thì live vẫn chạy bằng verdict cũ trong hạn 24h, quá hạn thì vào nửa size + cảnh báo — không bao giờ chặn vì thiếu verdict. Lưu ý trung thực: verdict tự động là bộ chấm từ khóa xác định, KHÔNG phải phân tích của Muse — verdict Muse nạp tay vẫn có hiệu lực, nhưng sẽ bị verdict tự động mới hơn ghi đè sau tối đa 30 phút trong phiên (kho chỉ giữ bản mới nhất theo `created_utc`); muốn giữ verdict Muse thì dừng verdict-watch. Kích hoạt sau pull v41: `git pull` → `quickstart.bat` một lần → STOP live/listener cũ → START ALL lại (verdict-watch chạy cùng). Chi tiết vận hành xem `docs/verdict-auto.md`, lịch chạy xem `docs/dx10-flow.md` §2b.
81. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] Lưu mật khẩu demo MT5 bằng DPAPI (Windows)** (v43): Phu lệnh tối 2026-12-03 — không nhập mật khẩu mỗi lần chạy quickstart nữa. Thứ tự lấy mật khẩu: (a) biến môi trường MT5_PASSWORD nếu có; (b) mật khẩu đã lưu mã hóa bằng DPAPI (Windows, user scope — chỉ tài khoản Windows này giải mã được) trong file `%APPDATA%\DiamondX10Trading\mt5_password.bin` (NGOÀI repo); (c) chưa có thì hỏi ẩn bằng getpass 1 lần rồi tự lưu mã hóa + báo 1 dòng. Trên Linux/macOS giữ hành vi cũ: hỏi mỗi lần chạy, không lưu. File chỉ chứa ciphertext — không bao giờ có plaintext trong file/log/repo/config/setx (KHÔNG dùng setx cho mật khẩu — repo cũ đã từng lộ mật khẩu MT5 thật một lần). Quên mật khẩu đã lưu: `python -m diamondx10 forget-password` (xóa file + báo xác nhận). Module `src/diamondx10/dpapi.py` (chỉ stdlib ctypes, CryptProtectData/CryptUnprotectData, cờ CRYPTPROTECT_UI_FORBIDDEN); test mock `ctypes.windll` trong `tests/test_dpapi.py` (round-trip, file thiếu → None, blob hỏng → None, forget xóa file, phi-Windows → None/False). Key i18n mới: term.quickstart.password_from_saved / password_saved_dpapi / password_save_failed, term.cli.password_forgotten / password_forget_none (term.* 449→454, tổng 540→545).
82. **[ĐÃ CHỐT — 2026-12-03, Phu duyệt] Web UI không OTP + tự START ALL** (v43): Phu lệnh tối 2026-12-03 — "chỉ cần chạy quickstart.bat là xong". Hai cờ mới trong `config.example.yaml` (mục `webui:`, quickstart tái tạo config.yaml từ đó nên cờ chảy về máy Phu): `webui.require_auth: false` và `webui.auto_start: true`. Khi require_auth false: middleware bỏ qua kiểm tra phiên cho mọi `/api/*`, `/api/auth/status` trả `{"authenticated": true}` nên frontend vào thẳng tab Quản lý (không màn hình đăng nhập, không gửi OTP) — không cần build lại React (App.tsx vốn đã vào Manager khi auth status authed). Khi auto_start true: server tự chạy đúng tập START ALL (live recommend + listener + verdict-watch) ngay khi lên, qua hàm `_start_all()` dùng chung với endpoint `POST /api/start-all`. Code OTP giữ nguyên sau cờ nên đổi cờ về true là bật lại. Chỉ an toàn vì server chỉ bind 127.0.0.1 (localhost-only, KHÔNG BAO GIỜ 0.0.0.0) — không mở port ra ngoài. Lưu ý: nút Sign out vẫn hiện; bấm vào ra màn hình đăng nhập nhưng OTP vẫn chạy được sau cờ. Chi tiết xem `docs/web-ui.md` §6/§9.
83. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] TA sync — live đẩy kết quả TA lên GitHub để Muse trên VM nắm được TA** (v45): Phu lệnh chiều 2026-12-04 ("khi chạy ra các kết quả TA thì nó cũng push lên 1 chỗ trên github, để bạn có thể nắm được TA"). Mỗi chu kỳ live M15, `run_live_cycle()` gọi `ta_sync.sync_result()` với bản ghi TA của từng symbol (`process_symbol()` gắn vào `result["ta_sync"]` qua closure — mọi return, kể cả lỗi sớm). Ghi local mirror `decisions/ta-sync/` LUÔN (không push lên repo); đẩy lên GitHub khi có token. Schema (JSON, giờ UTC) — `ta/<desk>-latest.json` ghi đè MỖI chu kỳ: `{desk, symbol, updated_utc, cycle_time_utc, indicators {sma10, sma30, rsi, adx, atr_pct, h1_trend}, ta_signal, ta_reason, fa {direction, confidence, factor, blocked, status}, ai {win_prob, blocked}, gates {kill_switch, session, market_closed, margin, trade_allowed}, decision (RECOMMENDED|HELD|BLOCKED-*|TRADED|ERROR), reason, price, sl, tp, volume, risk_usd, pending_order_id}`. `ta/<desk>-YYYYMMDD-HHMM.json`: 1 file cho mỗi SỰ KIỆN quyết định (tin hiệu BUY/SELL, hoặc kết quả RECOMMENDED/TRADED/BLOCKED-*) — KHÔNG ghi file dated cho chu kỳ HOLD lặng (tránh spam). Đẩy bằng Contents API (GET sha rồi PUT base64, branch main, redirect tắt, timeout 10s) với token GitHub; **đẩy lỗi KHÔNG BAO GIỜ làm hỏng live**: log cảnh báo + chạy tiếp, thử lại chu kỳ sau; không có token thì chỉ ghi local, không lỗi, không hỏi. Giữ file TA dated 7 ngày (prune như verdict, chỉ khi đẩy sự kiện, không bao giờ xóa latest). Token: biến môi trường `DIAMONDX10_GITHUB_TOKEN` trước, rồi file DPAPI `%APPDATA%\DiamondX10Trading\github_token.bin` (file RIÊNG, ciphertext — cùng cơ chế như mật khẩu MT5 mục 81); dùng chung PAT với verdict push nếu Phu đã lưu, không thì tạo PAT thứ hai giống hệt (fine-grained, Contents Read+write, chỉ repo DiamondX10Trading, 1 phút). quickstart hỏi 1 lần rồi tự lưu mã hóa (Windows); các lần sau dùng lặng, không hỏi lại. Không bao giờ in token, không ghi vào config/setx/log/repo. Xóa: `python -m diamondx10 forget-github-token`. Chế độ TEST không sync (khuyến nghị thử không phải TA thật). Muse trên VM đọc TA: helper `github_push.py get ta/xauusd-latest.json` (token trong vault) hoặc `list ta/`. Chi tiết xem `docs/ta-sync.md`, lịch chạy xem `docs/dx10-flow.md` §2c.

84. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] Lấy tin mới theo nhịp verdict — 30 phút/lần** (v46): Phu lệnh chiều 2026-12-04 — trang đăng tin chỉ hoạt động 1 lần, muốn mỗi khi có verdict mới (30 phút/lần) thì tool đăng tin mới lên. Nguyên nhân gốc (đã kiểm chứng trong code/config): `news.auto_fetch_enabled` mặc định `false` nên vòng tự lấy tin không bao giờ chạy — tin chỉ đăng đúng 1 lần Phu bấm tay (`POST /api/news-fetch`); và `verdict-watch` (chỉ kéo verdict) không hề kích hoạt lấy tin, nên nhịp verdict 30 phút không tạo ra tin mới. Sửa trong `webapi.py` (không đụng `verdict_auto.py`): server luôn chạy thêm 1 vòng nền (daemon thread, không có công tắc) — cứ 60 giây kiểm tra verdict xauusd mới nhất trong kho; `created_utc` đổi (verdict mới vừa về qua verdict-watch) thì lấy tin ngay 1 lượt và đăng thẻ mới lên feed. Chỉ tin THẬT MỚI mới đăng: dedupe MD5 trong `run_news` + dedupe id trong `NewsCardStore` nên tin cũ không bao giờ đăng lại, không spam feed. Vòng lấy tin lỗi thì giữ lại verdict cũ để nhịp sau thử lại; khởi động server chỉ ghi nhận verdict hiện có, không lấy tin (tránh đăng lại tin cũ khi restart). Phu không cần bật auto-fetch hay bấm nút gì thêm. Cùng v46, tab Quản lý có thêm card verdict-watch (trạng thái + start/stop) và tab Signals sửa 2 lỗi (dropdown trống với xauusd/us_securities, trục thời gian biểu đồ lệch về 1970) — xem `docs/web-ui.md` §7/§10.

85. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] Mọi tin Telegram đều tiếng Anh** (v47): Phu lệnh chiều 2026-12-04 sau khi nhận tin BLOCKED-FA-CONFLICT mà dòng Reason là tiếng Việt ("PTKT: SELL; PTCB: buy (tin cay 0.615) — PTCB mau thuan manh voi PTKT, chan khong vao lenh") — "tôi muốn là tiếng anh hết, không dùng tiếng việt cho các tin". Đây là thi hành mục 68 (tiếng Anh mặc định mọi nơi, tiếng Việt chỉ trong web UI qua toggle): nguyên nhân gốc là các chuỗi lý do viết cứng bằng tiếng Việt trong code, không qua i18n — tiêu đề tin đã tiếng Anh (lấy từ `config.language` → "en") nhưng `reason` thì không. Sửa: (a) dịch sang tiếng Anh tự nhiên mọi chuỗi lý do chạm tới Telegram — rationale + `fa_label` trong `synthesis.py` ("TA: SELL; FA: buy (confidence 0.615) — FA strongly conflicts with TA, blocked from entering."), tóm tắt bài tổng hợp trong `posts.py` (`_synthesis_summary`), các lý do chặn trong `live.py` (market closed, kill switch, no-trade window, no levels, no balance, volume zero, FA conflict, AI low win prob, margin, test), lý do TA trong `strategies/base.py` / `breakout.py` / `soft_rules.py` / `multitimeframe.py`, lý do drawdown/giới hạn quỹ trong `risk.py`, thông báo lỗi ký quỹ trong `execution.py` (đồng thời đổi điều kiện bắt lỗi `live.py` từ `"ky quy"` sang `"margin"` và `startswith("bo qua")` sang `"skipping"`), cảnh báo rủi ro danh mục trong `__main__.py`; (b) ÉP tiếng Anh tại các điểm gửi Telegram, không đọc ngôn ngữ web UI nữa: `live.py` `_maybe_send_alert` dùng `lang = "en"`, `posts.py` `_notify` truyền `lang="en"`, `listener.py` mọi lời đáp/sửa tin dùng `"en"`, `muse_auto.py` (hết phiên Muse) và `__main__.py` (tin thử + cảnh báo rủi ro) truyền `lang="en"` — theo đúng mẫu đã có ở webapi OTP (`lang = "en"`). Các khóa i18n tiếng Việt GIỮ NGUYÊN (toggle web UI vẫn cần); mã khuyến nghị nội bộ `"MUA"/"BAN"/"CHO"/"KHONG MUA"` trong `synthesis.py` GIỮ NGUYÊN (không phải text hiển thị). Kiểm chứng: 6 test mới trong `tests/test_telegram_english.py` — rationale đúng từng chữ cho case SELL vs buy 0.615 của Phu; tin BLOCKED-FA-CONFLICT + tin RECOMMENDED + tóm tắt bài đăng + lời đáp listener đều tiếng Anh hoàn toàn khi `cfg.language = "vi"`; khẳng định blocklist ("tin cay", "mau thuan", "chan khong", "khong vao lenh", "dong thuan", ...) không xuất hiện trong bất kỳ text Telegram nào — cần blocklist vì các cụm này là ASCII, kiểm tra dấu sẽ bỏ sót. Chi tiết xem `docs/ta-sync.md` (mục Ngôn ngữ). Bổ sung v48: các ghi chú của `htf_filter` trong `multitimeframe.py` ("— dong thuan]", "khong BUY/SELL", "trung lap — cho phep", "thieu du lieu — khong ap dung loc") bị sót ở v47 — đã dịch sang tiếng Anh ("— in agreement]", "BUY/SELL blocked", "trend neutral — allowed", "no data — filter not applied") + 1 test mới trong `tests/test_telegram_english.py`; phát hiện nhờ file TA sync 09:07 UTC 2026-12-04 vẫn còn "dong thuan" trong `ta_reason`.

86. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] Hysteresis cho bộ chấm verdict — chống lật hướng ở ngưỡng trung lập** (v49): Phu chọn "Thêm hysteresis" chiều 2026-12-04 sau khi verdict lật 3 lần trong buổi sáng (buy 06:56 → neutral 08:25 → buy 08:55) vì 6/7 lượt đẩy ngày 2026-12-04 có điểm tin 10–11, đúng sát band trung lập ±10, làm live đổi size 1.0 ↔ 0.5 mỗi 30 phút. Ngưỡng: vào từ neutral KHÔNG đổi (|S′| ≤ 10 → neutral, > 10 → buy/sell); THOÁT khỏi buy: S′ < −10 → sell, S′ ≤ 5 → neutral, còn lại GIỮ buy; thoát khỏi sell đối xứng (S′ > 10 → buy, S′ ≥ −5 → neutral, còn lại GIỮ sell). S′ là điểm đã chỉnh theo giá (band áp cho S′, không phải điểm thô). Hướng trước lấy từ mirror local `verdict-auto/xauusd-latest.json` (verdict đã tạo gần nhất); thiếu/hỏng/không đọc được → band thường, không hysteresis, ghi log fallback. Độ tin cậy tính KHÔNG đổi (theo |S′|, tối đa 0.9) — hysteresis chỉ giữ HƯỚNG. Thông tin hysteresis chỉ ghi vào run log (`prev_direction`, `held`) + 1 dòng stdout, KHÔNG thêm trường vào verdict JSON (validate_verdict chỉ giữ 8 trường chuẩn, trường lạ bị lược — thêm cũng mất). Replay trên log 2 ngày (live runs, chuỗi liên tục): 2026-12-03 lật 2 → 1; 2026-12-04 lật 3 → 0 (lượt 20:26 tự giữ buy nên sáng 04-12 không rời buy nữa; nếu gieo ngày 04-12 từ verdict thật cuối ngày 03-12 là neutral thì là 3 → 1, chỉ lật 1 lần lúc 06:56 khi điểm phá band). Chi tiết xem `docs/verdict-auto.md`.

87. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] A3 thay C1 làm phương pháp live XAUUSD** (v50): Phu lệnh tối 2026-12-04 sau khi cuộc săn kế nhiệm C1 hoàn tất — "áp dụng A3 vào thay cho C1 hiện tại, và các bộ rule thì nên backup lại chứ không xoá". A3 = toàn bộ tham số C1 KHÔNG ĐỔI (SMA 10/30, RSI mua 55–75 / bán 25–45, cực trị 85/15, ADX≥30, ATR%≥0,03%, lọc xu hướng H1, cổng phiên 07:00–11:00 + 17:00–20:00 UTC, SL 3,0×ATR, TP 1,5×SL, trailing OFF, giữ tối đa 72 bar, risk 10%) + 1 soft rule mới `xauusd-d1-regime-filter` (YAML, theo quy tắc "build rule bằng YAML"): chặn lệnh NGƯỢC trend D1 — SELL bị chặn khi close ngày D−1 > SMA20 các close ngày, BUY bị chặn khi close ngày D−1 < SMA20; flat (bằng nhau hoặc chưa đủ 20 close) thì không chặn. Không lookahead: bar M15 ngày D chỉ thấy trạng thái D1 qua D−1 (bar D1 ngày D chỉ đóng lúc 00:00 UTC ngày D+1). Cài đặt: condition mới `d1_countertrend {sma_period}` trong `strategies/soft_rules.py` (cần biết hướng lệnh nên `evaluate_condition` nhận thêm tham số action; regime D1 đi vào ctx qua khóa `d1_regimes` do caller truyền vào `Strategy.signal(d1_regimes=...)`); helper dùng chung trong `multitimeframe.py` (`resample_daily` gộp H1→D1 đúng logic hunt `regime.build_daily`, `d1_regime_state` / `D1RegimeIndex` — kiểm tra khớp 100% trạng thái A3 của hunt trên 624 ngày); live lấy bar D1 thật từ MT5 (lazy — chỉ khi có rule D1, 40 bar), backtest gộp H1→D1 với cửa sổ mở rộng 90 ngày để SMA20 có đủ lịch sử (nếu chỉ dùng bar H1 trong tháng thì 20 ngày đầu tháng nào cũng 'flat' và lọc gần như tắt). Thiếu bar D1 → 'flat' (không chặn — fail-open, có cảnh báo), không bao giờ đoán mò. C1 được BACKUP nguyên vẹn tại `docs/rule-backups/config.example.c1-time72-sl3.2026-12-04.yaml` (diff byte-identical với `config.example.yaml` trước khi sửa), không xóa gì. Kiểm chứng (repo engine trên Dukascopy, KHÔNG monkey-patch — xem `~/workspace/dx10-gold-analysis/verify_a3_repo.py`): kết quả KHỚP 100% với hunt trên cả 23 tháng (từng tháng, từng xu): 2025 n=107, WR 53,27%, P&L +2.307,69, 9/12 tháng lãi, tháng tệ nhất 2025-08 −272,17; ref (12/2025–11/2026) n=105, WR 52,38%, P&L +2.556,05, 9/12, tháng tệ nhất 2026-04 −246,01; gộp n=204, WR 52,45%, P&L +4.452,33, 17/23, tháng tệ nhất −272,17. `d1_enabled=true` cả 23 tháng, không tháng nào thiếu bar D1.. **CHƯA XÁC NHẬN TRÊN EXNESS** — A3 được áp theo bằng chứng Dukascopy; Phu chạy `backtest-a3-exness.bat` trên Windows để xác nhận trước khi restart live. adx40-mh96 (phương án dự phòng của cuộc săn) KHÔNG áp — chỉ nằm trong report săn. **CẬP NHẬT 2026-12-04 (rule 88):** cổng phiên trong A3 đã gỡ — live mở lệnh mới mọi giờ thị trường mở; xem rule 88.

88. **[ĐÃ CHỐT — 2026-12-04, Phu duyệt] Gỡ cổng phiên XAUUSD — live mở lệnh mới mọi giờ thị trường mở** (v52): Phu lệnh 2026-12-04 19:34 +08 — "mở toàn bộ hệ thống cho mọi khung giờ giao dịch của XAUUSD, không có lý do gì đóng cửa phiên sáng của Mỹ". Soft rule `xauusd-session-gate` (YAML, `hour_window` 07:00–11:00 + 17:00–20:00 UTC, một phần của C1 mục 74) đã GỠ khỏi `config.example.yaml`; rule được BACKUP nguyên văn tại `docs/rule-backups/session-gate-removed.2026-12-04.yaml` (4 dòng, diff-confirmed), không xóa lặng — khôi phục bằng cách chèn lại vào `strategy.soft_rules`. Cơ chế `hour_window` vẫn còn trong code (`evaluate_condition` + test) để dùng lại nếu Phu muốn. Bảo vệ đóng cửa còn lại duy nhất là rule 69 (market-closed gate: không có tick mới 30 phút → HELD yên lặng) — bao phủ break đêm Exness 04:58–06:02 giờ VN + cuối tuần qua việc không có tick. `ta_sync.session_open()` khi không còn rule hour_window nào thì trả True (luôn mở), không còn None — bản ghi TA sync `gates.session` báo true. Lịch verdict đồng bộ giờ thị trường (thay cả kế hoạch 18 slot và 27 slot): pre-open Chủ nhật 17:30 ET, trong phiên Chủ nhật 18:30 ET đến Thứ sáu 16:30 ET mỗi 30 phút, post-close Thứ sáu 17:30 ET — 239/tuần; không slot ngày Thứ bảy / ngày Chủ nhật. Cửa DST tự động theo giờ New York: mùa đông (EST) pre-open CN 22:30 UTC, trong phiên CN 23:30 → T6 21:30 UTC, post-close T6 22:30 UTC; mùa hè (EDT) pre-open CN 21:30 UTC, trong phiên CN 22:30 → T6 20:30 UTC, post-close T6 21:30 UTC; đổi mùa tiếp theo 14/03/2027, tự động, không cần sửa tay. Cron `dx10-auto-verdict` không đổi lịch (đã chạy mỗi 30 phút quanh đồng hồ, chỉ sửa quy tắc slot trong body); `gen-verdict.py` có `is_us_dst()` + `verdict_slot_kind()` + `in_verdict_slot()` + tự chặn ngoài slot (live run), `--dry-run` và `--verdict-file` không bị chặn; `verdict_auto.py` (máy Windows, vòng `verdict-watch`) dùng cùng quy tắc (`is_verdict_slot()` / `next_verdict_slot()` quét rãnh :00/:30) để không ngủ qua các verdict ngoài phiên cũ. **CẢNH BÁO XÁC THỰC — mọi số liệu A3/C1/adx40 đã xác nhận đều đo CÓ cổng phiên** (A3 Dukascopy gộp 52,45% WR +4.452/1000; Exness gộp 53,40% +5.012/1000; C1, adx40 tương tự): số KHÔNG cổng xem report so sánh v52 `~/workspace/dx10-gold-analysis/no-gate-comparison.md` (Dukascopy, 23 tháng, cùng harness cho cả 3 phương pháp) — không được dùng số cũ để diễn giải hiệu quả live sau khi gỡ cổng. Xác nhận Exness không cổng còn nợ Phu chạy lại `backtest-a3-exness.bat` trên Windows. Live nhận config không cổng chỉ sau khi restart quickstart (config nạp 1 lần lúc khởi động).
89. **[ĐÃ CHỐT — 2026-12-05, Phu duyệt] R2 thay A3 làm phương pháp live XAUUSD** (v54): Phu lệnh 2026-12-05 ~08:15 +08, chọn R2 ("lãi gộp cao nhất") trong 3 ứng viên regime của cuộc săn tiếp theo — R2 = toàn bộ A3 KHÔNG ĐỔI (tham số C1 + soft rule `xauusd-d1-regime-filter` d1_countertrend SMA20) + 1 soft rule mới `xauusd-d1-persist-gate` (YAML, theo quy tắc "build rule bằng YAML"): chặn lệnh mới khi trạng thái D1 (close ngày vs SMA20) mới đổi chưa đủ 3 ngày (persist < 3); trạng thái giữ nguyên ≥ 3 ngày thì cho giao dịch; thiếu bar D1 thì không chặn (fail-open). Ngữ nghĩa NGƯỢC tên gọi: condition `d1_persist_min` đúng = nên chặn — chỉ dùng với effect `block`, KHÔNG dùng `require` (xem `strategies/soft_rules.py` v4). Điều kiện mới `d1_persist_min` (cùng `d1_adx_min`, dùng cho R1, không áp ở R2) được cài trong engine ở v54 (`models/quant.py` adx_series, `multitimeframe.py` D1QuantitiesIndex, `soft_rules.py` v4, threading qua base/signals/backtest/live; 10 test mới trong `tests/test_d1_regime.py`; full suite xanh; parity engine == replica trên toàn bộ chuỗi ADX/persist, chỉ lệch cửa sổ tháng ±0,38% số bar — xem `~/workspace/dx10-gold-analysis/hunt-no-gate.md` follow-up §2). A3 được BACKUP nguyên vẹn tại `docs/rule-backups/config.example.a3.2026-12-05.yaml` (diff byte-identical với `config.example.yaml` trước khi sửa), không xóa gì. Kiểm chứng (repo engine trên Dukascopy, 35 tháng 01/2024–11/2026, TA-only, cùng harness với F1): R2 gộp n=432, WR 49,8%, P&L +4.888/1000 (cao nhất từ trước tới nay), 23/35 tháng lãi, tháng tệ nhất −548; 2025 49,3% +1.718 9/12 −206 (4/4); 2026 56,8% +3.598 10/11 −227 (4/4); **2024 0/4** — 44,3% WR, −428/1000, 4/12 tháng lãi, tháng tệ nhất 2024-06 −548. **Phu CHẤP NHẬN tiêu chí tháng lãi 2024 không đạt khi chọn R2** (tốt nhất cả cuộc săn cũng chỉ 6/12 tháng lãi năm 2024, R4) — không được trình bày R2 là "qua tiêu chuẩn". So với A3 không cổng gộp (+740/1000, 16/35 tháng) và F1 (+3.326/1000, 21/35): R2 hơn hẳn cả hai. Sửa kèm trong v54: `_D1_BARS_N` 40 → 100 trong `live.py` (đo được: cửa sổ 40 bar làm ADX≥20 đảo chiều trên 92/1.917 bar tháng 11/2026, toàn bộ 13–15/11; cửa sổ 100 bar thì 0 lần đảo — live phải tính cùng ADX mà backtest đã kiểm chứng). **CHƯA XÁC NHẬN TRÊN EXNESS — KHÔNG restart live từ bản v54 trước khi Phu xác nhận**: Phu chạy `backtest-r2-exness.bat` trên Windows (35 tháng 01/2024–11/2026, kiểm tra rule `xauusd-d1-persist-gate` + condition `d1_persist_min` trong code), gửi log cho Muse so sánh với số Dukascopy trên, rồi MỚI restart `quickstart.bat` để live nhận R2. Backtest không mô phỏng cổng DD 10% của quỹ — tháng −548 live sẽ dừng sớm hơn ở cổng DD nên lỗ thực nhỏ hơn, nhưng các lệnh hồi phục sau đó cũng mất theo.

90. **[ĐÃ CHỐT — 2026-12-05, Phu duyệt] Live đa symbol: 10 symbol, chu kỳ lệch pha, verdict PTCB riêng từng symbol** (v55): Phu lệnh 2026-12-05 ~12:54 +08 — chạy live cho cả 10 symbol (EURUSD, XAUUSD, BTCUSD, ETHUSD, BNBUSD, AMD, INTC, NVDA, UKOIL, USOIL), các symbol chạy cách nhau một khoảng thời gian để không conflict, FA verdict cũng khác nhau theo symbol; đồng thời chuyển live XAUUSD sang R2 (đã ship ở v54, mục 89 — v55 không đụng tham số R2). **(a) Desk dầu mới + mọi desk đều live**: thêm desk `oil` (UKOIL+USOIL, quản lý Rich) vào `fund.desks`, `capital.active_desks` = cả 5 desk `[xauusd, forex, crypto, us_securities, oil]` trong `config.example.yaml`; lớp chiến lược `OilTrend` (strategies/oil.py) dùng quy tắc chung làm placeholder nghiên cứu — 9 symbol ngoài XAUUSD chạy bằng tham số config hiện tại (chưa qua săn luật riêng; cuộc săn từng symbol đang chạy riêng, luật săn được sẽ thay sau khi Phu duyệt). **(b) Lệch pha (stagger)**: mỗi desk vẫn là 1 tiến trình live riêng, nhưng mọi chu kỳ M15 được neo vào biên nến + offset theo symbol — `live.symbol_schedule(cfg)`: thứ tự desk active × thứ tự `data.symbols`, symbol thứ i chạy ở biên + i×`live.stagger_step_seconds` (mặc định 60s): XAUUSD +0s, EURUSD +60s, BTCUSD +120s, BNBUSD +180s, ETHUSD +240s, AMD +300s, INTC +360s, NVDA +420s, UKOIL +480s, USOIL +540s — không 2 symbol nào chạy cùng một instant, offset luôn < chu kỳ 900s (sai cấu hình → ValueError rõ ràng, không chạy lệch âm thầm); ghi đè từng symbol bằng `live.symbol_offsets_seconds` trong config. Mốc chu kỳ tính lại từ đồng hồ tường mỗi vòng (không drift). START ALL (mục 77 — phần "desk đầu tiên" bị mục này thay thế): khởi động 1 tiến trình `live-<desk>` cho MỖI desk active + listener + verdict-watch; `/api/live` trả trạng thái gộp + trường `desks`; Stop Live dừng mọi tiến trình live. **(c) Giảm conflict giữa các tiến trình**: state vốn/vị thế dùng chung `decisions/equity-state.json` được NẠP LẠI ngay trước khi xử lý từng symbol (không giữ bản cũ cả chu kỳ) và lưu atomic (tmp + os.replace); `decisions/pending-orders.json` vẫn nạp lại trước mỗi thao tác (mục 78); TA-sync ghi file riêng theo desk nên không tranh chấp. **(d) Hệ quả vốn — ĐỌC KỸ**: sizing vẫn theo số dư demo chia đều cho các desk active (mục 75): 5 desk × số dư 10.000 USD → vốn mỗi desk 2.000 USD (trước đây XAUUSD một mình hưởng cả 10.000). **Risk mỗi lệnh XAUUSD giảm từ 1.000 USD xuống 200 USD** (10% của 2.000); EURUSD 60 USD/lệnh (3% × 2.000); mỗi symbol crypto ≈ 53,33 USD (vốn desk 2.000/3 symbol × 8% cho BTC; ETH/BNB theo bảng risk riêng), mỗi cổ phiếu ≈ 6,67 USD (2.000/3 × 1%), mỗi symbol dầu 10 USD (2.000/2 × 1%). **(e) Verdict PTCB riêng từng symbol**: kho `decisions/fundamental-verdicts.json` khóa theo SYMBOL khi verdict mang trường `symbol` (không mang thì khóa theo desk như cũ — tương thích ngược hoàn toàn); live đọc verdict riêng của symbol trước, thiếu thì lùi về verdict cấp desk (`synthesis.load_verdict_for_symbol`); hành vi khi thiếu/cũ verdict giữ nguyên mục 39 (hệ số 0,5 + cảnh báo, require_fa false), mâu thuẫn mạnh vẫn BLOCKED-FA-CONFLICT theo từng symbol. Máy tạo verdict trên VM (`gen-verdict.py`, cron `dx10-auto-verdict`) nay sinh verdict cho cả 10 symbol: tin theo desk qua module news của repo + lọc bài theo symbol (bài nêu tên symbol anh em thì loại, tin chung của desk áp cho mọi symbol của desk), bộ từ khóa riêng từng nhóm (EURUSD / dầu / crypto / cổ phiếu Mỹ — **CHƯA hiệu chuẩn, chỉ bộ vàng đã hiệu chuẩn 2026-12-03**; dải trung tính ±10 giữ verdict ở neutral trừ khi tin một chiều rõ rệt), hysteresis mục 86 áp riêng từng symbol theo mirror của symbol đó, nudge giá CHỈ có ở XAUUSD (chưa nối nguồn giá cho 9 symbol còn lại — verdict của chúng là news-only, nudge 0). Lịch sinh verdict vẫn theo lưới 30 phút nhưng lệch pha trong slot: XAUUSD +0 phút, EURUSD +2, UKOIL +4, USOIL +6, BTCUSD +8, ETHUSD +10, BNBUSD +12, AMD +14, INTC +16, NVDA +18; cửa slot theo loại: XAUUSD/EURUSD/dầu theo giờ thị trường (mục 88), crypto mọi slot (24/7), cổ phiếu Mỹ theo giờ sàn Mỹ (T2–T6, 08:30–17:00 ET). File verdict: `verdicts/<symbol>-latest.json` + bản dated trên GitHub, đẩy bằng cùng token helper; `verdict-watch` trên Windows mặc định kéo verdict của MỌI symbol (1 lần git pull, lưu từng symbol vào kho; `--desk` vẫn kéo theo desk như cũ). **(f) Không đổi**: recommend-only cho mọi symbol (mục 41–43 — không lệnh nào tự đặt), mọi cổng cứng giữ nguyên (kill switch, demo-only, margin, DD guard, cổng tick thị trường đóng mục 69), AI block chỉ XAUUSD (mục v33), định dạng Telegram không đổi. Test: `tests/test_multi_symbol_live.py` (16 test: bảng offset, neo biên không drift, kho verdict theo symbol không ghi đè nhau, FA gate ưu tiên verdict symbol, pull-all) + test generator `verdict-auto/test_gen_verdict.py` (39 test, gồm calibration vàng giữ nguyên xanh).

91. **[ĐÃ CHỐT — 2026-12-05, Phu duyệt] Năm rule săn per-symbol được duyệt live + tập live rút còn 6 symbol + bỏ BNBUSD** (v56): Phu duyệt 2026-12-05 20:31 +08 sau đợt săn per-symbol (báo cáo `hunt-per-symbol.md`, 35 tháng Dukascopy 01/2024–11/2026, engine kiểm chứng, vốn reset theo tháng). **(a) 5 rule được duyệt, áp NGUYÊN VĂN từ `hunted-rules/<CODE>-P1/rule.yaml`, không chỉnh số:** EU-P1 (EURUSD, desk forex, risk 3% — SMA 8/21, RSI mua 60–80 / bán 30–50, cực trị 80/20, ADX≥40, ATR%≥0.001, SL 3.5×ATR, TP 1.5×SL, trailing TẮT, max hold 144, lọc H1 BẬT, không soft rule; gộp WR 55,2%, +612/1000, 17/35 tháng lãi); BTC-P1 (BTCUSD, desk crypto, risk 8% — SMA 9/21, RSI 55–70 / 25–45, ADX≥50, ATR%≥0.0003, SL 2.5×ATR, TP 1.25×SL, trailing TẮT, max hold 0, CỘNG 2 soft rule D1 `btcusd-d1-regime-filter` + `btcusd-d1-persist-gate` — pattern R2 chạy được trên BTC; gộp WR 55,2%, +2.629/1000, 21/35); INTC-P1 (INTC, desk us_securities, risk 1% — SMA 10/30, RSI 55–75 / 30–45, ADX≥45, ATR%≥0.0003, SL 3.0×ATR, TP 1.5×SL, trailing TẮT, max hold 72, lọc H1 BẬT, soft rule `intc-d1-regime-filter`; gộp WR 53,5%, +263/1000, 21/35, 4/4 năm 2025); NVDA-P1 (NVDA, desk us_securities, risk 1% — SMA 9/21, RSI 55–80 / 30–45, ADX≥35, ATR%≥0.0003, SL 3.0×ATR, TP 1.5×SL, trailing TẮT, max hold 96, lọc H1 **TẮT riêng cho NVDA**, không soft rule; ứng viên mạnh nhất đợt săn: WR 47,0%, +614/1000 ở risk 1%, 26/35 tháng lãi, chỉ rớt 1 ô tiêu chí trong 35 tháng); USOIL-P1 (USOIL, desk oil, risk 1% — SMA 10/30, RSI mua 60–70 / bán 30–40, ADX≥45, ATR%≥0.0015, SL 2.5×ATR, TP 1.25×SL, trailing TẮT, max hold 144, lọc H1 BẬT, KHÔNG soft rule — họ D1 đã bị loại trên dầu khi săn; gộp WR 48,0%, +63/1000, 20/35, lãi dương cả 3 năm). **Miễn trừ tiêu chí tháng lãi kiểu R2 (mục 89):** cả 5 rule đều rớt tiêu chí ≥9/12 tháng lãi ở ít nhất 1 năm — Phu duyệt với cùng cơ sở đã duyệt R2 (không symbol nào qua 4/4 cả 3 năm; tiêu chí tháng là rào cản chung). AMD-P1 + UKOIL-P1 KHÔNG được duyệt; ETH-P1 BỊ LOẠI (không có edge: +15/1000 trên 249 lệnh). **(b) Toggle lọc trend H1 theo symbol:** khóa mới `timeframes.per_symbol.<SYMBOL>.trend_enabled` ghi đè cờ global `timeframes.trend_enabled` cho riêng symbol đó (mặc định = global) — NVDA-P1 cần lọc TẮT trong khi INTC-P1 (CÙNG desk us_securities) cần lọc BẬT nên ghi đè theo desk là không đủ chi tiết. Áp ở backtest (nạp bar trend + cổng segment), live (tính/fetch trend) và CLI compare/sweep; bar H1 vẫn được nạp cho các việc khác (resample D1, AI). **(c) Fix crash KNOWN_SYMBOLS:** `Strategy.__init__` trước đây validate soft rule bằng danh sách cứng 8 symbol (thiếu dầu) nên mọi soft rule scope UKOIL/USOIL làm sập engine dù `resolve_soft_rules` (lấy symbol từ config) đã cho qua; danh sách mặc định nay = universe 9 symbol (thêm UKOIL/USOIL, bỏ BNBUSD) + test hồi quy (soft rule scope dầu validate + resolve + build được). USOIL-P1 không có soft rule — fix này gỡ mìn cho symbol đã đăng ký. **(d) Tập live = 6 symbol:** khóa mới `live.enabled_symbols: [XAUUSD, EURUSD, BTCUSD, INTC, NVDA, USOIL]` — chỉ các symbol này mới vào chu kỳ live (phát khuyến nghị + tính vốn + có mốc lệch pha); AMD / UKOIL / ETHUSD vẫn nằm trong `data.symbols` (dữ liệu + tin tức + verdict) nhưng KHÔNG live vì chưa có rule được duyệt và params ship/placeholder của chúng đã kiểm chứng là THUA trên Dukascopy 2024–26 (EURUSD ship −85.354, BTC ship −26.441... theo báo cáo săn). Không khai báo khóa này thì hành vi như cũ (mọi symbol trong data.symbols đều live — tương thích ngược). Lệch pha tính lại cho tập live (bước 60s, thứ tự desk active × data.symbols): XAUUSD +0s, EURUSD +60s, BTCUSD +120s, INTC +180s, NVDA +240s, USOIL +300s. Vốn live (số dư demo 10.000, 5 desk → 2.000/desk, chỉ chia cho symbol ĐƯỢC LIVE của desk): XAUUSD 2.000 risk 10% = 200 USD/lệnh; EURUSD 2.000 risk 3% = 60; BTCUSD 2.000 (crypto chỉ BTC live) risk 8% = 160; INTC 1.000 risk 1% = 10; NVDA 1.000 risk 1% = 10; USOIL 2.000 (oil chỉ USOIL live) risk 1% = 20. Lệnh `live --symbol X` chỉ rõ vẫn chạy symbol X (lệnh tay của người vận hành, không lọc). **(e) Bỏ BNBUSD khỏi universe** (Phu lệnh 2026-12-05 19:24 +08 "dùng 9 symbol thôi"): gỡ khỏi `strategy.per_symbol`, `data.symbols` (crypto còn BTCUSD + ETHUSD), các kịch bản stress, `DEFAULT_SYMBOLS` dự phòng của webapi, tập symbol của `gen-verdict.py` (offset các symbol còn lại giữ nguyên) và mặc định verdict-watch (theo config nên tự theo). Tài liệu lịch sử + file săn giữ nguyên. **(f) Sao lưu + xác nhận:** config trước v56 lưu nguyên văn ở `docs/rule-backups/config.example.v55.2026-12-05.yaml` (diff khớp 100%); XAUUSD/R2 KHÔNG đổi một số nào. 5 file `backtest-<symbol>-p1-exness.bat` ở gốc repo chạy 35 backtest tháng trên dữ liệu Exness của Phu để xác nhận từng rule trước khi restart live (guard kiểm params P1 trong config.yaml; dữ liệu Exness có thể bắt đầu muộn hơn 01/2024 — tháng trống đầu là bình thường). Test: `tests/test_rule91_v56.py` (13 test: config ship đủ 5 rule + R2 nguyên vẹn + tập live + không BNB; toggle H1 NVDA-tắt/INTC-bật cùng desk trên engine backtest; soft rule dầu hết crash; tương thích ngược khi thiếu enabled_symbols) + cập nhật 3 test contract `resolve_timeframes` (thêm khóa `per_symbol`) và assert danh sách crypto ở test_quickstart.

92. **[ĐÃ CHỐT — 2026-12-05, Phu yêu cầu] BNBUSD quay lại ở chế độ RESEARCH ONLY — chỉ dữ liệu + backtest, không live, không rule săn** (v57): mục 91(e) đã bỏ BNBUSD khỏi universe; tối 2026-12-05 Phu yêu cầu "chạy backtest cho BNB luôn" trong lúc backfill USOIL, nên BNBUSD được thêm lại ở phạm vi hẹp nhất phục vụ việc đó. **(a) Thêm lại:** `strategy.per_symbol.BNBUSD` với params NGUYÊN VĂN từ bản sao lưu trước v56 (`docs/rule-backups/config.example.v55.2026-12-05.yaml`): SMA 10/30, ADX≥20, ATR%≥0.0010, phần còn lại theo mặc định desk crypto; KHÔNG có mục `risk.per_symbol_pct` riêng (dùng mức chung 1% như trước v56); `data.symbols` crypto = [BTCUSD, ETHUSD, BNBUSD]. **(b) Research-only, nói rõ:** BNBUSD KHÔNG có rule đã săn — Dukascopy không có instrument BNB nên đợt săn per-symbol (mục 91) không săn được; params trên là PLACEHOLDER ship từ trước, CHƯA kiểm chứng lợi nhuận trên bất kỳ nguồn dữ liệu nào, và kết quả backtest Exness sắp tới là số liệu nghiên cứu đầu tiên chứ không phải xác nhận một rule đã duyệt. **(c) Không đổi:** tập live vẫn đúng 6 symbol (`live.enabled_symbols` không có BNBUSD — BNB không phát khuyến nghị, không tính vốn live, không có mốc lệch pha); KHÔNG khôi phục BNBUSD vào các kịch bản stress (đã gỡ ở mục 91); KHÔNG sinh verdict cho BNBUSD (`gen-verdict.py` giữ nguyên tập 9 symbol). **(d) Chống sập engine:** `KNOWN_SYMBOLS` mặc định trong `strategies/soft_rules.py` thêm lại BNBUSD (kèm comment research-only) để `Strategy.__init__` không validate-rớt soft rule scope BNBUSD — cùng họ bug mục 91(c); `resolve_strategy_params` vốn lấy symbol từ config nên tự theo. **(e) Backtest Exness:** file `backtest-bnbusd-exness.bat` ở gốc repo chạy 35 backtest tháng 01/2024–11/2026 trên dữ liệu Exness do Phu backfill từ MT5 (guard kiểm params placeholder trong config.yaml; log `backtest-bnbusd-exness.log`); dữ liệu BNB trên Exness của Phu theo kiểm chứng Windows trước đây chỉ có từ khoảng 12/2024 và còn đoạn thiếu — các tháng đầu báo thiếu dữ liệu là bình thường. Test: `tests/test_rule92_v57.py` (6 test: params placeholder nguyên văn + build_strategy được; BNB không live / không lệch pha; soft rule scope BNBUSD validate + build qua `Strategy.__init__`; backtest engine chạy trọn trên bar giả) + cập nhật assert danh sách crypto ở `test_rule91_v56.py`, `test_soft_rules_integration.py` (BNB resolve được thay vì báo lỗi) và `test_quickstart.py`.

93. **[ĐÃ CHỐT — 2026-12-05, Phu chốt] Thu hẹp TOÀN BỘ hệ thống chạy còn 3 symbol đã xác nhận trên Exness: XAUUSD / EURUSD / BTCUSD** (v58): sau khi đủ các lượt xác nhận Exness (R2 + 5 rule P1 + USOIL/BNB bổ sung), bảng điểm: ✅ XAUUSD R2 (Exness gộp WR 49,8%, +4.544/1000, 23/35 tháng); ✅ EU-P1 (53,3%, +527, 19/35); ✅ BTC-P1 (54,5%, +2.744, 21/35); ⚠️ NVDA-P1 chỉ đạt MỘT PHẦN (lãi mọi năm trên Exness, gộp +492, nhưng WR 43,4% — dưới chuẩn 45% cả 3 năm — Phu KHÔNG chọn); ❌ INTC-P1 (năm 2025 lật lỗ trên Exness: −47, WR 37,1%; gộp 46,1%, +81 so với Dukascopy 53,5%, +263); ❌ USOIL-P1 (lỗ cả 2 năm có dữ liệu trên Exness — 2025 −38, 2026 −90, gộp 42,3%, −128 — so với Dukascopy +63); ⛔ params placeholder BNBUSD lỗ nặng trên Exness (−2.684/1000, WR 37,2%). Phu chốt bộ 3 mã ngày 2026-12-05 23:25 +08; mục này thay thế phần tập live của mục 91(d) và 92(c). **(a) Live:** `live.enabled_symbols: [XAUUSD, EURUSD, BTCUSD]` và `capital.active_desks: [xauusd, forex, crypto]` — code chia vốn demo theo SỐ DESK trong `capital.active_desks` (`resolve_live_capital`: balance / số desk active) chứ không tự suy từ symbol live, nên phải thu hẹp CẢ HAI khóa: balance 10.000 → 3.333,33/desk; mỗi desk còn đúng 1 symbol live nên risk/lệnh: XAUUSD 10% = 333,33 USD, EURUSD 3% = 100,00 USD, BTCUSD 8% = 266,67 USD. Lệch pha: XAUUSD +0s, EURUSD +60s, BTCUSD +120s (bước 60s). START ALL chỉ mở 3 process live (theo active_desks). **(b) Sinh verdict (máy VM):** `gen-verdict.py` thu `SYMBOLS` còn đúng 3 mã — offset GIỮ NGUYÊN từ thời 9 symbol (XAUUSD +0m, EURUSD +2m, BTCUSD +8m; slot của các symbol đã gỡ đơn giản bị bỏ qua), cổng slot giữ nguyên (XAUUSD/EURUSD theo lưới giờ thị trường mục 88; BTCUSD 24/7); đường XAUUSD không đổi hành vi (test hiệu chuẩn vẫn xanh; 39 test của generator đều đạt); các file `*-latest.json` local của symbol đã gỡ giữ nguyên trên đĩa (dữ liệu cũ, không còn dùng). **(c) verdict-watch / verdict-pull (Windows):** mặc định chỉ kéo symbol ĐƯỢC LIVE — hàm mới `watched_symbols` trong `verdict_auto.py` lọc `configured_symbols` theo `live.enabled_symbols` (KHÔNG thu hẹp `data.symbols` — danh sách đó dùng chung cho data/backtest/nghiên cứu); `--desk` / `--symbol` vẫn là override của người vận hành (không lọc); config thiếu khóa `enabled_symbols` thì kéo mọi symbol đã cấu hình như cũ (tương thích ngược). **(d) TA sync:** đã kiểm chứng trong code — `ta_sync.sync_result` chỉ được gọi từ chu kỳ live (`live.py`), mà chu kỳ chỉ xử lý symbol thuộc tập live (lọc qua `live.enabled_symbols`), nên bản ghi TA tự thu hẹp theo tập live; webapi chỉ ĐỌC mirror cho `/api/ta-live`, không tự sinh bản ghi. Không có producer nào khác. **(e) KHÔNG đổi:** params của MỌI symbol (R2 / EU-P1 / BTC-P1 nguyên văn từng số; params INTC / NVDA / USOIL / AMD / UKOIL / ETHUSD / BNBUSD giữ nguyên cho nghiên cứu), `data.symbols` đủ 10 symbol (dữ liệu + backtest + nghiên cứu KHÔNG thu hẹp), cổng AI block XAUUSD 0,50, bảng risk, soft rules. Test: `tests/test_rule93_v58.py` (8 test: tập live + thứ tự + active_desks; lệch pha 3 symbol; chia vốn 3 desk + risk/lệnh kiểm qua code thật `resolve_live_capital`; `data.symbols` nguyên vẹn; `watched_symbols` mặc định = tập live / override desk không lọc / thiếu khóa thì kéo tất cả; pull-all chỉ lưu verdict của symbol live) + cập nhật test ghim tập live ở `test_rule91_v56.py` và `test_rule92_v57.py`.

94. **[ĐÃ CHỐT — 2026-12-06, Phu duyệt] REFOCUS: live + FA + TA + verdict chỉ còn XAUUSD (XA-M1) + EURUSD (EU-P1); lệnh mới chỉ trong khung sáng Mỹ 08:00–12:00 ET; BTCUSD về research-only** (v60): Phu lệnh 2026-12-06 ~10:53 +08 thu hẹp hệ thống về 2 mã + chỉ giao dịch phiên sáng Mỹ (Khung A: 08:00–12:00 giờ New York; mùa đông EST = 21:00→01:00 SGT hôm sau, mùa hè EDT từ 2027-03-14 = 20:00→00:00 SGT) — đảo ngược lệnh gỡ cổng phiên ở mục 88. **(a) Trình tự kiểm chứng trước khi áp:** backtest R2 + EU-P1 CÓ cổng sáng (VM/Dukascopy, engine thật, cổng DST-exact; `~/workspace/dx10-gold-analysis/morning-window-check.md`): chất lượng mỗi lệnh gần như nguyên vẹn (XAUUSD lãi/lệnh +10,90 có cổng vs +11,31 không cổng; WR 50,0% vs 49,8%) nhưng cổng cắt ~64% số lệnh nên lãi gộp còn ~1/3 (XAUUSD +1.679 vs +4.888; EURUSD +131 vs +612) và KHÔNG năm nào đạt 4/4 cho cả hai mã. Phu không áp ngay mà lệnh săn rule MỚI trong khung sáng để NÂNG TỶ LỆ THẮNG (2026-12-06 16:37 +08); kết quả săn (`hunt-morning-window.md`, lưới 490.000 tổ hợp/mã, replica khớp engine tuyệt đối, chung kết kiểm bằng engine): **XAUUSD có winner XA-M1** (gộp n=65, WR 64,6%, +1.982/1000 ở risk 10%, 18/35 tháng lãi, tháng tệ nhất −107; từng năm 2024 63,2% +492 · 2025 59,1% +570 · 2026 70,8% +921 — **3/4 tiêu chí CẢ 3 NĂM**, chỉ rớt tiêu chí ≥9 tháng lãi/năm mà KHÔNG ứng viên nào trong lưới qua được — giới hạn cấu trúc của cửa sổ 4 giờ/ngày, không phải rule yếu); **EURUSD KHÔNG có ứng viên nào vượt EU-P1** đồng thời cả WR lẫn lãi (ứng viên sống sót tốt nhất WR 58,3% nhưng lãi +85 < +131 và lân cận dao sắc) → giữ EU-P1 + cổng sáng. Phu chốt XA-M1 + giữ EU-P1 ngày 2026-12-06 19:23 +08 và lệnh áp CẢ GÓI một lần (quyết định đóng gói từ 12:09 +08 cùng ngày: không lật từng phần trước). **(b) Live:** `live.enabled_symbols: [XAUUSD, EURUSD]`, `capital.active_desks: [xauusd, forex]` — balance 10.000 → **5.000,00/desk** (kiểm qua code thật `resolve_live_capital`); mỗi desk đúng 1 symbol live nên risk/lệnh: XAUUSD 10% = **500,00 USD**, EURUSD 3% = **150,00 USD**. Lệch pha: XAUUSD +0s, EURUSD +60s. START ALL chỉ mở 2 process live. **(c) XA-M1 thay R2 làm phương pháp live XAUUSD, áp NGUYÊN VĂN từ `hunted-rules/XA-M1/rule.yaml`:** params SMA 12/34, RSI mua 50–70 / bán 25–50, cực trị 85/15, ADX≥35, ATR%≥0,0003, lọc H1 BẬT, SL 3.5×ATR, TP 1.25×SL (R:R 1,25:1), trailing TẮT, max hold 72, risk 10%; soft rule = CẢ 3 rule D1: `xauusd-d1-regime-filter` (countertrend SMA20, giữ từ A3/R2) + `xauusd-d1-persist-gate` (persist ≥ 3, giữ từ R2) + **`xauusd-d1-adx-gate` MỚI** (`d1_adx_min` 20 — "cắt đuôi lỗ": bỏ nó thì lãi gộp tăng +2.795 nhưng tháng tệ nhất −331, rớt rào −250 năm 2024; giữ nó thì tháng tệ nhất chỉ −107). Config trước v60 backup nguyên văn tại `docs/rule-backups/config.example.r2-pre-refocus.2026-12-06.yaml`. **Cổng AI block XAUUSD 0,50 GIỮ NGUYÊN — nhưng tương tác AI block × XA-M1 CHƯA kiểm chứng** (đợt săn là TA-only, không mô phỏng cổng AI): Phu quyết trước khi restart live. **(d) Cổng sáng neo ET (engine v5):** condition `hour_window` thêm khóa tùy chọn `tz` — có `tz` thì giờ của bar tín hiệu tính theo mui giờ IANA đó (`zoneinfo`, tự động DST), không có thì giữ nguyên hành vi UTC (tương thích ngược toàn bộ, test cũ xanh nguyên); validate báo lỗi LOUD khi `tz` không phải mui giờ hợp lệ. Config cả 2 symbol: `hours: [8, 9, 10, 11], tz: "America/New_York"`, effect `require` (ngoài cửa → HOLD lệnh MỚI; đóng lệnh đang mở không bị ảnh hưởng). `ta_sync.session_open()` cũng tôn trọng neo `tz` (nhận thêm `bar_time` từ context của live; thiếu thì None như cũ). Cửa sổ là trong-ngày nên không thêm điều kiện thứ — ngày không có bar thì không có lệnh. **(e) Lưới verdict sáng (máy VM):** `gen-verdict.py` thu `SYMBOLS` còn XAUUSD + EURUSD (BTCUSD gỡ hẳn — `--symbol BTCUSD` báo lỗi unknown symbol như các symbol đã gỡ khác); lưới slot MỚI cho cả 2 mã: **thứ Hai–thứ Sáu giờ New York, mỗi 30 phút từ 07:30 đến 12:30 ET** (11 slot/ngày/mã = 55/tuần/mã, thay lưới 239/tuần ở mục 88) — mở rộng ±30 phút quanh cửa giao dịch để verdict 07:30 tươi sẵn khi cửa mở lệnh mở 08:00 và có lượt chốt 12:30 sau khi cửa đóng; DST-aware bằng `zoneinfo` (hàm `morning_slot`); offset giữ nguyên XAUUSD +0m, EURUSD +2m; hysteresis (mục 86) + nudge giá XAUUSD không đổi; test hiệu chuẩn vàng vẫn xanh. `verdict-watch` trên Windows tự thu về 2 mã qua `watched_symbols` (lọc theo `live.enabled_symbols`, mục 93) — không sửa code Windows. **(f) BTCUSD research-only:** giữ nguyên `data.symbols`, params BTC-P1 và 2 soft rule D1 của nó cho backtest/nghiên cứu; không live, không sinh verdict, không kéo verdict. **(g) KHÔNG đổi:** EU-P1 nguyên văn từng số; params + soft rule của mọi symbol nghiên cứu khác (INTC/NVDA/USOIL/AMD/UKOIL/ETHUSD/BNBUSD); `data.symbols` đủ 10 symbol; bảng risk; cổng AI; mọi cổng cứng. **(h) Còn nợ xác nhận Exness:** XA-M1 mới có số Dukascopy (n=65 → WR 64,6% còn biên ±~6 điểm) — Phu chạy `backtest-xauusd-m1-exness.bat` trên Windows (35 tháng 01/2024–11/2026, config ship đã là XA-M1 + cổng sáng) và gửi log so sánh TRƯỚC khi tin live; live nhận config v60 chỉ sau khi restart quickstart. Test: `tests/test_rule94_v60.py` (9 test: tập live 2 mã + lệch pha; chia vốn 2 desk + risk/lệnh qua code thật; XA-M1 nguyên văn + 4 soft rule XAUUSD; EU-P1 nguyên văn + cổng sáng; hành vi cổng ship theo DST cho cả 2 mã; BTCUSD research-only còn đủ coverage nhưng ngoài live/verdict; AI block không đổi; backup pre-v60 giữ trạng thái R2) + test `hour_window` neo tz trong `tests/test_soft_rules.py` (7 test: helper zone, evaluate mùa đông/hè, fail-closed khi thiếu bar_time, validate tz, cổng qua generate_signals, tuần chuyển mùa tháng 3/2027, tương thích ngược UTC) và `tests/test_ta_sync.py` (3 test session_open theo tz) + cập nhật các test ghim trạng thái ship ở `test_config.py`, `test_d1_regime.py`, `test_rule91_v56.py`, `test_rule92_v57.py`, `test_rule93_v58.py`, `test_soft_rules.py`, `test_soft_rules_integration.py`.
95. **[ĐÃ CHỐT — 2026-12-07, Phu duyệt] Quickstart cho chọn broker Exness / FTMO (mặc định FTMO) + hồ sơ đăng nhập theo broker + ngoại lệ `allow_non_demo` có phạm vi cho hồ sơ ftmo** (v61): Phu lệnh 2026-12-07 00:23 +08 — đã chuyển sang FTMO (terminal cài ở `C:\Program Files\FTMO Global Markets MT5 Terminal`; tin nhắn của Phu gõ "Teẻminal" — lỗi gõ, tên thư mục thật là "Terminal", code nhận diện theo mẫu tên chứ không hardcode lỗi gõ) — quickstart phải cho chọn Exness hoặc FTMO, **mặc định là FTMO**; và lệnh bổ sung 2026-12-07 00:25 +08: tài khoản FTMO của Phu là tài khoản ĐƯỢC TÀI TRỢ (funded/thật) nên nới chặn demo-only CÓ PHẠM VI cho nó. **(a) Nhận diện + nhãn terminal:** auto-scan (`mt5_feed.find_mt5_terminals`, bản số nhiều của `find_mt5_terminal`) liệt kê mọi terminal: thư mục chứa "FTMO" → broker id `ftmo`, nhãn "FTMO"; khớp đường dẫn Exness đã lưu / thư mục chứa "Exness" → `exness` / "Exness"; còn lại → broker id rút gọn từ tên thư mục, nhãn nguyên văn. Đường dẫn FTMO chuẩn thêm vào `KNOWN_TERMINAL_PATHS` (sau 2 đường dẫn cũ — thứ tự đã ghim bằng test); rank quét 1 cấp đặt FTMO trước. `find_mt5_terminal` cũ giữ nguyên hành vi cho MT5Feed. **(b) Chọn ở quickstart:** có ≥2 terminal thì hỏi, liệt kê FTMO TRƯỚC, Enter = mặc định; **mặc định là FTMO mỗi khi có terminal FTMO — kể cả khi lần trước đã lưu broker khác**; không có FTMO thì mặc định là terminal đã lưu / terminal đầu tiên tìm thấy; đúng 1 terminal thì dùng luôn không hỏi; `MT5_TERMINAL_PATH` ghi đè thì không hỏi; `--check-only` không hỏi (lấy mặc định). Terminal đã chọn ghi vào `mt5.terminal_path` như cũ (vẫn là trường được giữ qua mọi lần tái tạo config). **(c) Hồ sơ đăng nhập theo broker:** `mt5.profiles.<broker_id>` trong config.yaml giữ `login`/`server` (và cờ `allow_non_demo`) RIÊNG từng broker — đổi broker qua lại không phải nhập lại. Di trú lần đầu: `login`/`server` top-level cũ (bản trước v61, chỉ có Exness) thành hồ sơ `exness`. Khi chạy với broker B: login/server lấy từ hồ sơ B, thiếu thì hỏi như cũ rồi lưu vào hồ sơ B; hồ sơ đang dùng được SAO vào `mt5.login`/`mt5.server` top-level lúc ghi config nên live/feed/listener đọc như cũ, không sửa đường đọc. `mt5.broker` ghi broker đang dùng. **(d) Mật khẩu DPAPI theo broker:** file riêng `%APPDATA%\DiamondX10Trading\mt5_password_<broker_id>.bin`; chỉ còn file goc `mt5_password.bin` thì nó là mật khẩu của hồ sơ `exness` (đọc fallback, không di chuyển/xóa file gốc); `MT5_PASSWORD` vẫn thắng khi có; `forget-password` xóa mật khẩu của broker ĐANG DÙNG (thêm `--broker <id>` để chỉ định; broker `exness` thì xóa cả file gốc fallback). **(e) Ngoại lệ demo-only CÓ PHẠM VI (thay câu "không nới chặn demo" trong lệnh 00:23 bằng lệnh 00:25):** cổng tài khoản (`execution.account_gate` + `check_demo_only`) qua khi tài khoản là demo **HOẶC** hồ sơ của broker ĐANG DÙNG (`mt5.profiles.<mt5.broker>`) có `allow_non_demo: true`. Mặc định false/vắng mặt ở MỌI nơi; `config.example.yaml` ship `allow_non_demo: true` **CHỈ** trong hồ sơ `ftmo` (hồ sơ `exness` ship false; top-level giữ `demo_only: true`). Cờ nằm ở hồ sơ KHÁC (không đang dùng) thì KHÔNG có tác dụng. Mọi điểm chặn đều qua cổng chung này: quickstart bước 5, live startup/chu kỳ + lệnh thử test-mode, listener `_ensure_mt5_connected`/`check_demo_only` khi bấm [Place order], `place_demo_order`, CLI `mt5-trade`, `test_run`. Mỗi lần tài khoản thật được chấp nhận qua cờ đều **in cảnh báo LOUD** ("WARNING: non-demo (funded/real) account accepted via profile flag allow_non_demo — broker: ftmo") ở quickstart + live startup và **ghi decisions log** (action `NON-DEMO-ACCEPTED`) — không bao giờ im lặng. Hai từ chối cấu hình cũ giữ nguyên và đứng TRƯỚC ngoại lệ: `mt5.demo_only: false` hoặc `data.provider: live/real` vẫn bị từ chối tuyệt đối. **(f) KHÔNG đổi:** mọi cổng cứng còn lại (kill switch, margin, drawdown quỹ, recommend-only — lệnh thật vẫn chỉ đi khi Phu bấm [Place order] trên Telegram), tham số giao dịch, cổng sáng, bộ sinh verdict; logic hậu tố symbol giữ nguyên theo tên server (server FTMO không chứa "Trial" → tên symbol gốc; `build_symbol_map` vẫn thử có hậu tố trước rồi tên gốc). Test: `tests/test_rule95_v61.py` (29 test: quét/nhãn terminal 4 tình huống; chọn terminal — mặc định FTMO dù đã lưu Exness, chọn theo số, 1 terminal không hỏi, env ghi đè, --check-only không hỏi; di trú + ghep mặc định + ghi config 2 hồ sơ/mirror/đổi qua lại; mật khẩu DPAPI theo broker + fallback + forget đúng phạm vi; cổng tài khoản — demo qua không cần cờ, thật không cờ bị từ chối, thật + cờ ở hồ sơ đang dùng qua + có cảnh báo + có log, cờ ở hồ sơ khác không qua).
96. **[ĐÃ CÓ — v64, 2026-12-07] Sửa lỗi quickstart bước 6 dry-run chết trên cả 4 desk (config sinh ra giữ provider `simulated`)**: Phu chạy quickstart trên Windows 2026-12-07 10:05 +08 — bước 1–5 qua hết nhưng dry-run cả 4 desk đều traceback `AttributeError: 'SimulatedFeed' object has no attribute 'account_info'` ở `_mt5_context`, "4 desk dry-run(s) failed", quickstart exit 1 TRƯỚC khi start live/web UI. **Nguyên nhân gốc (đã kiểm chứng trong code):** `_write_config` (quickstart.py) dùng `text.replace("provider: simulated", "provider: mt5", 1)` trên text của `config.example.yaml` — occurrence đầu tiên của needle là dòng COMMENT `# provider: simulated | mt5` trong mục `data:` (dòng 423), nên replace ghi vào comment và dòng thật `  provider: simulated` (dòng 427) còn nguyên → mọi `config.yaml` sinh ra giữ `data.provider = simulated`. `build_feed` vì thế trả `SimulatedFeed` (không có `account_info`), `_mt5_context` gọi `feed.account_info()` vô điều kiện, và `AttributeError` KHÔNG nằm trong tuple exception mà vòng dry-run catch (`ImportError, ConnectionError, ValueError`) → traceback thay vì báo lỗi sạch. Quickstart bước 1–5 và live không đi qua nhánh provider của `build_feed` nên mọi thứ khác vẫn chạy — lỗi chỉ lộ ở bước 6. **Fix (tối thiểu):** (a) neo replace provider vào dòng config thật — `"\n  provider: simulated"` → `"\n  provider: mt5"`; hai replace kề bên (`login: 0`, `server: ""`) đã kiểm tra: occurrence đầu tiên của chúng là đúng khối `mt5:` top-level (dòng 459/462, trước khối profiles 499+) nên giữ nguyên không đụng. (b) Cứng `_mt5_context`: feed không có `account_info` thì raise `ValueError` rõ ràng (provider 'simulated' không phục vụ được mt5-dry-run/mt5-trade; đặt `data.provider: mt5`) — ValueError đã được catch theo từng symbol trong vòng dry-run nên CLI chạy tay với config simulated báo lỗi sạch thay vì traceback; hành vi với MT5Feed thật không đổi. **KHÔNG đổi:** `config.example.yaml` vẫn ship mặc định `provider: simulated` (an toàn cho clone mới), `config.ftmo1.yaml`, mọi tham số giao dịch. Test: `tests/test_rule96_v64.py` (3 test: config sinh ra parse YAML có `data.provider == "mt5"` + comment còn nguyên + login/server đúng khối top-level — test provider FAIL trên code trước fix; `_mt5_context` với config simulated raise ValueError thay vì AttributeError — tái hiện đúng traceback của Phu trước fix).
97. **[ĐÃ CÓ — v65, 2026-12-07] Tự reset trạng thái vốn khi đổi tài khoản MT5 (equity-state.json không ghi chủ tài khoản)**: Sau khi Phu đổi Exness → FTMO (mục 95), web UI vẫn hiện 10.000,39 — điểm cuối đường cong vốn trong `decisions/equity-state.json` ghi từ thời Exness — vì file state không hề ghi nó thuộc tài khoản nào; tệ hơn, cơ chế neo lại của mục 75 chỉ xây lại guard khi số dư lệch > 5% nên đổi tài khoản cùng cỡ số dư (10.000,39 → 10.000,00, lệch 0,004%) giữ nguyên đường cong + vị thế đã lưu của tài khoản cũ trong im lặng. **Fix:** state được đóng dấu tài khoản {broker, login, server} — broker từ `mt5.broker` (mục 95), login/server ưu tiên `account_info` của tài khoản thật đang đăng nhập, thiếu mới rơi về tham số server và cfg `mt5.login`/`server` — mang theo trong guard state (`DrawdownGuard.account_key`, serialise qua `to_state`/`from_state`, ghi xuống file qua đường save duy nhất `save_guard_and_positions`). Khi live load state (`load_guard_and_positions` nhận `account_key` từ `run_live_cycle` — nơi đã giải tài khoản cho mục 75): dấu đã lưu KHÁC tài khoản hiện tại → sao lưu file state cũ thành `decisions/equity-state.backup-<broker cũ>-<login cũ>.json` (nguyên vẹn, không xóa dấu vết), xây guard mới từ số dư/desk capital hiện tại, bỏ vị thế đã lưu, in log `term.live.account_state_reset` (chỉ chứa broker/login/server — không bí mật nào). Kiểm tra đổi tài khoản chạy TRƯỚC và hợp thành với neo > 5% của mục 75: đổi tài khoản thì reset dù số dư lệch ít; cùng tài khoản mà số dư lệch > 5% vẫn neo lại như cũ. **Di trú (migration):** state trước v65 không có dấu → được NHẬN NUÔI và đóng dấu tài khoản đang chạy ở lần save kế tiếp, KHÔNG bao giờ reset vì thiếu dấu (nâng cấp cùng tài khoản không mất state); hệ quả phải nói thẳng: lần chạy v65 đầu tiên trên tài khoản KHÁC với tài khoản đã sinh ra state cũ sẽ nhận nuôi + đóng dấu cho tài khoản mới (state vô chủ thì không phân biệt được thuộc ai), nên ca đổi broker đã biết trước vẫn nên đổi tên file state bằng tay như đã hướng dẫn Phu. **Phạm vi:** chỉ đường live (`run_live_cycle`); listener/quickstart và CLI dry-run/trade không truyền `account_key` nên không kích hoạt cơ chế này. Test: `tests/test_rule97_v65.py` (đổi tài khoản → reset + backup đúng nội dung cũ + log; cùng tài khoản → giữ nguyên đường cong/vị thế; state không dấu → nhận nuôi + có dấu sau save; đổi tài khoản lệch < 5% vẫn reset; `account_identity` ưu tiên account_info + round-trip dấu qua guard state).

98. **[ĐÃ CHỐT — 2026-12-07, Phu duyệt] CHALLENGE CONFIG: live chỉ còn XAUUSD với XA-M1.FTMO1 cho FTMO Challenge Phase 1; EURUSD về research-only** (v66): Phu lệnh 2026-12-07 09:59 +08 "tập trung vào xauusd" — không rule EURUSD cho Phase 1 — và đã duyệt XA-M1.FTMO1 làm THE rule cho challenge (đợt săn 2026-12-07, `~/workspace/dx10-gold-analysis/hunt-ftmo1.md`, rule file `hunted-rules/XA-M1.FTMO1/rule.yaml`). **(a) Cái gì đổi trong `config.example.yaml`:** `strategy.per_symbol.XAUUSD` := params FTMO1 nguyên văn (SMA 10/34, RSI mua 50–75 / bán 30–45, cực trị 85/15, ADX ≥ 35, ATR% ≥ 0,0003, SL 3.0×ATR, TP 2.0×SL, trailing TẮT, max hold 144); soft rule `xauusd-morning-gate` GỠ — FTMO1 giao dịch MỌI GIỜ thị trường mở (bản gated cùng tham số pass chậm hơn và dip sâu hơn trong simulator — xem hunt-ftmo1.md); 3 rule D1 của XAUUSD GIỮ NGUYÊN (regime countertrend SMA20 + persist ≥ 3 ngày + ADX D1 ≥ 20); `risk.per_symbol_pct.XAUUSD`: 10.0 → 1.5; `live.enabled_symbols`: [XAUUSD, EURUSD] → [XAUUSD]; `capital.active_desks`: [xauusd, forex] → [xauusd]. **KHÔNG đổi:** AI block XAUUSD 0,50, `fund.total_capital_usd` 10.000, params EU-P1 + `eurusd-morning-gate` (giữ nguyên cho backtest/nghiên cứu), params + soft rule D1 của BTCUSD và mọi symbol khác, `data.symbols`. XA-M1 gốc (mục 94) còn nguyên văn tại `rules/XA-M1/rule.yaml` và trong config backup `docs/rule-backups/config.example.xa-m1-eup1-pre-ftmo1.2026-12-07.yaml`. **(b) Toán sizing — vì sao 1,5%:** trên tài khoản challenge $10.000, `resolve_live_capital` chia balance cho SỐ DESK ACTIVE — chỉ 1 desk nên desk XAUUSD nhận TOÀN BỘ $10.000, và 1,5% vốn desk = **$150/lệnh**. Mức cũ 10% = $500/lệnh bằng đúng giới hạn lỗ/ngày FTMO (−$500) và bằng nửa giới hạn lỗ tổng (−$1.000): MỘT lệnh dừng lỗ là chạm giới hạn tổng, nên mức cũ không thể dùng cho challenge. Mức $150 là % vốn desk, không phải số cố định: balance lên $10.500 (mốc pass +$500) thì 1,5% = $157,50/lệnh. **(c) Bằng chứng FTMO1:** simulator challenge trên engine thật (Dukascopy 1/2024–11/2026, 35 monthly starts + 153 weekly starts, kiểm tra floating equity từng bar M15 theo cực trị bất lợi, mốc ngày Europe/Prague): pass 97,1% (monthly) / 97,4% (weekly), BREACH 0% cả hai, median 46 ngày, equity thấp nhất $9.476 (cách sàn $9.000 đúng $476); xác nhận trên feed FTMO thật: 166 lệnh / WR 53,0% / +63,16R (35 tháng, cả 3 năm đều lãi). **(d) Phạm vi — CHỈ cho FTMO Challenge Phase 1:** config này là config challenge, không phải config live chung của quỹ. Quay lại bộ 2 desk XA-M1/EU-P1 (mục 94) sau challenge là MỘT QUYẾT ĐỊNH RIÊNG của Phu — không tự revert, không gộp vào mục này. **(e) Biết trước (known leftover):** `gen-verdict.py` trên VM vẫn sinh verdict EURUSD theo lưới cũ — vô hại vì `watched_symbols` mặc định lọc theo tập live nên verdict-watch Windows chỉ kéo XAUUSD; dọn generator là việc riêng sau (không chạm trong v66). Test: `tests/test_rule98_v66.py` (8 test: tập live XAUUSD-only + lệch pha; vốn 1 desk $10.000 + risk $150/lệnh qua code thật `resolve_live_capital` + risk_pct; params FTMO1 byte-equal rule file; 3 rule D1, không morning gate, không hour_window cho XAUUSD; EURUSD EU-P1 + gate giữ nguyên nhưng không live/không verdict; AI block + tổng vốn không đổi; backup pre-v66 giữ trạng thái XA-M1) + cập nhật test ghim config ship ở `test_rule91_v56.py`, `test_rule92_v57.py`, `test_rule93_v58.py`, `test_rule94_v60.py`, `test_config.py`, `test_d1_regime.py`, `test_soft_rules.py`, `test_soft_rules_integration.py`, `test_backtest_config_flag.py`. **(f) Correction điều khoản (2026-12-07, tối cùng ngày):** điều khoản Phase 1 dùng trong đợt săn FTMO1 bị ĐỌC SAI từ ảnh chụp — target đúng là **+$1.000 (10%)** (balance ≥ $11.000), tối thiểu **4 trading days**; Phase 2 target +$500 (5%); các giới hạn lỗ (−$500/ngày, −$1.000 tổng) KHÔNG đổi. Theo đó "mốc pass +$500" ở (b) đã bị thay thế: mốc pass đúng là $11.000 (ở mốc đó 1,5% vốn desk = $165/lệnh). Re-simulation ở điều khoản đúng (cùng trade list engine F-UNG-A1, risk $150, `ftmo_sim.py --target 11000 --min-days 4`, kết quả `~/workspace/dx10-gold-analysis/ftmo-sim-A1-WINNER-r150-target1000.json`): pass **94,3%** (monthly, 33/35) / **94,1%** (weekly, 144/153), BREACH vẫn **0%** cả hai, median **86 ngày** cả hai, equity thấp nhất KHÔNG ĐỔI $9.476 (monthly) / $9.468 (weekly) — phần pass giảm (~3 điểm %) đi vào unresolved (start tháng 10–11/2026 hết dữ liệu), không đi vào breach. Headline ở (c) (97,1% / 97,4%, median 46 ngày) là số ở điều khoản cũ, giữ làm lịch sử. FTMO1 vẫn là rule challenge; sizing $150/lệnh và mọi ngưỡng rule 99/100 không đổi.

99. **[ĐÃ CÓ] QUẢN LÝ DANH MỤC VỊ THẾ MỞ — Yuling review sau mỗi chu kỳ, đề xuất ĐÓNG SỚM qua Telegram** (v67; Phu lệnh 2026-12-07 19:47 +08: trước v67 hệ thống chỉ có cổng MỞ lệnh — tín hiệu 1–2 giờ sau có thể ngược với vị thế đã mở, hoặc các vị thế mở mâu thuẫn nhau, mà không có luật quản lý nào cho vị thế đang mở; quản lý + rủi ro thuần túy, KHÔNG hiển thị ở web UI / Record vì vị thế nằm trong MT5): **(a) Luồng:** sau mỗi chu kỳ live của 1 symbol (TA + FA đã tổng hợp — kể cả chu kỳ HOLD), `live._run_portfolio_review` giao cho `portfolio_review.run_portfolio_review` (`src/diamondx10/portfolio_review.py`): đọc vị thế mở THẬT từ MT5 (`mt5.positions_get`; feed mô phỏng / không có positions → danh sách rỗng → no-op, kể cả chế độ TEST), quyết định TỪNG ticket độc lập (vị thế hedge đối xứng xét riêng từng ticket): **hold** (chờ tiếp) | **watch** | **close** (đề xuất đóng sớm). Mọi review (mọi vị thế, mọi chu kỳ) ghi 1 dòng decisions log `PORTFOLIO-REVIEW` kèm lý do — bằng chứng truy vết; Telegram chỉ gửi THEO CẠNH: close → tạo 1 khuyến nghị đóng trong `decisions/pending-closes.json` + tin "PORTFOLIO REVIEW — Yuling" (vị thế, giá hiện tại, P/L theo USD và R, tuổi vị thế, lý do mâu thuẫn, trạng thái TA/FA) kèm nút **[Close now]** (`cls:<id>`) / **[Keep holding]** (`keep:<id>`); tối đa 1 khuyến nghị đóng đang sống cho mỗi vị thế — Phu đã bấm Keep với CÙNG tập lý do thì không nhắc lại (chỉ nhắc khi tập lý do đổi, hoặc khuyến nghị cũ hết hạn mà mâu thuẫn còn đó); watch → 1 tin thông tin (không nút) khi vị thế BƯỚC VÀO trạng thái watch. **(b) Ngưỡng — toàn bộ từ block `portfolio:` trong `config.example.yaml` (luật YAML theo chỉ thị 2026-11-28, không hardcode):** `enabled: true`; `close_on_ta_flip: true` (TA của chu kỳ ngược hướng vị thế: TA SELL vs long, TA BUY vs short); `close_on_fa_strong_opposite: true` (FA mạnh ngược theo ngưỡng rule 39: FA sell confidence ≥ `synthesis.fa_high_confidence` (0,6) vs long, FA buy ≥ 0,6 vs short — gồm cả trường hợp BLOCKED-FA-CONFLICT liên quan hướng của vị thế; verdict FA quá hạn `synthesis.verdict_max_age_hours` thì coi như không có FA, giống cổng FA của lệnh mới); `watch_loss_r: 0.5` (P/L tạm tính ≤ −0,5R, R = rủi ro kế hoạch = |entry − SL| × volume × contract size); `watch_age_frac: 0.75` (tuổi vị thế ≥ 75% × `max_hold_bars` của symbol theo khung chu kỳ); `telegram_ttl_min: 15` (khuyến nghị đóng sống 15 phút, dùng 1 lần — cùng kỷ luật lệnh chờ mục 41–43). **(c) Thực thi khi bấm [Close now]:** listener `close_pending_position` kiểm tra LẠI: khuyến nghị còn hạn + chưa dùng, kill switch TẮT, cổng tài khoản `execution.account_gate` qua (demo hoặc profile cho phép non-demo — FTMO), vị thế CÒN MỞ đúng ticket + đúng hướng trên MT5 (đã đóng/mất → báo "Position no longer open" và tiêu thụ khuyến nghị); rồi đóng bằng `execution.close_position` (deal ngược hướng TOÀN BỘ volume gắn ticket, giá bid để đóng long / ask để đóng short, deviation 20), sửa tin nhắn gốc thành "POSITION CLOSED — ticket #X" kèm giá đóng + P/L đã thực hiện (đọc từ history deals, fallback P/L tạm tính cuối), ghi log `PORTFOLIO-CLOSED-VIA-TELEGRAM`; MT5 từ chối → sửa tin kèm nguyên văn retcode/comment như luồng đặt lệnh. Khuyến nghị đóng được đánh dấu đã dùng ở MỌI đường kết thúc (closed/kept/gone/refused/failed). Nút [Keep holding] sửa tin thành "Kept — position left open by your choice", tiêu thụ khuyến nghị và ghi nhớ tập lý do đã từ chối vào `decisions/portfolio-review-state.json`. Chỉ chat được ủy quyền (`telegram.chat_id`) mới bấm được — dùng chung cổng auth của listener; callback chỉ mang id ngắn, thông số luôn lấy từ kho local. **(d) An toàn vòng lặp:** review nằm NGOÀI đường quyết định giao dịch — lỗi review (đọc vị thế, ghi state, gửi Telegram) không bao giờ làm hỏng chu kỳ live (try/except + log, cùng kỷ luật TA sync mục 83); review KHÔNG tự đóng vị thế — đóng chỉ khi Phu bấm nút, và KHÔNG đổi bất kỳ tham số nào của XA-M1.FTMO1 hay tập live XAUUSD-only (mục 98). Test: `tests/test_portfolio_review.py` (ma trận quyết định TA flip/FA mạnh/watch lỗ/watch tuổi/hold yên lặng, store TTL + single-use + pending theo ticket, state edge-trigger watch/keep, chạy review end-to-end với MT5 giả), `tests/test_listener_close.py` (đóng thành công với MT5 giả, vị thế đã mất, kill switch bật, hết hạn, keep, sai chat), `tests/test_rule99_v67.py` (ghim block `portfolio:` trong config ship + tích hợp chu kỳ live: review được gọi, lỗi review bị cô lập).
100. **[ĐÃ CÓ] SIẾT QUẢN LÝ DANH MỤC + ĐÓNG CỬA HẬU FETCH-NOW** (v68; Phu duyệt 2026-12-07 20:16 +08 "Siết cả hai hệ theo đề xuất" sau audit 20:14 +08 — mục 99 xét từng vị thế ĐỘC LẬP nên mù trước tổng lỗ ngày kiểu FTMO, đóng sớm chỉ sau 1 chu kỳ mâu thuẫn nên dễ whipsaw/mệt cảnh báo, và nút Fetch now của web UI vẫn ghi verdict chấm-từ-khóa vào kho verdict mà live đọc như verdict đang hiệu lực, vượt qua toàn bộ pipeline phân tích FA): **(a) Bền vững mâu thuẫn (contradiction persistence):** mâu thuẫn TA-lật (`ta_flip`) hoặc FA-mạnh-ngược (`fa_opposite`) phải xuất hiện `contradiction_cycles` chu kỳ review LIÊN TỤC (mặc định 2) mới thành đề xuất ĐÓNG; lần xuất hiện đầu chỉ là WATCH thông tin (contradiction-watch, gửi Telegram theo cạnh khi một LOẠI mâu thuẫn mới xuất hiện). Số đếm liên tục theo từng ticket + từng loại được lưu trong `decisions/portfolio-review-state.json` (`contra_counts`); chu kỳ vắng mặt thì đếm của loại đó reset về 0; TA và FA đếm độc lập. Lý do đóng khi kích hoạt ghi rõ "(persisted N consecutive cycles)". `review_position()` giữ nguyên ngữ nghĩa thuần của mục 99 — lớp bền vững nằm ở `run_portfolio_review`. Watch lỗ / watch tuổi (mục 99) không đổi. **(b) Leo thang tổng lỗ ngày (aggregate escalation — KHÔNG qua cổng bền vững, đây là van rủi ro cứng):** mỗi chu kỳ tính `day_loss = P/L đã thực hiện hôm nay + tổng P/L tạm tính của mọi vị thế mở`; nguồn P/L thực hiện là `risk.today_pnl_from_log()` — CÙNG nguồn live dùng cho khóa lỗ ngày 3%, live truyền vào qua điểm dán `_run_portfolio_review`, không dựng tracker thứ hai. `day_loss ≤ −daily_loss_escalate_usd` (350) → vị thế YẾU NHẤT (P/L tạm tính theo R thấp nhất; hòa thì theo USD tạm tính thấp nhất) nhận lý do đóng leo thang trích dẫn số tổng; `day_loss ≤ −daily_loss_close_all_usd` (425) → MỌI vị thế mở đều nhận lý do đóng. Hai ngưỡng nằm dưới đường cứng FTMO Phase 1 (lỗ ngày −500, lỗ tổng −1.000 USD) và trên khóa lỗ ngày 3% của quỹ (300 USD ở tài khoản 10.000). Lý do leo thang chạy qua đúng cơ chế lệnh chờ đóng / thông báo / chặn nhắc của mục 99, nhưng chặn nhắc sau [Keep holding] so theo TẬP LOẠI lý do (`kinds` lưu trong record lệnh chờ + `last_close_kinds` trong state) thay vì text — vì text thay đổi theo số đếm/số liệu tổng (state từ thời mục 99 chưa có kinds thì fallback so text như cũ). Nguồn P/L thực hiện không có (feed mô phỏng/test → `realized_today=None`) thì bỏ qua leo thang lặng lẽ, dòng log `PORTFOLIO-REVIEW` ghi rõ "[daily-loss escalation skipped: realized P/L source unavailable]", không bao giờ làm hỏng review. **(c) Ba khóa config mới trong block `portfolio:` của `config.example.yaml` (luật YAML theo chỉ thị 2026-11-28):** `contradiction_cycles: 2`, `daily_loss_escalate_usd: 350`, `daily_loss_close_all_usd: 425` — block đầy đủ nay là 9 khóa: `enabled`, `close_on_ta_flip`, `close_on_fa_strong_opposite`, `watch_loss_r`, `watch_age_frac`, `telegram_ttl_min` (mục 99) + 3 khóa trên. **(d) Fetch-now thành PREVIEW-ONLY:** `POST /api/fetch-now` (webapi.py) không còn `save_verdict` — verdict chấm điểm chỉ trả về UI kèm `verdict_stored: false` + `preview: true` và nhãn i18n `newsFetch.fetchNowPreviewNote` ("Preview only — not an official FA verdict" / "Chỉ là bản xem trước — không phải verdict FA chính thức"); việc lấy tin + đăng thẻ tin giữ nguyên; mốc `last_seen` của vòng rule 84 trỏ vào verdict ĐÃ LƯU mới nhất (không bao giờ vào timestamp của preview). Kho verdict (`decisions/fundamental-verdicts.json`) chỉ còn chứa verdict CHÍNH THỨC từ pipeline phân tích (VM cron / verdict-watch / file tay) — đó là thứ live và các khối hiển thị verdict đọc. Bộ chấm điểm `verdict_scorer.py` được giữ lại làm máy chấm preview và được CĂN THẲNG với generator trên VM: port thêm `_article_id` (mỗi article chấm mang `news_id`) + bảng cụm từ đã mở rộng 2026-12-07 của VM — test cross-check `test_cross_check_score_articles_matches_vm_generator` xanh trở lại. Test: `tests/test_rule100_v68.py` (đếm bền vững xuất hiện→watch / ×2→đóng / biến mất→reset / TA-FA độc lập; tổng lỗ ngày: trộn realized+floating, chọn vị thế yếu nhất + tie-break USD, close-all, ngưỡng đúng biên, leo thang không qua cổng bền vững, chặn spam + Keep theo kinds, realized None → bỏ qua có ghi log; điểm dán live truyền realized từ log + lỗi nguồn → bỏ qua), `tests/test_portfolio_review.py` + `tests/test_rule99_v67.py` cập nhật theo hành vi 2 chu kỳ, `tests/test_webapi_fetch_now.py` (fetch-now không đổi kho verdict, preview được gắn nhãn, verdict chính thức đã lưu không bị ghi đè, hysteresis vẫn áp theo verdict chính thức).
101. **[ĐÃ CÓ] `--no-webui` = START ALL CHẠY NGẦM (HEADLESS)** (v69; Phu lệnh 2026-12-07 20:17 +08: "khi chạy ./quickstart.bat --no-webui thì không mở giao diện web chứ vẫn start all (mode chạy ngầm)… cho đến khi muốn tắt thì ctrl + c" — trước v69, `--no-webui` chỉ setup rồi THOÁT, muốn chạy ngầm phải mở tay 3 cửa sổ PowerShell: live / telegram-listen / verdict-watch, và các tiến trình CLI độc lập đó không đọc được mật khẩu DPAPI đã lưu nên phải đặt `$env:MT5_PASSWORD` tay): **(a) Hành vi:** `quickstart.py --no-webui` (qua `quickstart.bat --no-webui` — file .bat chỉ chuyển tiếp `%*`, không đổi) chạy setup bình thường (bước 0–8, gồm cổng test_run ở bước 7) rồi START ALL ngay trong cùng cửa sổ bằng `quickstart._run_headless`: live cho MỌI desk active trong config (`capital.active_desks` qua `live.active_live_desks` — hiện XAUUSD-only, chế độ `--recommend-only`), `telegram-listen`, `verdict-watch` — CÙNG argv như nút START ALL của web UI (`webapi._start_all`), nhưng do quickstart tự quản. KHÔNG hỏi tương tác ở chế độ này (không hỏi 'chay live', không hỏi desk — desk lấy từ config). Banner in rõ: các thành phần, desk, symbol live (`live.enabled_symbols`), "Press Ctrl+C to stop". **(b) Vòng đời:** quickstart chặn ở foreground; output mỗi con được đọc theo dòng và in kèm tiền tố `[live-<desk>]` / `[listener]` / `[verdict-watch]`. Ctrl+C một lần → dừng sạch mọi con (terminate → chờ → quá timeout thì kill), in tóm tắt dừng, thoát 0. Một con chết bất thường → in rõ con nào + mã thoát, dừng các con còn lại, thoát khác 0. Một con không khởi động được → dừng các con đã chạy, thoát 1. Không để tiến trình mồ côi ở mọi đường thoát kiểm soát được. **(c) Mật khẩu:** mật khẩu MT5 đã giải ở bước setup (env / DPAPI theo broker / hỏi) nằm sẵn trong `os.environ` của tiến trình quickstart và được truyền xuống các con qua `_child_env()` — CHỈ trong bộ nhớ, không in ra, không ghi thêm ở đâu — khép papercut "CLI độc lập không đọc DPAPI" cho đường chạy ngầm (đường mở CLI tay vẫn như cũ). **(d) Giữ nguyên mọi đường khác:** quickstart.bat mặc định (chạy ngầm, không web UI — từ v75, mục 106), `quickstart.bat test`, `--check-only`, `--trade`, `--live-once`, `--live` tương tác, `python -m diamondx10 forget-password` — không đổi. Setup-only có cờ riêng MỚI `--setup-only` (chỉ setup rồi thoát, không web UI, không headless); các điểm gọi nội bộ/trong test từng dùng `--no-webui` cho mục đích setup-only đã chuyển sang `--setup-only`. Test: `tests/test_quickstart_headless.py` (quản lý tiến trình bằng tiến trinh giả: spawn đủ + đúng argv, env con mang MT5_PASSWORD, tiền tố output, con chết → dừng các con còn lại + rc 1, Ctrl+C mô phỏng → dừng sạch + rc 0, spawn lỗi → rc 1, con lì → kill sau timeout), ma trận cờ trong `tests/test_quickstart_webui.py` (--setup-only không gọi cả hai đường chạy; --no-webui gọi _run_headless, không gọi _start_webui), `tests/test_quickstart.py` (2 điểm gọi full-flow chuyển sang --setup-only). Kiểm chứng trên Windows (chạy .bat thật, Ctrl+C thật) là của Phu — bằng chứng ở đây là test Linux + đọc code.
102. **[ĐÃ CÓ] LISTENER LONG-POLL KHÔNG SPAM + DÒNG LOG TÍN HIỆU GỌN** (v70; Phu lệnh 2026-12-07 21:37 +08 sau khi log live hiện 1 dump thô dài: `generate_signals` nhúng toàn bộ list `patterns` — mọi mẫu hình nến phát hiện trên 60 bar, kèm chi tiết từng mẫu — vào dict tín hiệu, và `live.py` + `__main__.py` in NGUYÊN dict đó qua `tprint("term.live.signal", ...)` mỗi chu kỳ M15): **(a) Định dạng:** `signals.format_signal_line(sig)` trả 1 dòng duy nhất — action + reason + tóm tắt pattern: `HOLD — ADX 18.0 < 35 | patterns: 5 mau hinh tang, 3 mau hinh giam (score -0.12)`; tóm tắt + điểm (−1..1) lấy từ `patterns.pattern_summary` đã có, KHÔNG bao giờ `repr()` list patterns hay in dict; patterns rỗng → `khong co mau hinh (score +0.00)`; thiếu khóa / sig không phải dict / pattern lạ / điểm lạ → vẫn trả 1 dòng hợp lệ, không raise (dòng log không bao giờ được làm hỏng chu kỳ live). **(b) Điểm in:** cả 2 chỗ in dict thô — `live.py` (vòng live M15) và `__main__.py` (dry-run `mt5-trade`) — đều dùng lại template i18n sẵn `term.live.signal` (`"Signal: {sig}"` / `"Tín hiệu: {sig}"`) với chuỗi đã format; không còn chỗ nào trên đường live/dry-run in dict tín hiệu hay list patterns thô (đã grep: lệnh `signals` của CLI vẫn in nguyên dict theo yêu cầu — đó là lệnh kiểm tra 1 lần theo tay người dùng, không phải log chu kỳ — và `term.live.order_sent` chỉ in dict kết quả lệnh MT5 nhỏ, không phải tín hiệu, nên giữ nguyên). Telegram đã sạch từ trước (mọi tin gửi qua builder đã format, không chỗ nào chạm `patterns`) nên không đổi. **(c) Không đổi hành vi (nửa log):** chỉ log terminal — tín hiệu, gate, sizing, Telegram, TA sync giữ nguyên. **(d) Listener long-poll không spam (Phu lệnh 2026-12-07 21:44 +08 — console listener lặp cảnh báo \"khong goi duoc getUpdates (The read operation timed out)\" mỗi chu kỳ):** nguyên nhân gốc — `telegram._post` dùng chung timeout urllib 10 giây cho MỌI lệnh Bot API, trong khi `get_updates(timeout=30)` là long-poll 30 giây nên client tự cắt ở 10 giây, `_post` in cảnh báo, `get_updates` trả `[]` (không phân biệt được poll lặng lẽ với lỗi) và vòng lặp listener ngủ rồi lặp lại. **Timeout theo lệnh:** `_post(..., timeout=...)`; `get_updates` gọi với timeout HTTP = poll + 15 (mặc định 30 → 45 giây); các lệnh ngắn (send/edit/answer) giữ `TIMEOUT_SECONDS` = 10 giây (đủ cho request/response ngắn; kéo dài chỉ làm chậm phát hiện lỗi trên đường đặt lệnh). **Hợp đồng None-vs-[]:** `get_updates` trả list khi gọi thành công (có thể `[]` khi không có update mới) và `None` khi lỗi (mạng/timeout/HTTP/JSON/thiếu token); lỗi truyền tải không in ở tầng `_post` (`quiet=True` cho getUpdates) và thiếu token cũng không in — caller (listener) gom cảnh báo. **Throttle + backoff ở listener (`run_listener`):** `None` = lỗi; exception từ `get_updates` đi chung đường này. Đếm lỗi liên tiếp: lần 1 in 1 cảnh báo (`term.listener.get_updates_error` khi có exception, `term.listener.get_updates_failed` khi None — kèm số giây sẽ nghỉ), các lần sau im lặng trừ tóm tắt mỗi 20 lần (`term.listener.get_updates_failed_summary`), poll thành công (kể cả `[]`) thì reset đếm và in 1 dòng khôi phục (`term.listener.get_updates_recovered`); ngủ sau lỗi tăng gấp đôi từ `interval_sec` (mặc định 5 → 5, 10, 20, 30, 30, … giây, trần 30). Chế độ `once` giữ nguyên: lỗi → cảnh báo 1 lần rồi trả 1; Ctrl+C giữ nguyên. Taps vẫn xử lý như cũ (update đến là getUpdates trả ngay; offset chỉ tăng khi update đã xử lý) — chỉ hết spam cảnh báo. Test: `tests/test_rule102_v70.py` (đơn vị: HOLD có pattern / patterns rỗng / BUY / thiếu khóa; hồi quy: chu kỳ live HOLD in đúng 1 dòng `Signal:` gọn, không `{`, không `bar_index`/`detail`), `tests/test_terminal_i18n.py` cập nhật theo hành vi mới (test giới hạn đã biết trước đây khẳng định chi tiết pattern trong dòng `Signal:` nay khẳng định dòng gọn), `tests/test_telegram_keyboard.py` (hợp đồng None-vs-[] + timeout poll+15 + send giữ timeout 10), `tests/test_listener_polling_v70.py` (mới: throttle/backoff/khôi phục, once → 1, lỗi raise đi chung đường).

103. **[ĐÃ CÓ] BẢN GHI TA SYNC MANG THÊM TRẠNG THÁI D1** (v72; Phu duyệt 2026-12-08 18:57 +08): bản ghi TA sync (mục 83 — `ta_sync.build_record`, file `ta/<desk>-latest.json` + mirror local) thêm 2 trường trong `indicators`: **`d1_trend`** — regime D1 (`"up"`/`"down"`/`"flat"`, CÙNG định dạng giá trị với `h1_trend` hiện có) và **`d1_adx`** — ADX14 D1 dạng số. **Nguồn giá trị:** live `process_symbol` ĐÃ tính sẵn cho 3 soft rule D1 (mục 87/89: `d1_countertrend` → `multitimeframe.d1_regimes_for_periods`; `d1_adx_min`/`d1_persist_min` → `D1QuantitiesIndex.adx_at`) rồi truyền vào `generate_signals` — v72 chỉ luồn đúng các giá trị đó qua state tích lũy `_ta` vào bản ghi, KHÔNG tính D1 lần hai ở nơi khác. `d1_regimes` là dict theo `sma_period` của các rule `d1_countertrend`: nhiều period thì lấy period nhỏ nhất (XAUUSD live chỉ có 1 rule — `sma_period: 20`). **Fail-open như chính các soft rule:** symbol không có rule D1, hoặc thiếu bar D1 → cả 2 trường `null`, bản ghi vẫn xây bình thường, không bao giờ raise. **Mục đích:** phía VM tính Điểm xu hướng TA (`compute_trend_score` trong `gen-verdict.py` — trọng số D1 0,40 / H1 0,35 / M15 0,25, thang 0–1) trước đây không có trường D1 nên tầng D1 luôn tính 0; từ v72 điểm dùng đúng tầng D1 thật (consumer map `"up"` → +1, `"down"` → −1, `"flat"` → 0 — khớp định dạng regime). **Chỉ cộng thêm, không đổi hành vi:** không trường cũ nào đổi; tín hiệu, gate, soft rule, sizing, thứ tự chu kỳ giữ nguyên. Trường chỉ xuất hiện trong bản ghi sau khi Phu pull + khởi động lại live trên Windows. Test: `tests/test_ta_sync.py` (schema có `d1_trend`/`d1_adx`; dạng dict `{direction}`; `d1_adx` không phải số → null; thiếu dữ liệu → null không raise), `tests/test_d1_regime.py` (live: bar D1 tăng đều → bản ghi `d1_trend "up"`; đủ 3 rule FTMO1 → `d1_adx` là float > 0; thiếu bar D1 → cả 2 null, chu kỳ vẫn TRADED fail-open).

104. **[ĐÃ CÓ] TẤT TOÁN CƯỠNG BỨC TRƯỚC QUÃNG NGHỈ THỊ TRƯỜNG DÀI — PHƯƠNG ÁN C CỦA AUDIT FTMO INTRADAY LÊN LIVE** (v73; Phu lệnh 2026-12-08 21:52 +08 "Chuyển đổi lên live luôn" — áp dụng NGAY ở Phase 1, ghi đè khuyến nghị chờ-funded của audit): **(a) Cơ sở:** audit 2026-12-08 (`~/workspace/dx10-gold-analysis/ftmo-intraday-audit.md` + phụ lục C) kiểm chứng từ FAQ chính thức FTMO: hạn chế giữ lệnh qua quãng nghỉ > 2 giờ KHÔNG áp dụng trong Evaluation (Challenge + Verification) ở cả Standard lẫn Swing — nó chỉ áp ở FTMO Account (funded) loại Standard, và kể cả ở đó luật thật là đóng trước mọi quãng nghỉ thị trường **dài hơn 2 giờ** (cuối tuần, nghỉ lễ dài); quãng nghỉ ngày của vàng chỉ 1 giờ (17:00–18:00 ET) nên giữ qua đêm thường vẫn hợp lệ. Phương án C (chỉ phẳng trước quãng nghỉ > 2 giờ, giữ nguyên mọi lệnh vắt 1 quãng nghỉ ngày) đã đo đầy đủ bằng đúng replica walker của đợt săn FTMO1 trên Dukascopy 2024–2026: **180 lệnh, WR 54,4%, +74,27R so với +69,39R gốc (+7,0%)**, mô phỏng challenge ở điều khoản đã sửa **pass 97,1% (monthly) / 96,1% (weekly), 0 breach, median 80/81 ngày, dip $471/$479** (gốc 94,3%/94,1%, 86 ngày, $524/$532) — **in-sample trên Dukascopy, chưa kiểm chứng ngoài mẫu, không phải feed FTMO** (đọc đúng ở phụ lục C). **(b) Cơ chế (module mới `src/diamondx10/long_break_flat.py`, điểm dán `live._run_long_break_flat` chạy ngay sau review danh mục mỗi chu kỳ):** với mỗi symbol được bật, nếu giờ ET hiện tại nằm trong cửa sổ đóng (`close_lead_minutes` phút ngay trước khi quãng nghỉ bắt đầu) thì live đóng **TOÀN BỘ** vị thế mở của symbol đó ở giá thị trường, toàn bộ volume, qua `execution.close_position` (cùng cổng tài khoản như mọi lệnh đóng; `close_position` thêm 2 tham số tùy chọn `reason_label`/`order_comment`, mặc định giữ nguyên văn bản mục 99). Đây là cơ chế **TUÂN THỦ TỰ ĐỘNG — KHÔNG qua nút bấm Telegram**, khác hẳn đóng sớm đề xuất mục 99/100. Mỗi lần đóng ghi 1 dòng decisions log `CLOSE` với lý do **LONG-BREAK-FLAT**; đóng thất bại ghi dòng `LONG-BREAK-FLAT-FAILED` LOUD và thử lại ở các chu kỳ sau còn trong cửa sổ. Sau 1 chu kỳ có đóng/thất bại, gửi **1 tin Telegram thông tin** qua CÙNG đường gửi như tin WATCH mục 99 (stream 3, không nút, không tạo stream mới). Lỗi của cơ chế không bao giờ làm hỏng chu kỳ live (nuốt lỗi từng vị thế + try/except ở điểm gọi, cùng kỷ luật mục 83/99). **(c) Các quãng nghỉ kích hoạt (mọi tính toán theo giờ ET, `America/New_York` tự theo DST):** (i) đóng cửa thứ Sáu 17:00 ET (nghỉ cuối tuần ~49 giờ — quy tắc theo thứ, không cần danh sách ngày); (ii) ngày **đóng cửa sớm** trong `early_close_et` (lễ Mỹ: MLK, Presidents, Memorial, Juneteenth, Quốc khánh, Labor Day, Thanksgiving — 14:30 ET; đêm Giáng Sinh / đêm Tết — 13:45 ET; giờ đóng lấy theo phép phát hiện quãng nghỉ trên dữ liệu Dukascopy của audit); (iii) **tối trước** ngày nghỉ cả ngày trong `holiday_dates_et` — phẳng ở cửa sổ trước 17:00 ET của ngày giao dịch liền trước (Giáng Sinh, Tết dương lịch, Good Friday, Giáng Sinh bù). Mọi ứng viên đều phải qua kiểm tra độ dài quãng nghỉ > `break_threshold_hours` (mặc định 2) tính theo lịch mở lại 18:00 ET suy ra. **Quãng nghỉ ngày 17:00–18:00 ET (1 giờ) KHÔNG bao giờ kích hoạt.** Danh sách lễ seed cho 12/2026–12/2027 trong config kèm comment bắt buộc rà soát định kỳ đối chiếu FTMO Trading Updates (FTMO có thể lệch lịch CME). **(d) Config (luật YAML theo chỉ thị 2026-11-28 — block mới `long_break_flat:` ở gốc `config.example.yaml`, KHÔNG hardcode):** `enabled: true` (cổng tổng), `break_threshold_hours: 2`, `close_lead_minutes: 15`, `holiday_dates_et: [...]`, `early_close_et: {ngày: "HH:MM"}`, `per_symbol: {XAUUSD: {enabled: true}}` — opt-in theo symbol (không liệt kê = tắt), khóa riêng ghi đè khóa chung; thiếu block = TẮT. **(e) Xấp xỉ đã chấp nhận:** walker của phép đo đóng ở GIÁ ĐÓNG CỬA của bar M15 cuối trước quãng nghỉ; live đóng ở giá thị trường **trong cửa sổ lead** (vd cửa sổ thứ Sáu 16:45–17:00 ET) — chênh lệch tối đa 15 phút cuối phiên, ghi rõ ở đây và trong docstring module. **(f) KHÔNG đổi:** tham số vào lệnh XA-M1.FTMO1 (mục 98), rule 39, AI block, review danh mục mục 99/100, sizing — cơ chế chỉ ĐÓNG vị thế, không mở lệnh, không đổi tín hiệu. Cửa sổ tin ±2 phút ở funded Standard (audit §1.2) là rủi ro tuân thủ RIÊNG, mục này không xử lý. **(g) Lưu ý vận hành lần đầu:** đây là lần đầu live TỰ đóng vị thế không qua bấm nút (mọi lần đóng trước đây đều qua [Close now] của Phu) — **lần phẳng thứ Sáu đầu tiên là thứ Sáu 2026-12-11** (cửa sổ 16:45–17:00 ET = 05:45–06:00 SGT thứ Bảy 12/12): cần mắt người đối chiếu tin LONG-BREAK FLAT + dòng log với vị thế thật trên MT5. Test: `tests/test_rule104_v73.py` (config ship chỉ bật XAUUSD; cửa sổ thứ Sáu kích hoạt đúng biên 16:45/16:44/17:00; quãng nghỉ ngày không kích hoạt; đóng cửa sớm lễ + tối trước ngày nghỉ cả ngày kích hoạt; đóng hết vị thế + dòng log LONG-BREAK-FLAT + tin thông tin không nút; đóng thất bại ghi LONG-BREAK-FLAT-FAILED không raise; symbol tắt / không vị thế thì no-op; điểm dán live), `tests/test_terminal_i18n.py` (ghim số khóa i18n cập nhật theo khóa cảnh báo mới).
105. **[ĐÃ CÓ] TIN TA THÔ M15 GỬI THẲNG TỪ MÁY WINDOWS LÊN TELEGRAM — FORMAT B** (v74; Phu lệnh 2026-12-11 ~10:00 +08, chọn Format B — giải thích tiếng Việt — trong 3 mẫu đề xuất): **(a) Cơ chế (module mới `src/diamondx10/ta_raw_post.py`, điểm dán `live.run_live_cycle` chạy ngay sau TA sync mục 83 mỗi chu kỳ):** sau khi TA M15 được tính, live gửi THẲNG 1 tin TA thô lên kênh DiamondX10 Insights (chat id -1005620880013) qua CÙNG đường gửi như tin khuyến nghị lệnh (`telegram.send_message`, cùng bot/token, parse_mode HTML, escape &<>). Mọi chu kỳ đều gửi, kể cả :00/:30 (trước đây hook VM bỏ qua các nhịp này). Đẩy TA lên GitHub (mục 83) GIỮ NGUYÊN — VM vẫn đọc TA từ đó để chạy verdict / bắt tín hiệu; chỉ phần gửi Telegram chuyển từ hook VM sang máy Windows (hook VM tắt sau khi xác nhận được 1 bài do Windows gửi). **(b) Format B (cố định, máy tự sinh — không AI viết lại):** header `<b>XAUUSD · TA M15 — HH:MM SGT</b>` (giờ chu kỳ theo giờ Singapore, UTC+8 cố định, không DST); dòng tín hiệu kèm gloss (HOLD → "chờ — chưa có lệnh mới", BUY → "mua", SELL → "bán"); 5 bullet giải thích bằng luật cố định theo ngưỡng luật live — SMA10 vs SMA30 (dấu </>/= theo dead-band 0,05% như Điểm xu hướng TA v2; "<" → "giá ngắn hạn dưới trung bình → đang giảm", ">" → "giá ngắn hạn trên trung bình → đang tăng", "=" → "đi ngang"), RSI (≤30 quá bán; 30–45 trên vùng quá bán nhưng trong vùng chặn bán; 45–50 trung tính; 50–75 trong vùng mua; ≥75 quá mua), ADX (≥35 xu hướng đang mạnh, <35 chưa đủ mạnh), H1/D1 (up → tăng, down → giảm), Điểm xu hướng TA v2 (`compute_trend_score` port trung thực từ `gen-verdict.py` của VM: 0,5 + 0,5×(0,40·D1 + 0,35·H1 + 0,25·M15), M15 từ dấu SMA10−SMA30, dead-band 0,05% SMA30, fallback về ta_signal — hàm VM trả dict nên parser cũ ép float đã lặng lẽ làm mất dòng điểm trong các bản thô hook VM, module mới parse đúng `score` từ dict); dòng "Vì sao {SIGNAL}:" ánh xạ xác định từ lý do máy (quá bán / RSI trong 30–45 + luật mềm chặn SELL / ADX dưới 35, còn lại giữ nguyên văn lý do đã escape); chu kỳ BUY/SELL kèm dòng Entry/SL/TP (+ Risk/Vol khi có) và dòng báo lệnh chờ khi có pending_order_id; cuối tin luôn "Không phải lời khuyên đầu tư. — TA hệ thống (raw)". Thiếu chỉ số thì in "—" / bỏ dòng, không bao giờ crash. **(c) An toàn + chống trùng:** chỉ XAUUSD; chỉ gửi khi `telegram.enabled` bật + có token + block `ta_raw_post` bật (mặc định bật; `insights_chat_id` trong `config.example.yaml` ghi đè id kênh, mặc định -1005620880013); mỗi stamp chỉ gửi 1 lần (state `decisions/ta-raw-post-state.json`, ghi atomic tmp + os.replace; chạy lại cùng stamp thì bỏ qua); lỗi gửi không bao giờ làm hỏng chu kỳ live (nuốt lỗi ở điểm gọi như mục 83/99/104), không ảnh hưởng TA sync GitHub hay giao dịch. **(d) KHÔNG đổi:** tham số vào lệnh XA-M1.FTMO1, rule 39, AI block, review danh mục, TA sync GitHub, mọi đường Telegram cũ (khuyến nghị lệnh vẫn đi chat riêng). Test: `tests/test_rule105_v74.py` (builder: HOLD/BUY/SELL + gloss, đủ dải RSI, ADX trên/dưới 35, SMA tăng/giảm/bằng/thiếu, thiếu chỉ số, điểm xu hướng dict/float/lỗi, dòng Entry/SL/TP + Risk/Vol, dòng lệnh chờ, escape HTML của lý do, các ca ánh xạ Vì-sao; post: chống trùng theo stamp, chỉ XAUUSD, telegram tắt / ta_raw_post tắt thì không gửi, gửi lỗi không raise + không đánh dấu; parse_mode HTML qua send_message; điểm dán live qua run_live_cycle với MT5/feed giả).

106. **[ĐÃ CÓ] QUICKSTART MẶC ĐỊNH CHẠY NGẦM, `--webui` MỚI MỞ WEB UI** (v75; Phu lệnh 2026-12-11 ~10:25 +08 — đổi mặc định quickstart): **(a) Hành vi:** `quickstart.bat` (qua `quickstart.py`, file .bat chỉ chuyển tiếp `%*`) không có cờ thì sau setup (bước 0–8) START ALL chạy ngầm ngay trong cửa sổ đó — live mọi desk active + `telegram-listen` + `verdict-watch`, KHÔNG mở web UI, đến Ctrl+C; chỉ khi có `--webui` mới mở web UI (server con `python -m diamondx10 webapi`, http://127.0.0.1:8000) rồi giữ ở foreground đến Ctrl+C. `--no-webui` vẫn được chấp nhận (giờ là mặc định, giữ lại để tương thích) — không đổi hành vi. `--setup-only`, `--trade`, `--live-once`, `--live`, `--check-only`, `quickstart.bat test` không đổi; `start-webui.bat` (mở UI đơn lẻ) không đổi. **(b) Chỗ đổi:** `quickstart.py` (argparse thêm `--webui`, đảo nhánh cuối main), header `quickstart.bat`, docstring, `docs/mt5-demo.md`, `docs/dx10-flow.md`, `docs/web-ui.md`. Test: `tests/test_quickstart_webui.py` (mặc định → `_run_headless`, `--webui` → `_start_webui`, `--no-webui` → `_run_headless` như cũ, `--webui` có trong `--help`).
107. **[ĐÃ CÓ] SỬA LỖI 400 KHI GỬI TIN TA THÔ FORMAT B — DẤU < > PHẢI ESCAPE THÀNH THỰC THỂ HTML** (v76; sửa lỗi v74 phát hiện 2026-12-11 ~12:18 +08): 2 chu kỳ đầu chạy code v74 (12:00 stamp 20261211-0400, 12:15 stamp 20261211-0415) đều gửi lỗi — live in `CANH BAO Telegram: khong goi duoc sendMessage (HTTP Error 400: Bad Request)` + `CANH BAO ta-raw-post: gui that bai`. Nguyên nhân: dòng SMA trong Format B chứa dấu `<` thô (`SMA10 3,649.7 < SMA30 3,673.9`) trong khi tin gửi với parse_mode HTML — Telegram yêu cầu mọi `<`, `>`, `&` ngoài thẻ phải escape, nên trả 400 `can't parse entities: Unsupported start tag "" at byte offset 110` (đúng vị trí dấu `<`); tái hiện từ VM với cùng token/bot và cùng nội dung tin đã xác nhận lỗi, loại trừ nguyên nhân token/chia sẻ token (token Windows đã kiểm chứng OK bằng `telegram-test`). Sửa: `_sma_bullet` trong `src/diamondx10/ta_raw_post.py` dùng `&lt;` / `&gt;` cho dấu so sánh (Telegram hiển thị lại đúng `<` / `>`, mẫu Format B đã chốt không đổi về mặt nhìn); đồng thời escape cả chữ xu hướng H1/D1 và pending_order_id (phòng cùng lỗi 400 từ dữ liệu máy khác). Kiểm chứng: gửi lại đúng nội dung tin 12:15 đã sửa qua Bot API thật → `ok: true`, message_id 122, nội dung hiển thị `SMA10 3,649.7 < SMA30 3,673.9` đúng mẫu. Test: `tests/test_rule105_v74.py` thêm 3 test hồi quy (dấu `<`/`>` thành thực thể ở cả xu hướng giảm/tăng, chữ xu hướng chứa thẻ bị escape, helper `_assert_telegram_html_safe` quét không còn `<` `>` `&` thô ngoài thẻ); ví dụ chuẩn 09:45 và test_sma_direction cập nhật kỳ vọng sang `&lt;`/`&gt;`. Toàn bộ test: 1918 passed, 27 skipped.
108. **[ĐÃ CÓ] XA-AW1 THAY XA-M1.FTMO1 LÀM RULE LIVE XAUUSD — CHỈ MỞ LỆNH MỚI TRONG KHUNG GIỜ THỨC CỦA PHU** (v77; Phu duyệt 2026-12-14: "Duyệt XA-AW1: chuẩn bị bản live để tôi pull" + "FA cũng theo TA luôn, FA bỏ 2 buổi là buổi sáng phiên á và buổi chiều phiên mỹ, rich cũng bỏ 2 phiên đó" + "Cập nhật git hub luôn, tất cả liên quan khung thời gian đều phải được cập nhật"): **(a) Lý do:** Phu ngủ qua sáng Á (07:00–12:00 SGT) và chiều Mỹ (12:00–17:00 ET) nên không bấm được khuyến nghị lệnh (hết hạn 15 phút) trong hai khung đó — FTMO1 (mục 98, mọi giờ) có 63/172 entry backtest rơi vào giờ ngủ, nên hiệu quả live thật của nó thấp hơn backtest. Khung thức = chiều Á + sáng Âu + chiều Âu + sáng Mỹ = entry 12:15 SGT–12:00 ET (mùa đông EST 12:15–01:00 SGT hôm sau; mùa hè EDT 12:15–00:00 SGT). **(b) Rule XA-AW1 (áp nguyên văn từ `rules/XA-AW1/rule.yaml`):** SMA 12/34, RSI mua 50–70 / bán 30–50, cực trị 85/15, ADX≥35, ATR%≥0,0003, lọc H1 BẬT, SL 3,0×ATR, TP 2,5×SL, trailing TẮT, max hold 72 bar M15 (18h), risk 1,5% = $150/lệnh (không đổi); soft rule = 3 rule D1 giữ nguyên (countertrend SMA20 + persist ≥3 + ADX D1 ≥20) + **2 rule cổng khung thức mới** `xauusd-awake-window-sgt` (hour_window require, tz Asia/Singapore, hours [12–23, 0]) và `xauusd-awake-window-et` (hour_window require, tz America/New_York, hours [23, 0–11]) — giao của hai rule là nến tín hiệu UTC 4–16 (EST) / 4–15 (EDT), entry khớp bar kế tiếp; hours đọc theo giờ nến tín hiệu (`bar_time`), thiếu bar_time thì fail-closed. Chỉ lệnh MỚI bị cổng (soft rule không bao giờ chặn đóng lệnh — `reversal_exit` dùng đường tín hiệu thô; SL/TP gắn sẵn từ lúc mở lệnh, time-exit và rule 104 chạy mọi giờ). **(c) Bằng chứng (săn 2026-12-14 trong khung thức, brief đăng ký trước `hunt-awake-window-brief.md`, báo cáo `hunt-awake-window.md`):** lưới 2.592 + 3.675 ứng viên, 570 trade list mô phỏng, 8 ứng viên qua mọi rào nghiêm; winner B487 engine xác nhận 113/113 lệnh khớp replica (ΔR 0,00000): 113 lệnh, WR 54,9%, +66,23R, expectancy +0,586R, 20/35 tháng lãi (20/26 tháng có lệnh), tháng tệ nhất −1,09R, từng năm 2024 +11,49R / 2025 +22,48R / 2026 +32,26R. Mô phỏng điều khoản đúng vòng 1 (target $11.000, min 4 ngày, sàn $9.000) ở $150: monthly pass 94,3% (33/35), 0 breach, median 90 ngày, dip tệ nhất $417 (equity min $9.583); weekly 94,1% (144/153), 0 breach, median 93, dip $417; cohort monthly 2024/2025 pass 100%, 2026 81,8% + 2 unresolved, 0 breach mọi cohort. Nhạy cảm risk: $100 → 94,3% / 166 ngày / $278; $200 → 97,1% monthly / 94,8% weekly, 0 breach, median 80/71, dip $557 ($200 là quyết định riêng, ship giữ $150). Vòng 2 (target $10.500): pass 97,1% monthly / 96,1% weekly, median 51,5/49, dip $417. So với FTMO1 không cổng (94,3% / 86 ngày / $524): dip nông hơn $107, expectancy cao hơn (+0,586R so với +0,404R), median chậm hơn 4 ngày và đuôi chậm hơn (mean 113,6 so với 100,4; p90 232 so với 191) — đổi lại mọi entry đều bấm được. Cổng live hai rule tz đã chứng minh trùng khớp cổng backtest trên 105.216 bar M15 (2024–2027), 0 lệch. **(d) Đồng bộ khung giờ toàn hệ:** FA bỏ 2 buổi sáng Á (07:00) và chiều Mỹ (01:00) — còn 4 vòng cố định 13:00 / 16:00 / 20:00 / 21:00 SGT + vòng theo tín hiệu TA (tín hiệu nay chỉ sinh trong khung thức); Rich (Spark/X) chỉ đăng TA/comment/trả lời thread trong khung thức; TA vẫn tính mỗi M15 cả tuần 24/5 (ngoài khung tín hiệu là HOLD do cổng). Format B cập nhật dải RSI theo XA-AW1 (mua 50–70 / bán 30–50) + dòng Vì-sao cho cổng khung thức. **(e) Phone TA mirror:** `phone-ta/phone_ta.py` cập nhật params XA-AW1 + cổng `awake()` (DST tay qua `et_offset_hours`, fail-closed khi thiếu bar_time; TA vẫn chạy cả tuần, chỉ tín hiệu vào lệnh bị cổng); bản ghi TA `sma30` = SMA chậm (34) khớp ngữ nghĩa bản ghi Windows. **(f) FTMO1 giữ nguyên:** `config.ftmo1.yaml` + backup nguyên văn `docs/rule-backups/config.example.ftmo1-pre-aw1.2026-12-14.yaml`; quay lại FTMO1 là quyết định riêng. **(g) Còn nợ xác nhận feed FTMO:** XA-AW1 mới có số Dukascopy — Phu chạy `backtest-xauusd-aw1-ftmo.bat` (config `config.aw1.yaml`, 35 tháng trên `data/history.db` FTMO) và gửi `backtest-xauusd-aw1-ftmo.log` để so sánh trước khi tin live; live nhận config v77 chỉ sau pull + restart quickstart. Vị thế mở có thể sống tối đa 18h qua giờ ngủ — SL/TP gắn sẵn chặn lỗ ở mức risk $150, rule 104 + leo thang lỗ ngày là van tự động; đề xuất đóng sớm vẫn cần Phu bấm (đường tối ưu, không phải biên an toàn). **(h) KHÔNG đổi:** risk $150, rule 39, AI block 0,50, review danh mục mục 99/100, rule 104, luồng khuyến nghị/bấm nút, EU-P1 + cổng sáng (research-only), params mọi symbol nghiên cứu khác. Test: `tests/test_rule108_v77.py` (params ship nguyên văn + khớp rule file; 5 soft rule XAUUSD đúng tz/hours; biên cổng EST/EDT + tuần chuyển DST 2027 qua `apply_soft_rules`; fail-closed thiếu bar_time; signal end-to-end BUY trong khung / HOLD ngoài khung + đường thoát không bị cổng; backup tiền-v77 là trạng thái FTMO1; config.aw1 khớp ship; phone params + `awake()` + tín hiệu cổng), `tests/test_rule98_v66.py` chuyển các assert FTMO1 sang `config.ftmo1.yaml`, `tests/test_rule105_v74.py` cập nhật dải RSI Format B sang 50–70/30–50.

109. **[ĐÃ CÓ — VM-side; thiết bị chờ checklist] QUY ƯỚC GIỜ UTC THỐNG NHẤT + PARITY LIVE↔BACKTEST (Phase D Android live)** (2026-12-14; audit `phone-live-parity-audit-2026-12-14.md`): **(a) Quy ước giờ:** mọi thời gian từ MT5 (bar, tick, vị thế, deal) là epoch giờ tường server (FTMO EET UTC+2 / EEST UTC+3, DST EU) — engine chuyển server→UTC thật tại biên MT5 ở cả hai đường (Windows native qua `UtcNormalizingMT5` trong `load_mt5()`, Android qua adapter cầu nối; dây rpyc giữ epoch server thô, client chuyển đổi) và chuyển UTC→server cho tham số khoảng truy vấn. Sau chuyển đổi: live feed, `history.db` backfill Android (Phase A) và backtest kit `config.aw1.yaml` cùng dùng **UTC thật**, nên cổng khung thức mục 108 nhận đúng `bar_time` UTC như backtest Dukascopy đã xác nhận và log backtest trên điện thoại so được với hunt. Hiệu chuẩn tick: tick tươi xác nhận luật EET/EEST; broker không phải EET thì dùng offset cố định đo được; tick chuyển đổi còn ở tương lai > 1h thì feed từ chối khởi động (giả định offset sai phải lộ rõ, không chạy mù). Giờ lặp fall-back: chuỗi bar chuyển đổi theo bước thời gian nên đơn điệu đúng; epoch đơn lẻ mơ hồ (01:00–02:00 UTC Chủ nhật chuyển giờ, vàng đóng cửa) lấy lượt hai — sai tối đa 1h chỉ trong giờ thị trường đóng. **(b) Parity quyết định live = backtest:** tín hiệu chỉ trên bar M15 **đã đóng** (bar đang hình thành bị loại; trước đây live tính cả bar dở), cửa sổ chỉ báo 300 bar (ADX EWM cần đủ lịch sử — cửa sổ 60 cũ lệch ~1% trọng số), cửa sổ H1 chỉ bar **đã đóng** ở cả live và backtest (backtest cũ dùng close cuối của bar H1 đang chạy — lookahead nhẹ, đã sửa; XA-AW1 trailing tắt nên số hunt không đổi vì trailing, nhưng H1-đã-đóng có thể làm lệch nhẹ so với B487 gốc — báo cáo Phase D nêu số đối chiếu), D1 dựng từ H1 theo **ngày UTC** như backtest (không lấy bar D1 của MT5 theo ngày server), live có **time-exit** như backtest (trước đây live không tự thoát theo max_hold — 29/113 lệnh B487 thoát kiểu này) và thứ tự thoát từng bar y hệt backtest: trailing → SL → TP → đảo chiều → time-exit, chỉ xét bar sau bar vào lệnh. Trailing: khoảng cách kích hoạt tính từ **SL gốc** (`sl_initial`) ở cả hai đường — tính từ SL hiện tại thì trailing dừng hẳn sau khi về hòa vốn. **(c) Đóng lệnh trên broker:** trailing/đảo chiều/time-exit là quyết định của engine nên phải đóng thật trên MT5 trước khi ghi sổ (trước đây đảo chiều chỉ ghi sổ, vị thế vẫn sống trên MT5); đóng broker thất bại thì giữ vị thế mở, log `BROKER-CLOSE-FAILED`, chu kỳ sau thử lại; SL/TP cũng qua xác nhận broker (vị thế đã biến mất khỏi MT5 mới ghi sổ). Partial fill: retcode 10010 đọc lại vị thế, ghi volume/giá khớp thật; đóng partial thử lại phần còn lại tối đa 3 lần. Deal MT5 chỉ đóng đúng vị thế của nó (`position_id` khớp ticket; deal mở `entry=0` không bao giờ đóng vị thế; deal trước `opened_epoch` bị loại) — trước đây deal đóng của lệnh trước trong cùng ngày có thể đóng nhầm vị thế mới, mở khóa giới hạn vị thế và xếp lệnh chồng nhau (replay Phase D bắt được). Listener ghi sổ ngay khi lệnh chờ khớp (ticket, giá khớp, `signal_bar_time`, ATR) — adoption vẫn là lưới dự phòng. Ngày kế toán (decisions log, P&L ngày, mốc ngày vị thế) theo **UTC** thống nhất. **(d) Chính sách còn mở:** replay parity chạy với tối đa 1 vị thế (mô hình backtest); live mặc định vẫn tối đa 2 vị thế/desk — hạ xuống 1 là quyết định riêng của Phu, chưa chốt. **(e) Kiểm chứng VM:** `tests/test_phase_d_time.py` (chuyển đổi EET/EEST, fall-back, hiệu chuẩn, cổng awake: epoch server thô lệch ở biên giờ ngủ, epoch UTC khớp), `tests/test_phase_d_replay.py` (cùng chuỗi bar qua native + cầu nối rpyc thật + backtest: TA record từng chu kỳ giống hệt hai đường live, lệnh live khớp lệnh backtest, review + rule 104 giống nhau, lượng hóa lệch ngữ nghĩa cũ), `tests/test_phase_d_execution.py` (order_check/retcode/partial qua cầu nối giả, test-mode 0,01 lot armed đầu-cuối, 0 lệnh thật), `tests/test_phase_d_shadow.py` + `phone-ta/shadow_report.py` (báo cáo shadow trước arm). **(f) Còn nợ thiết bị:** checklist `phone-ta/PHASE-D-DEVICE.md` — MT5 trên điện thoại, backfill + backtest FTMO đối chiếu, tuần shadow, lệnh test-mode 0,01 lot thật, rồi mới arm hai khóa. Chưa arm thì mọi đường lệnh vẫn OBSERVE.

110. **[ĐÃ CÓ] TẦNG THĂM DÒ PROBE-MR + VÀO LIVE TRỰC TIẾP (bỏ shadow)** (2026-12-15; Phu duyệt: "bỏ qua shadow đi, vào chính luôn" + cài cả AUDUSD và EURUSD làm tầng thăm dò): **(a) Lý do:** tuần shadow bị bỏ để vào thẳng live; lệnh XA-AW1 đầu tiên sẽ là lệnh thật đầu tiên của hệ thống, nên cần một tầng lệnh rẻ để kiểm chứng đường lệnh thật (đặt/khớp/đóng/SL/TP) trước và giữ tài khoản hoạt động trong lúc XA-AW1 ít tín hiệu (~1,5 lệnh/tuần). Tầng thăm dò là brief mới với thành phần mới (mục đích thăm dò đường lệnh ở 0,01 lot) + phê duyệt của Phu — không hồi sinh ứng viên lợi nhuận đã bị đóng ở mục đóng chương trình đa symbol (EURUSD vẫn không phải ứng viên lợi nhuận). **(b) Rule PROBE-MR** (hồi quy về đường trung bình, hunt vòng 2 trên feed FTMO 35 tháng, chi phí 1 pip, cổng khung thức): AUDUSD — RSI ≤30/≥70, lệch ≥0,8×ATR khỏi SMA20, ADX ≤25, SL 1,0×ATR, TP về SMA20, giữ tối đa 24 bar: 353 lệnh, kỳ vọng +0,212R, maxDD 20R, +$40,07 ở 0,01 lot, ngày tệ nhất −$2,17. EURUSD — cùng khung, ADX ≤30, SL 1,5×ATR, giữ tối đa 12 bar: 648 lệnh, kỳ vọng −0,030R nhưng +$15,79 ở 0,01 lot, ngày tệ nhất −$2,77. Cả hai dưới ngưỡng chịu lỗ thăm dò $50 Phu đặt. **(c) Cơ chế:** lot cố định 0,01 (`risk.fixed_lot`), không theo vốn/risk%, không bị soft-rule scale, bỏ qua cổng PTCB (không có verdict cho symbol thăm dò; FA-lite = blackout ±30 phút quanh sự kiện impact trung bình/cao của đồng tiền liên quan từ `phone-ta/events-probe.json`, cập nhật cùng lịch sự kiện hàng tuần); cổng riêng: tối đa 1 vị thế mở/symbol, tối đa 4 lệnh vào/ngày (UTC), cooldown 60 phút sau deal gần nhất; cổng khung giờ thức như XA-AW1; desk forex là `capital.probe_desks` — chạy live nhưng không chia vốn (desk vàng giữ toàn bộ số dư làm cơ sở risk, XA-AW1 vẫn $150/lệnh), vốn danh nghĩa $1.000 chỉ để cảnh báo drawdown desk 5% = $50. Lệnh thăm dò vẫn recommend-mode (Phu bấm mới đặt) như mọi lệnh; kết quả thăm dò ghi riêng, không trộn vào thống kê XA-AW1; lỗ thăm dò vẫn tính vào giới hạn ngày/toàn quỹ FTMO như thường. Max-hold của thăm dò qua cơ chế review danh mục (đề xuất đóng sớm) như lệnh thường — khác hunt ở điểm thoát thời gian là đề xuất bấm, không tự đóng. **(e) Chốt bổ sung 2026-12-16 (Phu: "lot 0.01, tp và sl trong ngày, lỗ dưới 10$ là được, đó là giới hạn thôi chứ bạn tối ưu theo phương pháp của bạn"):** lot giữ 0,01; $10 là trần lỗ ngày gộp cả tầng thăm dò (`risk.probe.daily_loss_cap_usd: 10` — P&L đã chốt trong ngày chạm −$10 thì dừng vào lệnh probe mới); TP/SL phân giải trong ngày giao dịch qua cổng `risk.probe.intraday_flat_sgt: "05:45"` (chặn lệnh nếu cửa sổ giữ tối đa vượt mốc phẳng 05:45 SGT, trước rollover ngày FTMO cả hai mùa). Tham số hunt không đổi. Kiểm chứng: `tests/test_probe_mr.py` (14 test). **(d) Vào live:** arm hai khóa (`android_live.arm_orders=true` trong config.yaml trên máy + `DX10_ARM_ORDERS=1`); lệnh XA-AW1 đầu tiên được gắn cờ "lệnh thật đầu tiên" khi khuyến nghị để Phu cân nhắc thêm. Kiểm chứng: `tests/test_probe_mr.py`.
111. **[ĐÃ CÓ] ZENITH CHỈ GỬI TÍN HIỆU HÀNH ĐỘNG ĐƯỢC** (2026-12-16; ông chủ chốt: giám sát TA từ Aura, Zenith chỉ gửi khi có tín hiệu): bot riêng Zenith (@DiamondX10_bot) chỉ gửi tin hành động được — khuyến nghị lệnh (kèm nút), xác nhận khớp lệnh, đề xuất đóng sớm, thông báo tất toán rule 104. Tin thông tin thuần TA (cảnh báo BLOCKED-*, WATCH danh mục) không gửi Zenith nữa; các sự kiện đó vẫn ghi decisions log (`ZENITH-SIGNAL-ONLY-SUPPRESSED`) và giám sát TA đi qua kênh Aura (bài TA/FA mỗi vòng verdict). Công tắc: `telegram.zenith_signal_only` (mặc định true). Kiểm chứng: `tests/test_portfolio_review.py`, `tests/test_telegram.py`.
112. **[ĐÃ CÓ] TA/FA BA SYMBOL — AURA M15 + VERDICT ZENITH** (2026-12-16; ông chủ duyệt sơ đồ): **(a) TA → Aura:** điện thoại đăng trực tiếp 1 tin TA M15 lên Aura mỗi chu kỳ cho cả 3 symbol (XAUUSD, EURUSD, AUDUSD) theo Format B; XAUUSD hiện mặc định, EURUSD/AUDUSD nằm trong blockquote mở rộng (bấm để xem). Bullet RSI/ADX theo luật từng symbol (XA-AW1 cho vàng; PROBE-MR: RSI cực trị ≤30/≥70, trần ADX EURUSD 30 / AUDUSD 25). Desk vàng đăng tin tổng hợp, đọc bản ghi forex từ local mirror theo symbol (`decisions/ta-sync/<SYMBOL>-latest.json`); chống trùng theo stamp chu kỳ. **(b) TA → Muse → FA → verdict:** khi có tín hiệu BUY/SELL của bất kỳ symbol nào, và trước các giờ FA cố định, TA đi qua GitHub tới Muse; Muse chạy FA và tổng hợp verdict cho cả 3 symbol (mở rộng mục 37–40: nhịp FA theo symbol, verdict riêng từng symbol). **(c) Verdict → Aura mỗi vòng; Zenith chỉ khi đủ điều kiện** (ông chủ sửa 2026-12-16): verdict gửi lên Aura ở mọi vòng, đủ điều kiện hay không; Zenith chỉ nhận verdict khi đủ điều kiện tức là có khuyến nghị lệnh — tin Zenith gồm verdict + khuyến nghị đặt lệnh + nút vào lệnh trong cùng một tin. Khuyến nghị vẫn qua cổng Rule 39 theo symbol (tầng thăm dò qua cổng verdict của symbol mình, thay blackout đơn thuần). Giám sát TA qua Aura (mục 111). Kiểm chứng: `tests/test_ta_raw_post.py`, `tests/test_ta_sync.py`.
113. **[ĐÃ CÓ] TIMING NHANH TA–FA–VERDICT–LỆNH** (2026-12-16 18:37–18:53; ông chủ chốt sơ đồ `diamondx10-timing-diagram` làm chuẩn): **(a) Vòng cố định:** slot danh tính xx:00 (13:00/16:00/20:00/21:00 SGT), vòng FA bắt đầu xx:01 — TA xx:00 lên GitHub trong phút đầu; mỗi symbol đẩy verdict lên GitHub ngay khi Yuling ký xong (XAUUSD trước), mục tiêu xx:06–xx:08; narrative/Record/Aura sau khi đẩy xong. **(b) FA theo tín hiệu:** hook `dx10-ta-signal` kiểm tra mỗi 60 giây; tín hiệu T → FA bắt đầu ≤T+1 phút → verdict lên ~T+7 → khuyến nghị ~T+8–9. **(c) Engine:** kéo verdict ở +6/+8 phút sau mỗi mốc M15 và ở đầu chu kỳ; verdict mới tới cho symbol đang bị FA chặn (BLOCKED-FA-*/BLOCKED-PROBE-FA-*) thì chạy mini-cycle xét lại ngay (chống trùng bằng pending đang sống cùng nến tín hiệu); Zenith nhận khuyến nghị đủ điều kiện khoảng xx:08–xx:09. **(d) Giới hạn thật:** phần phân tích FA không nén dưới ~5 phút (ba thành viên đọc tin thật cho ba mã); mốc xx:03/xx:05 là mục tiêu, hệ thống đạt xx:06–xx:08 và đo mỗi vòng. Kiểm chứng: `tests/test_verdict_auto.py` (mốc kéo, mini-cycle eligibility, chống trùng pending).

## 8. Những điểm đang lệch giữa nghiên cứu và code

| Điểm | Nghiên cứu viết | Code hiện tại |
|---|---|---|
| Lọc RSI khi vào lệnh | Chỉ mua khi RSI không quá mua (`research/forex-yuling.md`) | Đã chốt ngưỡng (BUY 50–70, SELL 30–50); code nối ở Phase 2 |
| Cắt lỗ theo ATR | "Cắt lỗ theo ATR" (`research/forex-yuling.md`) | Đã chốt SL 1,5× ATR (crypto 2,0×), TP 2× SL; code ở Phase 2; SL 5% cũ đã bị thay thế |
| Giới hạn drawdown 10% | Ghi trong config | Đã chốt tính theo toàn quỹ + cảnh báo desk 5%; **Phase 4:** `DrawdownGuard` đã nối vào luồng chạy, chặn lệnh mới và log `BLOCKED-DRAWDOWN-*` |

## 9. Checklist cần chốt (Yuling quyết, LJ/Kel cài đặt)

- [x] Ngưỡng RSI cho BUY/SELL — chốt 2026-11-27: BUY 50 < RSI < 70, SELL 30 < RSI < 50 (mục 5); đã cài ở Phase 2.
- [x] Stop loss theo ATR thay cho 5% cố định — chốt 2026-11-27: SL 1,5× ATR, crypto 2,0× ATR; TP = 2× SL (mục 11, 13); đã cài ở Phase 2.
- [x] Quy tắc chốt lời cố định 5% — chốt xong 2026-11-26 (mục 13), rồi **đã bị thay thế ngày 2026-11-27** bằng TP theo ATR; đã cài ở Phase 2.
- [x] Trailing stop — chốt 2026-11-27 (mục 14); đã cài ở Phase 2.
- [x] Quy tắc thoát khi tín hiệu đảo chiều; quản lý vị thế mở — chốt 2026-11-27 (mục 14); thoát khi đảo chiều đã cài ở Phase 2, quản lý vị thế mở ở Phase 4/5.
- [x] Drawdown 10% — chốt 2026-11-27: tính theo toàn quỹ + cảnh báo desk 5% (mục 12); đã cài ở Phase 4.
- [x] Giới hạn số lệnh mỗi ngày / mỗi desk; có lọc phiên, lọc tin không — chốt 2026-11-27: tối đa 1 lệnh mới/symbol/ngày, mặc định không lọc phiên, danh sách sự kiện lọc tin mặc định rỗng (mục 6); đã cài ở Phase 4. **Giới hạn 1 lệnh/symbol/ngày đã BỎ ngày 2026-12-03 (mục 79)** — chỉ còn giới hạn quỹ Phase F (lỗ ngày, số vị thế mở) chặn số lệnh.
- [x] Chiến lược riêng theo từng desk, hay giữ một quy tắc chung — chốt 2026-11-27: giữ một quy tắc chung cho cả 4 desk (mục 4); tách sau chỉ khi backtest cho thấy cần.
- [x] Registry chiến lược + tham số riêng theo symbol — Phase B, xong 2026-11-27: `default`/`donchian` trong `STRATEGY_REGISTRY` (donchian `backtest_only`), `strategy.per_symbol` resolve theo thứ tự mặc định < chung < desk < symbol, validate giá trị lạ (mục 4, 30); xem `docs/strategy-engine.md` §1–§2. Luồng live `mt5-*` đã nối per-symbol ở bước tích hợp sau Phase B.
- [x] So sánh chiến lược + sweep tham số chống overfitting — Phase B, xong 2026-11-27: `compare_strategies` (bảng chỉ dùng OOS), `sweep_params` (chỉ xếp hạng theo OOS, báo cả train/test, lưới mặc định 9 tổ hợp, không tự áp tham số thắng vào config) (mục 24, 30); xem `docs/strategy-engine.md` §3–§5, `docs/backtest.md`.
- [x] Backtest trên dữ liệu thật từ kho lịch sử — Phase C, xong 2026-11-27: `run_backtest_from_history` / `run_walk_forward_from_history` (mỗi symbol 1 chuỗi bar riêng, lỗi rõ khi kho trống/thiếu bar), `import_csv_bars` (CSV của `export-bars`, trùng thì bỏ qua, sai thì báo số dòng) (mục 32); xem `docs/real-data-backtest.md`. CLI `--source history` và `import-bars` đã nối ở bước tích hợp.
- [x] Dashboard web chỉ đọc — Phase E, xong 2026-11-27: `python -m diamondx10.dashboard` (stdlib `http.server`, chỉ bind `127.0.0.1`, chưa có auth), trang `/` tự refresh 60 giây: vị thế mở + P&L ước tính theo giá kho mới nhất, vốn + P&L theo ngày từ log, 10 tín hiệu gần nhất, backtest gần nhất từ `results/backtest-latest.json`, rủi ro từng desk (mục 36); xem `docs/dashboard.md`. Giới hạn: không đặt lệnh, không tự chạy tín hiệu/backtest, số liệu chỉ đúng tới lần chạy tool gần nhất.
- [x] Backtest tính lãi/lỗ thật thay cho bản nháp hiện tại
      (`backtest.py` mới chỉ in tín hiệu cuối, chưa có P&L) — Phase 3,
      xong 2026-11-27: engine chạy bar-by-bar (vào ở close, SL/TP theo
      ATR, trailing, thoát khi đảo chiều), sizing theo
      `risk.position_size` + bảng risk theo symbol, phí 0,02% +
      trượt giá 0,01% (config mục `backtest`), metrics return/win
      rate/profit factor/Sharpe/max DD theo desk + symbol + train/test
      (mặc định 70/30), xem `docs/backtest.md`. Giới hạn: dữ liệu mô
      phỏng theo desk (mọi symbol cùng chuỗi giá), kết quả KHÔNG phải
      hiệu suất thật.
- [x] Vòng lặp live M15 + cảnh báo Telegram — Phase D, xong 2026-11-27:
  `process_symbol` dùng chung cho `mt5-trade` và `live`, chu kỳ `--once`
  cho Task Scheduler/cron, cảnh báo chỉ khi có tín hiệu/lệnh/bị chặn,
  Telegram mặc định tắt, token chỉ qua biến môi trường (mục 31); xem
  `docs/live-loop.md`. Chưa kiểm chứng live: chu kỳ thật trên máy Windows
  có MT5 demo + token Telegram thật.
- [x] Tin tức lên feed + chuẩn kích hoạt Telegram — chốt 2026-11-27:
  thẻ tin (`decisions/news-cards.json`) trộn vào feed trang chủ cùng
  bài đăng phân tích, mỗi thẻ có phân tích tác động của Muse hoặc trạng
  thái đang chờ; tin chỉ kích hoạt khuyến nghị Telegram khi verdict tác
  động buy/sell với độ tin cậy ≥ 0,6, tier 1/2, và tổng hợp Yuling đồng
  thuận — tier 3 không bao giờ kích hoạt một mình (mục 58); xem
  `docs/web-ui.md` §7–8, `docs/live-loop.md` §4.
- [x] Chế độ TEST tin tức + tự động tải tin — chốt 2026-11-27:
  `news.test_mode` (toggle ở tab Quản lý, bài test đánh dấu [TEST] trên
  feed và trong tin Telegram) và auto-fetch (`news.auto_fetch_enabled` /
  `news.auto_fetch_interval_min`, mặc định tắt / 5 phút, vòng nền trong
  server, không bao giờ tự gửi Telegram) (mục 59–60); xem
  `docs/web-ui.md` §7, §9.
- [x] Tham số TA riêng theo symbol + gate ADX/ATR% — xong 2026-11-27:
  bảng `strategy.per_symbol` cho 8/8 symbol (CDNS/SNPS ra khoi danh muc
  2026-11-29, khong co tren Exness-MT5Trial6), thứ tự ưu tiên mặc định < chung < desk < symbol, gate
  `adx_min` / `min_atr_pct` trong đường signal (mục 61); xem
  `docs/per-symbol-ta.md` §1–§2. Giới hạn: điểm xuất phát theo tài
  liệu/thực hành, chưa kiểm chứng trên chính symbol của dx10 — kiểm
  chứng thật cần backfill MT5 + walk-forward OOS, ~50–100 lệnh/symbol.
- [x] Mô hình quy tắc cứng / quy tắc mềm cho TA — xong 2026-11-27:
  khóa cứng (`HARD_RULE_KEYS`) không ghi đè được từ mục `strategy:`,
  soft rule `block` / `require` / `scale` (chỉ giảm size) với condition
  v1, đánh giá ở 1 điểm duy nhất trong `Strategy.signal`, rule gõ sai
  báo lỗi LOUD lúc resolve (mục 62); xem `docs/per-symbol-ta.md`
  §3–§4. Không có condition cửa sổ thời gian/phiên ở v1.
- [x] Vòng học TA — xong 2026-11-27: ghi log khuyen nghi
  (`outcomes.py`) + chấm điểm bằng nến M15 thật (`evaluator.py`,
  `evaluate-signals`) + review/de xuat (`ta_review.py`,
  `ta-review`, `ta-review --apply <file>` go chu APPLY) (mục 63);
  kiểm chứng end-to-end bằng `tests/test_learning_loop_e2e.py`
  (win + loss + timeout, de xuat `validated: false` khi chua co
  lich su OOS); xem `docs/ta-learning-loop.md`. Chưa kiểm chứng
  trên máy Windows có MT5 demo (backfill + vòng live thật).
- [x] Phân tích kỹ thuật đa khung thời gian — xong 2026-11-27:
  stack v1 xu huong H1 + entry M15 (timing M5 NGOAI v1, H4 NGOAI
  v1); khung cao hon dat huong cho phep, khung thap hon cho diem
  vao; tin hieu M15 nguoc xu huong H1 manh (ADX >= 20) thanh HOLD
  (levels None, ghi chu HTF trong reason); ADX H1 thap / thieu du
  lieu H1 / trend trung lap thi loc KHONG ap dung — tin hieu M15
  chay tiep kem ghi chu (mục 64); xem `docs/multi-timeframe-ta.md`.
  Thieu muc `timeframes:` trong config thi M15-only nhu cu.
  Chua kiem chung tren thi truong that: loc giam so lenh va co the
  bo lo dao chieu dung — can walk-forward theo tung symbol (co loc
  / khong loc, OOS) truoc khi tin; neu khong cai thien expectancy
  thi tat loc.
- [x] Mo hinh AI outcome offline — xong 2026-11-28: GRU hoc
  P(ket qua lenh | context, tham so TA) de chinh tham so TA tu log;
  `ai-tune` xep hang ung vien + kiem dinh OOS walk-forward that +
  de xuat qua duong ta-review, khong bao gio tu ap; gate promotion
  file mo hinh (thang ca baseline quy tac va mo hinh live); tich
  hop live chi la boi canh mac dinh (`ai_win_prob` / `ai_probs` /
  `ai_model_version` trong tin hieu + outcome log), chan opt-in
  `ai.block_on_low_win_prob` (mac dinh TAT) dat sau moi gate cung
  (mục 65); xem `docs/ai-ta-model.md`. Chua kiem chung tren may
  Windows co MT5 demo (train that + du doan that + lenh demo that).
- [x] Rủi ro danh mục — xong 2026-11-28: VaR có tính tương quan
  (tham số + lịch sử + Monte Carlo Cholesky, 10.000 path, chân trời
  1 ngày), component VaR phân bổ Euler theo symbol/desk, stress
  scenario định nghĩa bằng YAML (`risk.stress_scenarios`, 7 kịch bản
  mặc định + ngày tệ nhất lịch sử), giới hạn VaR 2% vốn quỹ; chỉ
  báo cáo + cảnh báo, KHÔNG phải cổng chặn trong vòng live
  (mục 66); xem `docs/portfolio-risk.md`. Chưa kiểm chứng trên dữ
  liệu thật: cần backfill ≥90 ngày mới tin các con số; Monte Carlo
  chuẩn đánh giá thấp đuôi béo (nhất là crypto).
- [ ] Theo dõi: hạ rủi ro desk vàng xuống 2–3% — chỉ quyết sau khi có số ATR thật từ MT5 demo (mục 8).
- [ ] **Giới hạn rủi ro toàn quỹ — các con số mặc định Phase F (mục 33): lỗ trong ngày 3% vốn quỹ, tối đa 10 vị thế mở toàn quỹ, tối đa 2 vị thế mở/desk — cần Phu duyệt (giữ nguyên, tăng hay giảm).**
- [ ] Donchian breakout có dùng cho đường live không — cần Phu duyệt + bằng chứng walk-forward (mục 23).
- [ ] Có dùng regime (ADX) để chặn/giảm lệnh không (mục 21) — cần Phu quyết.
- [ ] Nguồn dữ liệu vĩ mô live cho macro edge: yfinance hay Yuling nhập tay (mục 22) — cần Phu quyết.
- [ ] Kelly 25% + risk parity có thay bảng rủi ro cố định theo symbol không (mục 27) — cần Phu quyết.
- [ ] Chốt lời từng phần TP1/TP2 thay TP duy nhất 2×SL không (mục 28) — cần Yuling/Phu quyết.

## Tài liệu liên quan

- `docs/architecture.md` — kiến trúc, luồng dữ liệu.
- `docs/workflow.md` — quy trình làm việc Yuling → LJ/Kel.
- `docs/live-loop.md` — vòng lặp live M15, cảnh báo Telegram, Task Scheduler/cron (mục 31).
- `docs/fund-risk-ops.md` — giới hạn rủi ro toàn quỹ, kill switch, audit log, báo cáo ngày tự động (mục 33–35).
- `docs/dashboard.md` — dashboard web chỉ đọc (mục 36).
- `docs/mt5-demo.md` — hướng dẫn Exness demo + MT5, giới hạn vốn nhỏ.
- `docs/history-store.md` — kho nến OHLC local, backfill/export CSV (mục 29).
- `quickstart.py` — chạy nhanh: cài gói, hỏi login lúc chạy, dry-run 4 desk.
- `config.example.yaml` — mọi con số rủi ro/vốn (mức chung 1%/lệnh, riêng EURUSD 3% / XAUUSD 10% / BTCUSD 8%, TP/SL 5%, drawdown 10%, 2.500 USD/desk).
- `docs/backtest.md` — engine backtest, walk-forward, VaR/CVaR, so sánh chiến lược, sweep tham số.
- `docs/strategy-engine.md` — registry chiến lược, tham số riêng theo symbol, walk-forward + so sánh + sweep, cảnh báo overfitting (Phase B).
- `docs/per-symbol-ta.md` — bảng tham số TA riêng theo symbol, mô hình quy tắc cứng/mềm, schema `soft_rules` + ví dụ (mục 61–62).
- `docs/ta-learning-loop.md` — vòng học TA: ghi log khuyen nghi, cham diem bang nen M15 that, bao cao bai hoc + de xuat tinh chinh, kiem dinh OOS truoc khi ap tay (mục 63).
- `docs/multi-timeframe-ta.md` — phân tích kỹ thuật đa khung thời gian: xu hướng H1 + entry M15, bảng cho phép/chặn, suy giảm khi thiếu dữ liệu H1, bối cảnh htf trong outcome log (mục 64).
- `docs/ai-ta-model.md` — mô hình AI outcome offline: GRU học P(kết quả lệnh | context, tham số TA) để chỉnh tham số TA từ log, vòng tune + kiểm định OOS, tích hợp live chỉ là bối cảnh (mặc định) + chặn opt-in, giới hạn trung thực (mục 65).
- `docs/market-news.md` — nguồn tin thị trường theo desk, phân tầng độ tin cậy.
- `docs/analysis-workflow.md` — quy trình phân tích PTKT + PTCB + tổng hợp Yuling (mục 37–40).
- `docs/verdict-auto.md` — verdict PTCB tự động qua GitHub: máy VM tạo verdict, máy Windows tự kéo (mục 80).
- `docs/muse-browser.md` — gửi briefing cho Muse bằng trình duyệt tự động, chờ verdict, chu kỳ tự động `muse-auto` (mục 45–46, 49).
- `docs/merge-diamondx10-2026-11-27.md` — hồ sơ merge từ repo DiamondX10 cũ + ThaoResearch (lấy gì, không lấy gì, mâu thuẫn nào cần Phu quyết).
- `research/` — bài nghiên cứu/nhận định theo từng mảng.
