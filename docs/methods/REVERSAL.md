# REVERSAL — Lệnh bắt đảo chiều / ngược xu hướng (bản nháp chờ duyệt)

Lệnh **bổ sung** cho hai bot ONE (swing, scalp), không chạy riêng. Mọi quy tắc xác định, chỉ dùng nến đã đóng.
Mục tiêu: chỉ bắt đảo chiều khi có đủ 3 bằng chứng — **mẫu hình đảo chiều + vùng S/R mạnh + CHoCH khung lớn** —
rồi đánh ngắn, SL/TP cố định, không gồng.

Ký hiệu: ATR = ATR(14) của khung mẫu hình. Mô tả cho lệnh SELL; BUY đối xứng.

---

## 1. Điều kiện vào lệnh (phải thỏa tất cả)

### 1.1 Mẫu hình đảo chiều (khung mẫu hình: swing H2 + H4, scalp H1; swing fractal 3 nến)

| Mẫu hình | Điều kiện | Neckline / cạnh phá |
|---|---|---|
| Hai đỉnh | 2 swing high trong 80 nến, cách nhau ≥ 5 nến, chênh ≤ 0,5 ATR; giữa hai đỉnh không có đỉnh cao hơn | Đáy thấp nhất giữa hai đỉnh (đường ngang) |
| Vai-đầu-vai | 3 swing high: đầu cao hơn vai cao hơn ≥ 0,5 ATR, hai vai chênh ≤ 1 ATR | Đường nối 2 đáy giữa vai–đầu–vai |
| Nêm tăng | 2 cạnh cùng dốc lên, hội tụ, mỗi cạnh ≥ 2 chạm, kéo dài ≥ 12 nến | Cạnh dưới |

- Chiều cao mô hình (đỉnh cao nhất − neckline) trong [1,5; 12] × ATR.
- **Phá:** nến đóng cửa dưới neckline quá 0,2 ATR, trong vòng 30 nến sau đỉnh/vai cuối.
- Mô hình hỏng nếu trước nến phá đã có nến đóng dưới neckline, hoặc giá vượt đỉnh mô hình quá 0,5 ATR.

### 1.2 Mô hình nằm tại vùng S/R mạnh W1/D1
- Vùng = cụm ≥ 2 swing W1/D1 cách nhau ≤ 0,5 ATR (W1: 52 tuần, còn hiệu lực nếu chạm gần nhất ≤ 26 tuần;
  D1: 250 ngày, ≤ 120 ngày). Chỉ dùng vùng đã biết tại lúc nến phá đóng cửa.
- **Đỉnh cao nhất của mô hình** nằm trong vùng kháng cự, nới ± 0,5 × ATR vùng; vùng nằm phía trên giá vào.
- Không có vùng → bỏ (`zone.mode: require`).

### 1.3 CHoCH khung H4 hoặc D1 (mới)
- Cấu trúc khung H4/D1 (`playbook/trend_structure.py`, chỉ dùng cấu trúc swing, không trendline): đóng cửa vượt
  đỉnh swing gần nhất → tăng; thủng đáy swing gần nhất → giảm.
- **CHoCH giảm** = nến H4 (hoặc D1) đóng cửa thủng đáy swing gần nhất khi cấu trúc khung đó đang **tăng**.
- Điều kiện: có CHoCH giảm ở H4 **hoặc** D1, nến CHoCH đã đóng **trước hoặc cùng lúc** nến phá neckline, và cách nến
  phá không quá `choch_max_bars` nến của khung đó (mặc định H4: 30 nến ≈ 5 ngày, D1: 10 nến), và cấu trúc khung đó
  chưa quay lại tăng.
- Swing H4/D1: fractal 3 nến (H4), 2 nến (D1).

### 1.4 Bộ lọc
| Bộ lọc | Lệnh đảo chiều |
|---|---|
| Lọc EMA50/200 H4 | **Bỏ qua** |
| Vĩ mô W1/D1 (`macro: block_against`) | **Bỏ qua** |
| ADX D1 ≥ 20 (scalp) | **Bỏ qua** — đảo chiều thường xảy ra khi xu hướng cũ yếu đi |
| Khoảng trống tới vùng cản phía trước | Thay bằng điều kiện R:R ở mục 2.2 |
| Học kinh nghiệm (≥ 5 lệnh nháp, E > 0) | **Bỏ** — mẫu hình hiếm, sẽ bị chặn rất lâu |
| Giờ giao dịch / cuối tuần | Giữ như bot (không vào sau `last_entry` thứ Sáu, đóng hết `flat` thứ Sáu) |
| Trùng nến + chiều với lệnh chính | Giữ lệnh chính |

---

## 2. Lệnh

### 2.1 Vào và SL
- **Vào:** lệnh thị trường tại giá đóng cửa nến phá neckline.
- **SL:** trên đỉnh cao nhất của mô hình + 0,2 ATR (cố định, không dời).
- Bỏ nếu khoảng SL > 3 × ATR (SL quá xa).

### 2.2 TP — lấy mức GẦN hơn trong hai mức
1. **Chiều cao mô hình:** neckline − chiều cao (vai-đầu-vai: tính tại điểm phá).
2. **Vùng S/R gần nhất phía dưới** (W1/D1 + vùng của bot): mép gần của vùng + 0,1 ATR (chốt trước vùng).

- Nếu R:R tới TP < **1,5** → bỏ tín hiệu.
- Không có vùng S/R phía dưới → TP = chiều cao mô hình.

### 2.3 Quản lý (cố định, không gồng)
- Không trailing, không bỏ TP (biến thể `hold_tf` của bot không áp dụng cho lệnh này).
- **Hết hạn:** chưa chạm SL/TP sau `max_hold_bars` nến khung mẫu hình (mặc định 30) → đóng thị trường.
- Đóng hết lúc `flat` thứ Sáu như bot.

### 2.4 Rủi ro và số lệnh
- Rủi ro = **1/2** rủi ro lệnh chính của bot (swing 5%, scalp 2,5% phần vốn bot), vẫn chịu `risk_caps`, `max_lot`.
- Tối đa **1** lệnh đảo chiều mở cùng lúc mỗi bot; tính vào `max_positions` (3).
- Được mở ngược chiều với lệnh thuận xu hướng đang mở (tài khoản hedging).

---

## 2.5 Trạng thái sau đảo chiều (xu hướng mới)

Mục đích: khi đảo chiều đã được xác nhận, bot đánh thuận xu hướng MỚI ngay, không chờ EMA H4 / vĩ mô đổi chiều,
và không đánh lại theo xu hướng cũ.

- **Bật:** khi một tín hiệu đảo chiều thỏa đủ mục 1 (mẫu hình + vùng S/R + CHoCH) — tính cả khi lệnh không được vào
  vì đủ lệnh / ngoài giờ — bot ghi trạng thái `regime = SELL` (hoặc BUY), kèm mốc vô hiệu = SL của tín hiệu đó
  (đỉnh mô hình + 0,2 ATR).
- **Trong khi trạng thái còn hiệu lực:**
  - Lệnh chính (mẫu hình, bật trendline) chiều SELL được vào **dù EMA H4 / vĩ mô còn báo tăng** (bỏ qua hai bộ lọc
    này); các bộ lọc còn lại của lệnh chính giữ nguyên (khoảng trống S/R, ADX D1 với scalp, học kinh nghiệm,
    giờ giao dịch, `max_positions`).
  - Lệnh chính chiều BUY (xu hướng cũ) **bị chặn**, lý do bỏ `reversal_regime`.
  - Lệnh đảo chiều ngược lại (BUY) vẫn được xét theo mục 1; nếu đủ điều kiện → thay trạng thái bằng BUY.
- **Kết thúc** khi xảy ra điều nào trước:
  1. Nến khung mẫu hình đóng cửa vượt mốc vô hiệu → đảo chiều thất bại, trả về bộ lọc EMA/vĩ mô bình thường.
  2. EMA H4 đã cùng chiều mới (close & EMA50 < EMA200 với SELL) → trả quyền cho bộ lọc EMA (đã cùng chiều).
  3. Quá `regime.max_days` ngày (mặc định 20) mà EMA chưa đổi → hết hiệu lực (tránh giữ trạng thái vô hạn).
- Lệnh chính vào trong trạng thái này dùng rủi ro bình thường của bot, quản lý lệnh như lệnh chính (`hold_tf`).
- Live: trạng thái lưu trong kv journal của bot (như `manual_bias`), hiện trên thẻ bot; điều chỉnh xu hướng bằng tay
  (`manual_bias`) vẫn ưu tiên cao nhất.

---

## 3. Ghi log và thống kê
- Khoá lệnh `<bot>:rev_<mẫu hình>@<khung>`; lý do ghi: mẫu hình, vùng S/R (giá), CHoCH (khung, thời điểm), TP lấy từ
  chiều cao hay vùng S/R, R:R.
- Báo cáo tách riêng: theo mẫu hình, theo khung CHoCH (H4/D1), theo nguồn TP, thuận/ngược xu hướng H4.
- Lệnh chính vào nhờ trạng thái xu hướng mới ghi `meta.regime` (thời điểm bật, mốc vô hiệu) để thống kê riêng;
  lệnh bị chặn ghi lý do `reversal_regime`.

## 4. Kiểm chứng trước khi bật live
- Backtest 2015–2026 (M15), mô phỏng vốn $100 cent ($50 mỗi bot), so 3 cấu hình: bot gốc | + lệnh đảo chiều |
  + lệnh đảo chiều + trạng thái xu hướng mới (đo riêng phần đóng góp của mục 2.5).
- Chia 2015–2020 / 2021–2026: phải dương ở cả hai giai đoạn, ≥ 100 lệnh đảo chiều trước khi tin số liệu.
- Đạt → bật trên demo, forward test riêng phần đảo chiều.

---

## Tham số (`playbook.yaml`, khối `reversal`)

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `kinds` | double_top/bottom, head_shoulders, inv_head_shoulders, wedge_break | Mẫu hình |
| `zone.near_atr` | 0,5 | Nới vùng S/R khi so cực trị mô hình |
| `choch.timeframes` | H4: {swing 3, max_bars 30}, D1: {swing 2, max_bars 10} | CHoCH khung lớn |
| `sl_extreme_atr` | 0,2 | Đệm SL ngoài cực trị |
| `max_sl_atr` | 3,0 | Bỏ nếu SL xa hơn |
| `tp.zone_buffer_atr` | 0,1 | Chốt trước vùng S/R |
| `tp.min_rr` | 1,5 | R:R tối thiểu |
| `max_hold_bars` | 30 | Hết hạn lệnh |
| `risk_mult` | 0,5 | Hệ số rủi ro so với lệnh chính |
| `max_open` | 1 | Lệnh đảo chiều mở cùng lúc |
| `regime.enabled` | true | Bật trạng thái xu hướng mới sau đảo chiều (mục 2.5) |
| `regime.max_days` | 20 | Hết hiệu lực nếu EMA H4 chưa đổi chiều |
