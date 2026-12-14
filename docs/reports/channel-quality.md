# Kênh giá của lớp vẽ có giữ giá không (2026-12-14)

Người dùng: kênh H1 trên chart nhiễu, giá xuyên qua lại; "giữ giá trong vùng, có phản ứng tốt thì mới là một kênh giá
thỏa mãn". Đo bằng `research/channel_quality.py` (tiêu chí định trước trong docstring), dữ liệu XAUUSD: M15 từ 2020,
H1/H4 toàn bộ cache.

- Kênh: đúng cách lớp vẽ dựng (mẫu hình hai cạnh của bot swing + `web.bot_overlays.channels.patterns`, có lọc điểm neo),
  nhân quả, mỗi kênh tính một lần từ lúc hợp lệ.
- Gọn = râu xuyên cạnh ≤ 0,3 ATR từ điểm đầu kênh; phản ứng tốt = mọi swing chạm cạnh trước đó bật ≥ 1 ATR trong 20 nến;
  thỏa mãn = cả hai.
- Lần tới cạnh sau khi phát hiện (≤ 30 nến, tới khi kênh bị phá): GIỮ = bật ≥ 1 ATR trong 20 nến trước khi đóng cửa vượt
  cạnh ≥ 0,2 ATR. Đối chứng: cùng kênh dời ±2 ATR.
- Đạt: ≥ 100 lần, cận dưới Wilson 95 % > đối chứng, và GIỮ > đối chứng ở cả hai nửa.

| Khung | Nhóm | Kênh | Lần tới cạnh | GIỮ | Cận dưới 95 % | Đối chứng | Nửa 1: GIỮ / đối chứng | Nửa 2: GIỮ / đối chứng | Đạt |
|---|---|---|---|---|---|---|---|---|---|
| H4 | all | 1292 | 2934 | 47.5 % | 45.7 % | 50.5 % | 48.1 % / 52.1 % | 46.8 % / 49.0 % | không |
| H4 | clean | 495 | 1172 | 46.2 % | 43.3 % | 51.3 % | 47.3 % / 52.1 % | 45.0 % / 50.6 % | không |
| H4 | reacted | 1222 | 2755 | 46.8 % | 45.0 % | 50.6 % | 47.7 % / 51.9 % | 45.8 % / 49.5 % | không |
| H4 | satisfied | 475 | 1122 | 45.6 % | 42.7 % | 51.7 % | 46.9 % / 52.5 % | 44.3 % / 51.1 % | không |
| H1 | all | 4280 | 10360 | 49.2 % | 48.2 % | 50.4 % | 49.0 % / 51.1 % | 49.3 % / 49.9 % | không |
| H1 | clean | 1857 | 4621 | 49.4 % | 48.0 % | 50.0 % | 48.3 % / 50.9 % | 50.4 % / 49.1 % | không |
| H1 | reacted | 4039 | 9844 | 49.1 % | 48.1 % | 50.5 % | 49.1 % / 51.4 % | 49.2 % / 49.8 % | không |
| H1 | satisfied | 1764 | 4419 | 49.5 % | 48.0 % | 49.9 % | 48.6 % / 50.6 % | 50.3 % / 49.2 % | không |
| M15 | all | 8801 | 20961 | 48.4 % | 47.8 % | 49.2 % | 48.0 % / 48.9 % | 48.8 % / 49.4 % | không |
| M15 | clean | 3709 | 9024 | 47.0 % | 46.0 % | 49.2 % | 47.1 % / 48.7 % | 47.0 % / 49.7 % | không |
| M15 | reacted | 8270 | 19887 | 48.6 % | 47.9 % | 49.5 % | 48.2 % / 49.5 % | 49.0 % / 49.6 % | không |
| M15 | satisfied | 3498 | 8596 | 47.3 % | 46.3 % | 49.6 % | 47.3 % / 49.3 % | 47.3 % / 49.9 % | không |

**Kết luận:** không khung / nhóm nào đạt — cạnh kênh giữ giá ngang hoặc kém đường ngẫu nhiên cùng dốc (47–50 % so với
49–52 %), kể cả kênh gọn + phản ứng tốt. Theo quy tắc định trước: tắt vẽ kênh trên chart (`channels.timeframes: []`).
"Phản ứng tốt" gần như kênh nào cũng có (94–95 %) vì kênh vốn được dựng từ các đỉnh/đáy đã bật.
Bot swing vẫn vào lệnh phá kênh H2/H4 (channel_break) — đó là lệnh phá, không dựa vào cạnh giữ giá; không đổi.
