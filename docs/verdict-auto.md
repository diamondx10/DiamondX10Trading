# Verdict PTCB tự động qua GitHub (v41–v44, mục 80)

Verdict FA cho desk vàng không nạp tay nữa: máy VM tạo verdict mới
liên tục → push lên GitHub → máy Windows tự kéo về trước và trong
mỗi phiên. Live đọc verdict đã nạp như cũ (ma trận Yuling, mục 39).

## 3 mảnh

| Mảnh | Ở đâu | Làm gì |
|---|---|---|
| `gen-verdict.py` | VM (`~/workspace/dx10-gold-analysis/`) | Lấy tin vàng mới + giá spot live, chấm điểm xác định → verdict JSON → push lên GitHub |
| Kho `verdicts/` | GitHub `diamondx10/DiamondX10Trading`, branch `main` | `verdicts/xauusd-YYYYMMDD-HHMM.json` (giờ UTC) + `verdicts/xauusd-latest.json` (luôn mới nhất) |
| `verdict-pull` / `verdict-watch` | Máy Windows (code trong repo) | `verdict-pull`: git pull + chọn file mới nhất + validate + nạp vào `decisions/fundamental-verdicts.json`. `verdict-watch`: lặp theo lịch dưới, khởi động cùng live/listener khi bấm START ALL |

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

Token hết hạn sau 90 ngày kể từ khi tạo (Phu tạo 2026-12-04, ngày hết
hạn chính xác chưa rõ) — cần gia hạn trước khi hết hạn, nếu không các
lượt đẩy sẽ lỗi 401 và log chạy ghi `push ok false`.

## Lịch chạy (18 lượt/ngày)

| Lượt | Giờ UTC | Giờ VN (+08) |
|---|---|---|
| Trước phiên sáng 30 phút | 06:30 | 14:30 |
| Trong phiên sáng, mỗi 30 phút | 07:00–10:30 (8 lượt) | 15:00–18:30 |
| Sau phiên sáng 30 phút | 11:30 | 19:30 |
| Trước phiên tối 30 phút | 16:30 | 00:30 (rạng sáng hôm sau) |
| Trong phiên tối, mỗi 30 phút | 17:00–19:30 (6 lượt) | 01:00–03:30 |
| Sau phiên tối 30 phút | 20:30 | 04:30 (rạng sáng hôm sau) |

Máy tạo (VM) chạy bằng cron theo lịch trên; máy Windows chạy
`verdict-watch` liên tục (ngủ yên ngoài slot, tự tính slot kế
tiếp). Ngoài các slot trên không có lượt chạy nào. Hai slot sau
phiên (11:30 / 20:30 UTC) thêm theo lệnh Phu 2026-12-03, v43.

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
python -m diamondx10 verdict-pull            # kéo 1 lần ngay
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

File dated giữ 7 ngày: generator tự xóa file `verdicts/xauusd-*.json`
cũ hơn 7 ngày trên GitHub mỗi lượt chạy (không bao giờ xóa
`xauusd-latest.json`). Ở trạng thái ổn định kho có ~126 file dated
(18 lượt/ngày × 7 ngày) + 1 file latest, mỗi file ~1,7 KB.

## Giới hạn trung thực

Verdict tự động là bộ chấm từ khóa xác định trên tin + giá spot —
KHÔNG phải phân tích của Muse, không đọc được tin rò rỉ tier 3 sâu
như Rich, không có giá/TA từ MT5 (giá spot web khác giá Exness đôi
chút — chỉ dùng cho hướng FA, không dùng làm giá vào lệnh). Tin cực
kỳ quan trọng (NFP, Fed) thì nên làm thêm verdict Muse tay.
