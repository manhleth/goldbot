# Backtest cách đánh hợp lưu (C0–C2), vốn $100

Chạy 2026-12-10 theo kế hoạch định trước ở `docs/knowledge/confluence.md` mục 3. **Không đổi bot live.**

## 1. Cách chạy

- Như bộ Active Trading: `cache/XAUUSD_M15_long.csv`, **2016-01-01 → 2026-11-27**, hai nửa tách 2021-06-15; thêm
  **2025-01-01 → 2026-11-27** (vốn $100 mới). Tài khoản cent, **$100**, rủi ro % lãi kép như bot live (swing 10 %, scalp 5 %),
  spread + trượt giá theo config, học kinh nghiệm, gồng `hold_tf`.
- Swing = `one_swing_wave_tp` **đúng bản live (đã có Ichimoku H4)** → gốc swing là +429,9R (khác +373,4R trong báo cáo
  Active Trading, lúc đó chưa có Ichimoku). Scalp = `one_day`.
- Code: `playbook/confluence.py` (mặc định tắt), cấu hình `research/experiments.py` (c0_…, c1_…, c2_…), kết quả
  `run/conf/results.json`. Lệnh:
  `python research/at_backtest.py --only c0_swing,c2_swing --out run/conf/results.json`,
  bảng: `python research/at_report.py --dir run/conf [--conf c0_swing,c0_day]`.
- "Tổng R" = R × hệ số rủi ro của lệnh. Tiêu chí như kế hoạch: thành phần riêng ≥ 30 lệnh, E > 0 cả hai nửa, PF ≥ 1,2;
  gộp: tổng R ≥ gốc và DD R ≤ 1,1 × gốc, hoặc ít năm lỗ hơn mà tổng R giảm ≤ 10 %. Phải đạt cả hai mới nhận.

## 2. Kết quả 10 năm

| Thí nghiệm | Lệnh | E (R) | Tổng R (Δ gốc) | DD R | Năm lỗ | E nửa 1/2 | $100 → (đáy, DD) | Tiêu chí |
|---|---|---|---|---|---|---|---|---|
| **Swing gốc (live)** | 766 | +0,56 | +429,9 | 30,1 | 2 | +0,35/+0,71 | $227.874 ($2, 99 %) | gốc |
| C1a bật trendline cần ≥ 1 loại mức trùng | 776 | +0,53 | +413,5 (−16,3) | 31,2 | 3 | +0,36/+0,66 | $119.118 | không |
| C1b phá mẫu hình: cạnh trùng ≥ 1 loại mức | 718 | +0,51 | +364,4 (−65,5) | 23,5 | 2 | +0,31/+0,65 | $144.017 | không |
| C1c chỉ vào khi D1/H4/H1 đồng thuận | 581 | +0,52 | +301,2 (−128,7) | 43,3 | 4 | +0,35/+0,69 | $1.466 | không |
| C1c không đồng thuận → rủi ro ×0,5 | 766 | +0,56 | +413,7 (−16,2) | 32,5 | 2 | +0,35/+0,71 | $350.384 ($4) | không |
| C2 chạy riêng, ≥ 3 loại (H4→H1) | 105 | +0,59 | +62,3 | 17,0 | 4 | **−0,01**/+1,12 | $352 ($18, 83 %) | không |
| C2 chạy riêng, ≥ 2 loại | 294 | +0,47 | +137,5 | 40,2 | 5 | −0,25/+1,01 | $81 ($1) | không |
| C2 gộp vào swing | 795 | +0,60 | **+480,0 (+50,2)** | 27,2 | 2 | +0,35/+0,77 | $325.465 ($4, 99 %) | gộp đạt, riêng không |
| **Scalp gốc (live)** | 465 | +0,45 | +209,9 | 26,9 | 3 | +0,30/+0,56 | $28.509 ($32, 77 %) | gốc |
| C1a | 413 | +0,40 | +164,9 (−45,1) | 22,3 | 2 | +0,25/+0,50 | $8.533 | không |
| C1b | 387 | +0,37 | +143,7 (−66,2) | 18,1 | 3 | +0,34/+0,40 | $3.737 | không |
| C1c chặn | 332 | +0,55 | +181,4 (−28,5) | 21,1 | 5 | +0,47/+0,59 | $12.983 | không |
| C1c rủi ro ×0,5 | 465 | +0,45 | +200,0 (−9,9) | **21,7** | 3 | +0,30/+0,56 | $31.370 ($40, 69 %) | không (sát) |
| C2 chạy riêng, ≥ 3 loại (H1→M15) | 231 | +0,10 | +23,2 | 44,2 | 7 | −0,03/+0,22 | $54 | không |
| C2 chạy riêng, ≥ 2 loại | 492 | −0,01 | −5,9 | 100,8 | 5 | −0,11/+0,28 | $1 | không |
| C2 gộp vào scalp | 559 | +0,39 | +215,5 (+5,6) | 33,5 | 4 | +0,22/+0,52 | $14.268 | không |

**Từ 2025-01-01 ($100 mới):** swing gốc +250,6R, $100 → $512.320 (đáy $108, DD 73 %); C2 gộp +291,9R, $913.154 (đáy $108,
DD 61 %); C1c rủi ro swing +230,3R. Scalp gốc +114,8R, $5.997; C1c rủi ro +110,1R, $5.187 (DD 43 % so với 48 %);
C2 gộp +109,1R, $3.347.

R từng năm (theo rủi ro tiền):

| Năm | Swing gốc | + C2 | C2 riêng | Scalp gốc | C1c rủi ro | + C2 |
|---|---|---|---|---|---|---|
| 2016 | +3,9 | +3,9 | −3,3 | +2,1 | +2,9 | +1,7 |
| 2017 | −5,6 | −5,6 | +4,7 | −8,6 | −8,7 | −10,3 |
| 2018 | +16,1 | +16,1 | +0,9 | −9,6 | −7,6 | −3,7 |
| 2019 | +43,4 | +43,4 | −7,4 | +4,6 | +5,8 | −2,6 |
| 2020 | +47,7 | +50,3 | +7,4 | +54,3 | +49,5 | +52,6 |
| 2021 | −3,9 | −6,7 | −2,8 | +12,2 | +13,1 | +11,0 |
| 2022 | +0,5 | +3,5 | +0,8 | −1,2 | +0,2 | −1,2 |
| 2023 | +2,2 | +13,0 | +5,7 | +0,4 | −2,2 | +0,4 |
| 2024 | +75,0 | +70,3 | −5,3 | +40,8 | +36,9 | +58,5 |
| 2025 | +178,5 | +215,3 | +56,0 | +68,4 | +69,6 | +61,1 |
| 2026 | +72,1 | +76,6 | +5,7 | +46,4 | +40,5 | +48,0 |

## 3. Đo C0 — hợp lưu có làm lệnh của bot tốt hơn không? (E R/lệnh, số lệnh)

| Điều kiện | Swing: phá mẫu hình | Swing: bật trendline | Scalp: phá mẫu hình | Scalp: bật trendline |
|---|---|---|---|---|
| 0 loại mức trùng | +0,68 (121) | +0,37 (45) | **+0,43 (137)** | +0,57 (48) |
| 1 loại | +0,97 (102) | **+1,15 (73)** | +0,17 (109) | +0,60 (73) |
| 2 loại | **+1,39 (43)** | −0,46 (43) | +0,05 (36) | **+1,66 (31)** |
| 3+ loại | +0,92 (22) | −0,34 (11) | −0,14 (12) | +0,52 (19) |
| D1/H4/H1 đồng thuận | **+1,21 (183)** | **+0,65 (129)** | **+0,36 (207)** | **+1,09 (105)** |
| không đồng thuận | +0,37 (105) | −0,15 (43) | +0,02 (87) | +0,27 (66) |

- **Số loại mức trùng không cho quan hệ "càng nhiều càng tốt"**: mỗi nhóm một kiểu, đảo chiều giữa hai bot (bật trendline
  swing 2+ loại lỗ, scalp 2 loại tốt nhất; phá mẫu hình scalp càng nhiều càng kém). Từng loại mức (vùng S/R, Fibo, EMA,
  số tròn, FVG) cũng không nhất quán giữa các nhóm và giữa hai nửa giai đoạn → không có quy tắc hợp lưu giá nào đáng dùng.
- **Đồng thuận khung (K23) là điều kiện duy nhất tốt hơn ở cả 4 nhóm** và cả hai nửa. Nhưng lệnh không đồng thuận của
  phá mẫu hình vẫn có E dương → chặn thì mất lãi (C1c chặn: swing −128,7R); giảm rủi ro ×0,5 chỉ đổi được DD (scalp DD −19 %,
  tổng R −4,7 %, không bớt năm lỗ) → không qua tiêu chí.

## 4. Kết luận

1. **Không thành phần hợp lưu nào đạt tiêu chí định trước.** Bot live giữ nguyên.
2. Lọc lệnh theo hợp lưu (C1a, C1b) làm cả hai bot kém đi 16–66R: như T1/T2 trước đây, lệnh bị loại vẫn có E dương.
3. "Vùng hợp lưu ≥ 3 loại" (Trade Lab) chạy riêng: swing E +0,59 nhưng nửa đầu −0,01 và 56/62R nằm ở năm 2025; scalp
   M15 gần hòa vốn. Hạ xuống ≥ 2 loại kém hẳn ($100 → $81 / $1) — ít nhất ngưỡng 3 loại của Trade Lab đúng hướng.
4. Ứng viên gần nhất: **C2 gộp vào bot swing** (+50,2R, DD 27,2R < gốc, $100 → $325.465 so với $227.874; từ 2025 +41,3R).
   Không nhận vì thành phần riêng không đạt (lãi dồn vào một năm xu hướng mạnh). Muốn dùng phải forward test hoặc chờ thêm dữ
   liệu ngoài 2025, không chỉnh tham số theo bảng này.
5. Quan sát thêm (không hành động, sẽ là dò tham số): trong lệnh C2, các mức "cổ điển" vùng S/R và Fibo cho E ≈ 0; có EMA50
   hoặc FVG trong cụm thì E cao hơn.
