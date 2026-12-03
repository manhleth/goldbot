# Lý thuyết Dow, trendline chuẩn, sóng Elliott → quy tắc cho bot (2026-12-01)

Nguồn: lý thuyết kinh điển (Dow theo Hamilton/Rhea; trendline theo Edwards & Magee và J. Murphy, *Technical Analysis of
the Financial Markets*; Elliott theo Frost & Prechter, *Elliott Wave Principle*), cộng số liệu backtest Elliott của Trade Lab
(docs/knowledge/tradecoinunderground.md mục 10). Diễn giải lại thành quy tắc định lượng; mọi quy tắc phải backtest lại.

## 1. Lý thuyết Dow

| Nguyên lý | Quy tắc định lượng | Trong bot | Trạng thái |
|---|---|---|---|
| Xu hướng tăng = đỉnh sau cao hơn, đáy sau cao hơn (HH + HL); giảm = LH + LL | Swing fractal N nến; xu hướng theo chuỗi đỉnh/đáy đã xác nhận | `playbook/trend_structure.py` (BOS/CHoCH) | Đã thử thay EMA50/200 H4: **kém hơn EMA** ở mọi cấu hình (CHANGELOG) |
| Ba cấp xu hướng: chính (tháng–năm), phụ (tuần), nhỏ (ngày) | Chính = D1, phụ = H4, nhỏ = H1 | Lọc EMA H4 + vĩ mô W1/D1 (`macro`) | Lọc thêm cấu trúc D1 (cộng thêm, không thay EMA) **chưa thử** |
| Xu hướng còn hiệu lực tới khi có tín hiệu đảo chiều rõ ràng | Tăng chỉ kết thúc khi đã có LH **và** thủng HL gần nhất | CHoCH trong trend_structure | Như trên |
| Hai chỉ số phải xác nhận nhau | Với vàng: có thể dùng DXY / bạc — bot chưa có dữ liệu | — | Chưa làm (cần nguồn dữ liệu) |
| Khối lượng xác nhận xu hướng | tick volume nến phá ≥ k × trung bình | `retest.volume_mult` | Đã thử trong retest: không cải thiện |

## 2. Trendline chuẩn

| Nguyên tắc | Quy tắc định lượng | Trong bot | Trạng thái |
|---|---|---|---|
| Cần 2 điểm để vẽ, điểm chạm thứ 3 xác nhận đường | `min_touches` / `neck_touches` | Mẫu hình 2 cạnh: ≥ 2 chạm/cạnh; neckline, `tl_bounce`: ≥ 3 | ≥ 3 cho mẫu hình 2 cạnh: **kém hơn** (swing +212R so với +308R) |
| Đường càng dài, càng nhiều chạm thì càng có ý nghĩa | độ dài ≥ N nến; chọn cạnh nhiều chạm nhất | `min_bars` 12; `edge_pick` | Chỉ cạnh nhiều chạm (swing): +237R, DD 14,7R so với +308R, DD 23R — tỉ lệ lãi/DD tốt hơn |
| Đường quá dốc dễ gãy, đường ~45° bền nhất | \|độ dốc\| ≤ k × ATR mỗi nến | — | **Chưa thử** → `max_slope_atr` |
| Râu xuyên nhẹ không làm hỏng đường; nếu nhiều râu xuyên thì vẽ lại theo thân | dung sai theo ATR; chỉ đóng cửa mới phá | `zone_atr`, `pierce_atr` | Giảm `pierce_atr` (ít râu hơn): kém hơn |
| Phá thật: đóng cửa vượt rõ (lọc %), hoặc 2 nến đóng cửa liên tiếp ngoài đường, hoặc giữ ≥ 2 phiên | `break_atr`; xác nhận bằng nến đóng cửa thứ 2 | `break_atr` 0,2 | `break_atr` 0,5: kém hơn. **2 nến đóng cửa: chưa thử** → `confirm_closes: 2` |
| Đường bị phá đổi vai (hỗ trợ ↔ kháng cự) → vào khi retest | chờ giá chạm lại đường trong N nến | `playbook/retest.py`, `tl_scales` retest | Đã thử: không cải thiện / DD cao hơn |
| Fan lines: đường thứ 3 bị phá = đảo chiều | — | — | Chưa làm (ít căn cứ định lượng) |

## 3. Sóng Elliott

- **3 quy tắc cứng** (định lượng được): sóng 2 không hồi quá điểm đầu sóng 1; sóng 3 không phải sóng ngắn nhất trong 1-3-5;
  sóng 4 không chồng lên vùng giá sóng 1. Các hướng dẫn khác (luân phiên, tỉ lệ Fibonacci, kênh sóng) chỉ là xu hướng thường gặp.
- **Vấn đề:** cùng một chart có nhiều cách đếm hợp lệ, cách đếm đổi khi có thêm nến → rất khó viết thành quy tắc vào lệnh
  không nhìn trước. CLAUDE.md mục 4.9: **không đưa Elliott vào logic vào lệnh**.
- **Số liệu Trade Lab trên XAUUSD 2018–2026** (đếm sóng tự động bằng pivot 5/5, M15): sóng 1–2 −504R (2.513 lệnh),
  sóng 1–2 rồi phá đỉnh sóng 1 −164 đến −218R (1.546 lệnh), ABC −186 đến −251R (1.478 lệnh). Mọi biến thể đều lỗ 7–8/8 năm.
- Phần gần nhất có lợi thế đã nằm trong bot: vào theo cú phá cùng xu hướng lớn (tương ứng "sóng 3") và gồng theo đỉnh/đáy.
- Nếu muốn dùng Elliott: người dùng tự nhập mốc vô hiệu/vùng mục tiêu theo cách đếm của mình vào `config.yaml` làm bộ lọc tay,
  rồi đo xem bộ lọc đó có cải thiện kết quả không.
