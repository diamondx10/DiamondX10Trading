# Verdict PTCB tự động qua GitHub (v41–v44, mục 80; đa symbol v55, mục 90)

Verdict FA không nạp tay nữa: máy VM tạo verdict mới liên tục →
push lên GitHub → máy Windows tự kéo về trước và trong mỗi phiên.
Live đọc verdict đã nạp như cũ (ma trận Yuling, mục 39). Từ v55
(mục 90) verdict là RIÊNG TỪNG SYMBOL — xem mục "Đa symbol" ở cuối.

## 3 mảnh

| Mảnh | Ở đâu | Làm gì |
|---|---|---|
| `gen-verdict.py` | VM (`~/workspace/dx10-gold-analysis/`) | Lấy tin mới theo desk + (chỉ XAUUSD) giá spot live, chấm điểm xác định → verdict JSON từng symbol → push lên GitHub |
| Kho `verdicts/` | GitHub `diamondx10/DiamondX10Trading`, branch `main` | `verdicts/<symbol>-YYYYMMDD-HHMM.json` (giờ UTC) + `verdicts/<symbol>-latest.json` (luôn mới nhất) cho mỗi symbol |
| `verdict-pull` / `verdict-watch` | Máy Windows (code trong repo) | `verdict-pull`: git pull + chọn file mới nhất + validate + nạp vào `decisions/fundamental-verdicts.json` (khóa theo symbol). `verdict-watch` không truyền `--desk`: kéo verdict của MỌI symbol, thức ở mọi biên :00/:30 (crypto chạy 24/7); truyền `--desk` thì giữ lịch giờ thị trường như cũ. Khởi động cùng live/listener khi bấm START ALL |

## Đẩy lên GitHub (v44 — không cần bấm duyệt)

Generator đẩy bằng token GitHub (fine-grained PAT, chỉ quyền đọc/ghi
Contents của repo `diamondx10/DiamondX10Trading`, lưu trong Secure
Vault dưới kết nối `custom.github-verdict-push`) qua GitHub Contents
API — helper `~/workspace/custom-connectors/custom.github-verdict-push/bin/github_push.py`
(GET sha hiện tại của file rồi PUT nội dung base64). Mỗi file 1 commit
(dated trước, latest sau), không có thẻ duyệt nào. Trước v44 dùng
`push_files` và cần Phu bấm duyệt mỗi lượt, không duyệt trước được —
đêm 2026-12-03 cả 6 lượt đẩy tối đều timeout chờ bấm duyệt nên verdict
BUY 0,667 không tới được live.

Token KHÔNG có hạn (Phu xác nhận 2026-12-04) — không cần gia hạn.

## Lịch chạy (239 lượt/tuần, đồng bộ giờ thị trường XAUUSD)

Quy tắc theo giờ New York (cố định quanh năm): pre-open Chủ nhật 17:30 ET; trong phiên Chủ nhật 18:30 ET đến Thứ sáu 16:30 ET mỗi 30 phút; post-close Thứ sáu 17:30 ET. Không slot ngày Thứ bảy / ngày Chủ nhật.

### Mùa đông (EST, UTC-5 — đến 13/03/2027)

| Lượt | Giờ UTC | Giờ VN (+08) |
|---|---|---|
| Pre-open | CN 22:30 | T2 06:30 |
| Trong phiên, mỗi 30 phút | CN 23:30 → T6 21:30 | T2 07:30 → T7 05:30 |
| Post-close | T6 22:30 | T7 06:30 |

### Mùa hè (EDT, UTC-4 — 14/03–06/11/2027)

| Lượt | Giờ UTC | Giờ VN (+08) |
|---|---|---|
| Pre-open | CN 21:30 | T2 05:30 |
| Trong phiên, mỗi 30 phút | CN 22:30 → T6 20:30 | T2 06:30 → T7 04:30 |
| Post-close | T6 21:30 | T7 05:30 |

Máy tạo (VM) chạy bằng cron theo lịch trên; máy Windows chạy
`verdict-watch` liên tục (ngủ yên ngoài slot, tự tính slot kế
tiếp). Ngoài các slot trên không có lượt chạy nào. Đổi mùa tiếp theo
14/03/2027, tự động theo ngày chạy — không cần sửa tay. Cửa DST tự
động ngăn lỗi lệch 1 giờ: cổng UTC cố định sẽ đẩy lượt pre-open mùa
hè ra SAU giờ mở cửa (22:05 UTC).

## Hysteresis (mục 86, v49)

Ngày 2026-12-04 verdict lật hướng 3 lần trong buổi sáng (buy 06:56
→ neutral 08:25 → buy 08:55) vì 6/7 lượt đẩy có điểm tin 10–11,
đúng sát band trung lập ±10, làm live đổi size 1.0 ↔ 0.5 mỗi 30 phút
theo cái nhích 1 điểm. Từ v49, bộ chấm có hysteresis: hướng trước
lấy từ mirror local `verdict-auto/xauusd-latest.json` (verdict đã
tạo gần nhất). Vào từ neutral KHÔNG đổi (|S′| ≤ 10 → neutral, >
10 → buy/sell); thoát khỏi buy: S′ < −10 → sell, S′ ≤ 5 →
neutral, còn lại GIỮ buy; thoát khỏi sell đối xứng (S′ > 10 → buy,
S′ ≥ −5 → neutral, còn lại GIỮ sell). S′ là điểm đã chỉnh theo giá
(band áp cho S′, không phải điểm thô). Độ tin cậy tính KHÔNG đổi
(theo |S′|, tối đa 0.9) — hysteresis chỉ giữ HƯỚNG. Mirror thiếu /
hỏng / không đọc được → band thường, không hysteresis, ghi log
fallback. Thông tin hysteresis chỉ ghi vào run log (`prev_direction`,
`held`) + 1 dòng stdout, KHÔNG thêm trường vào verdict JSON.
Replay trên log 2 ngày (live runs, chuỗi liên tục): 2026-12-03 lật
2 → 1; 2026-12-04 lật 3 → 0.

## Kiểm tra

- **Máy Windows:** log verdict-watch ở tab Quản lý → chọn
  `verdict-watch` trong mục xem log, hoặc `GET /api/logs?process=verdict-watch`.
  Mỗi lượt kéo in 1 dòng: `Đã kéo verdict: desk xauusd — direction … — từ …`
  (tiếng Anh mặc định). Trạng thái: `GET /api/verdict-watch`,
  `GET /api/status` (mục `verdict_watch_running`).
- **Kho verdict local:** `decisions/fundamental-verdicts.json` — xem
  `direction` / `confidence` / `created_utc` mới nhất của desk xauusd.
- **GitHub:** xem file `verdicts/xauusd-latest.json` trên repo.
- **Máy VM:** log mỗi lượt chạy ở
  `~/workspace/dx10-gold-analysis/verdict-auto/runs-YYYYMMDD.jsonl`.

## Lệnh tay (Windows, trong `D:\DiamondX\DiamondX10Trading`, PowerShell)

```powershell
$env:PYTHONPATH = "src"
python -m diamondx10 verdict-pull            # kéo 1 lần ngay (mọi symbol)
python -m diamondx10 verdict-pull --symbol BTCUSD   # chỉ 1 symbol
python -m diamondx10 verdict-pull --desk crypto     # chỉ 1 desk (cách cũ)
python -m diamondx10 verdict-watch --once    # như trên (dạng vòng lặp)
python -m diamondx10 verdict-pull --no-git   # bỏ qua git pull, chỉ dùng file local
```

## Fallback (không cần làm gì)

- `git pull` lỗi (mất mạng, repo bẩn): cảnh báo 1 dòng, vẫn dùng file
  `verdicts/` local đã pull lần trước.
- Không có file verdict nào: `verdict-pull` trả 1, live vẫn chạy bằng
  verdict cũ trong hạn 24h; quá hạn thì vào nửa size + cảnh báo (mục 39/40).
- Verdict kéo về không hợp lệ (sai schema): không nạp, giữ verdict cũ.
- Verdict kéo về cũ hơn bản đã lưu trong kho: không ghi đè.
- `verdict-watch` chết (Ctrl+C / web UI tắt): live vẫn chạy bằng verdict
  đã nạp; khởi động lại bằng START ALL hoặc `POST /api/verdict-watch/start`.

## Verdict Muse nạp tay

Verdict Muse nạp tay (`verdict --file`) vẫn có hiệu lực, nhưng sẽ bị
verdict tự động mới hơn ghi đè sau tối đa 30 phút trong phiên (kho chỉ
giữ bản mới nhất theo `created_utc`). Muốn giữ verdict Muse thì dừng
verdict-watch (`POST /api/verdict-watch/stop`) cho tới khi muốn chạy
tự động lại.

## Lưu trữ

File dated giữ 7 ngày: generator tự xóa file `verdicts/<symbol>-*.json`
cũ hơn 7 ngày trên GitHub mỗi lượt chạy (không bao giờ xóa
file `*-latest.json`). Ở trạng thái ổn định kho vàng có ~239 file dated
(239 lượt/tuần) + 1 file latest, mỗi file ~1,7 KB; các symbol khác
cộng thêm theo lịch slot của chúng (crypto 336 lượt/tuần).

## Đa symbol (v55, mục 90)

Generator sinh verdict cho cả 10 symbol trong cùng một lượt chạy
cron 30 phút, lệch pha TRONG slot theo offset cố định: XAUUSD +0
phút, EURUSD +2, UKOIL +4, USOIL +6, BTCUSD +8, ETHUSD +10,
BNBUSD +12, AMD +14, INTC +16, NVDA +18. Cửa slot theo loại symbol:
XAUUSD/EURUSD/UKOIL/USOIL theo lưới giờ thị trường ở trên (239
lượt/tuần); crypto ở MỌI slot (24/7, 336 lượt/tuần); cổ phiếu Mỹ
theo giờ sàn Mỹ (Thứ hai–Thứ sáu, biên :00/:30 trong 08:30–17:00
ET). Chạy 1 symbol: `gen-verdict.py --symbol BTCUSD` trên VM.

Mỗi symbol chấm điểm bằng bộ từ khóa riêng (vàng giữ nguyên bộ đã
hiệu chuẩn; EURUSD/dầu/crypto/cổ phiếu dùng bộ riêng — CHƯA hiệu
chuẩn, dải trung tính ±10 giữ verdict ở neutral trừ khi tin một
chiều). Bài tin của desk được lọc theo symbol: bài nêu tên symbol
anh em (vd tin Bitcoin) không tính cho symbol còn lại (Ethereum);
tin chung của desk tính cho mọi symbol của desk. Hysteresis (mục
86) áp riêng từng symbol theo mirror `verdict-auto/<symbol>-latest.json`
trên VM. Nudge giá chỉ có ở XAUUSD — 9 symbol còn lại là verdict
news-only (nudge 0) cho tới khi nối được nguồn giá riêng.

Phía Windows: kho `decisions/fundamental-verdicts.json` khóa theo
symbol (verdict không mang `symbol` thì khóa theo desk như cũ);
live đọc verdict riêng của symbol trước, thiếu thì lùi về verdict
cấp desk, thiếu nữa thì hệ số 0,5 + cảnh báo như mục 39.

## Thu hẹp còn 3 symbol (v58, mục 93)

Từ v58, generator chỉ sinh verdict cho 3 symbol đã xác nhận trên
Exness — XAUUSD / EURUSD / BTCUSD — với offset giữ nguyên từ thời
đa symbol (XAUUSD +0 phút, EURUSD +2, BTCUSD +8; các slot của
symbol đã gỡ bị bỏ qua) và cửa slot như cũ (XAUUSD/EURUSD theo
lưới giờ thị trường; BTCUSD 24/7). Phía Windows, verdict-watch /
verdict-pull mặc định cũng chỉ kéo 3 symbol này (lọc theo
`live.enabled_symbols` — hàm `watched_symbols` trong
`verdict_auto.py`); `--desk` / `--symbol` vẫn kéo theo chỉ định
cụ thể (override của người vận hành). Các symbol còn lại giữ
nguyên ở mức data + backtest + nghiên cứu, không sinh/không kéo
verdict nữa; file `<symbol>-latest.json` cũ của chúng trên GitHub
và trên máy VM giữ nguyên (không còn được cập nhật).

## Giới hạn trung thực

Verdict tự động là bộ chấm từ khóa xác định trên tin + giá spot —
KHÔNG phải phân tích của Muse, không đọc được tin rò rỉ tier 3 sâu
như Rich, không có giá/TA từ MT5 (giá spot web khác giá Exness đôi
chút — chỉ dùng cho hướng FA, không dùng làm giá vào lệnh). Tin cực
kỳ quan trọng (NFP, Fed) thì nên làm thêm verdict Muse tay.
