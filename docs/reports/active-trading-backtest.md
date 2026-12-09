# Backtest các phương pháp rút từ bộ "Active Trading" (T0–T8), vốn $100

Chạy ngày 2026-12-09 theo kế hoạch định trước ở `docs/knowledge/active-trading.md` mục 7–8. **Không đổi bot live.**

## 1. Cách chạy

- Dữ liệu `cache/XAUUSD_M15_long.csv` (nền M15, khung lớn gộp theo UTC). Giai đoạn chính **2016-01-01 → 2026-11-27**
  (kế hoạch ghi 2016-10; lấy 2016-01 cho khớp các lần chạy trên web), nửa 1 / nửa 2 tách ở 2021-06-15. Thêm giai đoạn
  **2025-01-01 → 2026-11-27** (vốn $100 mới) cho bản gốc và các ứng viên.
- Mô phỏng như backtest chính: tài khoản cent, mỗi cấu hình một tài khoản **$100**, rủi ro % lãi kép + chặn theo mốc vốn
  của từng bot (swing 10 %, scalp 5 %), lot tối đa 2, biến thể `hold_tf`, học kinh nghiệm, spread + trượt giá theo config.
- Swing = `one_swing_wave_tp`, scalp = `one_day` (đúng hai bot live). Thành phần mới nằm trong
  `playbook/methods_unified.py`, mặc định tắt.
- Lệnh: `python research/at_backtest.py --only <tên> --out run/at/<file>.json [--journal]` (danh sách cấu hình trong
  `research/experiments.py`), bảng: `python research/at_report.py [--period 2025-01-01|2026-11-27] [--years a,b]`.
- "Tổng R" = R × hệ số rủi ro của lệnh (lệnh rủi ro ×0,5 tính nửa). DD R = sụt giảm lớn nhất theo R. Số tiền $ phụ thuộc
  mạnh vào thứ tự lãi kép, chỉ để tham khảo; so sánh chính theo R.
- **Tiêu chí định trước:** thành phần chạy riêng ≥ 30 lệnh, E > 0 cả hai nửa, PF ≥ 1,2; gộp vào bot: tổng R ≥ gốc và
  DD R ≤ 1,1 × gốc, hoặc ít năm lỗ hơn mà tổng R giảm ≤ 10 %. Thành phần phải đạt cả hai mới vào "ONE-MT".

## 2. Kết quả theo từng thử nghiệm

Gốc 10 năm: **swing** 523 lệnh, WR 35 %, E +0,71R, PF 2,23, +373,4R, DD 25,3R, 4 năm lỗ, $100 → $193.727 (đáy $6);
**scalp** 465 lệnh, WR 35 %, E +0,45R, PF 1,81, +209,9R, DD 26,9R, 3 năm lỗ, $100 → $28.509 (đáy $32).

| # | Thử | Swing (Δ tổng R so với gốc) | Scalp (Δ tổng R so với gốc) |
|---|---|---|---|
| T1 | Rủi ro ×0,5 khi đi ngang (ADX D1 < 20) | −29,3R, DD 23,4R, năm lỗ 4 → không đạt | không tác dụng: bot scalp đã lọc ADX D1 ≥ 20 |
| T1 | Chặn lệnh khi đi ngang | −172,2R | không tác dụng |
| T2 | Q1–Q4 khi đi ngang | Q1 −50,0 · Q2 −45,8 · Q3 −21,7 · Q4 −39,6 | không tác dụng |
| T2 | Q1–Q4 mọi lúc | Q1 −116,9 · Q2 −178,0 · Q3 −66,1 · Q4 −67,8 | Q1 −1,9 · Q2 −42,8 · Q3 −28,5 · Q4 **+34,1** nhưng DD ×1,23, 4 năm lỗ → không đạt |
| T3 | Fade phá giả hộp 20 ngày (D1/H4, khi đi ngang) | chạy riêng 78 lệnh E +0,08R PF 1,12, nửa đầu −0,31 → loại (gộp +3,0R nhờ nhóm riêng) | đỉnh/đáy ngày trước H1: riêng 421 lệnh E −0,01R → loại |
| T3 | Fade thuận EMA | gần như không có tín hiệu (0–1 lệnh) | — |
| T4 | Hồi Fibo hợp lưu | H4→H1 qua lọc bot chỉ còn 1–3 lệnh → không đủ mẫu | H1→M15: **+16,5R**, DD = gốc → **đạt** (31 lệnh, xem mục 3) |
| T5 | Vào khi vượt đỉnh sau nhịp hồi | −146,0R | −44,6R, 5 năm lỗ |
| T6 | Ichimoku H4 thay EMA làm bộ lọc chiều | −168,0R | −130,5R |
| T6 | Ichimoku đứng riêng | **H4: 258 lệnh, E +0,25R, PF 1,55, hai nửa +0,25/+0,25 → đạt**; D1: 43 lệnh E +0,27R PF 1,76 → đạt | — |
| T7 | Đảo chiều SL giữa mô hình, TP = chiều cao | −36,1R | — |
| T8 | Pivot: BUY trên PP / SELL dưới PP | −27,8R, DD 32,7R | +0,7R, DD 24,8R (đạt sát nút) nhưng 2025–2026 −11,1R → không dùng |
| T8 | Camarilla phá H4/L4 | — | **+59,0R** nhưng DD 40,7R (×1,51), 4 năm lỗ → không đạt (xem dưới) |
| T8 | Camarilla fade H3/L3 | — | −55,4R; chạy riêng lỗ |
| T8 | Harmonic | H4 (≈ 95 % là ABCD): riêng 64 lệnh, nửa 2 −0,13 → loại; XABCD thật (Gartley/Dơi/Bướm/Cua) H4+H1: 70 lệnh E −0,33R | H1: −24,4R; riêng 395 lệnh E −0,10R |
| T8 | Thoát khi biến động lắng (BB co 20 %) | −150,7R | −28,5R (WR 41 % nhưng E giảm) |

**Camarilla phá H4/L4 (scalp):** bản thân cú phá có lợi thế — chạy riêng 429 lệnh E +0,20R PF 1,36 (nửa +0,30/+0,09),
trong bot 234 lệnh E +0,29R PF 1,54 (nửa +0,26/+0,33); gộp: $100 → $44.223 (gốc $28.509), từ 2025 $13.974 (gốc $5.997).
Nhưng DD tăng 51 % và thêm 1 năm lỗ → không đạt tiêu chí. Muốn dùng phải định trước thí nghiệm mới (vd rủi ro ×0,5).

## 3. ONE-MT: gộp các thành phần đạt

| Cấu hình | 10 năm: lệnh / tổng R (Δ) / DD R / năm lỗ | $100 → (đáy, DD) | 2025–2026: tổng R (Δ) | $100 → (đáy, DD) |
|---|---|---|---|---|
| Swing gốc | 523 / +373,4R / 25,3R / 4 | $193.727 ($6, 98 %) | +222,4R | $280.190 ($134, 71 %) |
| **Swing + Ichimoku H4** (nhóm riêng) | 766 / **+429,9R (+56,5)** / 30,1R (×1,19) / **2** → đạt (năm lỗ) | $227.874 ($2, 99 %) | **+250,6R (+28,2)** | $512.320 ($108, 73 %) |
| Swing + Ichimoku D1 (nhóm riêng) | 566 / +385,9R (+12,5) / 24,7R / 4 → đạt | $216.388 ($8, 98 %) | +226,3R (+3,9) | $283.416 ($134, 72 %) |
| Scalp gốc | 465 / +209,9R / 26,9R / 3 | $28.509 ($32, 77 %) | +114,8R | $5.997 ($99, 48 %) |
| **Scalp + hồi Fibo H1→M15** | 496 / **+226,4R (+16,5)** / 26,9R / 3 → đạt | $48.790 ($32, 77 %) | **+128,4R (+13,6)** | $10.165 ($99, 48 %) |
| Scalp + Fibo + pivot | 445 / +219,2R (+9,3) / 26,7R / 4 | $31.076 ($36, 77 %) | +112,5R (−2,4) | $5.835 ($113, 40 %) |

- Nhóm Ichimoku H4 trong bot swing: 243 lệnh, WR 39 %, E +0,23R, PF 1,51, hai nửa +0,19/+0,28; từ 2025: 35 lệnh E +0,80R.
  Lệnh chính và lệnh sóng giữ nguyên (suất riêng). Đổi lại: thêm một vị thế đồng thời → DD R +19 %, $100 có lúc còn $2.
- Hồi Fibo trong bot scalp (chỉ khi ADX D1 ≥ 25): 31 lệnh, E +0,53R, PF 1,88, nhưng nửa đầu −0,25 / nửa sau +0,72; từ 2025
  7 lệnh. Chạy riêng (mọi môi trường, không học) 84 lệnh E +0,24R PF 1,33, nửa +0,06/+0,41. Mẫu nhỏ → bằng chứng yếu.
- Pivot làm bản gộp scalp kém đi → bỏ khỏi ONE-MT.

R từng năm (theo rủi ro tiền):

| Năm | Swing gốc | + Ichimoku H4 | + Ichimoku D1 | Scalp gốc | + Fibo | + Fibo + pivot |
|---|---|---|---|---|---|---|
| 2016 | −1,5 | +3,9 | −0,7 | +2,1 | +2,1 | +4,2 |
| 2017 | −2,3 | −5,6 | −3,6 | −8,6 | −8,6 | −14,5 |
| 2018 | +8,4 | +16,1 | +10,1 | −9,6 | −9,6 | −4,0 |
| 2019 | +38,7 | +43,4 | +47,2 | +4,6 | +4,6 | +5,1 |
| 2020 | +42,4 | +47,7 | +40,1 | +54,3 | +53,7 | +73,2 |
| 2021 | −4,0 | −3,9 | −5,4 | +12,2 | +8,3 | +11,3 |
| 2022 | −6,2 | +0,5 | −2,9 | −1,2 | −5,7 | −5,1 |
| 2023 | +8,6 | +2,2 | +7,9 | +0,4 | +10,2 | −2,0 |
| 2024 | +66,7 | +75,0 | +66,8 | +40,8 | +43,1 | +38,6 |
| 2025 | +161,4 | +178,5 | +164,0 | +68,4 | +72,4 | +55,6 |
| 2026 | +61,0 | +72,1 | +62,3 | +46,4 | +56,0 | +56,8 |

## 4. Đo T0 (không đổi quy tắc)

E (R/lệnh) của lệnh bot gốc theo điều kiện trong tài liệu, 10 năm:

| Điều kiện | Swing | Scalp |
|---|---|---|
| Môi trường ADX D1: xu hướng ≥ 25 / chuyển tiếp / đi ngang < 20 (lệnh chính) | +0,74 (247) / +1,25 (76) / +0,43 (137) | +0,41 (348) / +0,58 (117) / — (bot đã lọc) |
| SMA 7/20/65 xòe cùng chiều lệnh / không xòe | +0,33 (256) / +1,11 (264) | +0,34 (298) / +0,65 (167) |
| Giá ở vùng ±1SD Bollinger kép cùng chiều / "không chơi" / ngược | +0,67 (255) / +0,79 (246) / +0,31 (22) | +0,49 (296) / +0,43 (158) / −0,30 (11) |
| Q1 tốc độ tới đường: đạt / không (chỉ lệnh phá mẫu hình) | +1,07 (173) / +0,66 (115) | +0,24 (195) / +0,30 (99) |
| Q2 nén trước khi phá: đạt / không | +0,70 (140) / +1,10 (148) | +0,28 (115) / +0,25 (179) |
| Q3 MACD cùng chiều, tăng: đạt / không | +1,09 (202) / +0,46 (86) | +0,18 (214) / +0,48 (80) |
| Q4 không phân kỳ RSI ngược: đạt / không | +1,00 (271) / **−0,55 (17)** | +0,32 (261) / **−0,18 (33)** |

- Lệnh phá mẫu hình của ONE vẫn có E dương cả khi đi ngang hay không đạt Q1–Q3 → lọc bỏ là bỏ lãi; đó là lý do T1, T2 thua.
- "MA xòe" (điều kiện xu hướng mạnh của tài liệu) cho E thấp hơn rõ: vào khi xu hướng đã chạy xa.
- Q4 là điều kiện duy nhất nhất quán ở cả hai bot (lệnh có phân kỳ ngược lỗ), nhưng mẫu nhỏ (17 và 33 lệnh) và lọc Q4
  không đạt tiêu chí gộp (swing −67,8R do thứ tự lệnh đổi; scalp +34,1R nhưng DD ×1,23).

## 5. Kết luận

1. Phần lớn quy tắc "sách giáo khoa" của tài liệu làm hai bot **kém đi**: rủi ro / chặn theo môi trường, Q1–Q3, vào khi
   vượt đỉnh sau hồi, Ichimoku làm bộ lọc chiều, pivot, thoát khi biến động lắng, SL giữa mô hình.
2. Đánh ngược (fade phá giả, Camarilla H3/L3, Harmonic) **không có lợi thế** trên XAUUSD sau spread và trượt giá.
3. Đạt tiêu chí: **Ichimoku H4 như hệ độc lập trong bot swing** (lãi thêm, năm lỗ 4 → 2, nhưng DD tăng) và **hồi Fibo
   H1→M15 trong bot scalp** (cải thiện nhỏ, mẫu nhỏ).
4. Gần đạt: Camarilla phá H4/L4 cho scalp (lãi thêm nhiều nhất, DD tăng 51 %).
5. **2026-12-09: người dùng bật Ichimoku H4 (nhóm riêng) cho bot swing live** (`one_swing_wave_tp`, CHANGELOG). Live đóng
   lệnh khi Tenkan cắt ngược Kijun (`OneEngine.deferred_exits`); backtest lại bot swing khớp hệt `mt_swing_ichi_h4`
   (run/at/live_ichi_2025.json, run/at/live_ichi_10y.json). Hồi Fibo cho scalp chưa bật.

## 6. Ghi chú

- Lỗi tìm thấy khi chạy thử và đã sửa trước khi backtest (có test chặn trong `tests/test_active_trading.py`): Camarilla
  lấy giờ mở nến H1 làm mã ngày nên "một lệnh mỗi ngày" không có tác dụng (20.159 tín hiệu phá thay vì 2.179); Harmonic
  đảo chiều mô hình (0 tín hiệu); phá giả hai nến dùng hộp đã gồm nến phá (bỏ sót tín hiệu D1).
- Chưa đo "E theo lần phá thứ n của cùng vùng S/R" (T0); T6 chưa so lại với XAU-02 / Donchian.
- Kết quả swing rất nhạy với thứ tự lệnh (3 suất, học kinh nghiệm, lãi kép): bỏ 17 lệnh Q4 không đạt (tổng −9,4R) làm tổng
  R giảm 67,8R. Chênh lệch vài R giữa các cấu hình swing là nhiễu; phần lớn lãi swing nằm ở 2024–2026.
- Swing rủi ro 10 %/lệnh với $100: mọi cấu hình 10 năm đều có lúc sụt 95–99 % trước khi tăng.

## 7. Rủi ro mỗi lệnh (10 năm, $100, bot swing)

Cùng lệnh, chỉ đổi `risk_pct` (vốn cuối 2024 / đáy / DD tối đa / vốn cuối 11/2026):

| Bot swing | 2 % | 3 % | 5 % | 10 % (chặn 5 % từ $5.000) |
|---|---|---|---|---|
| gốc | $596 / $74 / 43 % / $20.515 | $833 / $62 / 59 % / $107.057 | $794 / $44 / 81 % / $538.675 | $62 / $5,9 / 98 % / $193.727 |
| + Ichimoku D1 | $686 / $72 / 43 % / $24.222 | $978 / $61 / 60 % / $128.383 | $1.044 / $43 / 81 % / $654.067 | $79 / $8,3 / 98 % / $216.388 |
| + Ichimoku H4 | $834 / $75 / 48 % / $40.509 | $1.203 / $63 / 66 % / $228.578 | $1.067 / $42 / 87 % / $887.688 | $33 / $2,0 / 99 % / $227.874 |

Rủi ro giảm dần theo vốn 10 → 8 → 5 → 3 → 2 % (`risk_caps`, 15 bộ mốc t1 ∈ {150, 200, 300, 500, 1000} × bước ×2/×3/×5):
mọi bộ DD 85–99 % — rủi ro 10 % lúc đầu đã kéo vốn xuống $10–25 trước mốc đầu, và mốc tính theo vốn hiện tại nên thua về
dưới mốc là rủi ro tăng lại. Chỉ 2–3 % cố định giữ DD ≤ ~60 %. Rủi ro bot live do người dùng đặt tay trên giao diện.

## Phụ lục A — bảng đầy đủ 2016-01-01 → 2026-11-27

"Tiêu chí": thí nghiệm đứng riêng (`_only_`, `t6_ichi_`) chấm theo tiêu chí thành phần, còn lại theo tiêu chí gộp; "không đổi" = kết quả trùng bot gốc.

#### one_swing_wave_tp

| Thí nghiệm | Mô tả | Lệnh | WR | E (R) | PF | Tổng R | Δ gốc | DD R | Năm lỗ | E nửa 1/2 | $100 → | Tiêu chí |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base_swing | Swing gốc (live) | 523 | 35% | +0.71 | 2.23 | +373.4 |  | 25.3 | 4 | +0.46/+0.86 | $193,727 (đáy $6, DD 98%) | gốc |
| mt_swing_ichi_d1 | ONE-MT swing: + Ichimoku D1 (nhóm riêng) | 566 | 36% | +0.68 | 2.21 | +385.9 | +12.5 | 24.7 | 4 | +0.46/+0.81 | $216,388 (đáy $8, DD 98%) | ĐẠT |
| mt_swing_ichi_h4 | ONE-MT swing: + Ichimoku H4 (nhóm riêng) | 766 | 36% | +0.56 | 2.03 | +429.9 | +56.4 | 30.1 | 2 | +0.35/+0.71 | $227,874 (đáy $2, DD 99%) | ĐẠT (năm lỗ) |
| t0_swing | T0 swing (ghi môi trường + Q) | 523 | 35% | +0.71 | 2.23 | +373.4 | +0.0 | 25.3 | 4 | +0.46/+0.86 | $193,727 (đáy $6, DD 98%) | không đổi |
| t1_swing | T1 swing: rủi ro ×0,5 khi đi ngang | 523 | 35% | +0.71 | 2.23 | +344.1 | -29.3 | 23.4 | 4 | +0.46/+0.86 | $280,935 (đáy $10, DD 97%) | không |
| t1_swing_block | T1 swing: chặn lệnh chính khi đi ngang | 351 | 32% | +0.57 | 1.91 | +201.2 | -172.2 | 49.2 | 6 | +0.31/+0.79 | $1,963 (đáy $1, DD 99%) | không |
| t2_swing_q1_all | T2 swing: q1 mọi lúc | 450 | 35% | +0.57 | 1.95 | +256.5 | -116.9 | 32.6 | 4 | +0.34/+0.70 | $55,293 (đáy $3, DD 99%) | không |
| t2_swing_q1_range | T2 swing: q1 khi đi ngang | 513 | 35% | +0.63 | 2.07 | +323.4 | -50.0 | 20.9 | 4 | +0.43/+0.74 | $63,983 (đáy $4, DD 98%) | không |
| t2_swing_q2_all | T2 swing: q2 mọi lúc | 364 | 32% | +0.54 | 1.86 | +195.4 | -178.0 | 32.2 | 5 | -0.03/+0.86 | $7,060 (đáy $1, DD 99%) | không |
| t2_swing_q2_range | T2 swing: q2 khi đi ngang | 508 | 35% | +0.64 | 2.10 | +327.6 | -45.8 | 26.9 | 4 | +0.46/+0.76 | $139,874 (đáy $4, DD 98%) | không |
| t2_swing_q3_all | T2 swing: q3 mọi lúc | 461 | 36% | +0.67 | 2.14 | +307.3 | -66.1 | 27.9 | 5 | +0.28/+0.86 | $90,266 (đáy $3, DD 98%) | không |
| t2_swing_q3_range | T2 swing: q3 khi đi ngang | 501 | 35% | +0.70 | 2.19 | +351.7 | -21.7 | 22.0 | 4 | +0.45/+0.84 | $138,499 (đáy $5, DD 99%) | không |
| t2_swing_q4_all | T2 swing: q4 mọi lúc | 519 | 35% | +0.59 | 2.01 | +305.6 | -67.8 | 24.7 | 5 | +0.26/+0.78 | $65,684 (đáy $2, DD 98%) | không |
| t2_swing_q4_range | T2 swing: q4 khi đi ngang | 525 | 35% | +0.64 | 2.08 | +333.8 | -39.6 | 25.8 | 4 | +0.43/+0.76 | $135,541 (đáy $4, DD 98%) | không |
| t3_only_far | T3 chỉ fade D1/H4, TP biên (đi ngang) | 85 | 33% | +0.01 | 1.02 | +0.6 |  | 8.2 | 5 | -0.30/+0.26 | $80 (đáy $50, DD 56%) | không |
| t3_only_mid | T3 chỉ fade D1/H4, TP giữa (đi ngang) | 78 | 35% | +0.08 | 1.12 | +3.0 |  | 6.7 | 4 | -0.31/+0.39 | $102 (đáy $53, DD 50%) | không |
| t3_only_mid_any | T3 chỉ fade D1/H4, TP giữa, MỌI môi trường | 255 | 33% | -0.09 | 0.85 | -11.8 |  | 14.9 | 7 | -0.22/+0.03 | $16 (đáy $14, DD 86%) | không |
| t3_swing_far | T3 swing + fade D1/H4, TP biên đối diện | 608 | 35% | +0.62 | 2.05 | +374.0 | +0.6 | 24.3 | 3 | +0.34/+0.78 | $206,970 (đáy $5, DD 98%) | ĐẠT |
| t3_swing_far_with | T3 swing + fade D1/H4 thuận EMA, TP biên | 524 | 35% | +0.71 | 2.22 | +372.9 | -0.5 | 25.3 | 4 | +0.46/+0.85 | $188,631 (đáy $6, DD 98%) | không |
| t3_swing_mid | T3 swing + fade D1/H4, TP giữa hộp | 601 | 35% | +0.63 | 2.07 | +376.4 | +3.0 | 23.1 | 3 | +0.34/+0.80 | $213,969 (đáy $5, DD 98%) | ĐẠT |
| t3_swing_mid_with | T3 swing + fade D1/H4 thuận EMA, TP giữa | 523 | 35% | +0.71 | 2.23 | +373.4 | +0.0 | 25.3 | 4 | +0.46/+0.86 | $193,727 (đáy $6, DD 98%) | không đổi |
| t4_only_swing | T4 chỉ hồi Fibo H4→H1 (không học) | 29 | 17% | +0.21 | 1.27 | +6.0 |  | 9.7 | 6 | -0.58/+1.05 | $75 (đáy $32, DD 68%) | không |
| t4_swing_any | T4 swing + hồi Fibo, mọi môi trường | 523 | 35% | +0.71 | 2.23 | +373.4 | +0.0 | 25.3 | 4 | +0.46/+0.86 | $193,727 (đáy $6, DD 98%) | không đổi |
| t4_swing_div | T4 swing + hồi Fibo, xác nhận phân kỳ ẩn | 521 | 35% | +0.75 | 2.29 | +391.7 | +18.3 | 26.3 | 4 | +0.46/+0.92 | $264,118 (đáy $6, DD 98%) | ĐẠT |
| t4_swing_impulse | T4 swing + hồi Fibo H4→H1, SL gốc nhịp | 525 | 35% | +0.71 | 2.22 | +372.6 | -0.9 | 25.3 | 4 | +0.46/+0.85 | $187,093 (đáy $5, DD 98%) | không |
| t4_swing_next | T4 swing + hồi Fibo H4→H1, SL Fibo kế tiếp | 524 | 35% | +0.71 | 2.22 | +372.5 | -1.0 | 25.3 | 4 | +0.46/+0.86 | $188,631 (đáy $6, DD 98%) | không |
| t5_swing | T5 swing: vào khi vượt đỉnh sau nhịp hồi | 473 | 36% | +0.48 | 1.89 | +227.4 | -146.0 | 21.0 | 4 | +0.19/+0.65 | $35,272 (đáy $3, DD 97%) | không |
| t6_ichi_d1 | T6 Ichimoku D1 đứng riêng (thoát khi cắt ngược) | 43 | 44% | +0.27 | 1.76 | +11.7 |  | 4.7 | 4 | +0.37/+0.19 | $203 (đáy $89, DD 39%) | ĐẠT |
| t6_ichi_d1_trail | T6 Ichimoku D1 + gồng đỉnh/đáy | 45 | 42% | +0.11 | 1.83 | +5.2 |  | 1.5 | 4 | +0.19/+0.05 | $157 (đáy $100, DD 14%) | ĐẠT |
| t6_ichi_h4 | T6 Ichimoku H4 đứng riêng (thoát khi cắt ngược) | 258 | 39% | +0.25 | 1.55 | +64.3 |  | 12.9 | 2 | +0.25/+0.25 | $2,470 (đáy $53, DD 77%) | ĐẠT |
| t6_ichi_h4_trail | T6 Ichimoku H4 + gồng đỉnh/đáy | 263 | 39% | +0.21 | 1.56 | +56.4 |  | 10.9 | 2 | +0.21/+0.22 | $2,242 (đáy $88, DD 76%) | ĐẠT |
| t6_swing_filter | T6 swing: lọc chiều Ichimoku H4 thay EMA | 425 | 30% | +0.48 | 1.75 | +205.4 | -168.0 | 41.8 | 3 | +0.65/+0.34 | $392 (đáy $5, DD 100%) | không |
| t7_swing_half | T7 swing + đảo chiều SL giữa mô hình, TP chiều cao | 516 | 36% | +0.65 | 2.14 | +337.4 | -36.1 | 26.2 | 4 | +0.39/+0.80 | $112,754 (đáy $3, DD 98%) | không |
| t8_only_harm_h4 | T8 chỉ Harmonic H4 (thuận EMA, không học) | 64 | 19% | +0.19 | 1.23 | +6.0 |  | 8.2 | 3 | +0.55/-0.13 | $115 (đáy $84, DD 57%) | không |
| t8_only_harm_x | T8 chỉ Harmonic XABCD H4+H1 (không ABCD, không học) | 70 | 13% | -0.33 | 0.63 | -11.4 |  | 19.2 | 6 | -0.52/-0.18 | $23 (đáy $12, DD 88%) | không |
| t8_swing_harm | T8 swing + Harmonic H4 | 587 | 33% | +0.66 | 2.08 | +379.4 | +6.0 | 21.0 | 3 | +0.48/+0.76 | $222,624 (đáy $9, DD 98%) | ĐẠT |
| t8_swing_pivot | T8 swing: chỉ BUY trên PP / SELL dưới PP | 512 | 36% | +0.68 | 2.17 | +345.7 | -27.8 | 32.7 | 4 | +0.45/+0.80 | $163,248 (đáy $4, DD 99%) | không |
| t8_swing_volexit | T8 swing: thoát khi biến động lắng | 590 | 38% | +0.38 | 1.72 | +222.7 | -150.7 | 20.2 | 3 | +0.14/+0.51 | $9,945 (đáy $5, DD 95%) | không |

#### one_day

| Thí nghiệm | Mô tả | Lệnh | WR | E (R) | PF | Tổng R | Δ gốc | DD R | Năm lỗ | E nửa 1/2 | $100 → | Tiêu chí |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base_day | Scalp gốc (live) | 465 | 35% | +0.45 | 1.81 | +209.9 |  | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | gốc |
| mt_day | ONE-MT scalp: + hồi Fibo H1→M15 + lọc pivot PP | 445 | 35% | +0.49 | 1.87 | +219.2 | +9.3 | 26.7 | 4 | +0.45/+0.52 | $31,076 (đáy $36, DD 77%) | ĐẠT |
| mt_day_fib | ONE-MT scalp: + hồi Fibo H1→M15 (= t4_day_next) | 496 | 35% | +0.46 | 1.82 | +226.4 | +16.5 | 26.9 | 3 | +0.29/+0.58 | $48,790 (đáy $32, DD 77%) | ĐẠT |
| t0_day | T0 scalp (ghi môi trường + Q) | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t1_day | T1 day: rủi ro ×0,5 khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t1_day_block | T1 day: chặn lệnh chính khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t2_day_q1_all | T2 day: q1 mọi lúc | 416 | 37% | +0.50 | 1.90 | +208.0 | -1.9 | 21.1 | 4 | +0.47/+0.52 | $29,887 (đáy $37, DD 69%) | không |
| t2_day_q1_range | T2 day: q1 khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t2_day_q2_all | T2 day: q2 mọi lúc | 302 | 34% | +0.55 | 1.95 | +167.2 | -42.8 | 16.7 | 3 | +0.46/+0.63 | $14,407 (đáy $58, DD 58%) | không |
| t2_day_q2_range | T2 day: q2 khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t2_day_q3_all | T2 day: q3 mọi lúc | 400 | 36% | +0.45 | 1.80 | +181.5 | -28.5 | 18.2 | 4 | +0.47/+0.44 | $9,702 (đáy $37, DD 64%) | không |
| t2_day_q3_range | T2 day: q3 khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t2_day_q4_all | T2 day: q4 mọi lúc | 436 | 37% | +0.56 | 2.02 | +244.0 | +34.1 | 33.0 | 4 | +0.45/+0.63 | $83,561 (đáy $24, DD 82%) | không |
| t2_day_q4_range | T2 day: q4 khi đi ngang | 465 | 35% | +0.45 | 1.81 | +209.9 | +0.0 | 26.9 | 3 | +0.30/+0.56 | $28,509 (đáy $32, DD 77%) | không đổi |
| t3_day_box20 | T3 scalp + fade hộp 20 ngày ở H1, TP giữa | 572 | 36% | +0.37 | 1.67 | +212.0 | +2.1 | 22.8 | 4 | +0.30/+0.43 | $29,122 (đáy $41, DD 73%) | ĐẠT |
| t3_day_pdhl_far | T3 scalp + fade đỉnh/đáy ngày trước H1, TP biên | 953 | 34% | +0.20 | 1.33 | +200.5 | -9.4 | 33.9 | 4 | +0.13/+0.26 | $11,861 (đáy $24, DD 85%) | không |
| t3_day_pdhl_mid | T3 scalp + fade đỉnh/đáy ngày trước H1, TP giữa | 886 | 35% | +0.23 | 1.39 | +208.4 | -1.5 | 32.3 | 5 | +0.16/+0.29 | $19,690 (đáy $25, DD 82%) | không |
| t3_only_pdhl_any | T3 chỉ fade đỉnh/đáy ngày trước H1, MỌI môi trường | 1213 | 34% | -0.06 | 0.91 | -35.2 |  | 46.7 | 7 | -0.04/-0.08 | $10 (đáy $10, DD 94%) | không |
| t3_only_pdhl_mid | T3 chỉ fade đỉnh/đáy ngày trước H1, TP giữa | 421 | 35% | -0.01 | 0.99 | -1.5 |  | 12.8 | 7 | +0.01/-0.02 | $69 (đáy $54, DD 52%) | không |
| t4_day_impulse | T4 scalp + hồi Fibo H1→M15, SL gốc nhịp | 489 | 35% | +0.44 | 1.81 | +215.7 | +5.8 | 27.8 | 3 | +0.28/+0.55 | $35,609 (đáy $31, DD 78%) | ĐẠT |
| t4_day_next | T4 scalp + hồi Fibo H1→M15, SL Fibo kế tiếp | 496 | 35% | +0.46 | 1.82 | +226.4 | +16.5 | 26.9 | 3 | +0.29/+0.58 | $48,790 (đáy $32, DD 77%) | ĐẠT |
| t4_only_day | T4 chỉ hồi Fibo H1→M15 (không học) | 84 | 24% | +0.24 | 1.33 | +20.2 |  | 18.2 | 6 | +0.06/+0.41 | $119 (đáy $42, DD 63%) | ĐẠT |
| t5_day | T5 scalp: vào khi vượt đỉnh sau nhịp hồi | 395 | 37% | +0.42 | 1.79 | +165.3 | -44.6 | 29.6 | 5 | +0.36/+0.45 | $7,704 (đáy $32, DD 79%) | không |
| t6_day_filter | T6 scalp: lọc chiều Ichimoku H4 thay EMA | 378 | 35% | +0.21 | 1.36 | +79.5 | -130.5 | 36.0 | 6 | +0.22/+0.20 | $271 (đáy $26, DD 91%) | không |
| t8_day_cam | T8 scalp + Camarilla (phá H4/L4 + fade H3/L3) | 1304 | 33% | +0.12 | 1.19 | +212.6 | +2.7 | 75.7 | 5 | +0.02/+0.21 | $2,179 (đáy $2, DD 98%) | không |
| t8_day_cam_break | T8 scalp + Camarilla chỉ phá H4/L4 | 680 | 35% | +0.40 | 1.71 | +268.9 | +59.0 | 40.7 | 4 | +0.28/+0.49 | $44,223 (đáy $17, DD 89%) | không |
| t8_day_cam_fade | T8 scalp + Camarilla chỉ fade H3/L3 | 1090 | 32% | +0.09 | 1.14 | +154.5 | -55.4 | 63.0 | 5 | -0.03/+0.19 | $1,172 (đáy $4, DD 96%) | không |
| t8_day_harm | T8 scalp + Harmonic H1 | 737 | 28% | +0.22 | 1.33 | +185.5 | -24.4 | 40.7 | 3 | +0.10/+0.32 | $6,163 (đáy $16, DD 89%) | không |
| t8_day_pivot | T8 scalp: chỉ BUY trên PP / SELL dưới PP | 435 | 35% | +0.48 | 1.85 | +210.6 | +0.7 | 24.8 | 3 | +0.45/+0.51 | $22,509 (đáy $36, DD 74%) | ĐẠT |
| t8_day_volexit | T8 scalp: thoát khi biến động lắng | 538 | 41% | +0.34 | 1.70 | +181.4 | -28.5 | 19.6 | 3 | +0.23/+0.45 | $19,290 (đáy $39, DD 64%) | không |
| t8_only_cam | T8 chỉ Camarilla H1 (không học) | 1050 | 33% | -0.03 | 0.95 | +24.7 |  | 48.3 | 5 | -0.02/-0.04 | $24 (đáy $6, DD 96%) | không |
| t8_only_cam_break | T8 chỉ Camarilla phá H4/L4 H1 (qua lọc bot, không học) | 429 | 36% | +0.20 | 1.36 | +84.2 |  | 43.6 | 1 | +0.30/+0.09 | $665 (đáy $90, DD 89%) | ĐẠT |
| t8_only_harm_h1 | T8 chỉ Harmonic H1 (thuận EMA, không học) | 395 | 17% | -0.10 | 0.87 | -20.7 |  | 29.7 | 7 | -0.13/-0.08 | $21 (đáy $18, DD 85%) | không |

## Phụ lục B — 2025-01-01 → 2026-11-27 (vốn $100 mới)

Cũng có trên giao diện: mỗi cấu hình là một lần backtest tên "AT · …" (chọn ở ô nguồn dữ liệu hoặc bảng "Các lần backtest"), kèm chart từng lệnh. Bỏ các cấu hình trùng hệt bot gốc (T0, T1/T2 "khi đi ngang" của scalp, fade thuận EMA TP giữa, Fibo swing mọi môi trường) và `t4_day_next` (= `mt_day_fib`). Cột "Tiêu chí" ở bảng này chỉ để tham khảo: tiêu chí định trước áp cho giai đoạn 10 năm (2 năm gần đây không có năm lỗ nào để so).

#### one_swing_wave_tp

| Thí nghiệm | Mô tả | Lệnh | WR | E (R) | PF | Tổng R | Δ gốc | DD R | Năm lỗ | E nửa 1/2 | $100 → | Tiêu chí |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base_swing | Swing gốc (live) | 182 | 46% | +1.22 | 3.56 | +222.4 |  | 10.1 | 0 | +1.32/+1.02 | $280,190 (đáy $134, DD 71%) | gốc |
| mt_swing_ichi_d1 | ONE-MT swing: + Ichimoku D1 (nhóm riêng) | 186 | 46% | +1.22 | 3.59 | +226.3 | +3.9 | 10.3 | 0 | +1.32/+1.00 | $283,416 (đáy $134, DD 72%) | ĐẠT |
| mt_swing_ichi_h4 | ONE-MT swing: + Ichimoku H4 (nhóm riêng) | 217 | 46% | +1.15 | 3.51 | +250.6 | +28.2 | 10.5 | 0 | +1.30/+0.90 | $512,320 (đáy $108, DD 73%) | ĐẠT |
| t1_swing | T1 swing: rủi ro ×0,5 khi đi ngang | 182 | 46% | +1.22 | 3.56 | +202.6 | -19.8 | 8.0 | 0 | +1.32/+1.02 | $280,076 (đáy $134, DD 57%) | không |
| t1_swing_block | T1 swing: chặn lệnh chính khi đi ngang | 150 | 49% | +1.25 | 3.80 | +187.1 | -35.3 | 11.3 | 0 | +1.06/+1.65 | $229,663 (đáy $134, DD 53%) | không |
| t2_swing_q1_all | T2 swing: q1 mọi lúc | 151 | 46% | +1.09 | 3.22 | +164.5 | -57.9 | 9.6 | 0 | +1.20/+0.87 | $110,980 (đáy $120, DD 57%) | không |
| t2_swing_q1_range | T2 swing: q1 khi đi ngang | 173 | 45% | +1.21 | 3.46 | +209.6 | -12.8 | 8.8 | 0 | +1.28/+1.06 | $203,951 (đáy $120, DD 66%) | không |
| t2_swing_q2_all | T2 swing: q2 mọi lúc | 146 | 44% | +1.00 | 3.00 | +146.2 | -76.3 | 6.9 | 0 | +1.10/+0.80 | $57,519 (đáy $120, DD 56%) | không |
| t2_swing_q2_range | T2 swing: q2 khi đi ngang | 174 | 47% | +1.05 | 3.21 | +182.7 | -39.8 | 7.9 | 0 | +1.07/+1.02 | $206,429 (đáy $120, DD 60%) | không |
| t2_swing_q3_all | T2 swing: q3 mọi lúc | 165 | 48% | +1.19 | 3.56 | +196.4 | -26.1 | 8.3 | 0 | +1.36/+0.83 | $181,062 (đáy $134, DD 63%) | không |
| t2_swing_q3_range | T2 swing: q3 khi đi ngang | 172 | 45% | +1.22 | 3.46 | +209.2 | -13.2 | 8.3 | 0 | +1.34/+0.97 | $202,350 (đáy $134, DD 63%) | không |
| t2_swing_q4_all | T2 swing: q4 mọi lúc | 183 | 46% | +1.17 | 3.46 | +214.3 | -8.1 | 10.2 | 0 | +1.19/+1.13 | $229,859 (đáy $120, DD 71%) | không |
| t2_swing_q4_range | T2 swing: q4 khi đi ngang | 179 | 45% | +1.19 | 3.46 | +213.7 | -8.7 | 10.2 | 0 | +1.26/+1.05 | $231,983 (đáy $134, DD 71%) | không |
| t3_only_far | T3 chỉ fade D1/H4, TP biên (đi ngang) | 11 | 45% | +0.74 | 2.34 | +4.0 |  | 1.5 | 0 | +0.66/+0.87 | $137 (đáy $86, DD 14%) | không |
| t3_only_mid | T3 chỉ fade D1/H4, TP giữa (đi ngang) | 10 | 40% | +0.92 | 2.53 | +4.6 |  | 1.5 | 0 | +0.76/+1.30 | $146 (đáy $86, DD 14%) | không |
| t3_only_mid_any | T3 chỉ fade D1/H4, TP giữa, MỌI môi trường | 42 | 38% | +0.16 | 1.29 | +3.4 |  | 4.3 | 0 | +0.03/+0.34 | $121 (đáy $84, DD 35%) | ĐẠT |
| t3_swing_far | T3 swing + fade D1/H4, TP biên đối diện | 193 | 46% | +1.19 | 3.49 | +226.5 | +4.0 | 8.0 | 0 | +1.28/+1.01 | $367,375 (đáy $95, DD 62%) | ĐẠT |
| t3_swing_far_with | T3 swing + fade D1/H4 thuận EMA, TP biên | 182 | 46% | +1.22 | 3.56 | +222.4 | +0.0 | 10.1 | 0 | +1.32/+1.02 | $280,190 (đáy $134, DD 71%) | không đổi |
| t3_swing_mid | T3 swing + fade D1/H4, TP giữa hộp | 192 | 45% | +1.21 | 3.50 | +227.0 | +4.6 | 8.0 | 0 | +1.29/+1.03 | $376,206 (đáy $95, DD 60%) | ĐẠT |
| t4_only_swing | T4 chỉ hồi Fibo H4→H1 (không học) | 7 | 29% | +1.99 | 4.13 | +13.9 |  | 4.5 | 0 | +0.61/+3.02 | $213 (đáy $87, DD 37%) | không |
| t4_swing_div | T4 swing + hồi Fibo, xác nhận phân kỳ ẩn | 179 | 46% | +1.35 | 3.88 | +241.7 | +19.3 | 10.1 | 0 | +1.32/+1.42 | $349,753 (đáy $134, DD 71%) | ĐẠT |
| t4_swing_impulse | T4 swing + hồi Fibo H4→H1, SL gốc nhịp | 183 | 45% | +1.21 | 3.56 | +222.2 | -0.2 | 10.1 | 0 | +1.32/+0.99 | $278,278 (đáy $134, DD 71%) | không |
| t4_swing_next | T4 swing + hồi Fibo H4→H1, SL Fibo kế tiếp | 182 | 46% | +1.22 | 3.56 | +222.4 | +0.0 | 10.1 | 0 | +1.32/+1.02 | $280,190 (đáy $134, DD 71%) | không đổi |
| t5_swing | T5 swing: vào khi vượt đỉnh sau nhịp hồi | 156 | 48% | +1.02 | 3.52 | +159.6 | -62.8 | 5.3 | 0 | +1.15/+0.79 | $128,760 (đáy $120, DD 46%) | không |
| t6_ichi_d1 | T6 Ichimoku D1 đứng riêng (thoát khi cắt ngược) | 4 | 50% | +0.98 | 8.14 | +3.9 |  | 0.5 | 0 | +1.30/+0.65 | $139 (đáy $121, DD 5%) | không |
| t6_ichi_d1_trail | T6 Ichimoku D1 + gồng đỉnh/đáy | 5 | 20% | +0.00 | 1.03 | +0.0 |  | 0.8 | 1 | +0.10/-0.14 | $101 (đáy $101, DD 6%) | không |
| t6_ichi_h4 | T6 Ichimoku H4 đứng riêng (thoát khi cắt ngược) | 39 | 49% | +0.77 | 3.11 | +29.9 |  | 5.1 | 0 | +0.98/+0.58 | $944 (đáy $108, DD 42%) | ĐẠT |
| t6_ichi_h4_trail | T6 Ichimoku H4 + gồng đỉnh/đáy | 39 | 51% | +0.78 | 3.72 | +30.3 |  | 4.4 | 0 | +0.95/+0.63 | $1,090 (đáy $104, DD 37%) | ĐẠT |
| t6_swing_filter | T6 swing: lọc chiều Ichimoku H4 thay EMA | 105 | 41% | +0.92 | 2.70 | +96.1 | -126.3 | 12.4 | 0 | +1.27/+0.44 | $9,637 (đáy $90, DD 51%) | không |
| t7_swing_half | T7 swing + đảo chiều SL giữa mô hình, TP chiều cao | 182 | 47% | +1.14 | 3.45 | +208.0 | -14.4 | 9.1 | 0 | +1.22/+0.98 | $199,038 (đáy $117, DD 68%) | không |
| t8_only_harm_h4 | T8 chỉ Harmonic H4 (thuận EMA, không học) | 12 | 17% | +0.05 | 1.06 | +0.3 |  | 3.4 | 1 | -0.29/+0.40 | $95 (đáy $70, DD 30%) | không |
| t8_only_harm_x | T8 chỉ Harmonic XABCD H4+H1 (không ABCD, không học) | 18 | 28% | +0.50 | 1.69 | +4.5 |  | 4.0 | 0 | -0.35/+2.21 | $136 (đáy $71, DD 34%) | không |
| t8_swing_harm | T8 swing + Harmonic H4 | 194 | 44% | +1.15 | 3.30 | +222.7 | +0.3 | 11.1 | 0 | +1.24/+0.96 | $247,728 (đáy $134, DD 74%) | ĐẠT |
| t8_swing_pivot | T8 swing: chỉ BUY trên PP / SELL dưới PP | 180 | 47% | +1.24 | 3.65 | +222.8 | +0.4 | 10.1 | 0 | +1.38/+0.95 | $306,165 (đáy $120, DD 71%) | ĐẠT |
| t8_swing_volexit | T8 swing: thoát khi biến động lắng | 222 | 48% | +0.62 | 2.40 | +137.4 | -85.0 | 12.0 | 0 | +0.68/+0.51 | $53,980 (đáy $134, DD 74%) | không |

#### one_day

| Thí nghiệm | Mô tả | Lệnh | WR | E (R) | PF | Tổng R | Δ gốc | DD R | Năm lỗ | E nửa 1/2 | $100 → | Tiêu chí |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base_day | Scalp gốc (live) | 170 | 46% | +0.68 | 2.48 | +114.8 |  | 12.5 | 0 | +0.61/+0.78 | $5,997 (đáy $99, DD 48%) | gốc |
| mt_day | ONE-MT scalp: + hồi Fibo H1→M15 + lọc pivot PP | 162 | 45% | +0.69 | 2.48 | +112.5 | -2.4 | 10.1 | 0 | +0.58/+0.85 | $5,835 (đáy $113, DD 40%) | không |
| mt_day_fib | ONE-MT scalp: + hồi Fibo H1→M15 (= t4_day_next) | 177 | 46% | +0.73 | 2.57 | +128.4 | +13.6 | 12.5 | 0 | +0.63/+0.90 | $10,165 (đáy $99, DD 48%) | ĐẠT |
| t2_day_q1_all | T2 day: q1 mọi lúc | 147 | 45% | +0.57 | 2.17 | +84.0 | -30.9 | 8.7 | 0 | +0.68/+0.45 | $2,291 (đáy $95, DD 36%) | không |
| t2_day_q2_all | T2 day: q2 mọi lúc | 93 | 41% | +0.60 | 2.13 | +55.9 | -59.0 | 7.5 | 0 | +0.78/+0.39 | $810 (đáy $106, DD 33%) | không |
| t2_day_q3_all | T2 day: q3 mọi lúc | 146 | 44% | +0.49 | 1.99 | +71.0 | -43.8 | 11.4 | 0 | +0.59/+0.34 | $1,299 (đáy $108, DD 44%) | không |
| t2_day_q4_all | T2 day: q4 mọi lúc | 168 | 47% | +0.71 | 2.58 | +119.2 | +4.4 | 13.3 | 0 | +0.69/+0.75 | $7,707 (đáy $99, DD 50%) | ĐẠT |
| t3_day_box20 | T3 scalp + fade hộp 20 ngày ở H1, TP giữa | 186 | 45% | +0.59 | 2.25 | +112.6 | -2.3 | 13.0 | 0 | +0.55/+0.67 | $5,307 (đáy $90, DD 49%) | không |
| t3_day_pdhl_far | T3 scalp + fade đỉnh/đáy ngày trước H1, TP biên | 253 | 42% | +0.44 | 1.84 | +112.6 | -2.2 | 13.4 | 0 | +0.42/+0.47 | $5,047 (đáy $87, DD 50%) | không |
| t3_day_pdhl_mid | T3 scalp + fade đỉnh/đáy ngày trước H1, TP giữa | 242 | 44% | +0.51 | 2.03 | +119.5 | +4.7 | 13.4 | 0 | +0.50/+0.54 | $7,248 (đáy $95, DD 50%) | ĐẠT |
| t3_only_pdhl_any | T3 chỉ fade đỉnh/đáy ngày trước H1, MỌI môi trường | 219 | 35% | -0.05 | 0.91 | -6.0 |  | 14.4 | 1 | +0.02/-0.14 | $66 (đáy $65, DD 54%) | không |
| t3_only_pdhl_mid | T3 chỉ fade đỉnh/đáy ngày trước H1, TP giữa | 72 | 40% | +0.13 | 1.22 | +4.7 |  | 5.5 | 1 | +0.23/-0.04 | $119 (đáy $94, DD 24%) | không |
| t4_day_impulse | T4 scalp + hồi Fibo H1→M15, SL gốc nhịp | 174 | 47% | +0.69 | 2.53 | +119.6 | +4.8 | 12.5 | 0 | +0.63/+0.78 | $7,481 (đáy $99, DD 48%) | ĐẠT |
| t4_only_day | T4 chỉ hồi Fibo H1→M15 (không học) | 9 | 44% | +1.51 | 3.80 | +13.6 |  | 2.9 | 0 | +0.60/+2.66 | $169 (đáy $87, DD 13%) | không |
| t5_day | T5 scalp: vào khi vượt đỉnh sau nhịp hồi | 147 | 48% | +0.54 | 2.32 | +79.3 | -35.5 | 9.0 | 0 | +0.54/+0.54 | $1,852 (đáy $94, DD 40%) | không |
| t6_day_filter | T6 scalp: lọc chiều Ichimoku H4 thay EMA | 121 | 45% | +0.50 | 2.04 | +60.6 | -54.2 | 10.9 | 0 | +0.46/+0.57 | $799 (đáy $87, DD 44%) | không |
| t8_day_cam | T8 scalp + Camarilla (phá H4/L4 + fade H3/L3) | 310 | 40% | +0.45 | 1.87 | +146.2 | +31.3 | 13.1 | 0 | +0.39/+0.56 | $10,269 (đáy $79, DD 51%) | ĐẠT |
| t8_day_cam_break | T8 scalp + Camarilla chỉ phá H4/L4 | 217 | 44% | +0.70 | 2.52 | +151.3 | +36.5 | 13.9 | 0 | +0.66/+0.76 | $13,974 (đáy $94, DD 53%) | không |
| t8_day_cam_fade | T8 scalp + Camarilla chỉ fade H3/L3 | 263 | 41% | +0.40 | 1.74 | +109.7 | -5.2 | 11.7 | 0 | +0.32/+0.53 | $4,365 (đáy $83, DD 46%) | không |
| t8_day_harm | T8 scalp + Harmonic H1 | 221 | 39% | +0.48 | 1.88 | +109.9 | -4.9 | 11.5 | 0 | +0.49/+0.45 | $4,546 (đáy $99, DD 45%) | không |
| t8_day_pivot | T8 scalp: chỉ BUY trên PP / SELL dưới PP | 158 | 45% | +0.66 | 2.40 | +103.8 | -11.1 | 10.1 | 0 | +0.59/+0.75 | $4,180 (đáy $113, DD 40%) | không |
| t8_day_volexit | T8 scalp: thoát khi biến động lắng | 180 | 52% | +0.47 | 2.15 | +84.1 | -30.8 | 12.3 | 0 | +0.52/+0.37 | $2,444 (đáy $99, DD 47%) | không |
| t8_only_cam | T8 chỉ Camarilla H1 (không học) | 178 | 35% | +0.19 | 1.33 | +39.8 |  | 9.2 | 0 | +0.11/+0.31 | $357 (đáy $68, DD 37%) | ĐẠT |
| t8_only_cam_break | T8 chỉ Camarilla phá H4/L4 H1 (qua lọc bot, không học) | 85 | 38% | +0.53 | 2.07 | +45.0 |  | 9.1 | 0 | +0.57/+0.49 | $485 (đáy $89, DD 37%) | ĐẠT |
| t8_only_harm_h1 | T8 chỉ Harmonic H1 (thuận EMA, không học) | 73 | 19% | -0.01 | 0.99 | -0.3 |  | 8.9 | 1 | -0.03/+0.01 | $92 (đáy $75, DD 36%) | không |
