import type { EntryStatus, MarketMapEntry, PlanOutcome, PlanOutcomeStatus } from "../../api/types";
import { fmt, signed } from "../../lib/format";

interface StatusView { text: string; color: string; hint: string }

/** Trạng thái điểm vào tiềm năng (web/services/market_map.py): ready hoặc mã lý do chặn đầu tiên. */
export const ENTRY_STATUS: Record<EntryStatus, StatusView> = {
  ready: { text: "Bot sẽ vào", color: "teal", hint: "Qua các bộ lọc đã biết trước. Khi điều kiện xảy ra bot còn kiểm tra số lệnh đang mở, tin mạnh/spread." },
  against_filter: { text: "Ngược chiều lọc", color: "gray", hint: "Bộ lọc chiều của bot (EMA H4 / vĩ mô / xu hướng rõ) đang không cho chiều này — bot sẽ bỏ." },
  learning: { text: "Lớp học chặn", color: "gray", hint: "Loại tín hiệu này chưa đủ lệnh nháp hoặc trung bình chưa dương — bot sẽ bỏ." },
  sl_too_far: { text: "SL quá xa", color: "gray", hint: "Khoảng SL vượt giới hạn ATR của bot — bot sẽ bỏ." },
  line_used: { text: "Đường đã vào", color: "gray", hint: "Trendline này đã cho đủ số lệnh tối đa — bot không vào lại." },
  sr_room: { text: "Vùng S/R cản", color: "gray", hint: "Vùng S/R cứng phía trước gần hơn mức tối thiểu so với khoảng SL — bot sẽ bỏ." },
  weak_rr: { text: "R:R thấp", color: "gray", hint: "R:R ước tính tới TP thấp hơn mức tối thiểu." },
};

/** Phương án từ nét vẽ: chỉ đề xuất (bot không tự vào), nên "ready" = đạt chuẩn chứ không phải "bot sẽ vào". */
const PLAN_STATUS: Partial<Record<EntryStatus, StatusView>> = {
  ready: { text: "Đạt chuẩn", color: "teal", hint: "R:R đủ và thuận bộ lọc chiều của bot. Chỉ là đề xuất — bot không tự vào lệnh theo nét vẽ." },
  against_filter: { text: "Ngược bộ lọc bot", color: "gray", hint: "Bộ lọc chiều của bot đang không cho chiều này (EMA H4 / vĩ mô / xu hướng rõ)." },
};

export const statusView = (e: MarketMapEntry): StatusView =>
  (e.source === "drawing" ? PLAN_STATUS[e.status] : undefined) ?? ENTRY_STATUS[e.status];

/** Kết quả theo dõi phương án từ nét vẽ. */
export const OUTCOME: Record<PlanOutcomeStatus, { text: string; color: string }> = {
  pending: { text: "Chờ kích hoạt", color: "blue" },
  open: { text: "Đã vào", color: "yellow" },
  win: { text: "Thắng", color: "teal" },
  loss: { text: "Thua", color: "red" },
  timeout: { text: "Hết giờ giữ", color: "gray" },
  expired: { text: "Hết hạn", color: "gray" },
  invalidated: { text: "Huỷ", color: "gray" },
  withdrawn: { text: "Đã xoá nét", color: "gray" },
};

export function outcomeText(o: PlanOutcome): string {
  const base = OUTCOME[o.status].text;
  if (o.r != null) return `${base} ${signed(o.r, 2)}R`;
  if (o.status === "open" && o.entry_real != null) return `${base} ${fmt(o.entry_real)}`;
  return base;
}

/** Biểu tượng + màu cho một dòng lý do: đạt / chặn / thông tin. */
export const REASON_MARK = {
  pass: { icon: "✓", color: "teal" },
  block: { icon: "✗", color: "red" },
  info: { icon: "•", color: "dimmed" },
} as const;

export const reasonMark = (ok: boolean | null) => REASON_MARK[ok === null ? "info" : ok ? "pass" : "block"];
