# CHANGELOG

Mọi thay đổi quy tắc vào/ra lệnh hoặc tham số phải ghi ở đây kèm lý do, và chạy lại backtest toàn bộ.

## 2026-11-23 — v0.1.0
- Khởi tạo: data (MT5 + cache CSV), structure, 4 setup (fvg_retest, sr_flip_retest, sweep_reversal,
  trendline_break_retest), MTF bias, risk, backtest, journal SQLite, báo cáo thống kê, live demo.
- Diễn giải bảo thủ cho các điểm mơ hồ của spec: xem CLAUDE.md mục 13.

## 2026-11-23 — v0.2.0
- Thêm giao diện web local (`python main.py web`): chart kiểu TradingView, phân tích đa khung, lệnh mở,
  điều khiển bot/kill switch, backtest, thống kê, sửa config, xem log.
- Thêm bộ lọc tin kinh tế Mỹ (ForexFactory, impact High): blackout ±30 phút và **quy tắc mới**
  `news.forecast_rule: block_against` — bỏ tín hiệu khi tổng chiều dự báo (forecast so với previous) của tin
  trong 24h tới ngược chiều lệnh. Lý do: người dùng yêu cầu dùng dự báo tin để quyết định vào lệnh.
  Journal ghi cột `news` (aligned/against/neutral/none) để đo hiệu quả bộ lọc trong báo cáo.
- `news_blackout_minutes`/`news_events` chuyển vào mục `news:` của config.

## 2026-11-23 — v0.3.0
- **Quản lý vốn (thay đổi quy tắc):** `risk.sizing: fixed_money`, mỗi lệnh rủi ro tối đa `risk_per_trade_money: 20` USD
  (lot làm tròn xuống), áp dụng cho cả backtest và live. Backtest vốn ban đầu `initial_equity: 1000`.
  Lý do: người dùng yêu cầu vốn 1000$, mỗi lệnh mất tối đa 20$. Kiểu cũ vẫn dùng được với `sizing: percent`.
- Kết quả backtest 2023-11-23 → 2026-11-23 sau thay đổi: 137 lệnh, +233.21$ (+23.3%), PF 1.14, max DD 25.8%.
  Số lệnh/R không đổi so với v0.2.0 (chỉ đổi khối lượng).
- Giao diện viết lại bằng React + TypeScript (Vite, Mantine, Recharts, Lightweight Charts) trong `frontend/`,
  build ra `web/static/dist`. Dashboard thống kê theo USD + R, bật/tắt biểu đồ, giới hạn số vùng vẽ trên chart.
- Tải lịch sử MT5 theo đoạn (`data.fetch_chunk_bars`) vì MT5 từ chối yêu cầu quá lớn.

## 2026-11-23 — v0.4.0 — Đổi phương pháp sang SMC + ICT (intraday)
Lý do: người dùng thấy lợi nhuận phương pháp cũ quá thấp (2025-01 → 2026-11: +3.3%, PF 1.03) và yêu cầu chuyển sang
thuần SMC kết hợp ICT, khung ngắn dưới D1. Code phương pháp cũ giữ nguyên, chỉ tắt (xem `enabled_setups`).
- Khung: bias H4 → setup M15 → vào lệnh M5. Bias `method: smc` = chiều lần phá cấu trúc H4 gần nhất (bỏ EMA/ADX/RSI).
- Setup mới: `sweep_mss_fvg` (quét PDH/PDL hoặc range London → MSS → hồi FVG) và `judas_swing`
  (trong killzone quét range phiên Á → MSS → hồi FVG). Lọc premium/discount theo dealing range H4.
- Giờ theo New York (tự theo DST): chỉ mở lệnh trong killzone London 02–05h & New York 07–10h,
  đóng hết lệnh lúc 16:00 NY (`management.flat_time`) → không giữ lệnh qua đêm/cuối tuần.
- TP1 = thanh khoản đối diện / cấu trúc M15 đầu tiên đạt R:R ≥ 2 (`tp1_mode: first_valid`); SL ngoài đáy/đỉnh cú quét.
- Giới hạn dữ liệu: MT5 mặc định 100.000 nến/khung → M5 chỉ có từ 2025-06-13.

## 2026-11-23 — v0.4.1 — Nới bộ lọc ICT (theo lựa chọn của người dùng)
Lý do: backtest v0.4.0 (2025-06-20 → 2026-11-23) chỉ có 3 lệnh. Đo phễu: 21 setup → 9 tín hiệu → 3 lệnh;
nghẽn ở số mức thanh khoản, yêu cầu nến xác nhận M5 và lọc premium/discount.
- Thêm thanh khoản cấu trúc cho sweep: swing M15 trong 12 giờ gần nhất và equal highs/lows (chênh ≤ 0.1 ATR).
- `trigger.types: [touch]`: nến M5 chạm FVG và đóng cửa chưa phá invalidation là vào (kiểu ICT, không cần nến xác nhận).
- `ict.premium_discount: false`.
- Quy ước đánh giá: tinh chỉnh trên 2025-06 → 2026-03, kiểm tra trên 2026-04 → 2026-11 (không chỉnh thêm sau khi xem).
- Kết quả v0.4.1 (2025-06-20 → 2026-11-23, vốn 1000$, rủi ro 20$/lệnh): 67 lệnh, +19.70$ (+2.0%), PF 1.02,
  winrate 37% (27–49%), max DD 17.3%. Giai đoạn chỉnh 06/2025–03/2026: 41 lệnh, +0.18R/lệnh, PF 1.32;
  giai đoạn kiểm tra 04–11/2026: 26 lệnh, −0.22R/lệnh, PF 0.69 → CHƯA có bằng chứng edge. judas_swing: 0 lệnh.

## 2026-11-23 — v0.5.0
- **SL (thay đổi quy tắc):** `risk.sl_anchor: zone` — SL sau mép xa của FVG (+0.2 ATR) thay vì sau đỉnh/đáy cú quét.
  Lý do: người dùng yêu cầu SL chặt hơn để tăng RR.
- **TP (thay đổi quy tắc):** `risk.tp1_mode: fixed_rr`, `tp1_rr: 2.0` — chốt 50% ở 2R cố định; runner chạy tới
  thanh khoản đối diện của setup / cấu trúc H4, trailing sau TP1.
- **Hòa vốn (quy tắc mới):** `management.breakeven_at_r: 1.0` — giá chạy thuận 1R thì dời SL mọi chân về giá vào
  (backtest áp dụng từ nến sau, live: nếu giá đã quay về sau giá vào thì đóng luôn).
- **Vào lệnh:** `trigger.types: [engulfing, pin_bar, mini_choch]` — chờ nến xác nhận M5 thay vì chạm FVG là vào.
- Kết quả (2025-06-20 → 2026-11-23, vốn 1000$, 20$/lệnh): 62 lệnh, +9.52$, PF 1.01, winrate 26% (17–38%),
  max DD 18.2%. Giai đoạn chỉnh 06/2025–03/2026: 45 lệnh, +0.20R, PF 1.41; giai đoạn kiểm tra 04–11/2026:
  17 lệnh, −0.52R, PF 0.29 → không cải thiện so với v0.4.1, vẫn CHƯA có edge. Hòa vốn cứu 10 lệnh (0R thay vì −1R).

## 2026-11-23 — v0.6.0
- **Phương pháp mới (thay hoàn toàn ICT intraday):** setup `range_breakout` — xu hướng H4 (cấu trúc SMC),
  range tích lũy H1 (≥12 nến, cao ≤ 3 ATR) bị phá bằng nến thân ≥ 0.8 ATR cùng chiều H4; vào lệnh khi giá hồi về
  FVG / order block của sóng phá (lần chạm đầu, hết hạn sau 24 nến H1), xác nhận nến engulfing/pin/CHoCH ở M15 hoặc M5
  (`timeframes.confirm`, khung nào xác nhận trước). Lý do: người dùng yêu cầu breakout thuận xu hướng H1/H4 + điểm vào SMC/ICT.
- Invalidation = thấp hơn giữa mép xa vùng và giữa range; mục tiêu runner = measured move 1× chiều cao range.
- **Giữ lệnh qua đêm:** `management.flat_weekday: 4` — chỉ đóng hết lệnh 16:00 NY thứ Sáu (ngày giao dịch bắt đầu
  `sessions.trading_day_start: 17:00`); bỏ giới hạn killzone (`risk.entry_sessions: []`). Trail/invalidation theo H1.
- Kết quả (2023-11-22 → 2026-11-23, vốn 1000$, 20$/lệnh, tham số chọn trước, chưa tối ưu): 373 lệnh, +105.22$ (+10.5%),
  PF 1.03, winrate 28% (24–33%), expectancy +0.015R, max DD 33.5%. Nửa đầu (11/2023–05/2025): 190 lệnh −0.00R;
  nửa sau (05/2025–11/2026): 183 lệnh +0.03R → ổn định giữa hai nửa nhưng gần hòa vốn, CHƯA có edge rõ ràng.

## 2026-11-23 — v0.7.0
- Thêm module `playbook/` + `playbook.yaml` + lệnh `python main.py playbook`: backtest 12 phương pháp XAU Playbook
  (docs/knowledge/tradecoinunderground.md; bỏ XAU-07 vì không kiểm chứng được). Không đổi bot live.
  Khớp lệnh trên M5 bid/ask (market/limit/stop, lệnh chờ hết hạn/hủy, SL trước TP, nến khớp lệnh chờ chỉ xét SL,
  hòa vốn, chốt một phần, thoát theo giờ/sự kiện), rủi ro 20$/lệnh, vốn 1000$, khung lớn gộp từ M5 theo giờ UTC.
- Kết quả 2024-03-01 → 2026-11-21 (giai đoạn vàng tăng mạnh; chưa tối ưu tham số):
  | Phương pháp | Lệnh | WR | E (R) | PF | Lãi $ | Max DD |
  |---|---|---|---|---|---|---|
  | XAU-01 Hồi EMA21 H1 | 248 | 33% | −0.016 | 0.98 | −50 | 34.6% |
  | XAU-02 MACD/EMA200 H4 | 47 | 49% | +0.467 | 1.91 | +366 | 7.8% |
  | XAU-03 Bollinger H1 | 279 | 52% | −0.038 | 0.92 | −209 | 39.7% |
  | XAU-04 Pivot + Stoch M15 | 3 | — | — | — | +6 | — |
  | XAU-05 Phá hộp Á (stop) | 320 | 42% | +0.252 | 1.43 | +1433 | 18.2% |
  | XAU-06 Phá hộp London | 7771 | 44% | −0.138 | 0.76 | −21206 | cháy |
  | XAU-08 NY open + FVG | 366 | 30% | +0.014 | 1.02 | +82 | 26.6% |
  | XAU-09 Á/London + FVG | 328 | 28% | −0.035 | 0.94 | −224 | 44.4% |
  | XAU-10 EMA9 thuận D1 | 993 | 42% | +0.057 | 1.10 | +1118 | 33.4% |
  | XAU-11 Stoch thuận D1 | 818 | 45% | +0.110 | 1.20 | +1748 | 37.0% |
  | XAU-12 Donchian 55/20 D1 | 8 | 75% | +4.566 | 19.3 | +537 | 1.6% |
  | XAU-13 BOS + Fib + FVG | 151 | 35% | +0.052 | 1.09 | +158 | 24.8% |
- Ứng viên: XAU-05 (E dương cả 3 năm +0.24/+0.28/+0.23R, nhưng BUY +0.33R vs SELL +0.08R), XAU-11 (dương cả hai
  chiều, 2024 chỉ +0.03R), XAU-02 (ít lệnh). Cần kiểm tra trên giai đoạn dài hơn / thị trường giảm trước khi tin.

## 2026-11-23 — v0.7.1
- `playbook` chạy được trên khung gốc M15 (`--base M15 --data cache/XAUUSD_M15_long.csv`); tải M15 từ MT5 về tới
  2015-01. Kiểm chứng: cùng giai đoạn 2024–2026, nền M15 cho kết quả gần như nền M5 (XAU-05 +0.242R vs +0.252R).
- Kết quả 2015-04-01 → 2026-11-21 (11.6 năm, gồm giai đoạn vàng đi ngang/giảm):
  | Phương pháp | Lệnh | WR | E (R) | PF | Năm dương |
  |---|---|---|---|---|---|
  | XAU-02 MACD/EMA200 H4 | 206 | 40% | **+0.192** | 1.32 | 9/12 |
  | XAU-12 Donchian 55/20 D1 | 49 | 39% | **+0.855** | 2.72 | 7/12 (2025 chiếm ~2/3 tổng R) |
  | XAU-05 Phá hộp Á | 1635 | 35% | +0.041 | 1.06 | 6/12, DD 57% |
  | XAU-01 / 03 / 04 / 06 / 10 / 11 / 13 | — | — | âm | < 1 | — |
- Kết luận: XAU-10, XAU-11 (và XAU-05 phần lớn) chỉ lãi nhờ đợt tăng 2024–2026. XAU-02 là ứng viên bền nhất:
  lãi cả nửa đầu (+0.16R) lẫn nửa sau (+0.21R); BUY +0.35R, SELL −0.03R.

## 2026-11-23 — kiểm tra 2026 (01-01 → 11-21, nền M5)
- Lãi: XAU-11 265 lệnh +0.156R PF 1.29 +788$ (DD 17%); XAU-05 85 lệnh +0.234R PF 1.40 +291$ (DD 10%);
  XAU-13 58 lệnh +0.234R PF 1.49 +265$; bot hiện tại (range_breakout) 93 lệnh +0.086R PF 1.18 +153$ (DD 29%);
  XAU-02 14 lệnh +7$; XAU-12 4 lệnh +17$.
- Lỗ: XAU-01 −397$, XAU-03 −401$, XAU-06 cháy, XAU-08 −38$, XAU-09 −27$, XAU-10 −88$; XAU-04 không có lệnh.
- Lưu ý: 2026 là năm vàng tăng mạnh (3500 → 5600); trên 11.6 năm XAU-11 và XAU-13 âm.

## 2026-11-23 — v0.8.0
- **Biến thể gồng lệnh theo cấu trúc** (`playbook.yaml: variants`, `--variant hold_h1|hold_h4|hold_d1`): bỏ TP cố định,
  SL dời theo đỉnh/đáy swing (3 nến trái/phải) của khung H1/H4/D1 xác nhận SAU lúc vào lệnh, lùi 0.2 ATR, chỉ siết
  một chiều. Lý do: người dùng muốn dùng đỉnh/đáy làm hỗ trợ cứng để gồng lệnh dài.
- 12 năm (2015-04 → 2026-11, nền M15), hold_h4 so với TP cố định:
  | Phương pháp | TP cố định E / PF | Gồng H4 E / PF | Gồng H4 lệnh, DD, năm dương |
  |---|---|---|---|
  | XAU-01 | −0.008 / 0.99 | **+0.200 / 1.25** | 765, 47%, 8/12 |
  | XAU-02 | +0.192 / 1.32 | **+0.250 / 1.52** | 223, 13%, 8/12 |
  | XAU-05 | +0.041 / 1.06 | **+0.218 / 1.32** | 1298, 43%, 8/12 |
  | XAU-10 | −0.042 / 0.93 | **+0.193 / 1.22** | 1635, 61%, 7/12 |
  | XAU-11 | −0.050 / 0.92 | +0.099 / 1.12 | 1782, 108%, 6/12 |
  hold_h1 yếu hơn; hold_d1 E cao hơn nhưng DD lớn hơn. XAU-13 không đổi (thoát theo phá cấu trúc/96 nến).
  Lãi chủ yếu từ BUY (XAU-02 BUY +0.48R, SELL −0.06R; XAU-05 BUY +0.28R, SELL +0.09R).
- 2026 (nền M5) gồng H4: XAU-05 72 lệnh +0.61R PF 2.02 +740$ DD 10%; XAU-11 117 lệnh +0.53R +1216$ DD 23%;
  XAU-10 112 lệnh +0.65R +1431$ DD 38%; XAU-01 +213$; XAU-02 +69$.
- Lưu ý chọn lọc: đã thử 3 biến thể × 6 phương pháp trên cùng dữ liệu; hiệu ứng nhất quán (H4 cải thiện gần hết) nên
  đáng tin hơn một kết quả đơn lẻ, nhưng vẫn cần forward test.

## 2026-11-23 — v0.8.1
- Thêm phương pháp trendline đa khung (`playbook/trendlines.py`, `methods_trendline.py`): trendline nối 2 đáy/đỉnh swing
  đã xác nhận (đúng độ dốc, không bị đóng cửa xuyên), chiều theo trendline H4, điểm vào theo trendline H1.
  `tl_bounce` = bật trendline H1; `tl_retest` = phá trendline sóng hồi H1 + retest. Lý do: người dùng yêu cầu thử trendline.
- Kết quả 12 năm (nền M15): TP 2R đều âm (bounce −0.065R PF 0.91; retest −0.093R PF 0.87).
  Gồng H4: bounce 1191 lệnh +0.131R PF 1.15, 7/12 năm dương, DD 168R; retest 940 lệnh +0.244R PF 1.27, 6/12 năm,
  DD 132R, WR 11%. 2026 (M5) gồng H4: bounce +0.477R +870$; retest −0.565R −752$.
- Kết luận: không tốt hơn XAU-02/XAU-05 gồng H4 (DD 13R / 43%); drawdown quá sâu, kết quả theo năm thất thường.

## 2026-11-23 — v0.8.2
- Trendline yêu cầu ≥ 3 đỉnh/đáy chạm (dung sai 0.3 ATR, không bị xuyên) + phát hiện kênh giá song song (≥ 2 điểm chạm
  phía đối diện); thêm `tl_bounce_channel`, `tl_retest_channel` (`require_channel: true`); `playbook.yaml` hỗ trợ `fn`
  để dùng lại hàm với tham số riêng. Lý do: người dùng yêu cầu trendline 3 đỉnh/3 đáy, ưu tiên kênh giá.
- 12 năm (nền M15): TP 2R đều âm (−0.04 … −0.14R). Gồng H4: TL-1 455 lệnh +0.292R PF 1.34 (DD 178%);
  TL-1K (kênh) 129 lệnh +0.770R PF 1.93 nhưng nửa đầu +1.95R / nửa sau −0.26R; TL-2 +0.146R; TL-2K 59 lệnh +0.157R.
  2026 (M5) gồng H4: TL-1 32 lệnh +0.754R +435$; các biến thể khác âm.
- Kết luận: 3 chạm cải thiện TL-1, kênh giá làm ít lệnh và kết quả phụ thuộc vài lệnh rất lớn, không ổn định giữa hai
  nửa giai đoạn → chưa thay XAU-02/XAU-05 gồng H4.

## 2026-11-23 — v0.8.3
- Trendline chỉ vẽ trên H4 (3 chạm), chiều lệnh theo chính trendline; vào lệnh tại trendline H4, xác nhận bằng nến H4
  hoặc H1 (`line_tf`, `tf`, `trend_tf: null`). Mục `tl4_*` trong playbook.yaml (dùng YAML anchor cho tham số chung).
  Lý do: người dùng chỉ tin trendline từ H4 trở lên, chỉ backtest 2025 → nay.
- 2025-01-01 → 2026-11-21 (nền M5):
  | Phương pháp | TP 2R: lệnh, E, lãi | Gồng H4: lệnh, E, PF, lãi, DD |
  |---|---|---|
  | TL4-1 bật TL H4, nến H4 | 58, −0.28R, −284$ | 47, +0.26R, 1.35, +264$, 17% |
  | TL4-1H bật TL H4, nến H1 | 68, −0.04R, −48$ | 53, **+0.85R, 2.12, +909$, 14%** |
  | TL4-2 phá + retest, nến H4 | 39, **+0.23R, +165$** | 35, +0.15R, 1.21, +78$, 16% |
  | TL4-2H phá + retest, nến H1 | 39, −0.08R, −59$ | 38, +0.39R, 1.45, +254$, 31% |
  | XAU-02 (so sánh) | 32, +0.41R, +199$ | 29, +0.39R, 1.82, +194$, 12% |
  | XAU-05 (so sánh) | 202, +0.26R, +876$ | 160, +0.76R, 2.34, +2181$, 17% |
- TL4-1H gồng H4: BUY +0.91R, SELL +0.77R, nhưng 3 lệnh lớn nhất (+18.6/+25.4/+27.5R) chiếm hơn toàn bộ lãi.

## 2026-11-23 — v0.9.0
- **Kiến thức mẫu hình** từ 9 ảnh người dùng: `docs/knowledge/chart-patterns.md` (cờ/nêm, tam giác, neckline, kênh,
  hộp; trendline là vùng; mục tiêu measured move).
- **Nhận diện mẫu hình** `playbook/patterns.py` (H4 + D1, trendline vùng ± 0.3 ATR): flag, channel_break,
  triangle_break, broadening_break, neckline_break (≥ 3 chạm), channel_bounce. Thoát lệnh: gồng H4 (người dùng chọn).
- **Rút kinh nghiệm** `playbook/learning.py` (`learning` trong playbook.yaml): mọi tín hiệu được trade nháp; chỉ vào lệnh
  thật với loại tín hiệu@khung có ≥ 5 kết quả nháp đã đóng trước đó và trung bình 20 kết quả gần nhất > 0R. Tất định,
  không nhìn trước, lý do từ chối ghi journal (`learning_insufficient`, `learning_negative`). Lý do: mục tiêu của người
  dùng là bot vừa trade vừa rút kinh nghiệm.
- Kết quả 2025-01-01 → 2026-11-21 (nền M5, gồng H4):
  | Cấu hình | Lệnh | E | PF | Lãi | DD |
  |---|---|---|---|---|---|
  | Không học, tối đa 1 lệnh | 107 | +0.320R | 1.70 | +544$ | 12.7% |
  | Có học, tối đa 1 lệnh | 98 | +0.333R | 1.73 | +466$ | 12.2% |
  | Không học, tối đa 3 lệnh | 263 | +0.307R | 1.64 | +1412$ | 33.7% |
  | Có học, tối đa 3 lệnh | 202 | +0.334R | 1.66 | +1178$ | 24.7% |
  Kinh nghiệm nháp (từ 11/2023): neckline_break H4 +0.47R, triangle_break H4 +0.33R, channel_break H4 +0.26R,
  flag +0.14…0.26R; âm: channel_bounce, triangle/channel_break D1, broadening.

## 2026-11-23 — v0.10.0
- Thêm module `feeds/` + mục `feeds` trong config + lệnh `python main.py feeds [--backfill] [--media] [--watch]`:
  đọc channel Telegram công khai qua t.me/s/<channel> (không cần đăng nhập), lưu bài vào journal/feeds.db, tải ảnh vào
  data/telegram/<channel>/. Lấy lịch sử bằng cách lùi trang (`?before=`), theo dõi bài mới mỗi `poll_minutes`.
  Lý do: người dùng muốn bot học từ nhận định dài hạn của channel MJCapitalChannel (cả bài cũ và bài mới).
- Chưa có: ghi nhãn nhận định và kiểm chứng với giá thật (bước sau).

## 2026-11-23 — v0.10.1
- Lấy toàn bộ lịch sử MJCapitalChannel: 5.932 bài (07/2022 → nay); lọc chủ đề vàng/bạc/dầu (`feeds.topics`,
  `feeds/topics.py`): 274 bài, 162 ảnh. Ảnh chỉ đọc tạm rồi xoá (người dùng không cần lưu).
- Ghi nhãn 274 bài (bảng `calls` trong journal/feeds.db): 103 bài phân tích thật, XAUUSD 52 bài có hướng.
- Kiểm chứng `feeds/verify.py` (giá tham chiếu = giá mở H1 đầu tiên sau giờ đăng; mốc 1d/1w/1m/3m; mục tiêu vs vô hiệu):
  XAUUSD đúng hướng 51/59/65/67% so với mức nền cùng thời điểm 52/56/65/69% → chưa có lợi thế về hướng; không dùng
  làm bộ lọc. Kiến thức cách vẽ/phân tích: docs/knowledge/mj-capital.md.

## 2026-11-23 — v0.11.0 — PHƯƠNG PHÁP DUY NHẤT
- `playbook/methods_unified.py` + mục `unified` trong playbook.yaml: **phá cấu trúc H4 theo xu hướng, gồng theo
  đỉnh/đáy H4, có học kinh nghiệm**. Lý do: người dùng muốn một phương pháp duy nhất dựa trên toàn bộ kiến thức đã nạp.
  - Chiều: close & EMA50 > EMA200 trên H4 → chỉ BUY; ngược lại chỉ SELL (từ XAU-02).
  - Điểm vào: nến H4 đóng cửa phá cạnh mẫu hình dạng vùng: cờ, tam giác, kênh, neckline (chart-patterns.md,
    mj-capital.md); SL lùi vào trong cạnh 1 ATR; thoát: SL dời theo đỉnh/đáy H4 (hold_h4), không TP cố định.
  - Học: chỉ vào lệnh với loại mẫu hình có ≥ 5 kết quả nháp và trung bình 20 kết quả gần nhất > 0R. Tối đa 2 lệnh.
- Chọn cấu hình bằng thử bật/tắt thành phần trên 12 năm (2015-04 → 2026-11, nền M15), tiêu chí định trước
  R/năm ÷ max DD (R):
  | Tổ hợp | R/năm | DD (R) | Tỉ số | Năm dương | Năm tệ nhất |
  |---|---|---|---|---|---|
  | E1 mẫu hình | +14.3 | 89.8 | 0.16 | 8/12 | −30 |
  | E2 + xu hướng | +14.3 | 63.2 | 0.23 | 7/12 | −19 |
  | **E3 + xu hướng + học (chọn)** | +13.4 | **26.8** | **0.50** | 6/12 | −15 |
  | E4 hộp Á + xu hướng | +23.9 | 54.6 | 0.44 | 7/12 | −36 |
  | E5 mẫu hình + hộp Á + xu hướng + học | +19.0 | 48.6 | 0.39 | 7/12 | −28 |
  | E6 mẫu hình + hộp Á + học | +19.5 | 52.6 | 0.37 | 8/12 | −8 |
  | E7 mẫu hình + hộp Á + xu hướng | +25.2 | 68.2 | 0.37 | 7/12 | −33 |
- E3 12 năm: 311 lệnh, +0.500R, PF 1.93, nửa đầu +0.42R / nửa sau +0.57R; BUY +0.94R, SELL −0.17R.
  2025-01 → 2026-11 (nền M5): 79 lệnh, +1.198R, PF 4.05, +1674$, DD 9.3%; BUY +1.48R, SELL +0.62R;
  bỏ 5 lệnh lớn nhất vẫn +45R. Lưu ý: chọn trên cùng dữ liệu đã thử nhiều lần → cần forward test demo.

## 2026-11-23 — v0.11.1
- Bộ lọc hướng từ nhận định channel (`playbook/bias.py`; chỉ dùng HƯỚNG, không dùng mục tiêu — theo người dùng):
  `strict` (chỉ cùng hướng) / `block_against` (chặn ngược hướng); thêm `channel_bias` vào phương pháp ONE:
  **block_against, nhận định còn hiệu lực 60 ngày**.
- So sánh 8 phương pháp × 5 cách lọc (2024-04 → 2026-11, nền M5, gồng H4), xếp theo tổng R ÷ max DD (R):
  ONE đứng đầu ở mọi cách lọc (11.2–20.5; phương pháp thứ hai XAU-05 ≤ 7.6). ONE: không lọc 103 lệnh +94.7R DD 7.5R
  (12.6); block_against 60d 71 lệnh +76.8R DD 5.1R (14.9); strict 30d 41 lệnh +61.5R DD 3.0R (20.5, quá ít lệnh).
- ONE (có lọc) 2024-04 → 2026-11: 71 lệnh, +1.082R, PF 3.64, +1373$, DD 8.2% (nửa đầu +0.14R / nửa sau +1.90R);
  2025-01 → 2026-11: 53 lệnh, +1.352R, PF 4.40, +1277$, DD 8.9%.

## 2026-11-23 — v0.12.0 — HAI BOT ONE CHẠY SONG SONG TRÊN DEMO
- Bản mô tả phương pháp: `docs/methods/ONE.md` (điều kiện vào lệnh, SL, gồng lệnh, 2 bot, lý do từ chối, ví dụ chart).
- Chart lý do cho từng lệnh (`playbook/chart_svg.py`, SVG thuần): nến khung mẫu hình, cạnh trendline, vào/SL/mục tiêu
  tham khảo/thoát; lưu ở journal/charts/, cột `chart` trong bảng trades; xem qua `/api/charts/{mode}/{id}`.
- Backtest bổ sung: rủi ro % equity (lãi kép), giới hạn lệnh/ngày (`playbook/portfolio.py`), chế độ trong ngày
  (không vào sau 15:30 NY, đóng 16:30 NY), gồng theo khung của chính mẫu hình (`variants.hold_tf`).
- Hai bot (`bots` trong config, `python main.py bot --name swing|day [--dry-run]`, `execution/one_bot.py`,
  `playbook/live_engine.py` dùng đúng code backtest; nến khung lớn chưa đóng bị loại):
  - swing: ONE H4, tối đa 5 lệnh cùng lúc (nhồi lệnh khi có tín hiệu đạt chuẩn), 5% equity/lệnh, magic 20261124.
  - day: ONE M15 + H1, tối đa 10 lệnh/ngày, 5 lệnh cùng lúc, đóng 16:30 NY, 5% equity/lệnh, magic 20261125.
  Lý do: người dùng yêu cầu 2 bot (trong ngày + swing) chạy song song trên tài khoản demo, rủi ro 5%/lệnh.
- Backtest 2025-01 → 2026-11 (nền M5, vốn 1000$, 5%/lệnh lãi kép): swing 76 lệnh +1.28R PF 4.03 DD 26%;
  day M15+H1 721 lệnh +0.25R PF 1.52 DD 77%; day chỉ M15 DD 76%; day chỉ H1 211 lệnh +0.32R PF 1.94 DD 29%.
- Web: nút bật/tắt từng bot, nguồn dữ liệu theo bot, cột Chart ở Lịch sử lệnh, log từng bot.
- Đã chạy dry-run cả 2 bot với MT5 demo, rồi khởi động thật lúc 2026-11-23 10:30 UTC (equity demo 100.000$).

## 2026-11-23 — v0.12.1
- `docs/DEPLOY.md`, `start_all.bat`, lệnh `history` / `start-bots`, xuất/nhập nhãn channel (`feeds --export-calls/--import-calls`).
- **Sửa lỗi bot trong ngày:** nhiều thứ Sáu sàn đóng vàng sớm (nến cuối 15:55 NY) nên giờ đóng 16:30 NY rơi sau giờ
  đóng sàn → lệnh bị giữ qua cuối tuần, dính gap (có lệnh −3.3R). Thêm `intraday.friday`: thứ Sáu không vào sau
  14:30 NY, đóng lúc 15:30 NY. Áp dụng cho cả backtest và live (cùng code).
- Rủi ro năm 2026 (01-01 → 11-21, nền M5, vốn 1000$, 5%/lệnh lãi kép), sau khi sửa:
  | Bot | Lệnh | Vốn cuối | Max DD | Chuỗi thua | Ngày tệ nhất | Monte Carlo DD 95% xấu | P(DD ≥ 50%) |
  |---|---|---|---|---|---|---|---|
  | Swing (H4) | 44 | 3.972$ | 22.3% | 6 | −10.0% | 32% | 0% |
  | Trong ngày M15+H1 | 333 | 4.191$ | 63.6% | 19 | −25.4% | 74% | 79% |
  | Trong ngày chỉ H1 | 102 | 2.509$ | 28.4% | 5 | −10.0% | 44% | 1% |

## 2026-11-23 — v0.12.2
- Bot trong ngày (`one_day`): rủi ro 5% → **3%/lệnh**, tối đa **3 lệnh cùng lúc** (trước 5), giữ tối đa 10 lệnh/ngày.
  Lý do: người dùng hạ rủi ro sau khi xem drawdown backtest 2026 (63.6%).
- Năm 2026 (nền M5, vốn 1000$, lãi kép): 307 lệnh, +0.229R, PF 1.45, vốn → 3.769$, max DD 39.8% (trước 63.6%),
  chuỗi thua 19, ngày tệ nhất −14.0%, tháng tệ nhất −17.0%, rủi ro mở cùng lúc tối đa 9%;
  Monte Carlo DD trung vị 37%, 95% xấu nhất 52%, P(DD ≥ 50%) 7% (trước 79%).

## 2026-11-25 — v0.13.0 — Giao diện mới
- Thiết kế lại toàn bộ giao diện theo các app giao dịch phổ biến (TradingView, MT5, 3Commas/Pionex), chỉ cho máy tính,
  nền tối: menu icon bên trái (Tổng quan, Biểu đồ, Lệnh, Tín hiệu, Thống kê, Backtest, Log, Cấu hình); thanh trên có
  giá bid/ask và tài khoản kiểu MT5 (balance, equity, lãi thả nổi, margin level), tin sắp tới, kill switch.
- Tổng quan: thẻ từng bot (trạng thái/nhịp, lãi hôm nay, tổng, thả nổi, lệnh mở/giới hạn, tỉ lệ thắng, tín hiệu gần
  nhất, kinh nghiệm trade nháp từng loại mẫu hình), bảng lệnh đang mở kiểu MT5, dòng tín hiệu mới của mọi bot, tin tức.
- Mọi vùng kéo đổi kích thước được (`components/layout/Split.tsx`, nhớ kích thước, nhấp đúp về mặc định).
- Bấm một lệnh (đang mở hoặc đã đóng) → khung chi tiết với chart lý do vào lệnh + lý do + thông số.
- Backend: `/api/bots/summary`, `/api/leg-charts/{mode}/{ticket}`, lệnh mở theo magic của từng bot, thêm trường tài
  khoản (margin, margin level, lãi thả nổi, đòn bẩy). Bỏ panel phân tích của phương pháp cũ.
- Khung chi tiết lệnh hiện SL (ban đầu / hiện tại nếu đã dời), TP và mục tiêu tham khảo (measured move) kèm số tiền
  lời/lỗ nếu giá chạm (`web/services/levels.py`; lệnh đóng suy giá trị hợp đồng từ chính lãi/lỗ thực tế). Bảng
  trades lưu thêm cột `meta` (mục tiêu, khung, loại mẫu hình).
- Mỗi tín hiệu có khung chi tiết: lý do vào lệnh, kết quả (vào lệnh / bị bỏ vì sao), chart lý do. Tín hiệu đã vào lệnh
  dùng chart của lệnh; tín hiệu bị bỏ được vẽ theo yêu cầu (`web/services/signal_chart.py`, `/api/signal-charts/...`)
  từ nến M15 gộp lên khung mẫu hình. Bảng signals lưu thêm `meta` (cạnh mẫu hình, mục tiêu, khoảng SL) — tín hiệu cũ
  trước bản này không có nên không vẽ được chart. Thêm `restart_web.bat`.

## 2026-11-25 — v0.13.1
- **Tắt bộ lọc hướng channel** (`unified.channel_bias: null`, áp dụng cả 2 bot; đã khởi động lại bot). Lý do: người
  dùng muốn MJ Capital chỉ là nguồn học cách vẽ/phân tích. So sánh trước đó (ONE, 2024-04 → 2026-11): không lọc
  103 lệnh +94.7R DD 7.5R; có lọc 71 lệnh +76.8R DD 5.1R. Code bộ lọc giữ lại (`playbook/bias.py`), bật lại bằng config.
- Nạp kiến thức channel IRONMAN CAPITAL (`docs/knowledge/ironman-capital.md`, `feeds` thêm 66 bài): bẫy phá vỡ
  (trap) + checklist, quản lý vốn, rủi ro sàn (râu spike 28/11/2025, off-quotes), điều khoản FTMO; danh sách quy tắc
  đề xuất để backtest (B–G, A, S1, S3, S5). Chưa thay đổi quy tắc bot.

## 2026-11-25 — v0.14.0 — Chia vốn 2 bot
- Xoá toàn bộ lịch sử backtest cũ (journal/backtest.db, chart backtest) theo yêu cầu; journal live giữ nguyên.
- `capital_share`: mỗi bot dùng 1/2 tài khoản như tài khoản riêng (live: 50% equity ban đầu + lãi/lỗ của chính bot).
  Swing: 10% phần vốn/lệnh, tối đa 3 lệnh. Scalp (bot trong ngày cũ): 5% phần vốn/lệnh, tối đa 10 lệnh/ngày,
  3 lệnh cùng lúc. Thêm biến thể so sánh `one_scalp_m5` (mẫu hình M5, chỉ backtest).
- Backtest 2026-01-01 → 2026-11-22 (nền M5, mỗi bot 500$, lãi kép):
  | Cấu hình | Lệnh | Thắng | E | Vốn cuối | Max DD | Chuỗi thua | MC P(DD≥50%) |
  |---|---|---|---|---|---|---|---|
  | Swing H4 10% | 47 | 49% | +0.856R | 4.065$ (+713%) | 46.1% | 8 | 8% |
  | Scalp M15+H1 5% | 435 | 38% | +0.193R | 2.387$ (+377%) | 76.8% | 19 | 93% |
  | Scalp M5 5% | 668 | 29% | −0.047R | 7$ (−99%) | 99.7% | 23 | 100% |
  | Gộp swing + scalp M15+H1 (1000$) | — | — | — | 6.452$ (+545%) | 45.0% | — | — |
  | Gộp swing + scalp M5 (1000$) | — | — | — | 4.072$ (+307%) | 69.8% | — | — |

## 2026-11-25 — v0.15.0 — Chỉ giao dịch khung H1 trở lên
- Thử xác định xu hướng bằng cấu trúc (CHoCH/BOS + trendline khung lớn, `trend_filter.method: structure`,
  playbook/trend_structure.py) thay EMA: kém EMA ở mọi cấu hình (2026 và dài hạn) → giữ EMA, code để so sánh.
- Thử setup "phá có lực + cấu trúc khung lớn + retest + nến xác nhận" (`triggers: [retest]`, playbook/retest.py):
  2026 không cải thiện (scalp âm, swing mẫu quá nhỏ) → không bật.
- Bot scalp bỏ mẫu hình M15, chỉ còn H1 (theo yêu cầu người dùng). Backtest 2026-01-01 → 2026-11-23 (500$, 5%/lệnh):
  | Cấu hình | Lệnh | Thắng | E | Vốn cuối | Max DD | Chuỗi thua | MC P(DD≥50%) |
  |---|---|---|---|---|---|---|---|
  | Scalp M15+H1 (cũ) | 435 | 38% | +0.193R | 2.387$ | 76.8% | 19 | 93% |
  | Scalp H1 | 149 | 48% | +0.207R | 1.525$ | 32.2% | 5 | 8% |
  | Gộp swing + scalp H1 (1000$) | — | — | — | 5.590$ (+459%) | 42.7% | — | — |
- Bot scalp giữ lệnh qua đêm, chỉ đóng hết 15:30 NY thứ Sáu (`weekend`, theo yêu cầu người dùng; lý do: lệnh vào
  phiên NY bị đóng 16:30 sau ~4,5 giờ, ~90% đóng theo giờ). Bản cũ giữ làm `one_day_intraday`. Backtest 2026 (500$, 5%):
  | Cấu hình | Lệnh | E | Vốn cuối | Max DD | Chuỗi thua | MC P(DD≥50%) | Tháng lỗ |
  |---|---|---|---|---|---|---|---|
  | Đóng trong ngày (cũ) | 149 | +0.207R | 1.525$ | 32.2% | 5 | 8% | 4/11 |
  | Giữ qua đêm | 159 | +0.245R | 1.479$ | 54.9% | 7 | 39% | 5/11 |- `patterns.tf_hours`: giới hạn giờ vào lệnh theo khung mẫu hình. Thử `one_day_ny_m15` (H1 cả ngày + M15 chỉ 07:00–16:00 NY),
  backtest 2026 (500$, 5%): giữ qua đêm 248 lệnh +0.251R, 1.668$, DD 65.9%, MC P(DD≥50%) 83%, tháng lỗ 3/11;
  đóng trong ngày 263 lệnh +0.171R, 1.431$, DD 57.3%. M15 NY sáng giữ qua đêm +0.41R/64 lệnh. Chưa bật cho bot.- Thử đóng lệnh lai theo phiên (`session_exit`: Á đóng 16:30 cùng ngày, London/NY giữ tới hôm sau/cuối tuần) — 2026:
  H1 lai cuối tuần 1.619$, DD 44.6%; lai hôm sau 1.593$, DD 45.5%; H1 + M15 NY lai DD 68–69%.
- **Chốt (người dùng): giữ phương án DD thấp nhất** — bot scalp H1, đóng hết 16:30 NY mỗi ngày (DD 32.2%).
  Các phương án khác lưu làm so sánh: `one_day_weekend`, `one_day_hybrid`, `one_day_ny_m15`.

## 2026-11-25 — v0.16.0 — Lọc theo vùng hỗ trợ/kháng cự cứng
- `playbook/sr_zones.py`: vùng S/R từ cụm swing (≥ 2 chạm, gom trong 0.5 ATR) của W1/D1/H4, hết hiệu lực sau `max_age`
  nến kể từ lần chạm cuối; vai trò theo vị trí giá (vùng vỡ tự đổi vai). 4 cách dùng: `room` (lọc khoảng trống tới vùng
  cản), `break_bonus` (`Order.risk_scale`), `take_partial` (variant `keep_partial`), setup `zone_bounce`.
- Backtest 2026: chỉ `room` có ích; thưởng phá vùng không tác dụng, chốt một phần làm kém đi, bật vùng âm (swing −0.59R,
  scalp −0.14R). Vùng không giới hạn tuổi quá dày (chặn 75–90% lệnh) → thêm `max_age`.
- Chốt (người dùng): scalp lọc 0.5R theo vùng D1 (tuổi 120 nến) + H4 (180 nến); swing chỉ lọc theo vùng W1 (26 tuần,
  lookback 52 để vừa cửa sổ live 400 ngày) + D1 (120 ngày). Backtest 2026 (mỗi bot 500$):
  | Bot | Lệnh | Thắng | E | Vốn cuối | Max DD | Tháng lỗ | MC P(DD≥50%) |
  |---|---|---|---|---|---|---|---|
  | Swing không lọc (cũ) | 47 | 49% | +0.856R | 4.065$ | 46.1% | 3/11 | 8% |
  | Swing lọc W1+D1 | 28 | 57% | +1.121R | 3.212$ | 18.9% | 1/11 | 0% |
  | Scalp không lọc (cũ) | 149 | 48% | +0.207R | 1.525$ | 32.2% | 4/11 | 8% |
  | Scalp lọc D1+H4 | 36 | 69% | +0.886R | 1.913$ | 11.1% | 1/11 | 0% |
  | Gộp (1000$) cũ → mới | — | — | — | 5.590$ → 5.125$ | 42.7% → 16.2% | 2/11 → 1/11 | — |
  So sánh: swing chỉ W1 (52 tuần) 44 lệnh +1.01R, 5.884$, DD 34.6%. Chọn tham số trên chính dữ liệu 2026 → cần
  kiểm chứng ngoài mẫu (2024–2025) và forward test.

## 2026-11-25 — v0.17.0 — Swing H2 + H4
- Thêm khung H2 và M30 (core/timeframes.py, playbook/runner.py HIGHER; gồng SL `hold_tf` thêm M30, H2).
- Backtest 2026 (500$, cùng lọc S/R): swing H2+H4 48 lệnh +1.011R, 9.951$, DD 30.0%, MC P(DD≥50%) 2%, tháng lỗ 3/11
  (H4 cũ: 28 lệnh, 3.212$, DD 18.9%); swing H1+H2+H4 DD 71% → bỏ; scalp M30+H1 (M30 +0.02R) và M15+M30+H1 kém H1 → giữ H1.
- Chốt (người dùng): bot swing dùng mẫu hình H2 + H4.
- Giao diện: chi tiết lệnh đang mở có 2 tab ảnh — "Hiện tại" (`/api/leg-charts/{mode}/{ticket}/now`, web/services/live_chart.py:
  nến mới nhất của khung mẫu hình, SL ban đầu/SL hiện tại, giá hiện tại, R thả nổi; tự tải lại mỗi phút) và "Lúc vào lệnh".
- Sửa: bot live (khung gốc M15) lỗi khi danh sách khung gồng SL có M5 → `trail_tfs(variant, data)` bỏ khung không có dữ liệu.
- Sửa: `restart_web.bat` dùng `taskkill /T` giết luôn bot (tiến trình con của web) → bỏ `/T`.- Thử `breakeven` (dời SL về hòa vốn khi đạt xR) — backtest 2026, không bật:
  | Cấu hình | Swing E / vốn cuối / DD | Scalp E / vốn cuối / DD |
  |---|---|---|
  | Không (hiện tại) | +1.011R / 9.951$ / 30.0% | +0.886R / 1.913$ / 11.1% |
  | Hòa vốn 1R | +0.835R / 6.947$ / 29.3% | +0.332R / 846$ / 14.5% |
  | Hòa vốn 1.5R | +1.007R / 9.784$ / 33.4% | +0.572R / 1.232$ / 11.5% |
  | Hòa vốn 2R | +1.007R / 9.784$ / 33.4% | +0.804R / 1.637$ / 11.3% |
  Hòa vốn 1R gần như không giảm lệnh thua −1R (swing 13→12, scalp 5→6) mà cắt mất lệnh thắng lớn (≥3R: 8→6, 3→0).- playbook/patterns.py: `edge_pick` (newest | touches | longest), `pierce_atr` (râu swing được xuyên cạnh), `edge_bounce`
  (vào ở biên mẫu hình hai cạnh theo xu hướng, chốt `bounce_tp1.fraction` ở biên đối diện, phần còn lại gồng). Backtest
  2026, không bật (mặc định newest, không bounce):
  | Cấu hình | Swing lệnh / E / vốn cuối / DD | Scalp lệnh / E / vốn cuối / DD |
  |---|---|---|
  | Hiện tại (newest) | 48 / +1.01R / 9.951$ / 30.0% | 36 / +0.89R / 1.913$ / 11.1% |
  | Nhiều chạm, xuyên râu 1 ATR | 19 / +1.86R / 2.928$ / 18.9% | 23 / +0.69R / 968$ / 9.9% |
  | Dài nhất, xuyên râu 1 ATR | 12 / +0.31R / 641$ / 24.6% | 7 / +0.20R / 528$ / 14.1% |
  | Hiện tại + vào ở biên | 90 / +0.55R / 5.272$ / 69.3% (biên −0.01R) | 74 / +0.53R / 2.351$ / 45.7% (biên +0.18R) |
  | Nhiều chạm + biên | 46 / +1.01R / 4.912$ / 58.0% | 40 / +0.33R / 831$ / 19.0% |- **Chốt (người dùng): bot swing quét cạnh theo cả 2 cách** `edge_pick: [touches, newest]`, `pierce_atr: 1.0`. Backtest 2026:
  51 lệnh, thắng 69%, +1.433R, +73.1R (cũ +48.5R), 500$ → 41.711$, DD 34.9%. Scalp giữ nguyên (kết hợp kém hơn: 1.604$).
## 2026-11-26 — Nghiên cứu (không đổi bot)
- `min_lot_fallback` (vào lot tối thiểu thay vì bỏ lệnh). Phát hiện: backtest mặc định vốn 1.000$ (mỗi bot 500$) khiến
  nhiều tín hiệu bị bỏ vì lot nhỏ → so sánh dài hạn trước đó bị méo; so sánh công bằng cần vốn bằng tài khoản thật.
- Bộ học kinh nghiệm (learning gate): tắt đi tăng số lệnh nhưng DD gấp 1.6–2.3 lần → giữ.
- Backtest riêng từng năm 2020–2026 (vốn 100.000$): mọi cấu hình lãi ở năm xu hướng (2020, 2024–2026), lỗ ở năm đi
  ngang (2021–2023). Swing H4 gốc +188R (3 năm lỗ), swing live mới +165R (3 năm lỗ), scalp +53R (4 năm lỗ).
- docs/knowledge/gold-cycles.md: vàng không có chu kỳ nhiều năm đáng tin; mùa vụ tháng 1 (+3.8%, t 3.4), tháng 8;
  thứ Sáu tăng; pha xu hướng/đi ngang đổi mỗi 2–3 tháng.
- `regime_exit` (playbook/regime.py, ADX D1): xu hướng gồng D1 làm kém hẳn (H4 gốc +188R → +38…+86R); chỉ chốt
  1.5R khi đi ngang: +162R, năm lỗ 3 → 2. Swing live + gồng D1/TP 1.5R: +64R. Không bật.- playbook/macro.py: vĩ mô theo cú phá mẫu hình DÀI HẠN có xác nhận (W1 ≥ 52 tuần + 2 tuần giữ; D1 ≥ 120/250 nến + 3 ngày
  giữ). Swing live từng năm 2020–2026: +165R → +219R, năm lỗ 3 → 2 (2021 −20 → +5R, 2022 −17 → −9R, 2023 0 → −12R). Chưa bật.
- playbook/channel_regime.py: kênh xu hướng D1 hồi quy làm bộ lọc — kém (tổng +36…+90R), không bật. Ghi trường hợp kênh giảm
  D1 2022 vào docs/methods/ONE.md mục 7.- Kiến thức: khoá YouTube "K23 Alden Nguyen" (57 buổi, phụ đề tải bằng yt-dlp) — tổng hợp docs/knowledge/alden-k23.md,
  ghi chú chi tiết 9 nhóm buổi ở docs/knowledge/alden-k23/. Hệ thống RSI + EMA9/WMA45 trên RSI + S/R; đề xuất 4 backtest
  (lọc sideway không lực, lọc mô hình RSI, điểm vào sau quán tính, thoát 50% khi hết quán tính). Chưa đổi bot.

## 2026-11-27 — v0.18.0 — Scalp giữ lệnh trong tuần, mô tả xu hướng từng lệnh
- Bot scalp giữ lệnh trong tuần, đóng hết 15:30 NY thứ Sáu (người dùng chốt). Từng năm 2020–2026 (H1 + lọc S/R):
  +120R, 340 lệnh, 3 năm lỗ (≈ −4R mỗi năm) so với đóng trong ngày +53R, 4 năm lỗ. Bản cũ lưu `one_day_intraday`.
- Mỗi lệnh/tín hiệu ghi bối cảnh lúc vào lệnh (playbook/context.py → meta.context): xu hướng H4 EMA50/200, vĩ mô W1/D1
  (từ ngày nào, mẫu hình gì), ADX D1; giao diện hiện mục "Xu hướng lúc vào lệnh".
- Khoá lãi theo bậc (`profit_lock`, Order.lock_steps, simulator): swing 2R→+0.5R tổng R như cũ (+222R), hết lệnh lãi ≥ 2R
  quay thành lỗ nhưng tiền 2025 (vốn 1.000$) thấp hơn → không bật; scalp không cải thiện.
- Khoá K23 trên vàng (bộ lọc RSI, setup sau quán tính): không cải thiện → không bật. BTC (dữ liệu Binance): setup sau
  quán tính H4 +33R/48 lệnh, ONE H4 +63R — tạm gác.
- Giao diện: gộp Backtest vào trang "Thống kê & backtest". Backtest chạy phương pháp ONE (thay engine cũ): chọn nhiều
  phương pháp, giai đoạn, vốn và % rủi ro riêng từng phương pháp (`main.py playbook --capital-by … --risk … --refresh`).
- Bot live: chỉnh vốn và % rủi ro từng bot trên thẻ bot (execution/bot_settings.py, lưu trong kv journal bot, POST
  /api/bots/{name}/settings); bot dùng giá trị mới từ lệnh kế tiếp. Vốn đặt tay = số đặt + lãi/lỗ đã chốt kể từ lúc đặt.
- Sửa: cache/XAUUSD_spec.json ghi tick_value 0.1 (broker thật 1.0, hợp đồng 100 oz) → lot trong backtest bị phóng 10 lần
  (tiền/R vẫn đúng; tài khoản nhỏ vào được lệnh mà thực tế không vào được). Lệnh `history` giờ lưu lại thông số thật.
- Rủi ro: `risk_caps` (chặn % rủi ro theo mốc vốn, dùng mốc cao nhất đã đạt) và `max_lot` (trần lot mỗi lệnh), dùng cho
  backtest (form + --overrides) và bot live (thẻ bot). Mặc định 2 bot: vốn ≥ 500$ tối đa 10%, ≥ 5.000$ tối đa 5%;
  max_lot 2 (ký quỹ 3 lệnh × 2 lot ≈ 22.000$/bot ở 1:100). Lưới lot 1/2/3/5/10/∞ (2025–2026, mỗi bot 500$): swing
  240k/294k/321k/321k$ — lot 2 giữ ~91%; scalp không vượt 0.08 lot.

- Giao diện: vẽ tay trên chart (trendline / đường ngang / vùng, tẩy, 3 màu Ghi chú / Đúng / Sai) cho chart chính và
  tab "Vẽ & nhận xét" của từng lệnh/tín hiệu (chart tương tác có trendline bot vẽ màu trắng + vào/SL/TP). Mỗi lệnh chọn
  kết luận, lỗi sai (danh sách trong `config.yaml` mục `review`) và ghi chú; tự lưu vào `journal/reviews.db` theo
  setup_key (lệnh đang mở → đã đóng giữ nguyên). `python main.py reviews [--out file]` xuất tổng hợp lỗi + R trung bình
  theo lỗi + nét vẽ từng lệnh để sửa quy tắc rồi backtest lại. Không đổi logic vào lệnh (bot không tự học từ nhận xét).
- Vẽ tay: sửa nét cũ (con trỏ: bấm chọn, kéo cả nét hoặc kéo đầu mút; bấm màu để đổi màu nét đang chọn; Delete xoá),
  hoàn tác/làm lại Ctrl+Z / Ctrl+Y (hoặc Ctrl+Shift+Z) và nút trên thanh công cụ; "Xoá hết" lấy lại được bằng Ctrl+Z.
- Nghiên cứu (chưa áp dụng live): `tl_retest` = phá trendline ĐA TỈ LỆ + retest (playbook/tl_scales.py): không cố định
  độ dài đường, dò ở swing 3/5/8/13 trên H4 + D1, độ dốc tuỳ ý (hỗ trợ đi xuống / kháng cự đi lên), chờ retest tỉ lệ
  theo độ dài đường. Từng năm 2020–2026 (lọc như one_swing): riêng tl_retest 75 lệnh +69.2R (bản chỉ cho đường nối đáy
  đi lên: 59 lệnh +27.8R); gộp vào one_swing 328 lệnh +223.3R so với one_swing 281 lệnh +221.3R, DD năm 2025/2026 cao hơn.
  `LineRules.any_slope` (mặc định tắt, giữ nguyên các phương pháp cũ); lệnh khung không có trong danh sách dời SL
  (vd D1) dời theo khung lớn nhất ≤ khung lệnh (runner._nearest_trail) thay vì khung đầu danh sách.
- Chart chính: lớp vẽ của bot bật/tắt bằng chip — "S/R bot" (vùng cứng W1/D1/H4 theo phương pháp của nguồn đang chọn),
  "Trendline" (đa tỉ lệ H4/D1: liền = còn hiệu lực, đứt = vừa phá còn trong cửa sổ retest; gộp đường gần trùng),
  "Setup bot" (cạnh mẫu hình các tín hiệu đã quét, mờ = bị bỏ). API `/api/bot-overlays` (web/services/bot_overlays.py),
  cấu hình `web.bot_overlays`. FVG/OB/Swing ghi rõ là phân tích cũ. Sửa vẽ điểm nằm giữa hai nến (thư viện chart chỉ
  đổi chỉ số nến nguyên → nội suy).
- Chart chính gọn lại: "S/R bot" vẽ kiểu đỉnh/đáy trong quá khứ — dải ngang từ lần chạm đầu, kháng cự đỏ / hỗ trợ xanh,
  vòng tròn đánh dấu Đỉnh n / Đáy n; chỉ `zones_each_side` vùng gần nhất mỗi phía, vùng chồng nhau giữ khung lớn hơn.
  "Trendline" chỉ giữ `lines_each_side` đường mạnh nhất mỗi phía (số chạm × độ dài) + đường đã phá khi giá đang retest
  (≤ `broken_near_atr` × ATR), có đánh dấu các lần chạm. `sr_zones.current_zones` trả kèm vị trí các lần chạm.
- Chart chính có thêm D1, W1 (`web.chart_timeframes`; TF_MINUTES thêm W1). S/R trên chart dùng cấu hình hiển thị
  `web.bot_overlays.sr` (W1 5 năm + D1 750 nến từ lịch sử D1 dài trong cache, H4 300 nến) thay vì chỉ cửa sổ 400 ngày
  của bộ lọc bot — trước đó giá ở đáy thấp nhất 400 ngày nên không có vùng hỗ trợ nào, kháng cự gần nhất nằm ngoài
  khung nhìn M5/H1. Bộ lọc S/R của bot không đổi.
- Chart chính nạp nến cũ khi kéo sang trái (kiểu TradingView): `/api/candles/history?tf&before&bars` lấy từ MT5
  (`MT5Source.fetch_before`, copy_rates_from), hết dữ liệu thì đọc cache; mỗi lần 1.500 nến. EMA tính lại phía giao diện
  trên toàn bộ nến đã nạp. Đã thử H4 kéo về 2018; MT5 có M5 từ 2019, D1 từ 2011, W1 từ 2004.
- Giao diện: danh sách tín hiệu chuyển xuống dưới trang Thống kê (cùng nguồn đang chọn, trang "Tín hiệu" riêng bỏ);
  Backtest tách thành trang riêng, chạy xong tự mở Thống kê của lần chạy mới.
- Danh sách tín hiệu hiện kết quả lệnh: đã đóng → R + lãi/lỗ + lý do thoát (nối trades theo run_id + setup_key),
  đang mở → lãi/lỗ thả nổi theo MT5, bị bỏ → lý do; dòng tổng của các tín hiệu đang lọc. API `/api/signals` thêm outcome_*.
- Sửa: chart "Vẽ & nhận xét" của tín hiệu đã vào lệnh không vẽ giá vào/SL (tín hiệu ONE không ghi các giá này) → lấy
  từ lệnh khớp cùng setup_key, kèm điểm thoát và R.
- Nghiên cứu (không áp dụng): siết kênh theo nhận xét lệnh "Phá kênh H1" 25/11. Từng năm 2020–2026:
  scalp gốc 320 lệnh +73.1R | mỗi cạnh ≥3 chạm 70 lệnh −11.2R | chỉ phá ngược chiều dốc 286 lệnh +46.5R | cả hai −12.6R.
  swing gốc 281 lệnh +221.3R (DD 13.2R) | ≥3 chạm 183 lệnh +138.8R (DD 10.1R) | ngược dốc 256 lệnh +218.2R (DD 13.2R) |
  cả hai 175 lệnh +145.1R (DD 8.0R). Thêm tuỳ chọn `patterns.channel_break: against_slope` (mặc định tắt).
- "Vẽ & nhận xét": nút Vào / SL / TP để đặt mức người dùng cho là đúng (mỗi loại một mức, đặt lại thì thay), hiện R:R;
  `main.py reviews` in "Bạn đặt: Vào …, SL …, TP …, R:R … (bot: vào …, SL …)". Khoá nhận xét lệnh backtest bỏ run_id
  (setup:<mode>:<setup_key>) để chạy lại backtest vẫn thấy nhận xét cũ.
- **Vào lệnh trễ bằng nút bấm** (không đổi quy tắc tự vào lệnh): tín hiệu đã qua bộ lọc nhưng bot chưa vào (máy/bot tắt,
  đủ lệnh…) được kiểm tra mỗi chu kỳ (`playbook/late_entry.py`): lệnh nháp cùng bộ mô phỏng backtest vẫn đang mở, chưa
  quá `bot_common.late_entry.max_age_hours` (48h), giá chưa qua SL gốc, chưa chạy thuận quá `max_chase_r` (0.5R).
  Thẻ bot hiện "Tín hiệu bị lỡ — còn vào được" + nút Vào lệnh → web ghi `run/bot_<tên>.late.json`, bot kiểm tra lại với
  giá mới nhất rồi mới vào (SL gốc, lot tính lại để rủi ro tiền không đổi, lý do ghi "Vào trễ bằng tay"). Tín hiệu cũ
  đổi lý do thành `late_manual`. Web vẫn không tự đặt lệnh.
- Nghiên cứu lệnh ngược xu hướng (không áp dụng): thêm `trend_filter.mode` (with | against | reclaim | with_reclaim | off,
  mặc định with). Từng năm 2020–2026: chỉ lệnh ngược xu hướng → swing 272 lệnh −52.8R, scalp 354 lệnh −0.8R (thắng TB
  +1.8–2.0R, không cao hơn lệnh thuận). Nhóm dương ở cả 2020–23 lẫn 2024–26: giá đã lấy lại EMA50 H4 theo chiều lệnh.
  Gộp `with_reclaim`: swing +221.3R → +237.1R (năm lỗ 2 → 1, DD 13.2 → 16.0R); bỏ chặn vĩ mô thì +119.1R;
  scalp +73.1R → +106.6R (năm lỗ 3 → 2, DD 12.2 → 18.7R). Quy tắc chọn sau khi đã xem cả hai giai đoạn → cần forward test.
- Nghiên cứu đảo chiều tại vùng S/R mạnh W1/D1 (không áp dụng): `playbook/sr_reversal.py`, trigger `sr_reversal`
  (chạm vùng → xác nhận `rejection` pin/engulfing | `sweep` quét cạnh xa rồi đóng lại | `choch` phá swing gần nhất;
  SL ngoài cực trị/vùng). Từng năm 2015–2026, gồng theo khung vào lệnh: H4 rejection 472 lệnh +68.7R (5/12 năm lỗ),
  H4 choch 154 lệnh +63.5R, H4 sweep +1.6R, H1 rejection −6.9R, H1 sweep +28.4R, H1 choch −45.4R. Tách theo xu hướng
  H4: lãi đến từ lệnh THUẬN xu hướng (hồi về vùng rồi bật); lệnh ngược xu hướng (đảo chiều thật) 2021–2026 đều âm
  (rejection −12.2R, choch −8.1R, sweep H1 −5.4R). Ứng viên: H4 rejection thuận xu hướng + giá trên EMA50:
  2015–2020 101 lệnh +0.61R, 2021–2026 58 lệnh +0.69R (lệnh lớn nhất +43R).
- Gộp "hồi vùng W1/D1 + nến từ chối H4" vào bot swing (không áp dụng; thêm `trend_filter.mode: with_fast`).
  Từng năm 2020–2026: gốc 281 lệnh +221.3R DD 13.2R | gộp 313 lệnh +230.3R DD 16.7R (lệnh hồi vùng 39 lệnh +15.4R;
  2022 −12 → −17R, 2023 −13 → −4R) | gộp + mọi lệnh trên EMA50 +210.0R | gốc + EMA50 +202.4R | chỉ hồi vùng qua đủ lọc
  31 lệnh +19.1R (lọc kinh nghiệm chặn 41/83). Cải thiện nhỏ, DD tăng → không bật.

## 2026-11-30 — Bot live: giờ tham chiếu theo tick server
- Sửa lỗi: đồng hồ máy chạy nhanh hơn server ~90 giây nên lúc 06:00 UTC bot đọc nến M15 05:45 khi nó chưa đóng
  (giá đóng 3659.24 thay vì 3662.94), sinh 2 tín hiệu giả (neckline_break H2, triangle_break H1). Dữ liệu đã đóng
  không có 2 tín hiệu này. May là MT5 tắt AutoTrading nên không có lệnh nào được mở.
- Bot ONE dùng giờ của tick mới nhất trên server (`MT5Source.server_now`) để lọc nến đã đóng và hẹn chu kỳ. Không có
  tick, hoặc tick lệch quá `bot_common.clock.max_skew_seconds` (thị trường nghỉ, mất kết nối) thì dùng đồng hồ máy;
  đồng hồ máy lệch quá `warn_skew_seconds` thì ghi cảnh báo vào log. Quy tắc vào/ra lệnh không đổi → không cần chạy lại backtest.

## 2026-12-01 — Nghiên cứu: bật trendline đơn thuận xu hướng (từ nhận xét lệnh), chưa áp dụng live
- Trigger mới `tl_bounce` trong `unified` (playbook/methods_trendline.tl_bounce, chiều theo chính đường, lọc EMA H4 của
  bot), tuỳ chọn `exclude_channel`. Trigger `tl_zone` (chạm vùng W1/D1 + phá trendline ngược chiều): không có lợi thế
  (2021–2026 ≈ −1R) → không dùng.
- Backtest từng năm 2020–2026 (vốn 100k để không loại lệnh vì lot nhỏ), bot swing: gốc 280 lệnh +221.4R, năm lỗ 2/7,
  DD 18.0R | + bật trendline 3 chạm 408 lệnh +307.6R, 1/7, DD 16.0R | + bật trendline 2 chạm 617 lệnh +465.8R, 1/7,
  DD 24.4R | bỏ triangle_break + bật trendline +183.1R (triangle_break đang +123.6R → giữ). Chốt TP 2R thay vì gồng: kém.
- Thử theo nhận xét: râu xuyên cạnh `pierce_atr` 0.5 → +215.7R, 0.3 → +200.9R; khoảng trống S/R `room.min_r` 1.0 →
  +173.2R: đều kém gốc → không đổi. Lệnh trùng cùng chiều (nhiều mẫu hình/khung cùng một cú phá) có E +0.92R so với
  +0.67R của lệnh đầu tiên; bỏ chúng còn +104–143R → giữ.

## 2026-12-01 — Bật `tl_bounce` (bật trendline đơn) cho cả hai bot live (người dùng chốt)
- Trendline ≥ 3 chạm, nến bật cùng màu đóng cửa ngoài đường; thêm tham số `min_body_atr` (phản ứng mạnh = thân nến ≥ N × ATR).
- Swing (H2, H4), `min_body_atr: 0.0`: 408 lệnh +307.6R, năm lỗ 1/7, DD 16.0R (gốc 280 lệnh +221.4R, 2/7, DD 18.0R).
  Thân ≥ 0.3 ATR: +288.3R, DD 21.6R; ≥ 0.5: +249.4R → không dùng cho swing.
- Scalp (H1), `min_body_atr: 0.3`: 555 lệnh +208.6R, 2/7, DD 18.4R (gốc 340 lệnh +120.3R, 3/7, DD 12.2R; thân 0: +210.4R
  DD 23.5R; 0.5: +158.5R DD 15.8R).

## 2026-12-01 — Đóng lệnh bằng tay trên web
- Nút "Đóng" ở bảng "Lệnh đang mở" → web ghi `run/bot_<tên>.close.json` → bot đóng lệnh trên MT5 (web vẫn không tự gửi
  lệnh), trade ghi lý do thoát `manual` để thống kê tách riêng. Đóng thẳng trên MT5 (terminal/mobile/web) cũng ghi `manual`.
- Không đổi quy tắc vào/ra tự động. `bot_common.request_timeout_seconds` dùng chung cho vào trễ + đóng tay.

## 2026-12-01 — Nghiên cứu: quy tắc vẽ (nhận xét người dùng, Lucytraining, Dow/trendline) + mô hình đảo chiều
- Thêm (tắt mặc định, chưa bật live): `playbook/reversals.py` hai đỉnh/đáy + vai-đầu-vai; `patterns.wedge` (nêm, chỉ đánh
  ngược dốc); `sl_mode: extreme` (SL ngoài đỉnh/đáy mô hình); `max_slope_atr` (bỏ đường quá dốc); `confirm_closes: 2`
  (phá thật = 2 nến đóng cửa); `max_sl_atr`; `stacking: all|protected|none` (chống nhồi lệnh cùng chiều, live + backtest).
- Mô phỏng tiền tài khoản cent $100 (mỗi bot $50, lãi kép, rủi ro như live), 2020 → 11/2026:
  swing gốc $50 → $11.513 (đáy $22 12/2023); mọi biến thể swing đều kém hơn (đảo chiều $9.087, SL ngoài mô hình $960,
  2 nến $8.945, dốc ≤ 0,3 $11.138, ≤ 0,15 $6.012, cạnh nhiều chạm $7.260, ≥ 3 chạm $6.050, phá ≥ 0,5 ATR $9.289).
  Scalp gốc $4.216; đảo chiều $6.521 (đáy $25); dốc ≤ 0,15 ATR/nến $5.583 (sau đỉnh 2021 không xuống dưới $71);
  SL ngoài mô hình $220; 2 nến $1.408; ≥ 3 chạm $203; phá ≥ 0,5 ATR $167.
- Mọi biến thể đều sụt 72–97% trong 2020–2023 → vấn đề chính là mức rủi ro mỗi lệnh và giai đoạn đi ngang, không phải cách vẽ.

## 2026-12-01 — Điều chỉnh xu hướng bằng tay, đọc channel Telegram trên web, bộ lọc xu hướng D1 (chưa bật)
- **Điều chỉnh xu hướng** (`execution/manual_bias.py`, API `/api/bias`, bảng dưới thẻ bot ở Tổng quan): người dùng chặn BUY /
  SELL / cả hai cho bot chọn, tới khi nến M15 đóng cửa trên/dưới mốc giá hoặc hết số giờ. Chỉ chặn, không tự mở lệnh;
  tín hiệu bị chặn ghi lý do `manual_bias`. Không đổi quy tắc tự động.
- **Kênh Telegram** (trang mới, `web/routes/feeds.py`, `web/services/feed_sync.py`): web tự đọc t.me/s/<channel> mỗi
  `feeds.poll_minutes`, tải ảnh bài mới; thêm/bớt channel trên web; từ một bài có thể tạo điều chỉnh xu hướng. Bot không
  vào lệnh theo bài. Thêm Lucytraining vào `feeds.channels`.
- **Bộ lọc xu hướng D1** `trend_strength` (playbook/trend_strength.py, tắt mặc định): ADX D1 ≥ min và/hoặc độ dốc EMA50 D1.
  Mô phỏng tiền cent $100 2020 → 11/2026: scalp + ADX D1 > 20: $50 → $4.614 (gốc $4.216), đáy $76, sụt 57% (gốc 81%);
  swing + ADX/độ dốc EMA: đều kém gốc ($4.092–$7.609 so với $11.513). Swing gốc + scalp ADX: $100 → $16.127, đáy $108,
  sụt 64% (cả hai gốc: $15.729, đáy $74, sụt 80%).
- **Bật `trend_strength` (ADX14 D1 ≥ 20) cho bot scalp `one_day`** (người dùng chốt 2026-12-01). Bot swing giữ nguyên
  (mọi bộ lọc xu hướng D1 đều làm swing kém đi). Các biến thể kế thừa one_day (`one_day_intraday`, …) cũng nhận bộ lọc.
- **Nhận xét bài channel (Claude đọc local, không API):** `python main.py feeds-digest` gom bài mới nói về vàng/có ảnh +
  bối cảnh bot (giá, xu hướng H4, ADX D1, vùng S/R W1/D1, điều chỉnh đang chạy) → Claude đọc chữ + ảnh, ghi JSON →
  `python main.py feeds-analysis --import <file>` → web hiện nhận định channel, nhận xét so với bot, mốc giá, bài học, và
  đề xuất điều chỉnh xu hướng chờ người dùng **Duyệt** (bảng `analyses` trong journal/feeds.db). Bài học về vẽ/phương pháp
  vẫn phải backtest trước khi đưa vào quy tắc.

## 2026-12-02 — Nghiên cứu: lệnh đảo chiều bổ sung tại vùng S/R mạnh W1/D1 (chưa bật live)
- Thêm trigger `reversal` cho ONE (`playbook/reversal_zone.py`): hai đỉnh/đáy, vai-đầu-vai, nêm (SL ngoài cực trị mô hình)
  chạy THÊM vào lệnh chính, không qua lọc EMA H4 (`trend_mode`, mặc định off), vẫn qua lọc S/R room, vĩ mô, ADX, học
  kinh nghiệm. `zone.mode`: require (cực trị mô hình trong vùng W1/D1 ± 0.5 ATR) | bonus (ngoài vùng rủi ro × out_mult).
  Trùng nến + chiều với lệnh chính → giữ lệnh chính. Biến thể so sánh: `one_swing_rev*`, `one_day_rev*`.
- Sửa lỗi `trend_strength`: lệnh có trước nến D1 đầu tiên làm ADX thành NaT (iterrows) → crash.
- Mô phỏng tiền cent $100 (mỗi bot $50), nền M15, hold_tf, 2020-01 → 2026-11:
  swing gốc 410 lệnh +304R $122.249 (đáy $5,6, DD 97%); + đảo chiều ở vùng +1,1R/24 lệnh; ngoài vùng 1/2 rủi ro
  +2,0R/40; mọi nơi +5,3R/41; bỏ nêm +0,0R/8. Swing không có SELL đảo chiều nào (vĩ mô W1 tăng chặn hết).
  Scalp gốc 383 lệnh +221R $35.366 (DD 66%); ở vùng −4,6R/22 ($24.971); ngoài vùng 1/2 rủi ro +12,2R/66 ($58.539,
  DD 67%); mọi nơi đủ rủi ro cùng lệnh nhưng DD 72% ($51.886); bỏ nêm +2,3R/5.
- Kết luận: lệnh ngược xu hướng H4 thật vẫn quanh 0 hoặc âm; mẫu quá nhỏ (5–66 lệnh/7 năm), kết quả đổi dấu giữa
  require và bonus (do học kinh nghiệm + giới hạn lệnh) → chưa có edge, không bật live. Ứng viên duy nhất cần forward
  test: scalp `one_day_rev_bonus`.

## 2026-12-02 — Lệnh đảo chiều theo docs/methods/REVERSAL.md (chưa bật live)
- `playbook/reversal_zone.py` viết lại theo plan: mẫu hình + vùng W1/D1 + CHoCH H4/D1 (`choch`), lệnh ngắn
  (`trade`: TP = gần hơn giữa chiều cao mô hình và vùng S/R, R:R ≥ 1.5, SL ≤ 3 ATR, đóng sau 30 nến, rủi ro × 0.5,
  không gồng, không qua EMA/vĩ mô/học), trạng thái xu hướng mới (`regime`). Thêm `group_limits` (portfolio),
  miễn trừ `meta.no_learning` (learning), `meta.no_trail` (biến thể), `meta.regime` (vĩ mô).
  Thay các biến thể `one_*_rev*` cũ bằng `one_swing_rev`, `one_swing_rev_regime`. Live chưa nối `group_limits`.
- Swing vốn $100 cent, M15, hold_tf: gốc 2016→ $168.894 (đáy $8, DD 97%); 2020→ $160.922 (đáy $10,6).
  `one_swing_rev`: **0 lệnh đảo chiều** — 485 tín hiệu đủ mẫu hình+vùng+CHoCH (2016→), 413 bị SL > 3 ATR, 72 còn
  lại R:R < 1.5. SL ngoài cực trị + TP chiều cao từ neckline cho R:R ≈ cao/(cao + 0.4 ATR) < 1 → quy tắc không khả thi.
  `one_swing_rev_regime`: 2016→ $47.012 (đáy $2,5, DD 99%), 2020→ $52.670; lệnh chính nhờ xu hướng mới 68 lệnh
  +11R nhưng chặn lệnh chiều cũ làm tổng giảm 337R → 312R → không dùng.

## 2026-12-02 — Trang "Đảo chiều" trên web (không đổi quy tắc bot)
- Menu mới để cùng xem/vẽ/nhận xét tín hiệu đảo chiều và so sánh cách trade (xem CLAUDE.md mục 19). Tách
  `plan_trade`/`to_order` trong `playbook/reversal_zone.py` để web và backtest dùng chung; `ReviewWorkbench` dùng chung
  cho tab nhận xét lệnh và trang mới. Thêm nhãn lỗi: không phải đảo chiều, vùng yếu, nên chờ retest, SL ở đỉnh gần, TP vùng khác.
- Swing 365 ngày gần nhất: 41 tín hiệu (36 SL > 3 ATR, 5 R:R < 1.5 → bot không vào lệnh nào). So sánh (chưa trừ spread,
  mẫu nhỏ): vào nến phá + SL cực trị + TP 2R +6.7R/41; + TP plan +6.0R/29 (thắng 90%, R:R thấp); SL gần đều kém hơn.

## 2026-12-02 — Trang "Đảo chiều": backtest bằng tiền thay cho R (không đổi quy tắc bot)
- Người dùng yêu cầu bỏ thống kê theo R, chỉ xem vốn đầu → vốn cuối. Bảng so sánh cách trade giờ chạy mỗi cách trade như
  một tài khoản riêng qua bộ mô phỏng của backtest chính (spread + trượt giá, lot làm tròn, lãi kép), cấu hình
  `web.reversal_lab.capital/cent_scale/max_positions`. Gộp tín hiệu trùng khoá (cùng nến phá, nhiều cặp đỉnh/đáy).
- Swing 365 ngày, 36 tín hiệu, $100 cent, rủi ro 5%/lệnh: retest + SL gần + TP 2R $100 → $114,8 (16 lệnh, DD 16%);
  retest + SL cực trị + TP plan → $111,2 (19 lệnh, thắng 74%, DD 8%); plan hiện tại (phá + SL cực trị + TP plan)
  → $105,3 (21 lệnh). Mẫu < 30 lệnh → chưa kết luận.
- Thêm "lý do vào lệnh" có số liệu cho từng tín hiệu + vẽ vùng S/R (các lần chạm), vùng TP, điểm mẫu hình, mức swing bị
  CHoCH phá. Phát hiện khi đọc lý do: nhiều tín hiệu dùng vùng chỉ 2 chạm và đỉnh/đáy mô hình nằm NGOÀI vùng (tới 0.5 ATR
  D1 ≈ 40$) — `zone.near_atr: 0.5` tính theo ATR D1 nên quá rộng; ứng viên quy tắc: yêu cầu ≥ 3 chạm và cực trị trong
  vùng ± 0.25 ATR D1 (chưa áp dụng, cần backtest).

## 2026-12-02 — Nén vào vùng (`reversal.squeeze`, chỉ trong one_swing_rev)
- Người dùng (ảnh mẫu vai-đầu-vai H2 08/12/2025 tại kháng cự 4245–4265, đáy cao dần → giá phá lên): đáy cao dần ép
  kháng cự → chặn SELL đảo chiều tại vùng, BUY khi phá vùng; đỉnh thấp dần ép hỗ trợ đối xứng (playbook/zone_squeeze.py).
- Backtest bot đầy đủ 2020-01 → 2026-12, M15, hold_tf, $100 cent: one_swing và one_swing_rev GIỐNG HỆT (410 lệnh,
  +160.822$, DD 97,2%) — mọi tín hiệu đảo chiều và phá vùng nén đều bị loại bởi SL > 3 ATR / R:R < 1.5, nên rule chưa
  tác động lệnh thật.
- Trang Đảo chiều (không áp lọc SL/R:R, 2 năm): chỉ chặn 8 tín hiệu (hơi có lợi, mẫu quá nhỏ); lệnh phá vùng nén chỉ
  lãi với TP 2R (+16%), TP plan −11%.

## 2026-12-02 — Bắt sóng đảo chiều D1 (`one_swing_wave`, thử nghiệm, chưa live)
- Người dùng làm rõ: muốn bắt CON SÓNG LỚN khi xu hướng đổi chiều (không phải lệnh ngược xu hướng ngắn). Chốt: sóng D1;
  bắt buộc vùng S/R W1/D1 mạnh + mô hình lớn; không bắt buộc CHoCH/retest; TP ở vùng S/R lớn kế tiếp.
- Nhận xét 4/8 lệnh: mô hình cao 0,55–1,35 ATR D1 "biên độ quá ngắn / không thấy sóng"; #4 cao 2,72 ATR D1 được chấp
  nhận, người dùng vào khi retest neckline, SL trên đỉnh nhịp retest, TP theo chiều cao (R:R 3,9).
- `one_swing_wave`: mô hình H4/D1 (swing 5/3), cao ≥ 2 ATR D1, vùng ≥ 3 chạm, đỉnh/đáy trong vùng ± 0.25 ATR D1,
  TP = vùng kế tiếp cách ≥ 0.5 ATR D1 (`tp_mode: zone`, `tp_skip_atr`), SL/đệm theo ATR D1 (`atr_basis: zone`),
  giữ ≤ 40 ngày, rủi ro × 1.
- Mô phỏng tiền trên M15 2016-10 → 2026-12 ($100 cent, rủi ro 10%/lệnh, 1 lệnh/lúc, không áp lọc SL/R:R):
  73 tín hiệu đảo chiều (~7/năm); quy tắc hiện tại (SL ngoài cực trị, R:R ≥ 1.5) chỉ cho 1 lệnh. Mọi cách trade đều
  lãi: vào nến phá + SL ngoài đỉnh/đáy gần nhất + TP 2R → $407 (45 lệnh, WR 56%, PF 1,86, DD 36%); + TP vùng kế tiếp
  → $190 (56 lệnh, WR 71%, PF 1,41). Phá vùng sau nén (158 tín hiệu) lỗ ở hầu hết cách trade (TP 2R → $11) — kết quả
  +87% của 2 năm gần nhất chỉ do thị trường tăng mạnh.
- SL sau mức S/R vừa phá (người dùng: đã phá khung lớn thì SL dưới/trên S/R vừa phá, không để xa): `sl_mode: broken`,
  `sl_buffer_atr: 0.5` (ATR D1). Mô phỏng 2016-10 → 2026-12 (không lọc): vào nến phá + SL sau mức phá + TP vùng kế tiếp
  → đệm 0.2: $896 | 0.3: $861 | **0.5: $1.015** (63 lệnh, WR 59%, PF 2,02, DD 40%) | 0.75: $568 | 1.0: $296; đệm 0.5
  ổn định hai nửa (2016–21 PF 1,56; 2021–26 PF 2,32). Giữ `min_rr: 1.5` → bot vào 28 lệnh, $1.059, PF 3,59.
- Backtest bot đầy đủ (M15 2016-10 → 2026-12, hold_tf, $100 cent): one_swing 460 lệnh +168.794$ DD 97%;
  one_swing_wave 519 lệnh +156.553$ DD 98% — lệnh chính 450 lệnh +325R, sóng đảo chiều 20 lệnh +12,1R (WR 40%),
  phá vùng sau nén 49 lệnh +19,6R (WR 31%). Tổng R tăng (~357R so với ~337R) nhưng tiền cuối thấp hơn do thứ tự
  lãi kép + chiếm chỗ lệnh (max_positions chung) — chưa đưa vào bot live.
- Bỏ trùng tín hiệu đảo chiều cùng khoá (cùng nến phá, nhiều cặp đỉnh/đáy) trong `reversal_signals` — trước đó
  backtest có thể vào 2 lệnh giống hệt.
- Chỉ lệnh sóng D1 (`wave_only` = TP vùng kế tiếp, `wave_only_trail` = `exit: trail` gồng theo đỉnh/đáy, giữ ≤ 120 ngày),
  $100 cent, M15, hold_tf: 2025-01 → 2026-11: TP 6 lệnh → $354,67 (WR 83%, DD 10%); gồng 6 lệnh → $638,69 (DD 10%).
  2016-10 → 2026-11: TP 32 lệnh → $737 (WR 47%, PF 2,59, DD 48%, E nửa đầu/sau +0,91/+0,78R); gồng 32 lệnh → $433
  (WR 41%, PF 2,84, nửa đầu chỉ +0,13R). Gồng chỉ hơn khi có sóng tăng mạnh (2025); dài hạn TP vùng kế tiếp ổn định hơn.
- Lệnh sóng D1 suất riêng (`separate_groups: [reversal]` — không tính vào / không bị chặn bởi max_positions; mới:
  `Limits.separate`, `exit: partial` + meta `keep_partial`). Lệnh chính giữ nguyên 100% (10 năm 460 lệnh +337,4R;
  2025→ 173 lệnh +197,2R). Lệnh sóng cộng thêm: 10 năm TP vùng kế tiếp 24 lệnh +22,6R (WR 46%) | gồng 25 lệnh +16,6R |
  chốt 1/2 + gồng 25 lệnh +13,1R; 2025→ (4 lệnh) TP +10,8R | gồng +17,8R | 1/2 +14,3R. Tiền cuối 10 năm: gốc $168,8k,
  TP $206,1k, gồng $146,1k, 1/2 $148,0k (chênh tiền chủ yếu do thứ tự lãi kép; so sánh theo R).
- Trang Đảo chiều: kỳ quét 10 năm (3700 ngày; `base_frame` bù phần MT5 thiếu bằng cache M15 dài), mặc định
  `one_swing_wave_tp`, bộ nhận xét mới 8 lệnh sóng (4 thắng lớn, 4 thua; bộ cũ lưu ở `review_set.previous`), tổ hợp
  "plan" theo `sl_mode` của phương pháp.
- Nhận xét lệnh #7 (phá nêm D1 BUY 11/12/24): "trendline bot vẽ không đủ cơ sở" (mỗi cạnh nêm chỉ 2 chạm), "nếu buy
  tại điểm retest kháng cự thì hoàn hảo". Chỉ lệnh sóng, 10 năm: có nêm 32 lệnh E +0,85R PF 2,59 DD 48% ($737) | bỏ nêm
  20 lệnh E +1,35R PF 3,96 DD 41% ($813) | nêm mỗi cạnh ≥ 3 chạm 21 lệnh E +1,23R PF 3,57. Tổng R gần như nhau (~27R)
  → bỏ nêm khỏi `&wave` (ít lệnh thua, DD thấp hơn). Vào lệnh khi retest: chờ người dùng vẽ Vào/SL trên lệnh #7.
- Thử thay nêm bằng MỘT trendline sóng D1 mỗi chiều (`playbook/wave_trendline.py`, `reversal.trendline`): đỉnh lớn
  nhất 120 nến nối đỉnh thấp dần gần nhất (vẽ lại khi có đỉnh mới), đáy sóng tại vùng W1/D1, nhịp ≥ 2 ATR D1. Chỉ lệnh
  sóng, 10 năm (tổng R | lệnh | "phá giả" = thua trong ≤ 3 ngày, MFE < 0,5R): mẫu hình bỏ nêm 26,9R | 20 | 30% ·
  trendline 1 nến đóng 7,4R | 26 | 23% · 2 nến đóng −2,2R | 22 | 27% · phá đỉnh hồi 3,8R | 23 | 22% · ≥ 3 chạm 4,0R | 4 ·
  mẫu hình + trendline 34,3R | 46 | 26% (DD 69%). Trendline không giảm tỉ lệ phá giả, tỉ lệ thắng chỉ 26–31% →
  không dùng thay mẫu hình; giữ `wave_tl`, `wave_pat_tl` để xem, bỏ các biến thể còn lại. Lệnh #7: trendline tránh được
  lần phá giả 10/12/24 và vào 22/01/25 (+5,1R), nhưng 10 năm tổng thể kém.
- Người dùng: bỏ nêm vì bot NHẬN DIỆN SAI, nêm vẽ đúng vẫn tốt → thêm "nêm chuẩn" (`playbook/wedge_quality.py`,
  `reversal.wedge`): mỗi cạnh ≥ 2 chạm, tổng ≥ 5, không đỉnh/đáy swing nằm ngoài cạnh, đổi cạnh ≥ 3 lần, hội tụ ≥ 30%;
  nêm không đạt → `blocked: wedge_weak` (vẫn hiện trên trang). 10 năm: 35 nêm, 7 đạt chuẩn (cả 7 bị R:R < 1.5 nên bot
  không vào). Không lọc R:R, vào nến phá + SL sau mức phá: nêm chuẩn 7 lệnh TP vùng −1,9R / TP 2R 0/7 thắng; nêm
  không chuẩn 26 lệnh +4,4R; mẫu hình khác 36 lệnh +32,2R → tiêu chí sách vở KHÔNG tách được nêm tốt (mẫu nhỏ).
  Bộ nhận xét chuyển sang 10 nêm (7 đạt chuẩn + 3 bị loại, gồm lệnh #7) để người dùng chấm nêm nào vẽ đúng.

## 2026-12-03 — Nêm hai cạnh cùng thời gian + phá vùng đi ngang tại S/R (theo nhận xét 10 nêm)
- Nhận xét: 6/6 nêm "đạt chuẩn" bị chấm sai (vẽ sai trendline, phá yếu, không phải đảo chiều); lệnh #7 vẽ lại: "2 trendline
  của nêm cần có chiều ngang không quá chênh lệch" (bot: cạnh trên 55 ngày neo đỉnh cũ, cạnh dưới 20 ngày); lệnh 2019
  "sw kháng cự": đi ngang dưới vùng 1339–1348 rồi phá lên (SL ngắn, TP rất xa).
- `playbook/wedge_detect.py` (`reversal.wedge_detect`): nêm bắt đầu từ đáy/đỉnh sau nhịp đẩy, hai cạnh bắt đầu/kết thúc
  lệch ≤ 25% độ dài, độ dài tỉ lệ ≥ 0,6, ôm trọn đỉnh/đáy, hội tụ ≥ 30%. Lệnh #7 dò ra gần đúng nét người dùng. Nhưng
  10 năm: 14 nêm tại vùng, mọi cách trade đều lỗ (TP vùng −4,2R, 2R −8,1R) → vẫn không đưa nêm vào lệnh sóng.
- `playbook/range_zone.py` (`reversal.range`, vùng riêng cho phép 2 chạm): đi ngang ≥ 20 nến D1 dưới vùng W1/D1, ≥ 3
  đỉnh chạm vùng, hộp ≤ 8 ATR D1, nến D1 đóng vượt vùng → vào, SL dưới vùng vừa phá. 10 năm: 9 tín hiệu, mọi cách trade
  đều lãi (+4,9 … +9,3R, WR 56–78%), bắt được lệnh mẫu 2019 (+4,2R) → đưa vào `&wave`.
- Bot đầy đủ 10 năm ($100 cent, hold_tf): one_swing 460 lệnh +168.794$; one_swing_wave_tp (suất riêng, mẫu hình không
  nêm + phá vùng đi ngang) 481 lệnh +327.465$ — lệnh chính giữ nguyên +337,4R, lệnh sóng 21 lệnh +31,3R (hai đáy 8 lệnh
  +16,3R, VĐV ngược 3 lệnh +10,2R, phá vùng đi ngang 4 lệnh +4,6R, hai đỉnh 6 lệnh +0,2R).
- Từ 2025-01: one_swing 173 lệnh +172.039$ (DD 67,7%); one_swing_wave_tp 177 lệnh +156.750$ (DD 70,6%) — lệnh chính
  giữ nguyên +197,2R, lệnh sóng 4 lệnh +10,8R (phá vùng đi ngang 14/06/25 −1R); tiền thấp hơn do thứ tự lãi kép.
- Người dùng: "bỏ bớt các mô hình giá, chỉ giữ rule giá sw gần s/r" → `&wave.kinds: []`, lệnh sóng = nén vào vùng
  (`squeeze.trade`) + phá vùng đi ngang (`range`), SL sau vùng vừa phá 0,5 ATR D1, TP vùng kế tiếp, R:R ≥ 1,5, suất riêng.
  Dò ngưỡng đi ngang (10 năm, chỉ đi ngang): mặc định 5 lệnh +3,6R | ≥ 2 chạm 13 lệnh +7,3R | ≥ 10 nến 6 lệnh +5,7R |
  H4 9 lệnh +4,7R | vùng ≥ 3 chạm 1 lệnh −1R → giữ mặc định. Nén vào vùng qua bộ lọc bot: 71 lệnh +67,9R (WR 38%),
  lãi 8/10 năm (2017 −5,3R, 2021 −12,2R).
- Chỉ lệnh sóng ($100): 10 năm 76 lệnh E +0,94R PF 2,54 → $3.476 (DD 80%); từ 2025 11 lệnh E +3,2R → $1.147 (DD 10%).
  Bot đầy đủ one_swing_wave_tp: 10 năm 519 lệnh +222.322$ (DD 98%) | từ 2025 182 lệnh +280.090$ (DD 71%); bot gốc
  +168.794$ | +172.039$.
- Dời SL cho lệnh sóng nén / đi ngang (chỉ lệnh sóng, $100, biến thể `hold_tf_d1` = hold_tf + D1; mới: `trade.trail_tf`):
  10 năm (E/lệnh, tổng R, PF, tiền cuối, DD): TP vùng kế tiếp +0,94R 71R PF 2,54 $3.476 DD 80% | dời SL H4 +0,38R PF 1,69
  $225 | dời SL D1 +1,05R 78R PF 2,52 WR 27% $1.038 DD 88% | chốt 1/2 + dời H4 +0,46R $516 | chốt 1/2 + dời D1 +1,02R
  77R PF 2,73 $2.858 DD 84%. Từ 2025 (11 lệnh): TP +3,2R $1.147 | dời D1 +4,37R $1.038 | 1/2 + D1 +3,56R PF 14,3 $933.
  Dời theo H4 quá chặt (bị quét sớm); dời theo D1 thêm R mỗi lệnh nhưng thắng ít hơn → tiền lãi kép thấp hơn TP.

## 2026-12-03 — Đưa lệnh sóng (nén / đi ngang sát S/R) vào bot swing live
- `bots.swing.method: one_swing_wave_tp`, `signal_days: 480` (vùng W1 52 tuần + D1 250 ngày). Bot live: TP cố định cho lệnh
  `keep_tp` (trước đây live luôn gửi TP = 0), `exit_at` = lúc vào + `max_hold`, suất riêng theo `separate_groups` /
  `group_limits` (đếm nhóm từ meta live_legs) — khớp playbook/portfolio.simulate. Kiểm tra OneEngine ngoài luồng trên cache:
  200 ngày gần nhất ra 2 lệnh nén (R:R 4,4 và 2,5) có TP + hạn đóng đúng.
- Bộ review hàng loạt 19 lệnh sóng (10 năm): 5 đi ngang, 5 nén thắng lớn, 4 nén phá giả, 3 nén lãi rồi về SL, 2 gần đây.


## 2026-12-03 — Thử lọc lệnh phá vùng theo nhận xét review (chưa áp dụng cho bot)
- 7 nhận xét bộ lệnh sóng (đều thua): "chưa phá hẳn" ×2, "phá không có nến xác nhận", "vùng này sw", "ngược xu hướng khung
  lớn", "sai vùng S/R", "bị quét SL". Mới: `playbook/break_filter.py`, khối `reversal.break_filter` (mặc định tắt):
  `confirm_closes` (N nến đóng ngoài vùng, vào ở nến xác nhận), `sideway` (tỉ lệ nến đóng trong vùng trước khi phá),
  `trend` (EMA nhanh/chậm khung lớn cùng chiều). Lệnh bị lọc có meta `blocked` (unconfirmed / sideway / against_trend),
  trang Đảo chiều hiện ở bộ lọc "Bị chặn"; giao diện đọc cờ `blocked` từ server thay vì ghi cứng.
- Backtest cả bot $100 (cent, hold_tf). Trade nháp mọi tín hiệu sóng 10 năm (nén D1 / nén H4 / đi ngang, tổng R):
  gốc 27·+1,62 / 51·+0,40 / 6·+0,43 = 66,8R | xác nhận 2 nến 30,5R | không đi ngang (20 nến, ≥20%) 59,2R |
  xu hướng D1 EMA50/200 38,3R (E/lệnh cao nhất ~+0,98) | đi ngang + xu hướng 37,9R | cả 3 thấp nhất.
  Tiền cả bot 10 năm: gốc +193.627$ | xác nhận +195.169$ | đi ngang +249.497$ | xu hướng +328.413$ | đi ngang + xu hướng
  +269.751$ | cả 3 +125.166$. Từ 2025: gốc +280.090$ | đi ngang +214.105$ | xu hướng +222.420$ | đi ngang + xu hướng +186.070$.
- Kết luận: chờ nến xác nhận làm kém đi (vào trễ, giá xấu). Lọc xu hướng / đi ngang tăng E mỗi lệnh nhưng bỏ nhiều lệnh lãi
  (tổng R giảm), tiền 10 năm tăng nhưng từ 2025 giảm, mẫu 13–51 lệnh mỗi nhóm → không ổn định, chưa áp dụng.

## 2026-12-08 — Kiến thức: bộ "Active Trading" cấp 2–4 (không đổi bot)
- Đọc 3 PDF người dùng gửi (Maxpro.vn, bản dịch giáo trình BabyPips: S/R, nến, Fibo, MA, chỉ báo, mô hình giá, pivot, phân kỳ,
  Elliott, harmonic, môi trường thị trường, phá vỡ / phá vỡ sai, cơ bản, cặp chéo, đa khung) → docs/knowledge/active-trading.md:
  tóm tắt từng lớp, chỗ sai trong tài liệu (Camarilla, Gartley, MACD…), đối chiếu với bot, phương pháp đề xuất "ONE-MT"
  (môi trường ADX D1 → rủi ro theo môi trường, lọc chất lượng cú phá khi đi ngang, fade phá giả D1/H4 khi đi ngang,
  hồi Fibo hợp lưu khi xu hướng) và kế hoạch backtest định trước T0–T8. Chưa đổi quy tắc, chưa chạy backtest.

## 2026-12-09 — Backtest bộ "Active Trading" T0–T8, vốn $100 (không đổi bot live)
- Mới, mặc định tắt (gọi trong `unified`): `playbook/environment.py` (trạng thái ADX D1 → hệ số rủi ro / chặn, ghi meta
  `env`), `break_quality.py` (Q1–Q4 cho cú phá mẫu hình), `false_break.py` (đánh ngược phá giả biên hộp, nhóm `fade`),
  `fib_pullback.py` (hồi Fibo hợp lưu 2 khung), `breakout_entry.py` (vào khi vượt đỉnh sau nhịp hồi), `ichimoku.py`
  (lọc chiều `trend_filter.method: ichimoku`, phương pháp riêng `ichimoku`, trigger nhóm riêng `ichimoku`),
  `camarilla.py` (phá H4/L4, fade H3/L3, `pivot_sentiment`), `harmonic.py`, `vol_exit.py`; `reversal_zone` thêm
  `sl_mode: half`, `tp_mode: height`. Test: tests/test_active_trading.py.
- Công cụ nghiên cứu (không ghi journal): research/at_backtest.py, research/experiments.py, research/at_report.py →
  run/at/*.json. Báo cáo đầy đủ: docs/reports/active-trading-backtest.md.
- 2016-01 → 2026-11 ($100 cent, hold_tf), gốc: swing +373,4R DD 25,3R $193.727; scalp +209,9R DD 26,9R $28.509.
  Không đạt (làm kém đi hoặc không có lợi thế): rủi ro/chặn theo môi trường, Q1–Q4, vào khi vượt đỉnh sau hồi, Ichimoku
  làm bộ lọc chiều, pivot, thoát khi biến động lắng, SL giữa mô hình, fade phá giả, Camarilla H3/L3, Harmonic.
  Bot scalp đã lọc ADX D1 ≥ 20 nên mọi quy tắc "khi đi ngang" không tác dụng.
  Đạt: swing + Ichimoku H4 nhóm riêng +429,9R (năm lỗ 4 → 2, DD 30,1R), từ 2025 $280.190 → $512.320; scalp + hồi Fibo
  H1→M15 +226,4R (DD như gốc, chỉ 31 lệnh Fibo), từ 2025 $5.997 → $10.165. Gần đạt: Camarilla phá H4/L4 cho scalp
  +268,9R nhưng DD ×1,51. Chưa bật live: chờ người dùng quyết định; live chưa có thoát Ichimoku khi cắt ngược.
- Sửa trước khi backtest (lỗi thấy khi chạy thử): Camarilla "một lệnh mỗi ngày" dùng sai mã ngày; Harmonic đảo chiều mô
  hình; phá giả hai nến lấy hộp đã gồm nến phá.

## 2026-12-09 — Đưa kết quả Active Trading từ 2025 lên giao diện + sửa lớp vẽ chart
- `research/at_backtest.py --journal`: ghi mỗi cấu hình thành một lần backtest trong journal/backtest.db (tên "AT · …",
  method = bot gốc để giao diện vẽ vùng S/R / trendline, params.experiment = tên thí nghiệm), kèm chart SVG từng lệnh.
  Phần ghi journal của `runner.run_method` tách thành `runner.save_run` (dùng chung, kết quả không đổi).
- Đã ghi 60 cấu hình 2025-01-01 → 2026-11-27 ($100 cent, hold_tf), bỏ các cấu hình trùng hệt bot gốc
  (lệnh: run/at/journal_2025.sh). Số liệu khớp báo cáo; Phụ lục B của docs/reports/active-trading-backtest.md đủ 60 dòng.
- Sửa config.yaml: `web.bot_overlays.setups_limit` và `web.bot_overlays.sr` bị lạc vào `web.reversal_lab` từ c721a47 (khối
  reversal_lab chèn giữa bot_overlays) → `/api/bot-overlays` lỗi 500 với mọi nguồn. Chỉ dời 2 khoá về chỗ cũ, không đổi giá trị.

## 2026-12-09 — Bot swing live: thêm Ichimoku H4 nhóm riêng (người dùng chốt)
- **Quy tắc mới:** `one_swing_wave_tp` (bot swing) thêm trigger `ichimoku` (playbook/ichimoku.py): Tenkan cắt Kijun H4
  thuận chiều, giá ngoài mây, Chikou xác nhận → market; SL = Kijun hoặc mép mây xa hơn lùi 0,2 ATR H4, kẹp [1, 3] ATR;
  không TP, không gồng; thoát khi Tenkan cắt ngược Kijun hoặc chạm SL. Nhóm `ichimoku` suất riêng, tối đa 1 lệnh
  (`separate_groups`, `group_limits`), không qua bộ lọc lệnh chính, không học kinh nghiệm. Rủi ro = rủi ro của bot (đặt tay
  trên giao diện). Lý do: đạt tiêu chí định trước trong backtest Active Trading (docs/reports/active-trading-backtest.md).
- Live: giờ thoát (lần cắt ngược đầu tiên) chỉ biết sau giờ vào → `OneEngine.deferred_exits` tính lại mỗi chu kỳ trên nến
  đã đóng (`ichimoku.exit_times`), `OneBot._manage` đóng lệnh khi tới giờ đó, lý do thoát `signal_exit`. Đã kiểm tra trên
  dữ liệu cache: lệnh + giờ thoát live trùng backtest, không nhìn trước.
- Backtest lại bot swing ($100 cent, hold_tf): 2025-01 → 2026-11: 217 lệnh +250,6R $100 → $512.320 (trước: 182 lệnh +222,4R
  $280.190); 2016-01 → 2026-11: 766 lệnh +429,9R DD 30,1R, năm lỗ 2 (trước: 523 lệnh +373,4R DD 25,3R, năm lỗ 4).
  Lưu ý: ở rủi ro 10%/lệnh, 10 năm có đáy $2 (DD 99%); 2–3%/lệnh: DD 48–66% (xem báo cáo mục rủi ro).

## 2026-12-09 — Giao diện: lớp Ichimoku + mô tả lệnh Ichimoku có số liệu (không đổi quy tắc)
- Lý do vào lệnh Ichimoku ghi số liệu (`ichimoku._describe`): Tenkan/Kijun lúc cắt, giá so với mép mây, Chikou so với 26 nến
  trước, SL neo Kijun hay mép mây + khoảng cách theo ATR (ghi "kẹp" nếu bị kẹp [1, 3] ATR), cách thoát. Meta thêm
  `periods`, `tenkan`, `kijun`, `cloud_top`, `cloud_bottom`, `chikou`, `atr`, `sl_anchor`. Khoá lệnh, SL, kết quả không đổi.
- Chart lệnh (playbook/chart_svg.py): lệnh Ichimoku vẽ Tenkan, Kijun, mây khung lệnh; lý do dài → mỗi lý do một dòng.
- Chart chính: lớp "Ichimoku" (`/api/bot-overlays` trả `ichimoku` khi phương pháp có trigger `ichimoku`,
  `web.bot_overlays.ichimoku_bars`): Tenkan, Kijun, mây Senkou A/B (gồm 26 nến vẽ tới trước), Chikou của khung H4 bot dùng,
  mỗi nến chart lấy giá trị đã biết lúc nến đó đóng. Nguồn không dùng Ichimoku (bot trong ngày, backtest khác) → vẽ
  Ichimoku của bot swing (`web.bot_overlays.ichimoku_from`), `own: false`.

## 2026-12-09 — Bot ONE live: hoãn vào lệnh quanh tin mạnh, đợi thị trường ổn định (người dùng yêu cầu)
- **Quy tắc mới (live, cả 2 bot):** `bot_common.news_guard` (news/guard.py). Tin = lịch `news` (USD High + `manual_events`).
  Chặn mở lệnh mới từ 30 phút trước tới ít nhất 30 phút sau giờ tin (`news_window`); sau đó chờ tới khi lần đầu có 2 nến
  M15 liên tiếp (mở từ giờ tin, đã đóng) biên độ ≤ 2 ATR(14) M15 trước tin (`news_unsettled`), tối đa 240 phút. Ổn định
  một lần là thôi chặn theo tin đó. Mọi lúc: spread > 40 point → `spread_wide`. Đây là quy tắc §6 CLAUDE.md mà bot ONE
  còn thiếu. Lý do: người dùng sắp chạy tài khoản cent, lo trượt giá/spread giãn khi ra tin.
- Tín hiệu bị chặn không bỏ mà **hoãn** (kv `guard_pending`): hết chặn thì bot tự vào nếu còn hiệu lực theo đúng quy tắc vào
  trễ (`late_entry`: lệnh nháp còn mở, chưa chạm SL, giá chưa chạy quá 0,5R, ≤ 48 giờ), SL gốc, lot tính lại; lý do
  `guard_delayed`. Đủ suất lệnh / kill switch / chặn tay vẫn bỏ như cũ. Vào trễ bằng nút bấm cũng bị chặn khi có tin.
- Ngưỡng 2 ATR ≈ phân vị 95% biên độ nến M15 thường (2015–2026: P90 1,68, P95 2,08). Dữ liệu thật: NFP 04/12 nến tin
  10,5 ATR → chặn 13:00–15:15 UTC; PCE 25/11 → ổn định sau 45 phút.
- **Chưa backtest được:** lịch tin chỉ có từ 2026-11-22 (feed ForexFactory tuần hiện tại, không có lịch sử) → backtest
  10 năm không đổi. Quy tắc chỉ hoãn/bỏ lệnh, không đổi SL/TP. Muốn đo cần nhập lịch tin lịch sử (CSV, `news/store.py`).
- Giao diện: thẻ bot hiện đang hoãn (lý do, tin, tới giờ nào, số tín hiệu chờ) hoặc tin mạnh kế tiếp (`news_guard` trong
  `/api/bots/summary`).

## 2026-12-09 — Trang Tổng quan: "Bản đồ thị trường" (không đổi quy tắc)
- Panel mới theo từng bot (`/api/market-map?bot=`, web/services/market_map.py, cấu hình `web.market_map`), tính bằng code bot
  trên nến đã đóng: xu hướng EMA50/200 D1/H4/H1 + ADX D1, các bộ lọc chiều của bot (EMA H4 `trend_filter`, vĩ mô `macro`,
  xu hướng rõ `trend_strength`) → bot đang được vào chiều nào; vùng S/R mạnh gần giá (như lớp vùng trên chart) kèm khoảng
  cách theo ATR D1; điểm vào tiềm năng = mẫu hình đang hình thành (mức đóng cửa nến kế tiếp thành tín hiệu phá) + trendline
  ≥ 3 chạm còn hiệu lực (tl_bounce), mỗi điểm có SL, mục tiêu, R:R, trạng thái (bot sẽ vào / ngược chiều lọc / lớp học
  chặn / SL quá xa / đường đã vào).
- `playbook/patterns.pending()` dùng chung cách phân loại với `scan` (tách `_break_kind`). Kiểm tra lại: lệnh mẫu hình của
  bot swing (2.096) và bot trong ngày (2.411) trên dữ liệu 2023–2026 trùng khớp trước/sau khi tách.
- Đổi tên nội bộ thành hàm công khai: `methods_unified.trend_frame`, `methods_trendline.line_rules`,
  `bot_overlays.market_data` (kết quả không đổi). Trạng thái vĩ mô cache theo nến D1 (quét W1/D1 mất ~10 giây).
- Trang "Biểu đồ" gộp vào Tổng quan (bỏ khỏi menu; giá trị cũ trong trình duyệt tự mở Tổng quan): bot | biểu đồ + bản đồ
  thị trường dạng chữ | lệnh đang mở + tín hiệu/tin. Bản đồ dùng chung bot với "Nguồn lệnh" của biểu đồ. Biểu đồ thêm lớp
  "Điểm vào" (bật mặc định): mức điểm vào tiềm năng thành đường giá — bot sẽ vào: nét đứt đậm + đường SL; bị chặn: chấm mờ.
- Bấm một điểm vào tiềm năng → biểu đồ chuyển sang khung của nó (H2 → H1 vì chart không có H2), cuộn tới mẫu hình, vẽ cạnh
  mẫu hình / trendline (cạnh sẽ bị phá đậm hơn, đánh số Đỉnh/Đáy từng lần chạm), đường Vào / SL / Mục tiêu, và thẻ lý do
  thu gọn được: mẫu hình (số nến, chiều cao, số chạm, ATR), cán cờ, điều kiện vào, cách đặt SL + rủi ro, mục tiêu đo, từng
  bộ lọc chiều (✓ cho / ✗ chặn kèm số liệu), khoảng trống tới vùng S/R cản (`sr.room` như `apply_sr`; bật trendline bot
  không lọc vùng → chỉ tham khảo), lớp học; cuối thẻ: cách thoát lệnh của biến thể + các kiểm tra lúc nến đóng (số lệnh,
  tin, spread). Trạng thái điểm vào = lý do chặn đầu tiên; thêm trạng thái "Vùng S/R cản" (`sr_room`).
- `Experience.summary(window)`: trung bình R công bố (kv `experience` → thẻ bot, bản đồ) là trung bình `learning.window`
  kết quả gần nhất — đúng con số `gate` dùng để chặn; trước đây là trung bình toàn bộ nên có thể lệch với quyết định thật.
  Không đổi quyết định vào lệnh; bot đang chạy chỉ công bố số mới sau khi khởi động lại.

## 2026-12-09 — Phương án trade từ nét vẽ của bạn (chỉ đề xuất, không đổi quy tắc bot)
- Bot đọc nét vẽ trên chart chính (scope `chart:XAUUSD`): trendline, vùng, đường ngang, mức Vào/SL/TP. Hết vẽ
  `web.drawing_plans.quiet_minutes` (5 phút) mới lập lại phương án (`playbook/drawing_plan.py`, hàm thuần, nến đã đóng):
  trendline → bật đường (vai trò theo giá đóng cửa gần nhất, SL ngoài đường 1 ATR) + phá đường (đóng vượt 0,2 ATR); vùng →
  bật mép + phá vùng (giá trong vùng → phá hai phía); mức Vào/SL/TP → chiều theo phía SL, TP của bạn nếu đúng phía.
  TP = mép vùng S/R gần nhất phía trước (vùng bot + vùng bạn vẽ) lùi 0,2 ATR, không có thì 2R. Mỗi phương án có lý do: số
  lần chạm, độ dốc, R:R (< `min_rr` → "R:R thấp"), bộ lọc chiều của bot, kết quả đã học của loại đó.
- **Bot không tự vào lệnh theo nét vẽ.** Bạn duyệt từng phương án (Đồng ý / Không đồng ý + ghi chú) trên thẻ lý do.
- "Bot đã học": mỗi phương án được theo dõi bằng code trên nến đã đóng sau lúc lập (kích hoạt → thắng/thua/hết giờ/hết hạn/
  vô hiệu, R thật; SL trước nếu cùng nến) → thống kê theo loại, tách theo đánh giá của bạn. Lưu `journal/drawing_plans.db`,
  `python main.py reviews` in kèm. Không tự đổi quy tắc: muốn áp dụng phải đề xuất quy tắc + backtest như mục 18 CLAUDE.md.
- Nét vẽ mới ghi thêm khung vẽ (`tf`) để dựng đúng đường theo chỉ số nến của khung đó.

## 2026-12-10 — Nghiên cứu cách đánh hợp lưu (C0–C2), không đổi bot live
- Tổng hợp hợp lưu từ tài liệu trong repo (Trade Lab ≥ 3 yếu tố, Active Trading Fibo + S/R + trendline, MJ Capital số tròn +
  Fibo + MA, K23 đồng thuận khung, spec FVG) thành quy tắc xác định: `docs/knowledge/confluence.md` (kế hoạch định trước),
  `playbook/confluence.py` (mặc định tắt: chấm `confluence`, vào lệnh `triggers: confluence` + `confluence_entry`).
- Backtest $100, 2016 → 2026-11 (`docs/reports/confluence-backtest.md`): **không thành phần nào đạt tiêu chí**. Lọc theo hợp
  lưu làm hai bot kém 16–66R; vùng hợp lưu ≥ 3 loại gộp vào swing +50R nhưng chạy riêng nửa đầu E ≈ 0 (lãi dồn 2025);
  đồng thuận D1/H4/H1 là điều kiện duy nhất tốt hơn nhất quán nhưng chặn / giảm rủi ro đều giảm tổng R.
- `tl_bounce` ghi thêm meta `tl_level` (giá trị đường lúc vào) để chấm hợp lưu; không đổi lệnh. Bảng `research/at_report.py
  --conf` in E theo số loại mức trùng / đồng thuận khung / từng loại mức.

## 2026-12-11 — Lớp vẽ của bot theo khung chart (giao diện, không đổi quy tắc bot)
- Đổi khung chart chính → vùng S/R + trendline của bot tính lại trên đúng khung đó (cùng quy tắc vùng / `tl_scales` của bot),
  thay vì luôn gộp W1/D1/H4 + trendline H4/D1. `web.bot_overlays.follow_chart_tf` (false = như cũ), `chart_max_bars`
  (số nến dò, khung nhỏ vẫn < 1 giây), `chart_sr` (tham số vùng H1/M15). Khung nhỏ hơn M15 (M5) dùng nến M15. Ichimoku và
  cạnh mẫu hình setup giữ khung của bot.
- Sửa nối lịch sử D1 dài (nến 22:00 giờ broker) với D1 gộp UTC (00:00): trước đây trùng ~13 tháng nên vùng D1 không bao giờ
  ra (cả lớp vẽ, bản đồ thị trường, TP của phương án từ nét vẽ); nay chỉ lấy phần D1 dài trước nến D1 đầu tiên.
- Kênh giá khi tích lũy ngắn hạn (người dùng: đi biên trong thời gian ngắn thì vẽ kênh, S/R trong đó nhiễu và yếu): trên
  M15/H1/H4, mẫu hình hai cạnh của bot (`playbook/patterns`: kênh song song, nêm, tam giác — không lấy loe) đang chứa giá hoặc
  vừa bị phá còn trong cửa sổ retest như trendline → vẽ kênh (vàng chanh, nét đứt = đã phá), bỏ vùng S/R nằm trong khoảng
  giá kênh đã đi qua (thay bằng vùng gần nhất bên ngoài). Chọn kênh nhiều chạm nhất, hoà thì kênh còn hiệu lực gần nhất.
  `web.bot_overlays.channels` (khung, dạng, `patterns.max_pivots: 12` chỉ cho phần vẽ). H4 11/2026: bắt đúng nêm tăng
  23/11 → 9/12 (3/3 chạm, phá xuống 10/12) như người dùng vẽ. `patterns.Signal` thêm trường `shape` (không đổi tín hiệu).
  Chỉ hiển thị — bộ lọc S/R / TP của bot không đổi; muốn bot dùng kênh thay S/R phải backtest.

## 2026-12-11 — Lớp vẽ S/R + trendline theo Active Trading Lớp 1 + Lớp 14 (giao diện, không đổi quy tắc bot)
- Người dùng yêu cầu áp kiến thức S/R, trendline trong 3 PDF Active Trading (`docs/knowledge/active-trading.md` 1.2, Lớp 14)
  vào cách vẽ của bot. Chỉ đổi lớp vẽ (`web.bot_overlays`), bản đồ thị trường và vùng cản TP của phương án từ nét vẽ (cùng
  dùng `web.bot_overlays.sr`); bot vào lệnh / backtest giữ nguyên quy tắc (mặc định mới của các hàm = hành vi cũ).
  1. Vùng theo **giá đóng cửa** (`sr.basis: close`, `sr_zones.pivot_prices`): đỉnh/đáy fractal trên chuỗi giá đóng cửa,
     bớt nhiễu râu. Bot vẫn dùng râu (`wick`).
  2. Đếm lần **"thử"** (`sr.test_atr: 0.1`, `sr_zones.zone_tests`): giá tới từ một phía, râu xuyên mép xa của vùng ≥ 0,1 ATR
     nhưng đóng cửa chưa qua; mỗi lượt giá tới tính một lần (lượt mới khi đóng cửa rời vùng ≥ `tol_atr` × ATR); đóng cửa qua
     mép xa = phá, đổi phía. Vẽ dấu ×, nhãn "n chạm · m thử".
  3. Trendline nối đáy **chỉ đi lên**, nối đỉnh chỉ đi xuống (`trendline_rules.any_slope: false`; bot giữ mọi độ dốc).
  4. **Bỏ đường quá dốc** (`trendline_rules.max_slope_atr: 0.15`, `LineRules.max_slope_atr`). Đo XAU (H1 12.000 nến, H4
     8.000, D1 3.000; đường ≥ 3 chạm, swing 3/5/8/13): dốc ≤ 0,05 ATR/nến sống trung vị 12–14 nến sau điểm chạm xác nhận,
     7–12 % gãy trong ≤ 5 nến; dốc 0,15–0,3 sống 6–8 nến, 28–37 % gãy trong ≤ 5 nến; 0,1–0,15 ở giữa (9 nến, 16–24 %).
  5. **Đường kênh song song** của trendline còn hiệu lực (`trendline_rules.channel_min_touches: 2`,
     `trendlines.channel_width`): qua đỉnh (đường nối đáy) / đáy xa nhất đã xác nhận tới nến cuối, ≥ 2 điểm chạm; nét chấm.
  6. **Khung lớn luôn hiện trên khung nhỏ** (`context`: H4/D1/W1 lớn hơn khung chart, mỗi khung 1 vùng + 1 trendline mỗi
     phía, nét đậm hơn). Vùng khung lớn chọn trước; vùng khung nhỏ chồng hoặc cách vùng khung lớn ≤ dung sai gom vùng của
     khung nhỏ (`tol_atr` × ATR) bị bỏ; trendline trùng (cùng phía, cùng hai điểm giá) giữ khung lớn.
- Hiệu năng: `indicators.fractal_swings` viết lại dạng vector (kết quả giống hệt bản vòng lặp trên H1 19.730 nến, D1 dài,
  dữ liệu có giá bằng nhau / NaN, swing 0–13; nhanh ~100 lần — backtest cũng nhanh hơn, không đổi lệnh). Lớp vẽ nhớ vùng /
  trendline ứng viên theo (phương pháp, khung) tới khi dựng lại thị trường: mở khung đầu ~0,9 s, đổi khung 0,07–0,4 s.

## 2026-12-13 — Lớp vẽ chỉ giữ vùng S/R quan trọng, bỏ vùng M15/H1 (giao diện, không đổi quy tắc bot)
- Người dùng thấy lớp vẽ còn nhiều vùng nhiễu ở khung nhỏ; tiêu chí của người dùng: vùng quan trọng = lúc hình thành giá bật
  mạnh, một thời gian sau giá mới quay lại chạm (khung swing). Đo trước khi áp (`research/zone_strength.py`, báo cáo
  `docs/reports/zone-strength.md`): lọc theo số chạm + thử không tách được vùng thật khỏi vùng ngẫu nhiên ở khung nào; theo
  phản ứng thì H4 đạt (bật ≥ 2 ATR & vắng ≥ 30 nến: giữ 63 % vs 56–59 % đối chứng, cả hai nửa), D1 không, W1 thiếu mẫu,
  M15/H1 không (vùng đối chứng cũng giữ tốt khi vắng lâu).
- `web.bot_overlays.sr.important: {depart_atr: 2.0, away_bars: 30, horizon: 20}` (`null` = không lọc) →
  `sr_zones.zone_departure` (độ bật xa nhất sau các lần chạm, ATR) + `sr_zones.zone_absence` (số nến vắng vùng; đang trong
  lượt quay lại thì tính tới lúc giá vừa tới để vùng không biến mất đúng lúc giá đang test). `chart_sr: {}` → không còn
  vùng M15/H1; chart M15/H1 hiện vùng H4/D1/W1 (`context`).
- Ảnh hưởng: lớp vẽ, bản đồ thị trường và vùng cản TP của phương án từ nét vẽ (cùng dùng `web.bot_overlays.sr`). Bot vào
  lệnh / backtest không đổi.

## 2026-12-13 — Thử vùng S/R quan trọng trong phương pháp (nghiên cứu, không đổi bot live)
- Người dùng yêu cầu test luôn trên phương pháp vì bot dùng vùng S/R để vào lệnh. `sr_zones._snapshots` / `build_book` thêm
  tuỳ chọn `important` (mặc định tắt; không bật → sổ vùng giống hệt bản cũ): mỗi nến xét lại vùng nào quan trọng (bật ≥
  `depart_atr` × ATR lúc hình thành, giá vắng ≥ `away_bars` nến, đo trong `lookback`), hình dạng vùng + ATR tham chiếu
  giữ như cũ. `zone_absence` viết lại dạng vector (giống hệt bản vòng lặp trên 4.000 ca ngẫu nhiên).
- Backtest $100 (`research/experiments.py` imp_*, `docs/reports/zone-strength.md` mục 5): đủ tiêu chí lớp vẽ làm cả hai
  bot kém đi (bớt vùng cản → lọt lệnh kém; swing mất gần hết lệnh sóng); chỉ bật ≥ 2 ATR: scalp kém, swing +23,7R / 10 năm
  nhưng dồn vào 2020 và từ 2025 −3,0R → không áp.

## 2026-12-14 — Ép chiều bằng tay trên web (người dùng yêu cầu, CHƯA BACKTEST)
- Thẻ "Điều chỉnh xu hướng" (Tổng quan) thêm chế độ "Ép chiều" (Ép BUY / Ép SELL) bên cạnh "Chặn chiều": trong lúc ép, bot
  chặn chiều ngược lại và tín hiệu của CHÍNH bot theo chiều ép được bỏ qua các bộ lọc chiều
  (`bot_common.manual_force.overrides`: EMA50/200 H4 → mode off, vĩ mô → mode off, kênh D1 / hướng channel nếu bật). Bot vẫn
  chỉ vào khi có tín hiệu (phá mẫu hình, bật trendline, lệnh sóng, Ichimoku) và vẫn qua vùng S/R, lớp học, ADX D1 của bot
  ngày, số lệnh, tin mạnh/spread. Không tự mở lệnh khi không có tín hiệu.
- Hết ép khi nến đóng cửa vượt mốc / hết giờ như điều chỉnh chặn. Mâu thuẫn (ép BUY khi đang chặn BUY, ép hai chiều) bị từ
  chối (409).
- Bắt buộc xác nhận rủi ro: giao diện hiện xu hướng EMA các khung `warn_tfs` (D1/H4/H1/M15), khung nào ngược chiều ép, bộ
  lọc nào bị bỏ qua / vẫn chặn (`GET /api/bias/trends`), phải tích ô xác nhận mới lưu được; API từ chối nếu thiếu
  `risk_ack`. Điều chỉnh lưu `force`, `risk_ack_at`, `against` (khung ngược chiều lúc tạo).
- Đo hiệu quả: lệnh chỉ có nhờ ép mang meta `manual_force` (id điều chỉnh) + lý do "Ép … bằng tay … bỏ qua …"; tín hiệu
  thường giữ nguyên. Backtest không có ép (quyết định tay của người dùng).
- Bỏ ép: khung "Đang ép …" ở đầu thẻ có nút "Bỏ ép chiều" (`DELETE /api/bias/force`, kết thúc mọi ép chiều trên mọi bot),
  mỗi dòng ép có nút "Bỏ ép". Ô "Hoặc sau (giờ)" để trống mặc định; chỉ bắt điền khi không có mức giá nào.

## 2026-12-14 — Nút "SMC" trên chart chính (chỉ hiển thị, bot không dùng)
- Người dùng yêu cầu thêm các hình vẽ SMC quan trọng vào biểu đồ, KHÔNG áp dụng vào phương pháp. `web/services/smc.py` +
  `GET /api/smc?tf=` (cấu hình `web.smc`), tính trên nến đã đóng của khung chart đang xem, dùng lại `structure/`:
  BOS/CHoCH cấu trúc lớn (fractal 5, nét liền) + nhỏ (fractal 2, iBOS/iCHoCH nét đứt); đỉnh/đáy mạnh–yếu theo lần phá cấu
  trúc lớn gần nhất; Premium/Discount + EQ 50% + OTE 62–79% (ẩn khi giá đã đóng cửa qua đỉnh/đáy mạnh); EQH/EQL (chênh ≤
  0.1 ATR, trạng thái đã quét / đã phá); quét thanh khoản (râu vượt swing rồi đóng cửa quay lại); Breaker (OB bị đóng cửa
  xuyên, đổi vai); PDH/PDL, PWH/PWL, đỉnh/đáy phiên Á gần nhất.
- Giao diện: một nút "SMC" (mặc định tắt) trong lớp hiển thị của chart. Bot vào lệnh / backtest không đổi.
- Chỉ giữ điểm quan trọng (người dùng: chart quá rối): bỏ cấu trúc nhỏ (`internal: null`), 2 BOS/CHoCH lớn gần nhất,
  EQH/EQL chưa bị lấy gần giá nhất mỗi phía, 2 lần quét đỉnh/đáy cấu trúc lớn gần nhất, Breaker (từ OB cấu trúc lớn) gần
  giá nhất mỗi phía, đỉnh/đáy phiên Á chỉ trên M5/M15/H1.


## 2026-12-14 — Điểm neo trendline / kênh: bỏ nến râu dài, thân quá bé (lớp vẽ bật; phương pháp KHÔNG đổi)
- Người dùng: kênh và trendline hạn chế râu dài, thân nến quá bé → chọn "bỏ điểm neo xấu", thử cả trong phương pháp.
  `playbook.indicators.anchor_candles(df, {max_wick, min_body})`: nến làm điểm neo đỉnh cần râu trên ≤ `max_wick` × biên
  độ (đáy: râu dưới) và thân ≥ `min_body` × biên độ. Nến bị loại không làm điểm neo, râu của nó cũng không làm gãy đường
  (vẫn đếm là chạm). Tham số `anchor` (mặc định không có = như cũ) ở `trendlines.LineRules`, `patterns` (cạnh mẫu hình /
  kênh), `tl_bounce`, `reversal.squeeze.line`.
- Backtest $100 (`research/experiments.py` anc_*, `run/anc/`, `run/anc2025/`), tiêu chí định trước như bộ hợp lưu:
  | Thí nghiệm | Lệnh | E | Tổng R | DD R | Năm lỗ | Nửa 1/2 | $100 → | Từ 2025: R, DD, $100 → |
  |---|---|---|---|---|---|---|---|---|
  | base_swing | 766 | +0.56 | +429.9 | 30.1 | 2 | +0.35/+0.71 | $227,874 | +250.6, 10.5, $512,320 |
  | anc_swing (râu ≤ 50 %, thân ≥ 25 %) | 575 | +0.70 | +399.5 | 29.3 | 3 | +0.69/+0.70 | $1,139,423 | +230.2, 6.3, $456,535 |
  | anc_swing_loose (60 % / 15 %) | 624 | +0.47 | +292.6 | 36.6 | 5 | +0.25/+0.63 | $22,021 | +228.2, 8.3, $268,358 |
  | base_day | 465 | +0.45 | +209.9 | 26.9 | 3 | +0.30/+0.56 | $28,509 | +114.8, 12.5, $5,997 |
  | anc_day | 165 | +0.17 | +27.6 | 37.2 | 5 | −0.65/+0.48 | $115 | +41.1, 13.1, $414 |
  | anc_day_loose | 284 | +0.06 | +16.2 | 66.0 | 8 | −0.45/+0.26 | $45 | +47.9, 17.5, $436 |
  Không cấu hình nào đạt (swing chuẩn: E cao hơn, DD thấp hơn nhưng tổng R −7 % và thêm 1 năm lỗ; bot ngày mất phần lớn
  lệnh và lãi) → `playbook.yaml` không đổi, bot live không đổi.
- Lớp vẽ (chỉ hiển thị): bật `anchor: {max_wick: 0.5, min_body: 0.25}` ở `web.bot_overlays.trendline_rules` và
  `channels.patterns`.
- Thử thêm (người dùng): điểm neo chỉ cho bật trendline + neckline (`patterns.neck_anchor` mới — chỉ cạnh đơn; cạnh cờ /
  tam giác / kênh giữ nguyên), experiments sel_*, `run/sel/`. Lựa chọn rút từ kết quả anc_swing nên bot ngày (H1) làm mẫu
  kiểm tra.
  | Thí nghiệm | Lệnh | E | Tổng R | DD R | Năm lỗ | Nửa 1/2 | $100 → | Từ 2025: R, DD, $100 → |
  |---|---|---|---|---|---|---|---|---|
  | sel_swing | 690 | +0.62 | +430.3 | 36.4 | 3 | +0.46/+0.75 | $265,680 | +287.9, 10.9, $1,004,941 |
  | sel_day | 363 | +0.27 | +99.1 | 43.5 | 6 | −0.14/+0.54 | $1,395 | +98.4, 14.1, $3,364 |
  Swing không đạt (tổng R ngang gốc nhưng DD 36.4R > 1.1 × 30.1R, thêm 1 năm lỗ); bot ngày kém hẳn (bật trendline H1
  132.4R → 23.7R). Lọc chỉ giúp bật trendline H4 (+53.5R, 49 lệnh), làm hại H2 (−54.4R) và H1 (−108.7R) → không áp dụng.
- **Áp dụng cho bot swing live** (người dùng quyết định dù không đạt tiêu chí: tự điều chỉnh xu hướng bằng tay sớm hơn bot):
  `one_swing_wave_tp` thêm `patterns.neck_anchor` + `tl_bounce.anchor` = {max_wick 0.5, min_body 0.25}. Bot ngày và các
  cấu hình so sánh không đổi. Theo dõi: bật trendline H2 mất phần lớn lệnh (129 → 36 trong backtest).

## 2026-12-14 — Tắt vẽ kênh giá trên chart (chỉ hiển thị, bot không đổi)
- Người dùng: kênh H1 nhiễu; kênh thỏa mãn = giá gọn trong kênh + phản ứng tốt ở cạnh. Đo trước rồi quyết
  (`research/channel_quality.py`, `docs/reports/channel-quality.md`): kênh M15/H1/H4 của lớp vẽ giữ giá 47–50 % so với
  49–52 % của đường ngẫu nhiên cùng dốc; nhóm gọn / phản ứng tốt / thỏa mãn cũng không hơn → không nhóm nào đạt.
- `web.bot_overlays.channels.timeframes: []` (trước [M15, H1, H4]); vùng S/R trong khoảng giá kênh không còn bị ẩn.

## 2026-12-14 — Trang "Kênh & trendline": kiểm chứng đường bot vẽ trong quá khứ (chỉ hiển thị)
- Người dùng muốn tự kiểm chứng độ chính xác kênh giá + trendline từ 2025 trên H1/H4. Menu "Kênh & trendline"
  (`frontend/src/pages/LinesPage.tsx`, API `/api/lines`, `web/services/line_replay.py`, cấu hình `web.line_replay`):
  mọi kênh (mẫu hình hai cạnh như lớp vẽ) + trendline (`tl_scales` của bot swing, luật vẽ `trendline_rules`) xuất hiện từ
  `since`, mỗi đường như lúc bot vẽ (nhân quả) + nến sau đó, nhãn GIỮ / PHÁ ở mỗi lần giá chạm cạnh, cờ gọn / bật tốt;
  lọc theo loại / kết quả / chất lượng; vẽ + nhận xét (Vẽ đúng / Vẽ sai + lỗi) lưu scope `line:<id>`, xuất ở
  `python main.py reviews` mục "Nhận xét kênh / trendline".
- Logic đo dùng chung với nghiên cứu: `playbook/line_events.py` (research/channel_quality.py chuyển sang dùng, kết quả H4
  không đổi). Bot vào lệnh không đổi.

## 2026-12-14 — Chỉnh số lệnh mở tối đa của bot trên giao diện
- Nút chỉnh của thẻ bot thêm "Số lệnh mở tối đa" (1–20, trống = `max_positions` trong playbook.yaml), lưu kv
  `max_positions` của journal bot (`execution/bot_settings.py`); bot đọc lại mỗi lần xét lệnh mới (không cần khởi động
  lại). Chỉ tính nhóm lệnh chính; nhóm suất riêng (lệnh sóng, Ichimoku) vẫn theo `group_limits`.

## 2026-12-14 — Chạy trên máy khác / broker khác (không đổi quy tắc vào lệnh)
- Tên symbol vàng ở broker tách khỏi tên chuẩn: `mt5.symbol` (vd `GOLD` ở XM; trống = `symbol`) dùng cho mọi lệnh gọi MT5,
  cache/journal vẫn theo `symbol: XAUUSD`. Không chọn được symbol → lỗi gợi ý tên vàng broker có (`mt5.symbol_aliases`).
- `config.local.yaml` (không đưa lên git) gộp đè lên config.yaml: chỉnh riêng từng máy (symbol, đường dẫn MT5).
- `python main.py mt5-check`: kiểm tra MT5 đã đăng nhập, tài khoản DEMO, dò tên symbol vàng và ghi vào config.local.yaml;
  setup.bat chạy bước này trước khi tải lịch sử.
- start_all.bat chạy `start-bots` bằng pythonw (không gắn cửa sổ console): bấm vào cửa sổ (chế độ "Select") hay đóng cửa
  sổ không còn làm treo/dừng việc khởi động bot.

## 2026-12-14 — Cho phép chạy tài khoản thật (người dùng chốt)
- `account.require_demo: false`: bot chạy trên mọi tài khoản đang đăng nhập MT5, kể cả tiền thật. Trước đây bắt buộc `true`
  (config lỗi nếu khác). `true` vẫn dùng được: `MT5Broker.ensure_allowed` chặn tài khoản không phải demo trước mỗi lệnh.
- Log bot ghi "TÀI KHOẢN THẬT (tiền thật)" ở mức WARNING khi kết nối; web hiện "TÀI KHOẢN THẬT #login — tiền thật";
  `mt5-check` báo loại tài khoản, chỉ dừng khi `require_demo: true` mà tài khoản là thật.
- Quy tắc vào/ra lệnh không đổi. Kết quả live demo tới lúc này: swing 6 lệnh −4,2R, ngày 5 lệnh −3,2R (dưới 30 lệnh,
  chưa kết luận được).

## 2026-12-15 — `doctor`: kiểm tra + sửa máy chạy bot một lần (không đổi quy tắc vào lệnh)
- `python main.py doctor [--fix]` (`ops/doctor.py`, thay `mt5-check`): code (git), config (+ config.local.yaml), MT5 nối
  server, Algo Trading, tài khoản (loại, quyền giao dịch tự động), symbol vàng của broker (tên, thông số, spread so với
  `news_guard.max_spread_points`), lịch sử cache bot cần (`bot_common.cache_file` đủ mới để nối với `fetch_bars`, đủ
  `history_days`; D1_long ≤ `d1_long_max_age_days`), web (đang chạy code/config cũ?), từng bot (nhịp, lỗi gần nhất trong log).
  `--fix`: ghi symbol vào config.local.yaml, tải lại lịch sử thiếu/cũ, dừng êm bot + tắt web đang nghe cổng để bật lại.
- Lý do: máy XM chạy web + bot cũ (bật trước khi cập nhật) nên vẫn tìm XAUUSD dù đã có bản sửa; start_all không thay được
  tiến trình đang chạy.
- setup.bat chạy được nhiều lần: git pull → Python/.venv → `doctor --fix` → start_all.bat → `doctor` báo cáo cuối.
- `data.long_history_from` theo khung (M15 từ 2015, D1 từ 2004 như cache đang dùng cho bộ lọc vĩ mô); `history --from` tùy chọn.

## 2026-12-15 — Bỏ chặn mở lệnh theo spread (người dùng chốt)
- `bot_common.news_guard.max_spread_points: null` (trước 40): bot không còn hoãn lệnh vì spread rộng. Lý do: tài khoản XM
  micro (`GOLDmicro`) spread thường ~55 point nên ngưỡng 40 chặn gần như mọi lệnh; bot đã né tin mạnh (±30 phút + chờ ổn
  định), người dùng đánh giá nền tảng XM ổn định. Chặn theo tin giữ nguyên. Bộ chặn tin/spread chưa backtest được (không
  có lịch tin lịch sử) nên không có số liệu so sánh; spread thực tế mỗi lệnh vẫn ghi ở `spread_entry` trong journal.
- doctor: cảnh báo tài khoản chưa có tiền (equity ≤ 0); lỗi gần nhất của bot kèm nguyên nhân (dòng cuối traceback);
  spread hiện "không chặn theo spread" khi ngưỡng là null.

## 2026-12-15 — Bot vừa bật lại tính ngay trạng thái chặn (không chờ nến M15 kế tiếp)
- Bot khởi động trên nến M15 đã xử lý: không quét tín hiệu lại (tránh vào trùng) nhưng tính ngay chặn tin/spread theo config
  mới, thử vào tín hiệu đang hoãn (theo quy tắc vào trễ như mọi chu kỳ) và danh sách vào trễ; trước đây phải chờ nến M15
  đóng kế tiếp (tối đa 15 phút) nên web còn hiện trạng thái chặn cũ. Lúc khởi động cũng xóa trạng thái chặn của lần chạy
  trước. Quy tắc vào lệnh không đổi.

## 2026-12-15 — Tín hiệu bị lỡ: xem chi tiết + nút Bỏ qua (giao diện, không đổi quy tắc vào lệnh)
- Bấm tên tín hiệu bị lỡ trên thẻ bot → khung chi tiết: chart mẫu hình (`GET /api/bots/{tên}/late-chart?key=`), xu hướng
  lúc tín hiệu, lý do, giá vào gốc / giá nếu vào ngay (±R), SL, TP, rủi ro tiền, hạn vào trễ; nút "Vào lệnh trễ" / "Bỏ qua".
  Danh sách vào trễ bot ghi mỗi chu kỳ (`late_candidates`) thêm `meta` (hình học mẫu hình) + `tp`.
- "Bỏ qua" (`POST /api/bots/{tên}/late/dismiss`, kv `late_dismissed`, `execution/late_dismiss.py`): ẩn tín hiệu khỏi danh
  sách và bot không tự vào khi hết hoãn tin/spread; xoá khỏi kv khi quá hạn vào trễ.

## 2026-12-15 — Danh sách vào trễ bỏ tín hiệu ngược chiều đang chặn bằng tay (không đổi quy tắc vào lệnh)
- Đang ép BUY (chặn SELL) mà danh sách "Tín hiệu bị lỡ — còn vào được" vẫn hiện SELL; bấm vào cũng bị từ chối
  `manual_bias`. `_publish_late` giờ bỏ tín hiệu có chiều đang bị điều chỉnh / ép xu hướng chặn. Bot vẫn phát hiện mẫu hình
  cả hai chiều và ghi tín hiệu bị chặn (lý do `manual_bias`) để đo xem điều chỉnh tay có lợi không.

## 2026-12-15 — Ép chiều miễn lớp học (đổi quy tắc vào lệnh, chưa backtest)
- Người dùng chốt: khi đang "Ép chiều", tín hiệu của bot theo chiều ép không cần qua lớp học (`learning`)
  (`bot_common.manual_force.skip_learning: true`, `playbook/live_engine.exempt_learning`). Chỉ tín hiệu lớp học sẽ chặn
  mới được miễn: thêm meta `no_learning` + `manual_force` và lý do "Ép … bỏ qua lớp học (learning_insufficient|negative)".
  Chiều ngược lại và lúc không ép: lớp học giữ nguyên. Lý do: ép BUY từ 14/12 nhưng BUY neckline_break@H4 15/12 bị chặn
  `learning_insufficient` (mới 2 kết quả nháp, +1.58R). Rủi ro: backtest tắt lớp học cho DD gấp 1.6–2.3 lần; lệnh nhờ ép
  đo riêng được qua meta `manual_force`. Không backtest được (ép là quyết định tay).

## 2026-12-15 — Menu "Tin & kênh": nhận xét chung + hỏi chốt xu hướng (không đổi quy tắc vào lệnh)
- Gộp "Kênh Telegram" và tab "Tin kinh tế Mỹ" (bỏ khỏi Tổng quan) thành menu "Tin & kênh".
- `news/outlook.py` (`web.outlook`, `GET /api/outlook`): mỗi lần cập nhật tin Mỹ / bài channel / nhận xét của Claude / xu
  hướng EMA D1, H4 đổi chiều → nhận xét chung theo quy tắc xác định (phiếu +1/−1 × trọng số, ngưỡng `min_score`) và đề xuất
  chiều (hoặc để bot tự quyết). Web hỏi lại (chấm đỏ trên menu) tới khi người dùng chọn: để bot tự quyết / chặn / ép chiều.
  Chặn / ép tạo điều chỉnh xu hướng như cũ (`POST /api/bias`); quyết định lưu ở `journal/feeds.db` bảng `outlook_decisions`.
- "Để bot tự quyết" ghi rõ chiều từng bot được vào theo bộ lọc chiều của chính nó (EMA H4, vĩ mô, ADX D1…, nến đã đóng gần
  nhất) và kết thúc mọi điều chỉnh tay (chặn / ép) đang chạy.
- Đồng nhất với thẻ "Điều chỉnh xu hướng" ở trang chính: cùng tên + màu (Chặn BUY đỏ, Chặn SELL xanh, Đứng ngoài xám, Ép
  cam), "Tin & kênh" hiện đúng danh sách điều chỉnh đang chạy + nút kết thúc / bỏ ép như trang chính. Chặn / ép / kết thúc ở
  trang chính sau khi cập nhật xuất hiện cũng tính là đã quyết (bảng `outlook_seen`); trang chính nhắc khi còn chưa quyết.
- Nhận xét bài channel thêm trường `direction` (BUY | SELL | NEUTRAL): chiều vàng channel nghiêng (bài cũ suy từ đề xuất).

## 2026-12-16 — Tăng tốc web + quét mẫu hình (không đổi quy tắc vào lệnh)
- Lý do: người dùng thấy mở web lần đầu / chuyển trang chậm. Đo lúc nguội: Tổng quan đầy đủ sau ~9 s, "Kênh & trendline" ~8 s,
  "Đảo chiều" ~4 s.
- Quét mẫu hình / trendline (`playbook/patterns._edge`, `_recent`, `playbook/trendlines._candidate`) viết lại cho nhanh ~5 lần
  (bot, backtest và web dùng chung). Kết quả đối chiếu giống hệt trên 900 ngày M15 (H1/H2/H4) + D1/W1 dài cho mọi phương pháp
  có mẫu hình trong playbook.yaml → không cần chạy lại backtest.
- Bản đồ thị trường, lớp vẽ, Kênh & trendline, Đảo chiều: bỏ cache theo giây (`cache_seconds`), chỉ tính lại khi có nến mới
  đóng hoặc playbook.yaml đổi (`web/services/freshness.py`, giờ theo tick server như bot). Trước đây bản đồ có thể cũ tới 2 phút
  sau khi nến đóng.
- Web tính sẵn các phần nặng ở nền lúc khởi động + mỗi nến M15 (`web/services/warmup.py`, `web.warmup`).
- playbook.yaml chỉ đọc lại khi file đổi. Giao diện tách gói JS theo trang (gói đầu 1,21 MB → 0,73 MB), bảng dài vẽ dần khi cuộn.

## 2026-12-20 — Tùy chọn rủi ro tối đa khi vào lot tối thiểu (mặc định tắt, không đổi kết quả hiện tại)
- Lý do: máy khách (XM Micro, vốn nhỏ) bỏ các lệnh SL xa vì lot tính theo % rủi ro nhỏ hơn lot tối thiểu của sàn; bot bỏ
  lệnh mà không ghi gì. Backtest dùng tài khoản cent nên không gặp.
- `min_lot_max_risk_pct` (playbook.yaml, khối `unified`, mặc định null) và ô "Rủi ro tối đa khi vào lot tối thiểu (% vốn bot)"
  trên thẻ bot (kv `min_lot_max_risk_pct`, `execution/bot_settings.py`): lot tính ra < tối thiểu → vẫn vào lot tối thiểu nếu
  lỗ tại SL ≤ N% vốn bot, không thì bỏ. Bot ghi thêm lý do "Vào lot tối thiểu …" vào lệnh, và log cảnh báo kèm số tiền khi
  bỏ lệnh vì lot. Backtest dùng cùng quy tắc (`Limits.min_lot_risk_pct`, % equity lúc vào lệnh).
- Chưa backtest trên thông số tài khoản Micro (cần thông số GOLDmicro của máy khách).
