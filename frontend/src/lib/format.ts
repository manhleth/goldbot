const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });

export const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
export const fmt = (v: number | null | undefined, digits = 2) => (isNum(v) ? v.toFixed(digits) : "—");
export const money = (v: number | null | undefined) => (isNum(v) ? usd.format(v) : "—");
export const signedMoney = (v: number | null | undefined) => (isNum(v) ? `${v > 0 ? "+" : ""}${usd.format(v)}` : "—");
export const signed = (v: number | null | undefined, digits = 2) => (isNum(v) ? `${v > 0 ? "+" : ""}${v.toFixed(digits)}` : "—");
export const pct = (ratio: number | null | undefined, digits = 1) => (isNum(ratio) ? `${(ratio * 100).toFixed(digits)}%` : "—");
export const pctValue = (v: number | null | undefined, digits = 1) => (isNum(v) ? `${v.toFixed(digits)}%` : "—");

export const timeLocal = (sec: number) => new Date(sec * 1000).toLocaleString("vi-VN", { hour12: false });
export const isoLocal = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("vi-VN", { hour12: false }) : "—";
export const isoSeconds = (iso: string) => Date.parse(iso) / 1000;
export const dateShort = (sec: number) => new Date(sec * 1000).toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "2-digit" });

/** Lệch múi giờ của máy (giây) — biểu đồ giá hiển thị theo giờ máy. */
export const TZ_OFFSET = -new Date().getTimezoneOffset() * 60;

/** Độ dài một nến theo khung (giây). */
export const TF_SECONDS: Record<string, number> = {
  M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H2: 7200, H4: 14400, D1: 86400, W1: 604800,
};

/** Khung gần nhất có trong `available` không lớn hơn `tf` (vd H2 → H1 khi chart không có H2); không có thì khung đầu. */
export function nearestTf(tf: string, available: string[]): string | null {
  if (available.includes(tf)) return tf;
  const want = TF_SECONDS[tf] ?? 0;
  const smaller = available.filter((t) => (TF_SECONDS[t] ?? Infinity) <= want);
  return smaller.sort((a, b) => TF_SECONDS[b] - TF_SECONDS[a])[0] ?? available[0] ?? null;
}
