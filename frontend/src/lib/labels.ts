export const SETUP_LABEL: Record<string, string> = {
  fvg_retest: "FVG retest",
  sr_flip_retest: "S/R đổi vai",
  sweep_reversal: "Quét thanh khoản",
  trendline_break_retest: "Phá trendline",
  sweep_mss_fvg: "Sweep → MSS → FVG",
  judas_swing: "Judas swing (phiên Á)",
  range_breakout: "Breakout range (H1 theo H4)",
};

export const SETUP_ABBR: Record<string, string> = {
  fvg_retest: "FVG", sr_flip_retest: "SRF", sweep_reversal: "SWP", trendline_break_retest: "TLB",
  sweep_mss_fvg: "MSS", judas_swing: "JDS", range_breakout: "RBO",
};

export const REJECT_LABEL: Record<string, string> = {
  tp1_rr_too_low: "Mục tiêu gần nhất chưa đạt R:R tối thiểu",
  no_tp1_target: "Không có mục tiêu cấu trúc",
  sl_too_far: "SL quá xa (vượt giới hạn ATR)",
  sl_wrong_side: "SL sai phía",
  rsi_overbought: "RSI quá mua",
  rsi_oversold: "RSI quá bán",
  score_below_min: "Điểm confluence thấp",
  same_direction_same_zone: "Đã có lệnh cùng chiều cùng vùng",
  max_open_trades: "Đủ số lệnh mở tối đa",
  daily_loss_limit: "Chạm giới hạn lỗ ngày",
  paused_after_losses: "Tạm dừng sau chuỗi thua",
  spread_too_wide: "Spread quá rộng",
  blocked_window: "Khung giờ cấm",
  news_blackout: "Gần giờ ra tin",
  news_forecast_against: "Dự báo tin ngược chiều",
  news_forecast_not_aligned: "Dự báo tin không cùng chiều",
  lot_below_minimum: "Lot nhỏ hơn mức tối thiểu",
  atr_unavailable: "Chưa có ATR",
  outside_killzone: "Ngoài killzone",
  after_flat_time: "Sau giờ đóng lệnh (flat_time)",
  learning_insufficient: "Loại mẫu hình chưa đủ kết quả nháp",
  learning_negative: "Loại mẫu hình đang thua gần đây",
  against_channel_bias: "Ngược hướng channel MJ Capital",
  no_channel_bias: "Không có nhận định channel",
  max_trades_per_day: "Đủ số lệnh trong ngày",
  stale_signal: "Tín hiệu cũ",
  manual_bias: "Bạn đang chặn chiều này (điều chỉnh xu hướng)",
  same_direction_open: "Đã có lệnh cùng chiều đang mở",
  same_direction_at_risk: "Lệnh cùng chiều chưa dời SL về hòa vốn",
  late_manual: "Đã vào trễ bằng tay",
  news_window: "Hoãn: sát giờ tin mạnh",
  news_unsettled: "Hoãn: chờ thị trường ổn định sau tin",
  spread_wide: "Hoãn: spread quá rộng",
  guard_delayed: "Đã vào sau khi hết hoãn (tin/spread)",
  late_not_filled: "Lệnh nháp không khớp",
  late_closed: "Đã hết hiệu lực (chạm SL/TP hoặc hết giờ)",
  late_too_old: "Quá hạn vào trễ",
  late_sl_hit: "Giá đã qua SL",
  late_chased: "Giá đã chạy quá xa, không đuổi",
  late_missing: "Không còn trong danh sách vào trễ",
  late_disabled: "Chưa bật vào lệnh trễ",
  request_error: "Bot lỗi khi xử lý yêu cầu (xem log bot)",
  close_missing: "Lệnh không còn mở (có thể vừa chạm SL)",
  dry_run: "Bot đang chạy thử (dry-run), không gửi lệnh",
  stop_file: "Kill switch đang bật",
  order_failed: "Gửi lệnh thất bại",
  lot_too_small: "Lot nhỏ hơn mức tối thiểu",
  expired: "Lệnh chờ hết hạn",
  cancelled: "Lệnh chờ bị huỷ",
};

/** Loại mẫu hình của ONE (phần `loại@khung` trong khoá lệnh). */
export const KIND_LABEL: Record<string, string> = {
  flag: "Cờ", triangle_break: "Phá tam giác", channel_break: "Phá kênh", neckline_break: "Thủng neckline",
  channel_bounce: "Bật cạnh kênh", broadening_break: "Phá mẫu hình loe", asia_box: "Phá hộp Á",
  tl_bounce: "Bật trendline",
  double_top: "Hai đỉnh", double_bottom: "Hai đáy", head_shoulders: "Vai-đầu-vai", inv_head_shoulders: "Vai-đầu-vai ngược",
  wedge_break: "Phá nêm", squeeze_break: "Phá vùng sau nén", tl_wave: "Phá trendline sóng", range_break: "Phá vùng đi ngang",
  ichimoku: "Ichimoku (Tenkan cắt Kijun)",
  tl_break: "Phá trendline", zone_bounce: "Bật vùng", zone_break: "Phá vùng", levels: "Mức Vào/SL/TP bạn đặt",
};

/** "flag@H4" hoặc khoá "one_swing:flag@H4:2026…:BUY" → "Cờ · H4". */
export function kindLabel(value: string | null | undefined): string {
  if (!value) return "—";
  const part = value.includes(":") ? value.split(":")[1] ?? value : value;
  const [kind, tf] = part.split("@");
  return `${KIND_LABEL[kind] ?? kind}${tf ? ` · ${tf}` : ""}`;
}

export const NEWS_LABEL: Record<string, string> = {
  aligned: "Cùng chiều", against: "Ngược chiều", neutral: "Trung tính", none: "Không có tin",
};

export const RULE_LABEL: Record<string, string> = {
  off: "Tắt — chỉ hiển thị",
  block_against: "Bỏ tín hiệu ngược chiều dự báo",
  require_aligned: "Chỉ vào khi cùng chiều dự báo",
};

export const label = (map: Record<string, string>, key: string | null | undefined) => (key ? map[key] ?? key : "—");

/** Lý do thoát lệnh (phần sau dấu ":" của exit_reason, vd "single:trail"). */
export const EXIT_LABEL: Record<string, string> = {
  sl: "Chạm SL", trail: "SL dời (chốt theo đỉnh/đáy)", tp: "Chạm TP", tp1: "Chạm TP1", time: "Đóng theo giờ",
  end_of_data: "Hết dữ liệu backtest", invalidation: "Phá mốc vô hiệu", manual: "Đóng tay",
  signal_exit: "Tín hiệu thoát (vd Tenkan cắt ngược Kijun)",
};
export const exitLabel = (reason: string | null | undefined) => label(EXIT_LABEL, reason?.split(":").pop());

export const BOT_LABEL: Record<string, string> = { swing: "Bot swing", day: "Bot trong ngày", live: "Bot cũ" };
