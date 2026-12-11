# Đánh hợp lưu (confluence) — tổng hợp từ tài liệu trong repo → quy tắc xác định + kế hoạch backtest

Viết 2026-12-10, **trước khi chạy backtest** (kế hoạch định trước, không dò tham số sau khi xem kết quả).
Kết quả: `docs/reports/confluence-backtest.md`.

## 1. Tài liệu nói gì về hợp lưu

| Nguồn | Ý chính | Định lượng được? |
|---|---|---|
| Trade Lab (`tradecoinunderground.md` mục 3) | Điểm vào cần **≥ 3 yếu tố hợp lưu độc lập**; chỉ đánh setup rõ ràng tại **mức giá quan trọng** | Có: đếm số loại mức giá trùng nhau |
| Active Trading Lớp 3 (`active-trading.md` 1.4) | Hồi Fibo 38,2–61,8 % trùng **S/R đổi vai**, **trendline**, rồi **nến đảo chiều** (doji/búa/nhấn chìm) → xác suất cao hơn | Có (đã thử: `fib_pullback`, T4) |
| Active Trading Lớp 14 | "Khung lớn quyết định": giá khựng ở khung nhỏ vì chạm S/R / cạnh kênh **khung lớn** | Có: mức lấy ở khung lớn, nến kích hoạt ở khung nhỏ |
| MJ Capital (`mj-capital.md`) | Vùng hỗ trợ hợp lưu = **số tròn** + **mức Fibo** + **MA50**; mục tiêu cũng hay rơi vào các mức này | Có |
| Alden K23 (`alden-k23/A3, A5, A9`) | Hợp lưu theo thời gian: các khung **đồng thuận** cùng chiều → tăng kỳ vọng; **ngược pha** → giảm rủi ro / chỉ đánh biên | Có: chiều EMA50/200 từng khung |
| Spec gốc (CLAUDE.md 4.4) | FVG trùng S/R đổi vai, FVG khung nhỏ nằm trong FVG khung lớn → cộng điểm | Có |

Điểm chung: hợp lưu **không phải tín hiệu riêng**, mà là cách chọn *mức giá* để vào (nhiều loại mức độc lập trùng nhau)
và *thời điểm* (các khung cùng chiều). Không nguồn nào đưa số liệu thống kê → phải tự đo trên XAUUSD.

Bằng chứng đã có trong bot: hồi Fibo + ≥ 1 hợp lưu (vùng S/R hoặc EMA50) H1→M15 trong bot scalp +16,5R / 31 lệnh (đạt,
mẫu nhỏ); H4→H1 trong bot swing chỉ 1–3 lệnh. XAU-13 (BOS + Fibo 61,8–78,6 + FVG, M15) lỗ 12 năm.

## 2. Định nghĩa xác định (`playbook/confluence.py`)

Tại thời điểm t chỉ dùng nến đã đóng. Khung ngữ cảnh (khung lấy mức giá): **H4** cho bot swing, **H1** cho bot scalp.
Mỗi **loại mức** (family) đếm tối đa 1 lần:

| Loại | Mức giá | Nguồn |
|---|---|---|
| `zone` | vùng S/R cứng của chính bot (swing: W1 + D1; scalp: D1 + H4), dạng dải [thấp, cao] | `sr_zones` |
| `fib` | 38,2 / 50 / 61,8 % của nhịp đẩy gần nhất khung ngữ cảnh cùng chiều lệnh (swing 2 nến, nhịp ≥ 3 ATR, ≤ 30 nến; hết hiệu lực khi giá vượt đỉnh nhịp hoặc đóng cửa qua gốc nhịp) | như `fib_pullback` |
| `ema` | EMA50 khung ngữ cảnh | Active Trading, MJ Capital |
| `tl` | trendline khung ngữ cảnh ≥ 3 chạm đang hiệu lực (cùng bộ dựng trendline của `tl_bounce`), chiếu tới giờ nến | Active Trading, bot |
| `round` | bội số 50 USD | MJ Capital |
| `fvg` | FVG khung ngữ cảnh cùng chiều lệnh, chưa bị đóng cửa xuyên, ≤ 50 nến tuổi (cỡ ≥ 0,3 ATR, thân c2 ≥ 1 ATR) | spec 4.4 |

- **Hai mức "trùng"** khi cách nhau ≤ `tol` = 0,3 × ATR14 khung ngữ cảnh (dải: khoảng cách tới dải).
- **Đồng thuận khung** (`mtf`): chiều EMA50/200 (đóng cửa và EMA50 cùng phía EMA200, như bộ lọc H4 của bot) của **D1, H4, H1**
  đều cùng chiều lệnh.

## 3. Kế hoạch thử nghiệm (định trước)

Dữ liệu, mô phỏng, tiêu chí: y như bộ Active Trading (`docs/reports/active-trading-backtest.md` mục 1) — M15 2016-01 → 2026-11,
$100 cent, hai nửa tách 2021-06-15, swing = `one_swing_wave_tp` (đang live, đã có Ichimoku), scalp = `one_day`.

**Tiêu chí nhận:** thành phần chạy riêng ≥ 30 lệnh, E > 0 cả hai nửa, PF ≥ 1,2; gộp vào bot: tổng R ≥ gốc và DD R ≤ 1,1 × gốc,
hoặc ít năm lỗ hơn mà tổng R giảm ≤ 10 %. Mỗi thành phần 1 bộ tham số chính + 1 kiểm tra độ nhạy.

| # | Thử | Ghi chú |
|---|---|---|
| C0 | **Đo, không đổi quy tắc:** với từng lệnh chính đã khớp, đếm loại mức trùng tại **mức tham chiếu** (phá mẫu hình: cạnh bị phá `meta.line`; bật trendline: giá trị đường, không đếm `tl`) + `mtf`. Bảng E theo số loại 0 / 1 / 2 / 3+, theo từng loại có/không, theo `mtf` | swing + scalp |
| C1a | Bật trendline chỉ nhận khi có ≥ 1 loại mức khác trùng đường | swing + scalp |
| C1b | Phá mẫu hình chỉ nhận khi cạnh bị phá trùng ≥ 1 loại mức ("phá vùng hợp lưu") | swing + scalp |
| C1c | Lệnh chính chỉ nhận khi D1/H4/H1 đồng thuận (K23); độ nhạy: không đồng thuận → rủi ro × 0,5 | swing + scalp |
| C2 | **Phương pháp mới "vùng hợp lưu ≥ 3"** (Trade Lab): xem dưới. Chạy riêng rồi gộp; độ nhạy: ≥ 2 loại (đồng thời đo E theo số loại 2 / 3 / 4+) | swing H4→H1, scalp H1→M15 |

**C2 — vùng hợp lưu, mô tả cho BUY (SELL đối xứng):**
1. Nến khung vào lệnh (swing H1, scalp M15) đã đóng là nến kích hoạt BUY: nhấn chìm hoặc búa (bóng ≥ 2 thân, ≥ 50 % biên độ)
   — cùng định nghĩa `fib_pullback`.
2. Các mức của khung ngữ cảnh nằm dưới giá đóng cửa mà đáy nến chạm tới (đáy ≤ mức + 0,2 ATR khung vào lệnh); nến trước đóng
   cửa trên mức (giá hồi xuống, không phải phá lên). Với mỗi mức chạm: đếm số loại mức trùng nó (≤ `tol`); lấy mức có nhiều
   loại nhất. Cần ≥ 3 loại.
3. SL: dưới min(đáy nến, mức thấp nhất của cụm) − 0,2 ATR khung vào lệnh; bỏ nếu SL > 2 ATR khung ngữ cảnh.
4. Một lệnh mỗi chiều cho mỗi cụm mức trong 10 nến khung ngữ cảnh.
5. Qua mọi bộ lọc của lệnh chính (EMA50/200 H4, vĩ mô, `room`, học kinh nghiệm theo khoá `confluence@<khung>`), gồng theo
   đỉnh/đáy khung ngữ cảnh (`trail_tf`).

**Kỳ vọng trước khi chạy (để không tự lừa):** 30+ thử nghiệm trước cho thấy lọc bớt lệnh phá mẫu hình thường làm giảm tổng R
vì lệnh bị loại vẫn có E dương (T1/T2). C1 dễ thua vì lý do đó. C2 là loại "đánh hồi tại mức" — Fibo hợp lưu chỉ cải thiện
nhỏ, XAU-13 lỗ; xác suất C2 đạt tiêu chí: trung bình–thấp. Giá trị chính của C0: biết hợp lưu có làm E tốt hơn không trên dữ
liệu thật.

## 4. Kết quả (2026-12-10, chi tiết ở `docs/reports/confluence-backtest.md`)

- Không thành phần nào đạt tiêu chí → bot live giữ nguyên.
- Số loại mức trùng không làm E tăng đều; chỉ **đồng thuận D1/H4/H1** tốt hơn nhất quán, nhưng chặn / giảm rủi ro lệnh không
  đồng thuận đều làm tổng R giảm.
- Vùng hợp lưu ≥ 3 loại: gộp vào bot swing +50R (DD thấp hơn) nhưng chạy riêng nửa đầu E ≈ 0, lãi dồn vào 2025 → chưa nhận.
