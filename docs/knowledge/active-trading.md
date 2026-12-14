# Kiến thức: bộ "Active Trading" cấp độ 2–4 (Maxpro.vn) → quy tắc cho bot vàng (đọc 2026-12-08)

- **Nguồn:** 3 file PDF người dùng gửi — *ActiveTrading_CapDo_2* (84 trang), *_CapDo_3* (85 trang), *_CapDo_4* (70 trang),
  ghi "Nguồn Internet — Maxpro.vn". Nội dung là bản dịch giáo trình nhập môn BabyPips (Mẫu giáo → Lớp 14 + 2 lớp học hè).
- **Độ tin cậy:** giáo trình khái niệm cho người mới. Ví dụ đều là forex 2009–2010 (EURUSD, GBPUSD, USDJPY, USDCHF…),
  không có ví dụ vàng. Số liệu kiểm chứng duy nhất: bảng backtest 7 chỉ báo đơn lẻ trên EURUSD D1 (mục 1.6).
  Mọi quy tắc phải backtest lại trên XAUUSD.
- Đã đọc toàn bộ chữ và hình (chart ví dụ, sơ đồ vào lệnh/SL/TP, bảng). Một số chi tiết chỉ có trong hình (ghi rõ bên dưới).
  Diễn giải bằng lời của mình, không chép nguyên văn.

## 0. Rút gọn — 8 điều đáng giá nhất cho bot

1. **Chọn cách đánh theo môi trường** (Lớp 10): xu hướng → phá vỡ/hồi theo xu hướng; đi ngang → đánh biên, đánh ngược
   phá vỡ sai. Bot hiện dùng một kiểu (phá mẫu hình) cho mọi môi trường và lỗ đúng các năm đi ngang 2021–2023.
2. **Phá vỡ sai hay xảy ra** ở vùng S/R mạnh, trendline, mô hình phổ biến, đỉnh/đáy ngày trước (Lớp 11). Dấu hiệu định
   lượng được: giá tiến chậm tới đường, thị trường đi ngang, không có tin, lần phá đầu tiên.
3. **Cú phá thật:** tiến nhanh / nến rất mạnh, biến động nén trước đó (BB co, ATR thấp), động lượng mở rộng (histogram
   MACD lớn dần), không có phân kỳ ngược chiều.
4. **Vào phá vỡ an toàn:** chờ giá hồi về vùng vừa phá rồi **vượt đỉnh mới của nhịp sau phá** mới mua (hình EURUSD D1,
   Lớp 11). Khác kiểu "retest + nến xác nhận" bot đã thử.
5. **Hồi Fibo 38,2–61,8% có hợp lưu** (S/R đổi vai, trendline, nến đảo chiều) theo xu hướng khung lớn, vào ở khung nhỏ
   (công thức 3 khung "Lọ Lem", Lớp 14).
6. **Khung lớn quyết định** (Lớp 14): giá khựng ở khung nhỏ thường vì chạm S/R hoặc cạnh kênh của khung lớn.
7. **Phân kỳ ẩn** để vào theo xu hướng; phân kỳ thường chỉ để cảnh báo xu hướng hết sức (Lớp 9).
8. **Bảng backtest của chính tài liệu:** chỉ báo dao động đơn lẻ đều lỗ, chỉ Ichimoku (+30%) và MACD (+4%) dương.
   Khớp với kết quả 10–12 năm của bot: theo xu hướng khung lớn + để lệnh thắng chạy thì lãi; đánh ngược / oscillator thì lỗ.

## 1. Cấp độ 2

### 1.1 Mẫu giáo — ba cách phân tích, loại biểu đồ
- Kỹ thuật (giá phản ánh mọi thông tin, lịch sử lặp lại), cơ bản (cung–cầu từ kinh tế, chính trị), cảm tính (đám đông
  nghiêng mua hay bán). Hình "ghế 3 chân": thiếu một chân là đổ. Ví dụ: mua GBPUSD theo chart, một ngân hàng London phá
  sản → giá chạy ngược 100 pip.
- Biểu đồ đường (chỉ giá đóng cửa), thanh OHLC, nến; nến dễ đọc nhất.
- Trong bot: chỉ có kỹ thuật + bộ lọc tin USD. Cảm tính đã thử qua nhận định channel MJ Capital: không có lợi thế.

### 1.2 Lớp 1 — Hỗ trợ/kháng cự, trendline, kênh
| Quy tắc tài liệu | Định lượng | Trong bot |
|---|---|---|
| S/R là **vùng**; râu xuyên rồi đóng cửa quay lại = "thử", chưa phá. Hình: đóng cửa dưới 1.4700 rồi vẫn bật lên → vùng còn mạnh hơn | vùng ± k ATR; phá = đóng cửa | `sr_zones` (gom swing 0,5 ATR), `zone_atr`, `pierce_atr`. Lớp vẽ đếm lần thử (`sr_zones.zone_tests`, dấu ×) |
| Vẽ S/R trên biểu đồ đường (giá đóng cửa) để bớt nhiễu râu | cụm đỉnh/đáy của chuỗi giá đóng cửa | Lớp vẽ: theo giá đóng cửa (`sr.basis: close`, 2026-12-11). Bot vào lệnh vẫn dùng râu, **chưa backtest** bản giá đóng cửa |
| Càng nhiều lần chạm không phá càng mạnh; kháng cự bị phá thành hỗ trợ | đếm chạm; đổi vai | có (`min_touches`, đổi vai) |
| Sức đi sau khi phá phụ thuộc sức mạnh cú phá | thân/biên độ nến phá theo ATR | `break_atr` 0,5: kém hơn |
| Trendline: 2 điểm để vẽ, 3 điểm xác nhận; càng dốc càng dễ gãy; không ép đường cho vừa | ≥ 3 chạm; độ dốc ≤ k ATR/nến | ≥ 3 chạm cho `tl_bounce` (live). `max_slope_atr`: swing kém, scalp tốt hơn (chưa bật). Lớp vẽ: nối đáy chỉ đi lên, bỏ dốc > 0,15 ATR/nến (đo XAU: dốc hơn gãy nhanh gấp ~2) |
| Kênh: đường song song qua nhiều đỉnh nhất (kênh tăng) / đáy nhất (kênh giảm); biên dưới tìm mua, biên trên tìm bán | | `channel_break`; bật cạnh kênh: nháp âm, không dùng. Lớp vẽ: đường kênh song song của trendline (`trendlines.channel_width`) |
| Đánh **bật**: không đặt limit ngay tại vùng, chờ giá bật ra rồi vào, SL sau vùng | nến xác nhận rời vùng | `zone_bounce` âm (2026); `sr_reversal` chỉ lãi khi thuận xu hướng H4 |
| Đánh **phá**: hung hăng (vào ngay khi phá rõ) hoặc thận trọng (chờ hồi về vùng vừa phá, bật ra mới vào, SL phía bên kia). Hồi không phải lúc nào cũng có; luôn có SL, không giữ lệnh vì hy vọng | | bot = hung hăng; kiểu retest đã thử: không cải thiện |

### 1.3 Lớp 2 — Nến Nhật
| Mẫu | Điều kiện trong tài liệu | Ý nghĩa |
|---|---|---|
| Con xoay | thân nhỏ, bóng trên và dưới dài | lưỡng lự; ở cuối xu hướng → có thể đảo |
| Marubozu | không (gần không) có bóng | trắng: mua áp đảo; đen: bán áp đảo |
| Doji (bóng dài / chuồn chuồn / bia mộ / 4 giá) | mở ≈ đóng | sau chuỗi nến lớn cùng chiều → bên đó kiệt sức. Xác nhận: nến sau đóng vượt giá mở của nến trước doji |
| Búa / người treo cổ | bóng dưới 2–3 lần thân, bóng trên rất nhỏ, thân ở đầu trên, màu không quan trọng | búa ở đáy xu hướng giảm (tăng); treo cổ ở đỉnh hoặc kháng cự mạnh (giảm, thân đen mạnh hơn). Cần nến xác nhận |
| Búa ngược / sao băng | bóng trên dài, thân nhỏ ở dưới, gần không bóng dưới | búa ngược ở đáy (tăng); sao băng ở đỉnh (giảm) |
| Nhấn chìm | thân nến 2 ôm trọn thân nến 1, ngược màu | đảo chiều mạnh |
| Đỉnh/đáy nhíp | nến 1 cùng xu hướng, nến 2 ngược; hai bóng dài bằng nhau | đảo chiều |
| Sao mai / sao hôm | nến lớn cùng xu hướng → nến thân nhỏ → nến ngược chiều đóng quá giữa thân nến 1 | đảo chiều |
| 3 chàng lính / 3 con quạ | 3 nến cùng chiều; nến 2 thân lớn hơn nến 1; nến 2–3 gần như không bóng; nến 3 cỡ nến 2 | đảo chiều mạnh, nhất là sau xu hướng dài + đi ngang ngắn |
| Three inside up/down | nến 1 lớn cuối xu hướng; nến 2 ngược chiều lên tới giữa nến 1; nến 3 đóng vượt nến 1 | đảo chiều |
- Tài liệu nhấn mạnh: nến chỉ báo **khả năng**, phải đặt trong bối cảnh (vùng S/R, xu hướng).
- Trong bot: pin bar/nhấn chìm dùng làm nến xác nhận ở `sr_reversal`, `tl_scales`. Trade Lab: nhấn chìm M15 trên vàng
  −1.459R → **chỉ dùng nến làm điều kiện phụ tại vùng có ý nghĩa, khung ≥ H1**.

### 1.4 Lớp 3 — Fibonacci
- Mức hồi: 23,6 / 38,2 / 50 / 61,8 / 76,4 (hoặc 78,6); quan trọng nhất 38,2 / 50 / 61,8.
  Mức mở rộng: 38,2 / 50 / 61,8 / 100 / 138,2 / 161,8.
- Chỉ dùng khi xu hướng rõ. Xu hướng tăng kéo từ đáy lên đỉnh; giảm kéo từ đỉnh xuống đáy.
  Đỉnh swing = nến có ≥ 2 nến thấp hơn mỗi bên (cao nhất trong 5 nến); đáy swing tương tự.
- Ví dụ trong hình: AUDUSD D1 giữ 38,2% rồi phá đỉnh; EURUSD H4 (xu hướng giảm) bị cản ở vùng 50–61,8%;
  GBPUSD H4 "Fibo sai": giá vượt 50% rồi phá cả đỉnh, xu hướng đổi.
- **Hợp lưu làm tăng xác suất** (3 ví dụ có hình):
  - USDCHF D1: kháng cự cũ 1.0510 (đã phá, đổi vai) trùng mức 50% → giữ nhiều lần rồi phá đỉnh.
  - AUDJPY H1: trendline tăng cắt vùng 50–61,8% → 61,8% giữ, giá phá đỉnh.
  - EURUSD H1: doji bóng dài tại 61,8% → bán, giá về đáy cũ. Phải chờ nến hình thành, không đặt lệnh chờ trước.
- **TP bằng Fibo mở rộng** (cần 3 điểm: đáy – đỉnh – điểm hồi): USDCHF D1 chạy tới 161,8%; EURUSD H1 nghỉ ở 38,2 / 50 / 61,8%.
- **SL:**
  1. Sau mức Fibo kế tiếp (vào 38,2 → SL sau 50; vào 50 → sau 61,8): chặt, hợp giao dịch trong ngày, dễ bị quét rồi giá
     mới đi đúng hướng.
  2. Sau đỉnh/đáy swing: an toàn hơn. Giá vượt đỉnh/đáy đó nghĩa là xu hướng có thể đổi, kế hoạch sai.
     SL rộng thì giảm lot để rủi ro tiền không đổi.
- Trong bot: XAU-13 (BOS + Fibo 61,8–78,6 + FVG, M15) lỗ 12 năm, Trade Lab −114R. **Chưa thử** Fibo hợp lưu S/R/trendline
  ở H4–H1 theo xu hướng (đề xuất A1, mục 7).

### 1.5 Lớp 4 — Đường trung bình
- SMA mượt, chậm, ít tín hiệu sai; EMA nhạy, nhiều tín hiệu sai. SMA dài để xem xu hướng, EMA ngắn để tìm điểm vào.
- Một đường MA dễ bị cú tin xuyên qua đánh lừa (hình USDJPY H4) → dùng ≥ 2 đường: nhanh nằm trên chậm = xu hướng tăng.
- Giao cắt (USDJPY D1: SMA10 cắt xuống SMA20 tháng 7 → giảm ~1.000 pip): tốt khi có xu hướng, bị cắt lỗ liên tục khi đi ngang.
- MA là hỗ trợ/kháng cự động (EMA50 GBPUSD M15). Dùng "vùng" giữa 2 MA (hình ghi EMA10/EMA20) để chịu được râu xuyên.
  MA bị phá thì đổi vai.
- Trong bot: EMA50/200 H4 làm bộ lọc chiều; tốt hơn mọi cách thay thế đã thử (cấu trúc CHoCH, trendline, kênh D1).

### 1.6 Lớp 5 — Chỉ báo
| Chỉ báo | Cách dùng trong tài liệu |
|---|---|
| Bollinger (20, 2) | co = thị trường yên, giãn = biến động. **Bật dải** về giữa khi đi ngang. **Squeeze** rồi nến phá dải → đi theo hướng phá |
| MACD (12, 26, 9) | đường nhanh cắt đường chậm = xu hướng mới; histogram lớn dần = động lượng tăng; chỉ báo chậm |
| Parabolic SAR | chấm dưới nến = mua, trên = bán; tốt khi có xu hướng, hỏng khi đi ngang. **3 chấm đổi phía = thoát lệnh** |
| Stochastic | > 80 quá mua, < 20 quá bán |
| RSI | > 70 / < 30; **RSI qua 50 xác nhận xu hướng** |
| ADX | < 20 xu hướng yếu (đi ngang), > 50 mạnh; không cho biết chiều. ADX rơi xuống dưới 50 → khoá lợi nhuận |
| Ichimoku (9, 26, 52) | giá trên mây = tăng (mây là hỗ trợ), dưới = giảm, trong mây = đi ngang; Tenkan đi ngang = đi ngang. Tenkan cắt lên Kijun = mua; Chikou cắt lên giá = mua |
- Kết hợp: BB + Stoch (chạm dải trên + quá mua → bán); RSI + MACD (RSI báo trước, MACD xác nhận).
- **Bảng backtest của tài liệu** (EURUSD D1, 5 năm, 1 lot, không SL/TP, đảo lệnh khi có tín hiệu ngược):

  | Chiến lược | Lệnh | Lãi/lỗ | Max DD |
  |---|---|---|---|
  | Mua và giữ | 1 | −3,4% | 25,4% |
  | Bollinger (30,2,2) | 20 | −19,5% | 38,0% |
  | MACD | 110 | +3,9% | 27,6% |
  | PSAR | 128 | −9,7% | 22,0% |
  | Stochastic | 74 | −20,7% | 30,6% |
  | RSI(9) | 8 | −18,7% | 34,6% |
  | Ichimoku | 53 | **+30,3%** | 19,5% |

  Kết luận của tài liệu: dùng đơn lẻ không hiệu quả, phải kết hợp. Trên vàng, bot đã đo: XAU-03 (Bollinger) âm, XAU-11
  (Stoch) âm 12 năm, XAU-02 (MACD theo EMA200 H4) dương bền nhất. **Ichimoku chưa thử trên vàng.**

## 2. Cấp độ 3

### 2.1 Lớp 6 — Chỉ báo nhanh (dao động) và chậm (động lượng)
- Nhanh (PSAR, Stoch, RSI): báo trước, nhiều tín hiệu sai. Chậm (MACD, MA): báo sau, ít sai nhưng vào trễ.
- Hình GBPUSD D1: khi 3 chỉ báo nhanh cùng chiều → lãi (~400 pip). Khi chúng mâu thuẫn (PSAR bán, Stoch mua) → vào theo một
  cái thì lỗ. Nguyên nhân: công thức khác nhau. **Quy tắc: các chỉ báo mình tin không cùng chiều → đứng ngoài.**
- EMA10/20 + MACD: cùng cắt → lãi; MACD cắt mà EMA không cắt → lỗ (2 lần trong hình).

### 2.2 Lớp 7 — Mô hình giá (theo sơ đồ vào lệnh trong tài liệu)
| Mô hình | Bối cảnh | Vào | SL | Mục tiêu |
|---|---|---|---|---|
| Hai đỉnh / hai đáy | sau xu hướng tăng / giảm; đỉnh (đáy) 2 không vượt đỉnh (đáy) 1 | lệnh chờ qua neckline | **giữa mô hình** (½ khoảng neckline – đỉnh) | = chiều cao |
| Vai-đầu-vai / ngược | sau xu hướng; neckline dốc xuống (VĐV thuận) đáng tin hơn | qua neckline | giữa vai phải và neckline | = đầu → neckline |
| Nêm tăng | luôn là mô hình giảm: sau xu hướng tăng = đảo chiều, trong xu hướng giảm = tiếp diễn; cạnh dưới dốc hơn cạnh trên | dưới cạnh dưới | trên cạnh trên | = chiều cao phần rộng |
| Nêm giảm | luôn là mô hình tăng (đối xứng) | trên cạnh trên | dưới cạnh dưới | = chiều cao |
| Chữ nhật tăng/giảm | tiếp diễn | qua cạnh theo xu hướng | vài pip sau cạnh đối diện | ≥ chiều cao |
| Cờ đuôi nheo | tiếp diễn sau nhịp mạnh; tam giác cân nhỏ | qua cờ | sau cạnh đối diện của cờ | **= chiều dài cán cờ** |
| Tam giác tăng / giảm / cân | tăng thường phá lên, giảm thường phá xuống, nhưng tài liệu nói rõ là KHÔNG chắc; cân thì không đoán | **2 lệnh chờ hai phía (OCO)**, khớp một huỷ một | không ghi cụ thể | ≈ chiều cao |
- Cảnh báo: lệnh chờ đặt quá sát cạnh dễ bị phá giả khớp.
- Trong bot: cờ, kênh, tam giác, neckline (phá theo xu hướng, đóng cửa, gồng) là lõi ONE. Hai đỉnh/đáy, VĐV, nêm (đảo chiều
  tại vùng) đã thử: ~0 hoặc âm. SL ngoài cực trị + TP = chiều cao cho R:R < 1 → không khả thi.
  **SL giữa mô hình (R:R ≈ 2 theo cấu trúc) chưa thử.**

### 2.3 Lớp 8 — Điểm xoay (pivot)
- Tính từ H, L, C phiên trước (forex lấy giờ đóng New York).
  - Tiêu chuẩn: PP = (H+L+C)/3; R1 = 2PP−L; S1 = 2PP−H; R2 = PP+(H−L); S2 = PP−(H−L); R3 = H+2(PP−L); S3 = L−2(H−PP).
    Có thể thêm mức giữa các mức.
  - Woodie: PP = (H+L+2C)/4; R1, S1, R2, S2 như trên.
  - Fibonacci: R/S = PP ± 0,382 / 0,618 / 1,0 × (H−L).
  - Camarilla: công thức trong chữ bị sai, xem mục 4.
- Cách dùng:
  1. **Đi ngang:** giá thường nằm trong S1–R1, đôi khi S2/R2, hiếm khi S3/R3. Mua trên S1, SL dưới S2 (hoặc ngay dưới S1
     nếu tự tin), mục tiêu PP/R1; nên có doji hoặc Stoch quá bán đi kèm.
  2. **Phá vỡ:** hung hăng hoặc chờ retest. Hình EURUSD M15: R1, R2 bị phá mà không retest, người chờ retest lỡ nhịp.
     SL ngay sau mức vừa phá, dời dần; mục tiêu = mức kế tiếp. Hiếm khi phá hết các mức, trừ ngày có tin.
  3. **Cảm tính:** trên PP nghiêng mua, dưới PP nghiêng bán, nhưng đổi theo phiên (EURUSD thủng PP rồi phiên Âu đảo lên).
  4. Camarilla: đánh ngược ở L3/H3; giá phá mạnh tới L4/H4 = ngày xu hướng, đi theo.
- Trong bot: XAU-04 (pivot + Stoch M15) chỉ 3 lệnh/2,7 năm, 12 năm âm. Ứng dụng còn lại hợp lý: Camarilla cho bot scalp
  (ưu tiên thấp).

### 2.4 Lớp 9 — Phân kỳ
| Loại | Giá | Chỉ báo | Ý nghĩa |
|---|---|---|---|
| Thường, tăng | đáy thấp hơn | đáy cao hơn | xu hướng giảm sắp hết |
| Thường, giảm | đỉnh cao hơn | đỉnh thấp hơn | xu hướng tăng sắp hết |
| Ẩn, tăng | đáy cao hơn | đáy thấp hơn | xu hướng tăng tiếp diễn — "mua chỗ hồi" |
| Ẩn, giảm | đỉnh thấp hơn | đỉnh cao hơn | xu hướng giảm tiếp diễn — "bán chỗ hồi lên" |
- Chống vào sớm (3 cách): chờ hai đường Stoch cắt nhau; chờ chỉ báo vào vùng quá mua/bán rồi **ra khỏi** vùng; vẽ trendline
  trên chỉ báo và chờ cả giá lẫn chỉ báo phá đường.
- 9 quy tắc, rút gọn:
  - Giá phải tạo đỉnh cao hơn / đáy thấp hơn / 2 đỉnh hoặc 2 đáy bằng nhau; không có thì không xem chỉ báo.
  - Chỉ nối đỉnh/đáy đã hình thành xong; đỉnh nối đỉnh, đáy nối đáy, cả trên giá lẫn chỉ báo.
  - Đỉnh/đáy chỉ báo phải **thẳng hàng theo thời gian** với đỉnh/đáy giá; độ dốc hai đường phải khác nhau.
  - Lỡ nhịp (giá đã chạy) thì bỏ; chỉ xét từ H1 trở lên.
- Phân kỳ là chỉ báo, không phải tín hiệu vào lệnh; không chắc thì đứng ngoài.
- Trong bot: khoá K23 cấm dùng phân kỳ. **Chưa thử** phân kỳ dưới dạng (a) lọc: bỏ cú phá có phân kỳ thường ngược chiều;
  (b) điều kiện vào lệnh hồi theo xu hướng (phân kỳ ẩn).

### 2.5 Lớp hè — Sóng Elliott
- 5 sóng đẩy + 3 sóng điều chỉnh (zigzag, phẳng, tam giác); sóng lồng trong sóng.
- 3 quy tắc cứng: sóng 3 không ngắn nhất; sóng 2 không quá điểm đầu sóng 1; sóng 4 không vào vùng sóng 1.
- Kịch bản giao dịch: mua cuối sóng 2 tại Fibo 50% (SL dưới điểm đầu sóng 1); bán ở cuối sóng C của mô hình phẳng
  (SL trên điểm đầu sóng 4).
- Giữ quyết định cũ (CLAUDE.md 4.9, dow-trendline-elliott.md): **không tự động đếm sóng**. Phần dùng được là "hồi 50–61,8%
  sau nhịp đẩy, SL dưới gốc nhịp" — trùng đề xuất A1.

### 2.6 Lớp hè — Mô hình Harmonic (tỉ lệ theo tài liệu; khi code cho dung sai ± 5%)
| Mô hình | AB / XA | BC / AB | CD / BC | D so với XA |
|---|---|---|---|---|
| ABCD | — | 0,618 | 1,272 | AB ≈ CD về độ dài và thời gian |
| Ba nhịp (three-drive) | điểm hồi A, B = 0,618 nhịp trước | — | nhịp 2, 3 = 1,272 mở rộng | thời gian các nhịp tương đương |
| Gartley ("222") | 0,618 | 0,382 hoặc 0,886 | 1,272 (BC 0,382) / 1,618 (BC 0,886) | 0,786 |
| Con cua | 0,382 hoặc 0,618 | 0,382 / 0,886 | 2,24 / 3,618 | 1,618 (mở rộng) |
| Con dơi | 0,382 hoặc 0,5 | 0,382 / 0,886 | 1,618 / 2,618 | 0,886 |
| Con bướm | 0,786 | 0,382 / 0,886 | 1,618 / 2,618 | 1,27 hoặc 1,618 |
- Giao dịch: chờ mô hình **hoàn tất** tại D, vào ngược nhịp CD, SL vài pip sau D. Tài liệu thừa nhận rất khó gặp.
- Nhận định: bản chất là bắt đỉnh/đáy ngược nhịp gần nhất — nhóm lệnh bot đã nhiều lần đo là ~0 trên vàng. Nếu thử, chỉ thử
  Gartley/Dơi thuận xu hướng H4 (D là điểm kết thúc nhịp hồi). Ưu tiên thấp.

## 3. Cấp độ 4

### 3.1 Lớp 10 — Môi trường thị trường
- Hệ thống "không chạy" thường vì dùng sai môi trường. Xu hướng: Fibo, trendline. Đi ngang: pivot, S/R, dao động
  (Stoch/RSI) ở biên.
- **Công cụ nhận diện (định lượng được):**

  | Công cụ | Xu hướng | Đi ngang |
  |---|---|---|
  | ADX | > 25 | < 25 (càng thấp càng yếu) |
  | SMA 7 / 20 / 65 | ba đường tụ lại rồi **xòe ra** đúng thứ tự (7 > 20 > 65 = tăng) | xoắn, không xòe |
  | 2 dải Bollinger (độ lệch 1 và 2) | **đóng cửa** trong "vùng mua" (giữa +1SD và +2SD) = tăng; "vùng bán" (giữa −1SD và −2SD) = giảm | giữa ±1SD = "vùng không chơi" |
  | Bollinger | giãn ra | co hẹp và đi ngang |

- Theo tài liệu, giá đi ngang khoảng 70–80% thời gian.
- **Hồi hay đảo chiều:**
  - Hồi thường dừng trong 38,2–61,8%; vượt quá → có thể đảo chiều.
  - Dấu hiệu khác: thủng S1–S3 pivot trong xu hướng tăng (R1–R3 trong xu hướng giảm); gãy trendline chính.
  - Bảo vệ: trailing stop (không thoát quá sớm khi chỉ là hồi, thoát nhanh khi đảo chiều thật).
- Trong bot: ADX14 D1 ≥ 20 làm bộ lọc cho bot scalp (live, giảm DD); với swing mọi bộ lọc xu hướng D1 đều làm kém.
  gold-cycles.md: pha xu hướng / đi ngang đổi nhau mỗi 2–3 tháng; bot lỗ đúng các năm đi ngang 2021–2023.
  **Chưa thử đổi CÁCH ĐÁNH theo môi trường** (mới thử chặn lệnh và thoát lệnh theo ADX).

### 3.2 Lớp 11 — Phá vỡ và phá vỡ sai (lớp quan trọng nhất cho bot)

**Phá vỡ**
- Mục tiêu: vào ngay khi phá, đi theo tới khi biến động lắng xuống. Forex không có khối lượng → dùng biến động (MA, BB, ATR).
- Đừng đuổi lúc giá đang chạy điên cuồng; tìm chỗ **biến động thấp** rồi chờ phá.
- Hai loại: phá tiếp diễn (nghỉ sau nhịp mạnh rồi đi tiếp) và phá đảo chiều (nghỉ rồi đi ngược).
- Nhận diện qua mô hình giá, trendline, kênh, tam giác. Xác nhận bằng động lượng: hình EURUSD D1 gãy trendline tăng và
  gãy kênh tăng **đúng lúc MACD chuyển giảm** → bán.
- Đo sức mạnh: histogram MACD lớn dần = mạnh; phân kỳ MACD/RSI (giá đỉnh cao hơn, chỉ báo đỉnh thấp hơn) = sắp hết sức;
  RSI quá mua lâu rồi rơi xuống dưới 70 = bắt đầu đảo chiều.
- Phá vỡ đi thật thường **có tin/sự kiện** đi kèm; xem lịch tin trước.
- **Cách vào an toàn nhất:** chờ giá hồi về vùng vừa phá và **bật ra tạo đỉnh mới**. Chi tiết chỉ có trong hình: EURUSD D1 gãy
  trendline giảm, nhịp lên đầu tiên tạo một đỉnh (đường đứt), giá hồi, **mua khi vượt đỉnh đó**. Cách khác: bỏ qua lần phá
  đầu. Đổi lại có thể lỡ nhịp chạy thẳng.

**Phá vỡ sai và đánh ngược phá vỡ (fade)**
- Hay xảy ra tại: S/R, trendline, mô hình phổ biến (VĐV, hai đỉnh/đáy), **đỉnh/đáy ngày hôm trước**. Vùng S/R mạnh vẫn có thể
  giữ dù bị xuyên → cơ hội vào ngược.
- **Dấu hiệu phá sai (từ chữ và hình):**
  1. Giá tiến **chậm** tới đường → dễ phá sai. Tiến **nhanh**, nến rất mạnh → dễ phá thật, không nên đánh ngược (hình: nến tăng
     rất mạnh xuyên trendline giảm rồi chạy thẳng).
  2. Phải có **khoảng cách** giữa trendline và giá trước đó: giá đã bật đi xa theo xu hướng rồi mới quay về đâm qua đường.
  3. Râu dài tại đường (lực bán), xuyên qua nhưng **không đi tiếp** (hình: 2 lần xuyên trendline giảm, cả hai quay lại).
  4. Mô hình VĐV: **lần phá neckline đầu tiên thường sai** (nhiều người đặt SL quanh neckline). Hai đỉnh: thủng neckline rồi
     quay lên phá đỉnh.
  5. Không có tin quan trọng ủng hộ hướng phá → tỉ lệ phá sai cao hơn.
  6. Thị trường đi ngang → đánh ngược cho kết quả tốt nhất; khi một phe thắng thì xu hướng hình thành.
  7. "Phá vỡ thường thất bại vài lần đầu nhưng cuối cùng thành công."
- **Cách vào lệnh ngược:** chờ giá **đóng cửa quay lại bên trong** rồi vào; SL sau râu nến phá sai. Với VĐV có thể đặt lệnh chờ
  phía bên kia neckline; mục tiêu: gần vai phải.
- Tài liệu nói rõ: đánh ngược phá vỡ là chiến lược **ngắn hạn**, không phải dài hạn.
- Trong bot: chưa có lệnh fade phá vỡ sai ở H4/D1.
  - Liên quan: quét thanh khoản SMC M5/M15 (XAU-08/09, ICT) lỗ sau chi phí.
  - Trade Lab đo "PA false break D1" trên vàng 2018–2026: 78 lệnh, +0,28R/lệnh, +21,7R, PF 1,43 → bằng chứng ngoài cho fade
    ở **khung lớn**.
  - Lệnh sóng của bot có 22–30% lần "phá giả" (thua trong ≤ 3 ngày, MFE < 0,5R; CHANGELOG 2026-12-02).

### 3.3 Lớp 12 — Phân tích cơ bản
- Lãi suất là động lực chính; NHTW nhắm lạm phát ~2%; diều hâu (tăng lãi suất) và bồ câu. Thị trường quan tâm **lãi suất thực**
  = danh nghĩa − lạm phát kỳ vọng. Chính sách đổi từ từ (0,25–1% mỗi lần), tác động trễ 1–2 năm. Dòng vốn, cán cân thương mại.
- Tin: thị trường so **thực tế với dự báo đồng thuận**; lệch càng nhiều biến động càng mạnh. Phản ứng đầu ngắn và mạnh, sau đó
  mới tới phản ứng thứ hai. Luôn xem số **điều chỉnh kỳ trước** (ví dụ NFP). Chơi "nếu–thì", không đặt cược trước tin.
- Với vàng (định giá bằng USD, không có lãi suất): thường ngược chiều USD và lãi suất thực Mỹ.
- Bộ lọc tin của bot hiện so **forecast với previous trước khi ra tin** — khác cách tài liệu (so actual với forecast sau khi ra tin).
  Muốn backtest kiểu của tài liệu cần lịch tin lịch sử CÓ cột actual (hiện chưa có).

### 3.4 Lớp 13 — Cặp chéo
- Cặp chéo đi xu hướng mượt hơn vì bớt nhiễu tin Mỹ. Dùng cặp chéo đo sức mạnh tương đối (EURGBP giảm → chọn GBPUSD thay
  EURUSD). USDJPY phá mức quan trọng kéo theo các cặp JPY.
- Với vàng: tương tự là so XAUUSD với XAUEUR/XAUJPY hoặc DXY để tách "vàng mạnh thật" khỏi "USD yếu". Bot chưa có dữ liệu →
  chỉ ghi nhận.

### 3.5 Lớp 14 — Đa khung thời gian
- Chọn khung hợp tính cách; thử nghiệm và ghi kết quả. Dùng 2–3 khung, cách nhau đủ xa (15m–1h–4h, 1h–4h–D1, 4h–D1–W1).
- Khung lớn kế tiếp → quyết định chiến lược (mua hay bán, xu hướng hay đi ngang). Khung chính (hoặc nhỏ hơn) → quyết định
  chiến thuật (điểm vào, SL, TP).
- Khung nhỏ cho SL chặt; khung lớn cần SL rộng nên cần tài khoản lớn hơn để không bị gọi ký quỹ.
- **Ví dụ "Lọ Lem" (công thức đầy đủ nhất trong 3 tài liệu):**
  - H4 EURUSD có trendline tăng rõ → chỉ tìm mua.
  - H1: giá retest trendline, nến doji, Slow Stoch (14,3,3) cắt lên từ vùng quá bán (~9, chi tiết trong hình).
  - M15: trendline giữ, Stoch quá bán (~15) sắp cắt lên → mua trên 1.2800, xu hướng tiếp diễn ~400 pip.
- **Ví dụ GBPUSD:** M10 thấy SMA200 cản + doji → muốn bán, nhưng giá phá lên 200 pip. H1 cho thấy giá đang ở **cạnh dưới kênh
  tăng** + doji → đúng ra là mua; H4 kênh còn rõ hơn. Bài học: giá khựng/đảo ở khung nhỏ thường vì chạm S/R của khung lớn;
  S/R khung càng lớn càng mạnh.
- Trong bot: chiều theo EMA H4 + vĩ mô W1/D1; mẫu hình H1/H2/H4; lọc khoảng trống tới vùng S/R W1/D1 (swing) hoặc D1/H4
  (scalp) — đã áp dụng phần lớn. Chưa có: **kênh/trendline chéo của khung lớn** làm vùng cản (bộ lọc `room` chỉ dùng vùng ngang).
  Lớp vẽ (2026-12-11): vùng + trendline H4/D1/W1 luôn hiện trên khung nhỏ hơn, khung lớn thắng khi trùng (`context`).

## 4. Chỗ sai / mâu thuẫn trong tài liệu (phải sửa khi code)
| Chỗ | Vấn đề | Dùng khi code |
|---|---|---|
| Camarilla (Lớp 8) | Hệ số trong chữ (R1 = C + 1,0833 × (H−L) … R4 = C + 1,5 × (H−L)) đặt các mức nằm ngoài biên độ hôm trước. Mâu thuẫn với hình (các mức sát giá) và với chính câu "kháng cự Camarilla thấp hơn pivot chuẩn" | Công thức gốc: R/S 1..4 = C ± (H−L) × 1,1/12; 1,1/6; 1,1/4; 1,1/2 |
| Gartley (lớp hè) | Ý 2 ghi BC = 0,382/0,886 **của XA**; ý 3 và hình lại tính theo AB | BC tính theo AB |
| MACD (Lớp 5) | Giải thích hai đường là "MA của hiệu hai MA" chưa chuẩn | MACD = EMA12 − EMA26; signal = EMA9 của MACD; histogram = MACD − signal |
| Fibo EURUSD H4 (Lớp 3) | Chữ nói 50% cản; hình ghi "Fib 61.8 được giữ vững" | Hiểu là vùng 50–61,8% |
| Vùng MA (Lớp 4) | Chữ ghi SMA10/20, hình ghi EMA10/20 | Theo hình: EMA |
| RSI (Lớp 6, 11) | Hình dùng RSI chu kỳ 9 với mức 75/25; chữ dùng 70/30 | RSI14 70/30 làm chuẩn; 9 và 75/25 là biến thể |
| ADX (Lớp 5 và 10) | Lớp 5: < 20 là yếu; Lớp 10: < 25 là đi ngang, > 25 là xu hướng | < 20 đi ngang, ≥ 25 xu hướng, ở giữa = chuyển tiếp |
| Elliott (lớp hè) | Câu hướng dẫn về kênh sóng 5 bị dịch rối | Không dùng (không tự động Elliott) |

## 5. Đối chiếu nhanh: đã có / đã thử / chưa thử
| Ý tưởng tài liệu | Trạng thái trong bot | Kết quả đã đo |
|---|---|---|
| Theo xu hướng khung lớn, gồng bằng trailing | Lõi ONE | Dương 10–12 năm, lỗ ở các năm đi ngang |
| Phá mẫu hình tiếp diễn (cờ, tam giác, kênh, neckline) | Lõi ONE | Dương |
| Trendline ≥ 3 chạm, bật trendline | `tl_bounce` live | Swing 2020–2026: +221R → +308R, năm lỗ 2 → 1 |
| S/R khung lớn chặn đường đi | Lọc `room` live | DD 2026: swing 46% → 19%, scalp 32% → 11% |
| Khung lớn quyết định chiều | Vĩ mô W1/D1 (`macro`) live cho swing | 2020–2026: +165R → +219R, năm lỗ 3 → 2 |
| ADX D1 làm bộ lọc | Scalp live (≥ 20) | Scalp tốt hơn; swing kém hơn |
| Thoát theo môi trường (ADX D1) | `regime_exit`, tắt | Gồng D1 khi xu hướng: kém hẳn; chốt 1,5R khi đi ngang: tổng R giảm nhẹ, bớt 1 năm lỗ |
| Retest vùng vừa phá + nến xác nhận | Đã thử | Không cải thiện / DD cao hơn |
| Chờ 2 nến đóng cửa xác nhận | Đã thử | Kém hơn |
| Mô hình đảo chiều tại vùng (hai đỉnh/đáy, VĐV, nêm) | Đã thử, tắt | ~0 / âm; R:R không khả thi với SL ngoài cực trị |
| Bollinger bật dải, Stoch, pivot + Stoch (XAU-03/11/04) | Đã thử | Âm dài hạn |
| BOS + Fibo + FVG M15 (XAU-13) | Đã thử | Âm dài hạn |
| Bộ lọc RSI kiểu K23 | Đã thử | Không cải thiện |
| Elliott tự động | Không làm (quy tắc dự án) | Trade Lab: lỗ mọi biến thể |
| **Đổi cách đánh theo môi trường (xu hướng / đi ngang)** | Chưa | — |
| **Đánh ngược phá vỡ sai ở H4/D1 khi đi ngang** | Chưa | Trade Lab D1: +0,28R/lệnh |
| **Chất lượng cú phá: tốc độ tiếp cận, nén trước, động lượng MACD, phân kỳ** | Chưa (mới thử độ lớn nến phá) | — |
| **Vào khi vượt đỉnh mới sau nhịp hồi** | Chưa | — |
| **Hồi Fibo 38,2–61,8% có hợp lưu, vào theo 3 khung** | Chưa | — |
| **Rủi ro theo môi trường (giảm khối lượng thay vì chặn)** | Chưa | — |
| **SL giữa mô hình đảo chiều (R:R 2)** | Chưa | — |
| Ichimoku, 2 dải Bollinger, SMA 7/20/65 | Chưa | Ichimoku dương nhất trong bảng của tài liệu (EURUSD) |
| Camarilla / pivot cho scalp; Harmonic | Chưa (ưu tiên thấp) | — |
| Tin: actual vs forecast; sức mạnh vàng qua XAUEUR/DXY | Không làm được (thiếu dữ liệu) | — |

## 6. Nhận định riêng
1. Ba file là giáo trình nhập môn, không phải hệ thống giao dịch. Giá trị nằm ở **khung tư duy** (môi trường → cách đánh → điểm
   vào → quản lý lệnh), không ở từng chỉ báo. Chính bảng số liệu của tài liệu cho thấy chỉ báo đơn lẻ thua.
2. Khung tư duy đó **khớp với những gì bot đã tự đo**: theo xu hướng khung lớn + để lệnh thắng chạy là thứ duy nhất có lãi bền;
   đánh ngược xu hướng và oscillator khung nhỏ đều lỗ trên vàng sau chi phí. Không nên xây phương pháp mới quanh chỉ báo dao
   động, nến khung nhỏ hay harmonic.
3. Điểm yếu lớn nhất còn lại của bot là **giai đoạn đi ngang** (2021–2023 lỗ) và **phá giả** — đúng chủ đề của Lớp 10–11.
   Bot mới thử *chặn* lệnh khi đi ngang (kém cho swing). Điều tài liệu thật sự khuyên là **đổi cách đánh**: giảm khối lượng hoặc
   đòi cú phá chất lượng hơn khi đi ngang, và có lệnh ngắn đánh ngược phá vỡ sai ở biên range.
4. Đánh ngược phá vỡ sai chỉ nên làm ở **H4/D1** (Trade Lab D1 dương; M5/M15 lỗ vì spread và trượt giá): lệnh ngắn, TP cố định,
   rủi ro nhỏ, **suất riêng** (như lệnh sóng) để không chiếm chỗ lệnh xu hướng.
5. Trong xu hướng, chỗ tăng lợi nhuận hợp lý là thêm lệnh **hồi Fibo có hợp lưu** (Lọ Lem): vào cùng chiều dòng chảy đang có lãi,
   SL sau mức Fibo kế tiếp, gồng như lệnh chính. Rủi ro: trùng nhịp với lệnh phá mẫu hình (nhồi lệnh) → cần giới hạn nhóm.
6. Kỳ vọng thực tế: phần lớn ý tưởng sẽ không vượt được bot gốc (như hơn 30 thử nghiệm trước trong CHANGELOG). Theo tôi, ứng viên
   có xác suất tốt nhất: (1) rủi ro theo môi trường, (2) fade phá giả D1/H4 khi đi ngang, (3) lọc chất lượng cú phá khi đi ngang.
   Lệnh hồi Fibo và vào "vượt đỉnh mới": xác suất trung bình đến thấp.
7. Về giảm rủi ro: đòn bẩy lớn nhất vẫn là % rủi ro mỗi lệnh (CHANGELOG 2026-12-01: mọi biến thể sụt 72–97% giai đoạn 2020–2023
   ở mức rủi ro hiện tại). Các ý tưởng trên chỉ cải thiện ở biên.

## 7. Phương pháp đề xuất: "ONE-MT" (ONE theo môi trường thị trường)
Giữ ONE làm xương sống; thêm 1 lớp môi trường và 2 loại lệnh mới.
Tham số: ngưỡng nào tài liệu có thì lấy từ tài liệu (ADX 20/25, Fibo 38,2–61,8, Stoch chậm 14,3,3 < 20, MACD 12/26/9, BB 20/2,
swing 2 nến mỗi bên). Ngưỡng nào tài liệu chỉ nói định tính (nhanh/chậm, nén, hộp) thì tôi chọn trước theo đơn vị ATR quen dùng
của bot, ghi rõ ở đây, **không dò tối ưu**.

**Lớp 1 — Môi trường D1** (nến D1 đã đóng, tính lại mỗi ngày):
| Trạng thái | Điều kiện chính | Kiểm tra phụ (độ bền) |
|---|---|---|
| XU HƯỚNG | ADX14 D1 ≥ 25 | SMA 7/20/65 D1 xòe đúng thứ tự; đóng cửa trong vùng mua/bán của 2 dải Bollinger (20; 1 và 2 SD) |
| CHUYỂN TIẾP | 20 ≤ ADX < 25 | — |
| ĐI NGANG | ADX14 D1 < 20 | đóng cửa trong vùng ±1SD |

**Lớp 2 — Cách đánh theo môi trường:**
| | XU HƯỚNG | CHUYỂN TIẾP | ĐI NGANG |
|---|---|---|---|
| Lệnh ONE (phá mẫu hình, bật trendline) | giữ nguyên, rủi ro × 1 | giữ nguyên, × 1 | chỉ nhận cú phá **đạt chất lượng** (Q), rủi ro × 0,5 |
| A1 — Hồi Fibo hợp lưu (mới) | bật | tắt | tắt |
| A2 — Đánh ngược phá vỡ sai (mới) | tắt | tắt | bật, rủi ro × 0,5, suất riêng 1 lệnh |
Hệ số 0,5 lấy theo khoá K23 (rủi ro 0,3–0,5% thay vì 1% khi thị trường nhiễu).

**Q — Cú phá đạt chất lượng** (Lớp 11), xét ở khung mẫu hình; mỗi điều kiện thử riêng trước khi gộp:
- Q1 tốc độ: tổng quãng đóng cửa theo hướng phá trong 3 nến (kết thúc ở nến phá) ≥ 1,0 ATR.
- Q2 nén trước: độ rộng Bollinger(20,2) ở nến ngay trước nến phá ≤ phân vị 30% của 120 nến gần nhất.
- Q3 động lượng: histogram MACD(12,26,9) cùng dấu hướng phá và lớn hơn 3 nến trước.
- Q4 không phân kỳ ngược: không có phân kỳ thường RSI14 giữa 2 đỉnh (BUY) / 2 đáy (SELL) swing gần nhất trong 40 nến.

**A1 — Hồi Fibo hợp lưu, vào theo 3 khung (D1 môi trường → H4 nhịp → H1 điểm vào):**
- Chiều: EMA50/200 H4 như ONE; qua vĩ mô, S/R `room`, học kinh nghiệm như lệnh chính.
- Nhịp đẩy H4: đáy swing → đỉnh swing (swing 2 nến mỗi bên theo tài liệu; kiểm tra độ nhạy với 3), dài ≥ 3 ATR H4.
- Hồi: giá H1 vào vùng 38,2–61,8% và **không đóng cửa** quá 61,8%. Vùng hồi cách ≤ 0,3 ATR H4 với ít nhất một trong:
  vùng S/R D1/H4 (đổi vai), trendline H4 của bot, EMA50 H4.
- Kích hoạt (nến H1 đã đóng): nhấn chìm / búa (bóng ≥ 2 thân và ≥ 50% biên độ) / doji + nến sau đóng vượt đỉnh doji;
  **và** Stoch chậm (14,3,3) %K cắt lên %D từ dưới 20 trong 3 nến gần nhất. Biến thể: phân kỳ ẩn RSI14 thay cho Stoch.
- SL: sau mức Fibo kế tiếp sâu hơn mức giá đã chạm (chạm 38,2 → sau 50; chạm 50 → sau 61,8; chạm 61,8 → sau 78,6),
  trừ thêm 0,2 ATR H1. Biến thể an toàn: sau đáy nhịp đẩy (mức 100%).
- Thoát: gồng theo đỉnh/đáy H1 (`hold_tf`) như lệnh chính; mục tiêu tham khảo Fibo mở rộng 100 / 161,8%.

**A2 — Đánh ngược phá vỡ sai khi đi ngang:**
- Hộp: cao nhất / thấp nhất của 20 nến D1 gần nhất, cao 3–12 ATR D1 (định nghĩa range của Trade Lab; tài liệu không cho số).
- Tín hiệu ở D1 và H4 (cùng hộp D1, báo cáo tách theo khung):
  - râu vượt biên hộp ≥ 0,1 ATR nhưng **đóng cửa quay lại trong hộp**, hoặc 1 nến đóng ngoài rồi nến kế đóng trở vào;
  - 5 nến trước đó tiến tới biên **chậm** (tổng quãng < 1,5 ATR);
  - nến phá không phải nến "rất mạnh" (thân < 1,5 ATR).
- Vào: lệnh market khi nến đóng trở vào. SL: sau râu nến phá sai + 0,2 ATR. TP: giữa hộp (biến thể: biên đối diện − 0,1 ATR,
  cần R:R ≥ 1,5). Đóng sau 10 nến nếu chưa chạm SL/TP.
- Hai biến thể chiều: hai phía (đúng tinh thần đánh biên range) và chỉ thuận EMA H4 (như đề xuất G trong ironman-capital.md).
- Như lệnh sóng: không qua học kinh nghiệm, suất riêng (`separate_groups`), tối đa 1 lệnh (`group_limits`).

**Quản lý chung:** lệnh xu hướng (ONE, A1) gồng như hiện tại; A2 có TP cố định + hết hạn; rủi ro tiền theo trạng thái ở trên.

## 8. Kế hoạch backtest (định trước; đã chạy 2026-12-09 → docs/reports/active-trading-backtest.md)
- **Dữ liệu:** nền M15 2016-10 → 2026-11 (10 năm, như các so sánh gần nhất trong CHANGELOG), kèm bảng từng năm 2020–2026.
- **Chia giai đoạn:** 2016-10 → 2021-06 và 2021-07 → 2026-11 (nửa sau gồm cả đi ngang 2021–2023 lẫn xu hướng 2024–2026).
- **Đo:** số lệnh, tỉ lệ thắng (Wilson 95%), E (R), PF, tổng R, max DD (R), số năm lỗ, E từng nửa. Mô phỏng tiền theo cấu hình
  live ($100 cent, rủi ro như bot) chỉ để xem; so sánh chính theo R (tiền bị méo bởi thứ tự lãi kép và chỗ lệnh).
- **Tiêu chí nhận (định trước):**
  - Thành phần mới: ≥ 30 lệnh, E > 0 ở **cả hai** nửa (đã tính spread và trượt giá), PF ≥ 1,2.
  - Gộp vào bot: tổng R ≥ bot gốc và max DD (R) ≤ 1,1 × gốc; hoặc giảm số năm lỗ mà tổng R giảm ≤ 10%.
  - Mỗi thành phần chỉ thử 1 bộ tham số chính + 1 kiểm tra độ nhạy.
- **Thứ tự chạy:**

  | # | Thử | So với | Bot |
  |---|---|---|---|
  | T0 | Đo, không đổi quy tắc: E lệnh ONE theo trạng thái môi trường; tỉ lệ phá giả theo Q1–Q4; E theo **lần phá thứ n** của cùng một vùng S/R | — | swing + scalp |
  | T1 | Rủi ro theo môi trường (× 1 / 1 / 0,5) | gốc | swing + scalp |
  | T2 | Q1–Q4 từng cái, áp khi ĐI NGANG (và áp mọi lúc để đối chiếu) | gốc | swing + scalp |
  | T3 | A2 fade phá giả D1/H4 (TP giữa hộp / biên đối diện; hai phía / thuận EMA): chạy riêng rồi gộp suất riêng | gốc | swing |
  | T4 | A1 hồi Fibo hợp lưu (SL Fibo kế tiếp / sau đáy nhịp): chạy riêng rồi gộp | gốc | swing + scalp |
  | T5 | Vào khi "vượt đỉnh mới sau nhịp hồi" thay cho vào ngay ở nến phá | gốc | swing + scalp |
  | T6 | Ichimoku (Tenkan/Kijun + mây + Chikou) thay EMA50/200 H4 làm bộ lọc chiều; Ichimoku D1/H4 đứng riêng | EMA, XAU-02, Donchian | swing |
  | T7 | Lệnh đảo chiều tại vùng mạnh với SL giữa mô hình, TP = chiều cao (R:R 2) | `one_swing_wave_tp` | swing |
  | T8 (thấp) | Camarilla L3/H3 fade + L4/H4 theo cú phá cho scalp (trước đó đo tỉ lệ ngày vàng nằm trọn trong S1–R1); Harmonic Gartley/Dơi thuận xu hướng; thoát khi biến động lắng (ATR/BB co lại) | gốc | scalp / swing |

- Thành phần nào đạt tiêu chí mới gộp vào "ONE-MT" đầy đủ rồi chạy lại toàn bộ. Bật live hay không do người dùng chốt.
