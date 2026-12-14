import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createChart, CrosshairMode, LineStyle,
  type IChartApi, type IPriceLine, type ISeriesApi, type ITimeScaleApi, type SeriesMarker, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { useAnalysis, useBotOverlays, useCandles, useDrawingPlans, useMarketMap, useNews, usePositions, useSmc, useTrades } from "../../api/hooks";
import type { Analysis, BotIchimoku, BotOverlays, Candle, MarketMapEntry, Smc, ZoneOverlay } from "../../api/types";
import { LABEL_EXTEND_PX, type Shape } from "../../lib/drawing";
import { isoSeconds, TF_SECONDS, TZ_OFFSET } from "../../lib/format";
import { SETUP_ABBR, kindLabel } from "../../lib/labels";
import { useUi, type Overlay } from "../../state/ui";
import type { ShapeEditor } from "../../state/shapeEditor";
import { emaPoints, useCandleHistory } from "../../state/candleHistory";
import { CHART } from "../../theme";
import { EntryFocusCard } from "../market/EntryFocusCard";
import { DrawingLayer, type ChartApi } from "./DrawingLayer";

const FVG_EACH_SIDE = 3;
const SETUP_EDGE_BARS = 6;  // cạnh mẫu hình kéo dài tới sau nến phá (giống ảnh lý do vào lệnh)
const FOCUS_PAD_BARS = 12;  // bấm điểm vào: chừa thêm N nến trước điểm đầu mẫu hình / sau nến hiện tại
const FOCUS_CARD_SHARE = 0.4;  // phần bên trái khung nhìn để trống cho thẻ lý do (mẫu hình nằm phần còn lại)
const GUTTER_PX = LABEL_EXTEND_PX + 200;  // khoảng trống bên phải nến cuối: đoạn kéo dài + nhãn dài nhất (~190px)
const VIEW_BARS = 160;  // số nến nhìn thấy khi mở khung
const ROLE = {
  resistance: { color: "#ef5350", name: "Kháng cự" },
  support: { color: "#2f80ed", name: "Hỗ trợ" },
  inside: { color: "#ffb74d", name: "Giá trong vùng" },
};
const LINE_COLOR = { support: "#2f80ed", resistance: "#ef5350" };
const CHANNEL = { color: "#d4e157", name: { channel: "Kênh", wedge: "Nêm", triangle: "Tam giác" } as Record<string, string> };
const SETUP_COLOR: Record<string, string> = { BUY: "#5b9cf0", SELL: "#e68a3a", NEUTRAL: "#787b86" };
const ENTRY_FADED: Record<string, string> = { BUY: "rgba(91,156,240,.45)", SELL: "rgba(230,138,58,.45)" };

/** [đường, màu, độ dày] Ichimoku của bot. */
const ICHIMOKU_LINES: [Exclude<keyof BotIchimoku, "tf" | "own">, string, 1 | 2][] = [
  ["span_a", "#26a69a", 1], ["span_b", "#ef5350", 1], ["chikou", "#8d8d8d", 1], ["kijun", "#ba68c8", 2], ["tenkan", "#26c6da", 2],
];
const CLOUD = { up: "rgba(38,166,154,.16)", down: "rgba(239,83,80,.16)" };
interface CloudPoint { t: UTCTimestamp; a: number; b: number }
const MAX_FUTURE_BARS = 3000;  // giới hạn số nến tương lai khi kéo mây tới trước trên khung nhỏ

type Bar = Candle & { time: UTCTimestamp };
interface DrawZone { low: number; high: number; start: number; fill: string; line: string; label: string }

const shift = (t: number) => (t + TZ_OFFSET) as UTCTimestamp;

type View = { from: number; to: number };
const pendingView = new WeakMap<IChartApi, View>();

/** Đặt khung nhìn: thư viện chỉ áp ở khung hình kế tiếp, nên nhớ lại để lần đọc ngay sau (cùng lượt render) không
 *  lấy khung cũ rồi ghi đè. */
function setView(chart: IChartApi, view: View) {
  pendingView.set(chart, view);
  chart.timeScale().setVisibleLogicalRange(view);
  requestAnimationFrame(() => { if (pendingView.get(chart) === view) pendingView.delete(chart); });
}

function getView(chart: IChartApi): View | null {
  return pendingView.get(chart) ?? chart.timeScale().getVisibleLogicalRange();
}

/** Số nến trống bên phải nến cuối để còn `GUTTER_PX` (tối đa nửa chart) khi khung nhìn có `bars` nến. */
function gutterBars(chart: IChartApi, bars: number): number {
  const w = chart.timeScale().width();
  if (!w) return 8;
  const px = Math.min(w / 2, GUTTER_PX);
  return Math.ceil((px * bars) / (w - px));
}

function snapToBar(bars: Bar[], t: number): UTCTimestamp | null {
  if (!bars.length || t < bars[0].time) return null;
  let lo = 0;
  let hi = bars.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (bars[mid].time <= t) lo = mid; else hi = mid - 1;
  }
  return bars[lo].time;
}

/** Đường khung bot (mốc = giờ đóng nến khung `tfStep`) trên lưới nến chart (bước `step`): mỗi nến lấy giá trị đã biết
 *  lúc nến đó đóng; thêm nến tương lai cùng bước tới hết phần mây vẽ tới trước. */
function onGrid(points: [number, number][], times: number[], step: number, tfStep: number) {
  const out: { time: UTCTimestamp; value: number }[] = [];
  if (!points.length || !times.length) return out;
  const end = points[points.length - 1][0];
  const grid = [...times];
  for (let t = times[times.length - 1] + step, k = 0; t + step <= end && k < MAX_FUTURE_BARS; t += step, k++) grid.push(t);
  let j = -1;
  for (const t of grid) {
    if (t >= end + tfStep) break;
    while (j + 1 < points.length && points[j + 1][0] <= t + step) j++;
    if (j >= 0) out.push({ time: shift(t), value: points[j][1] });
  }
  return out;
}

/** Mây Ichimoku: tứ giác giữa Senkou A và B từng nến (xanh khi A ≥ B), chỉ phần đang nhìn thấy. */
function cloudSvg(cloud: CloudPoint[], scale: ITimeScaleApi<Time>, series: ISeriesApi<"Candlestick">, width: number,
  height: number): SVGSVGElement {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", String(width));
  svg.setAttribute("height", String(height));
  Object.assign(svg.style, { position: "absolute", left: "0", top: "0", pointerEvents: "none" });
  let prev: { x: number; ya: number; yb: number; up: boolean } | null = null;
  for (const c of cloud) {
    const x = scale.timeToCoordinate(c.t);
    const ya = series.priceToCoordinate(c.a);
    const yb = series.priceToCoordinate(c.b);
    const cur = x === null || ya === null || yb === null ? null : { x, ya, yb, up: c.a >= c.b };
    if (prev && cur && cur.x >= 0 && prev.x <= width) {
      const poly = document.createElementNS(ns, "polygon");
      poly.setAttribute("points", `${prev.x},${prev.ya} ${cur.x},${cur.ya} ${cur.x},${cur.yb} ${prev.x},${prev.yb}`);
      poly.setAttribute("fill", prev.up ? CLOUD.up : CLOUD.down);
      svg.appendChild(poly);
    }
    prev = cur;
  }
  return svg;
}

/** Chỉ giữ các vùng gần giá nhất mỗi phía để biểu đồ không bị rối. */
function nearestZones(zones: ZoneOverlay[], price: number, perSide: number): ZoneOverlay[] {
  const dist = (z: ZoneOverlay) => Math.min(Math.abs(z.low - price), Math.abs(z.high - price));
  const above = zones.filter((z) => z.low > price).sort((a, b) => dist(a) - dist(b)).slice(0, perSide);
  const below = zones.filter((z) => z.high < price).sort((a, b) => dist(a) - dist(b)).slice(0, perSide);
  return [...zones.filter((z) => z.low <= price && price <= z.high), ...above, ...below];
}

/** SMC (chỉ xem): màu theo chiều phá / vai trò. */
const SMC = {
  BUY: "#089981", SELL: "#f23645", liquidity: "#ff9800", ote: "#ffb74d",
  premium: "rgba(242,54,69,.05)", discount: "rgba(8,153,129,.05)",
  level: { PDH: "#b39ddb", PDL: "#b39ddb", PWH: "#4dd0e1", PWL: "#4dd0e1" } as Record<string, string>, session: "#ffd54f",
};
const SMC_LABEL = { BOS: "BOS", CHOCH: "CHoCH" } as const;
const EQ_STATUS = { active: "", swept: " · đã quét", broken: " · đã phá" } as const;

/** Vùng SMC: Premium / Discount (nền mờ), OTE, Breaker gần giá. */
function smcZones(smc: Smc | undefined, price: number): DrawZone[] {
  const out: DrawZone[] = [];
  const r = smc?.range;
  if (r && !r.broken) {  // đỉnh/đáy mạnh đã bị đóng cửa phá → range hết ý nghĩa
    const start = shift(r.start);
    out.push({ low: r.equilibrium, high: r.top.price, start, fill: SMC.premium, line: SMC.SELL, label: "Premium" });
    out.push({ low: r.bottom.price, high: r.equilibrium, start, fill: SMC.discount, line: SMC.BUY, label: "Discount" });
    out.push({ low: r.ote.low, high: r.ote.high, start, fill: "rgba(255,183,77,.10)", line: SMC.ote,
      label: `OTE ${Math.round(r.ote.from * 100)}–${Math.round(r.ote.to * 100)}%` });
  }
  nearestZones(smc?.breakers ?? [], price, FVG_EACH_SIDE).forEach((z) => out.push({ ...z, start: shift(z.start),
    label: `Breaker ${z.direction === "BUY" ? "hỗ trợ" : "kháng cự"}`, fill: "rgba(120,123,134,.12)",
    line: z.direction === "BUY" ? SMC.BUY : SMC.SELL }));
  return out;
}

/** Nét SMC (chỉ đọc): BOS/CHoCH, đỉnh/đáy mạnh–yếu, EQ 50%, EQH/EQL, đường quét thanh khoản, PDH/PDL/PWH/PWL, phiên. */
function smcShapes(smc: Smc | undefined, last: number | undefined): Shape[] {
  if (!smc || last === undefined) return [];
  const out: Shape[] = [];
  (smc.structure ?? []).forEach((b, i) => {
    const swing = b.scope === "swing";
    out.push({ id: `smc_b${i}`, kind: "trend", role: "bot", points: [{ t: b.from, p: b.level }, { t: b.to, p: b.level }],
      text: `${swing ? "" : "i"}${SMC_LABEL[b.kind]}`,
      style: { color: SMC[b.direction as "BUY" | "SELL"], width: swing ? 1.5 : 1, dash: swing ? undefined : "4 3", opacity: swing ? 1 : 0.8 } });
  });
  const r = smc.range;
  if (r) {
    [r.top, r.bottom].forEach((pt, i) => out.push({ id: `smc_r${i}`, kind: "trend", role: "bot", labelRight: true,
      points: [{ t: pt.time, p: pt.price }, { t: last, p: pt.price }],
      text: `${pt.label}${r.broken && pt.label.startsWith("Strong") ? " · đã phá" : ""}`,
      style: { color: pt.label.startsWith("Strong") ? SMC[i ? "BUY" : "SELL"] : CHART.axis, width: 1.5 } }));
    if (!r.broken) out.push({ id: "smc_eq", kind: "trend", role: "bot", labelRight: true, text: "EQ 50%",
      points: [{ t: r.start, p: r.equilibrium }, { t: last, p: r.equilibrium }], style: { color: CHART.axis, width: 1, dash: "2 3" } });
  }
  (smc.equal ?? []).forEach((e, i) => {
    const active = e.status === "active";
    out.push({ id: `smc_e${i}`, kind: "trend", role: "bot", labelRight: active, text: `${e.kind}${EQ_STATUS[e.status]}`,
      points: [{ t: e.a.t, p: e.level }, { t: e.end ?? last, p: e.level }],
      marks: [e.a, e.b].map((m) => ({ t: m.t, p: m.p, below: e.side === "low" })),
      style: { color: SMC.liquidity, width: 1.2, dash: active ? undefined : "4 3", opacity: active ? 1 : 0.6 } });
  });
  (smc.sweeps ?? []).forEach((w, i) => out.push({ id: `smc_w${i}`, kind: "trend", role: "bot",
    points: [{ t: w.from, p: w.level }, { t: w.time, p: w.level }], style: { color: SMC.liquidity, width: 1, dash: "1 3" } }));
  (smc.levels ?? []).forEach((lv, i) => out.push({ id: `smc_l${i}`, kind: "trend", role: "bot", labelRight: true, text: lv.name,
    points: [{ t: lv.start, p: lv.price }, { t: last, p: lv.price }],
    style: { color: SMC.level[lv.name] ?? SMC.session, width: 1, dash: "6 4" } }));
  return out;
}

function zonesToDraw(a: Analysis | undefined, bars: Bar[], ov: Record<Overlay, boolean>, smc?: Smc): DrawZone[] {
  if (!bars.length) return [];
  const out: DrawZone[] = [];
  const price = bars[bars.length - 1].close;
  if (ov.smc) out.push(...smcZones(smc, price));
  if (!a?.ready || !a.overlays) return out;
  if (ov.fvg) nearestZones(a.overlays.fvgs, price, FVG_EACH_SIDE).forEach((z) => out.push({ ...z, start: shift(z.start), label: "FVG",
    fill: z.direction === "BUY" ? "rgba(38,166,154,.12)" : "rgba(239,83,80,.12)", line: z.direction === "BUY" ? CHART.candleUp : CHART.candleDown }));
  if (ov.ob) nearestZones(a.overlays.order_blocks, price, FVG_EACH_SIDE).forEach((z) => out.push({ ...z, start: shift(z.start), label: "OB", fill: "rgba(144,133,233,.12)", line: "#9085e9" }));
  return out;
}

/** Đánh số các lần chạm theo loại: Đỉnh 1, 2… / Đáy 1, 2… */
function touchMarks(touches: BotOverlays["sr"][number]["touches"]) {
  const n = { high: 0, low: 0 };
  return touches.map((m) => {
    const kind = m.kind ?? "low";
    n[kind] += 1;
    return { t: m.t, p: m.p, text: `${kind === "high" ? "Đỉnh" : "Đáy"} ${n[kind]}` };
  });
}

/** Vùng / trendline của khung lớn hơn khung chart (Active Trading Lớp 14: khung lớn quyết định) vẽ đậm hơn. */
const higherTf = (bot: BotOverlays, tf: string) => !!bot.tf && (TF_SECONDS[tf] ?? 0) > (TF_SECONDS[bot.tf] ?? 0);

/** Vùng S/R quan trọng (dải ngang từ lần chạm đầu, đánh dấu từng đỉnh/đáy, × = lần thử: râu xuyên rồi đóng cửa quay
 *  lại), trendline quan trọng nhất mỗi phía (liền: còn hiệu lực; đứt: đã phá, giá đang retest) kèm đường kênh song song
 *  (chấm), khung lớn đậm hơn + cạnh mẫu hình các setup đã quét. */
function botShapes(bot: BotOverlays | undefined, ov: Record<Overlay, boolean>): Shape[] {
  if (!bot) return [];
  const out: Shape[] = [];
  if (ov.sr) {
    bot.sr.forEach((z, i) => {
      const role = ROLE[z.role];
      const tests = z.tests ?? [];
      out.push({ id: `sr${i}`, kind: "zone", role: "bot", points: [{ t: z.start, p: z.high }, { t: z.extend_to, p: z.low }],
        text: `${role.name} ${z.tf} · ${z.touches.length} chạm${tests.length ? ` · ${tests.length} thử` : ""}`,
        marks: [...touchMarks(z.touches), ...tests.map((m) => ({ t: m.t, p: m.p, kind: "test" as const }))],
        labelRight: true, style: { color: role.color, width: higherTf(bot, z.tf) ? 2.5 : 1.5 } });
    });
    (bot.channels ?? []).forEach((c, i) => c.edges.forEach((e, j) => out.push({
      id: `ch${i}_${j}`, kind: "trend", role: "bot", points: e.points.map(([t, p]) => ({ t, p })), extendTo: e.extend_to,
      text: `${CHANNEL.name[c.shape] ?? c.shape} ${c.tf} · ${e.touches} chạm${c.state === "broken" ? " · đã phá" : ""}`,
      labelRight: true, marks: e.marks.map((m) => ({ t: m.t, p: m.p })),
      style: { color: CHANNEL.color, width: 2, dash: c.state === "broken" ? "6 4" : undefined },
    })));
  }
  if (ov.trendlines) {
    bot.trendlines.forEach((l, i) => {
      const color = l.side > 0 ? LINE_COLOR.support : LINE_COLOR.resistance;
      const width = higherTf(bot, l.tf) ? 3 : 2;
      out.push({
        id: `tl${i}`, kind: "trend", role: "bot", points: l.points.map(([t, p]) => ({ t, p })), extendTo: l.extend_to,
        text: `Trendline ${l.tf} · ${l.touches} chạm${l.state === "broken" ? " · đã phá, retest" : ""}`, labelRight: true,
        marks: l.marks.map((m) => ({ t: m.t, p: m.p })),
        style: { color, width, dash: l.state === "broken" ? "6 4" : undefined },
      });
      const ch = l.channel;
      if (ch) out.push({  // cạnh kênh song song: màu phía đối diện (kênh tăng → cạnh trên là kháng cự)
        id: `tlc${i}`, kind: "trend", role: "bot", points: l.points.map(([t, p]) => ({ t, p: p + ch.offset })),
        extendTo: l.extend_to, text: `Kênh ${l.tf} · ${ch.touches} chạm`, labelRight: true,
        marks: ch.marks.map((m) => ({ t: m.t, p: m.p })),
        style: { color: l.side > 0 ? LINE_COLOR.resistance : LINE_COLOR.support, width: width - 0.5, dash: "2 4" },
      });
    });
  }
  if (ov.setups) {
    bot.setups.forEach((s) => s.edges.forEach(([t1, p1, t2, p2], j) => out.push({
      id: `su${s.id}_${j}`, kind: "trend", role: "bot", points: [{ t: t1, p: p1 }, { t: t2, p: p2 }],
      extendTo: s.breakout + SETUP_EDGE_BARS * (TF_SECONDS[s.tf ?? "H1"] ?? 3600),
      style: { color: SETUP_COLOR[s.direction], width: 1.2, dash: s.accepted ? undefined : "3 3", opacity: s.accepted ? 0.9 : 0.5 },
    })));
  }
  return out;
}

/** Điểm vào đang chọn: cạnh mẫu hình / trendline (cạnh sẽ bị phá đậm hơn), đánh số từng đỉnh/đáy chạm. */
function focusShapes(e: MarketMapEntry | null): Shape[] {
  if (!e) return [];
  return e.lines.map((l, i) => ({
    id: `focus${i}`, kind: "trend", role: "bot", points: l.points.map(([t, p]) => ({ t, p })), extendTo: l.extend_to,
    text: `${l.label} · ${l.marks.length} chạm`, labelRight: true,
    marks: l.marks.map((m, j) => ({ t: m.t, p: m.p, text: `${l.side > 0 ? "Đáy" : "Đỉnh"} ${j + 1}` })),
    style: { color: SETUP_COLOR[e.direction], width: l.broken || e.source === "trendline" ? 2.5 : 1.5 },
  }));
}

/** Nét vẽ tay trên chart chính (do ChartPanel giữ trạng thái và tự lưu). */
export interface ChartDrawing {
  editor: ShapeEditor;
  colors: Record<string, string>;
}

export function PriceChart({ drawing }: { drawing?: ChartDrawing }) {
  const { tf, overlays } = useUi();
  const candles = useCandles(tf, true);
  const history = useCandleHistory(tf, candles.data?.candles);
  const loadOlder = useRef(history.loadOlder);
  loadOlder.current = history.loadOlder;
  const analysis = useAnalysis(tf);
  const smc = useSmc(tf, overlays.smc);
  const { source, focus, setFocus } = useUi();
  const trades = useTrades(source);
  const news = useNews();
  const positions = usePositions();
  const since = history.bars[0]?.time ?? null;
  const bot = useBotOverlays(source, since, tf, overlays.sr || overlays.trendlines || overlays.setups || overlays.ichimoku);
  const botName = source.startsWith("bot:") ? source.slice(4) : "";
  const map = useMarketMap(overlays.entries || focus ? botName : "");
  const drawn = useDrawingPlans(botName);  // phương án từ nét vẽ: cùng cách chọn / vẽ / mô tả như điểm vào tiềm năng
  const focused = useMemo(() => [...(map.data?.entries ?? []), ...(drawn.data?.plans ?? [])]
    .find((e) => e.id === focus?.id) ?? null, [map.data, drawn.data, focus]);

  const boxRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const emaRef = useRef<Record<string, ISeriesApi<"Line">>>({});
  const ichiRef = useRef<Record<string, ISeriesApi<"Line">>>({});
  const linesRef = useRef<IPriceLine[]>([]);
  const entryLinesRef = useRef<IPriceLine[]>([]);
  const barsRef = useRef<Bar[]>([]);
  const zonesRef = useRef<DrawZone[]>([]);
  const cloudRef = useRef<CloudPoint[]>([]);
  const lastTfRef = useRef<string | null>(null);
  const firstRef = useRef<number | null>(null);
  const scrolledRef = useRef<string | null>(null);  // điểm vào + khung đã cuộn tới (chỉ cuộn một lần mỗi lần chọn)
  const LOAD_EDGE_BARS = 20;  // còn ≤ N nến bên trái khung nhìn thì nạp thêm nến cũ
  const [api, setApi] = useState<ChartApi | null>(null);

  const drawZones = useCallback(() => {
    const chart = chartRef.current;
    const series = candleRef.current;
    const layer = overlayRef.current;
    if (!chart || !series || !layer) return;
    layer.replaceChildren();
    const bars = barsRef.current;
    if (!bars.length) return;
    const scale = chart.timeScale();
    const width = scale.width();
    const first = bars[0].time;
    if (cloudRef.current.length > 1) layer.appendChild(cloudSvg(cloudRef.current, scale, series, width, layer.clientHeight));
    for (const z of zonesRef.current) {
      const top = series.priceToCoordinate(z.high);
      const bottom = series.priceToCoordinate(z.low);
      if (top === null || bottom === null) continue;
      let x = z.start <= first ? 0 : scale.timeToCoordinate(z.start as UTCTimestamp);
      if (x === null) continue;
      x = Math.max(0, x);
      if (x >= width) continue;
      const div = document.createElement("div");
      div.className = "chart-zone";
      Object.assign(div.style, {
        left: `${x}px`, width: `${width - x}px`, top: `${Math.min(top, bottom)}px`,
        height: `${Math.max(2, Math.abs(bottom - top))}px`, background: z.fill, borderColor: z.line,
      });
      const label = document.createElement("span");
      label.textContent = z.label;
      label.style.color = z.line;
      div.appendChild(label);
      layer.appendChild(div);
    }
  }, []);

  // Tạo chart một lần.
  useEffect(() => {
    const box = boxRef.current!;
    const chart = createChart(box, {
      autoSize: true,
      layout: { background: { color: CHART.surface }, textColor: CHART.text, fontFamily: "Inter, Segoe UI, sans-serif" },
      grid: { vertLines: { color: CHART.grid }, horzLines: { color: CHART.grid } },
      rightPriceScale: { borderColor: CHART.grid },
      timeScale: { borderColor: CHART.grid, timeVisible: true, secondsVisible: false, rightOffset: 8 },
      crosshair: { mode: CrosshairMode.Normal },
    });
    candleRef.current = chart.addCandlestickSeries({
      upColor: CHART.candleUp, downColor: CHART.candleDown, borderVisible: false,
      wickUpColor: CHART.candleUp, wickDownColor: CHART.candleDown,
    });
    chartRef.current = chart;
    setApi({ chart, series: candleRef.current });
    let frame = 0;
    const schedule = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(drawZones); };
    chart.timeScale().subscribeVisibleLogicalRangeChange(schedule);
    const nearLeft = (range: { from: number } | null) => { if (range && range.from < LOAD_EDGE_BARS) void loadOlder.current(); };
    chart.timeScale().subscribeVisibleLogicalRangeChange(nearLeft);
    const resize = new ResizeObserver(schedule);
    resize.observe(box);
    const onMove = (e: MouseEvent) => { if (e.buttons) schedule(); };
    box.addEventListener("wheel", schedule, { passive: true });
    box.addEventListener("mousemove", onMove);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      box.removeEventListener("wheel", schedule);
      box.removeEventListener("mousemove", onMove);
      setApi(null);
      chart.remove();
      chartRef.current = null;
      candleRef.current = null;
      emaRef.current = {};
      ichiRef.current = {};
      linesRef.current = [];
      entryLinesRef.current = [];
    };
  }, [drawZones]);

  // Nến + EMA.
  useEffect(() => {
    const chart = chartRef.current;
    const series = candleRef.current;
    if (!chart || !series || !candles.data || !history.bars.length) return;
    const bars = history.bars.map((c) => ({ ...c, time: shift(c.time) }));
    // Nạp thêm nến cũ phía trước: dời khung nhìn đúng số nến vừa thêm để chart không nhảy.
    const range = getView(chart);
    const prevFirst = firstRef.current;
    const newTf = lastTfRef.current !== tf;
    const added = prevFirst !== null && !newTf ? bars.findIndex((b) => b.time === prevFirst) : 0;
    firstRef.current = bars[0].time;
    barsRef.current = bars;
    // Ichimoku khung cũ nằm trên lưới thời gian khác (dài hơn về quá khứ) làm lệch chỉ số nến khi đặt khung nhìn.
    if (newTf) Object.values(ichiRef.current).forEach((s) => s.setData([]));
    series.setData(bars);
    Object.keys(candles.data.ema).forEach((period, i) => {  // EMA tính trên toàn bộ nến (kể cả nến cũ vừa nạp)
      if (!emaRef.current[period]) {
        emaRef.current[period] = chart.addLineSeries({
          color: CHART.emas[i % CHART.emas.length], lineWidth: 2, priceLineVisible: false,
          lastValueVisible: false, crosshairMarkerVisible: false, title: `EMA${period}`,
        });
      }
      emaRef.current[period].setData(emaPoints(bars, Number(period)).map((p) => ({ ...p, time: p.time as UTCTimestamp })));
    });
    if (newTf) {
      lastTfRef.current = tf;
      setView(chart, { from: Math.max(0, bars.length - VIEW_BARS), to: bars.length + gutterBars(chart, VIEW_BARS) });
    } else if (added > 0 && range) {
      setView(chart, { from: range.from + added, to: range.to + added });
    }
  }, [history.bars, candles.data, tf]);

  useEffect(() => {
    Object.values(emaRef.current).forEach((s) => s.applyOptions({ visible: overlays.ema }));
  }, [overlays.ema, history.bars]);

  // Ichimoku khung của bot (khi phương pháp của nguồn đang chọn có trigger ichimoku).
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || !tf) return;
    const ichi = overlays.ichimoku ? bot.data?.ichimoku : null;
    const times = history.bars.map((b) => b.time);
    const range = getView(chart);  // mây vẽ tới trước thêm nến tương lai: giữ khung nhìn
    const points: Record<string, { time: UTCTimestamp; value: number }[]> = {};
    for (const [key, color, width] of ICHIMOKU_LINES) {
      if (!ichiRef.current[key]) {
        ichiRef.current[key] = chart.addLineSeries({
          color, lineWidth: width, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        });
      }
      points[key] = ichi ? onGrid(ichi[key], times, TF_SECONDS[tf] ?? 3600, TF_SECONDS[ichi.tf] ?? 14400) : [];
      ichiRef.current[key].setData(points[key]);
    }
    if (range) setView(chart, range);
    const spanB = new Map(points.span_b.map((p) => [p.time, p.value]));
    cloudRef.current = points.span_a.filter((p) => spanB.has(p.time)).map((p) => ({ t: p.time, a: p.value, b: spanB.get(p.time)! }));
    requestAnimationFrame(drawZones);
  }, [bot.data, history.bars, tf, overlays.ichimoku, drawZones]);

  // Marker: lệnh, tin, swing.
  useEffect(() => {
    const series = candleRef.current;
    const bars = barsRef.current;
    if (!series || !bars.length || !tf) return;
    const lastEnd = bars[bars.length - 1].time + TF_SECONDS[tf];
    const place = (t: number) => (t <= lastEnd ? snapToBar(bars, t) : null);
    const markers: SeriesMarker<Time>[] = [];
    if (overlays.trades) {
      for (const tr of trades.data ?? []) {
        const buy = tr.direction === "BUY";
        const entry = place(isoSeconds(tr.entry_time) + TZ_OFFSET);
        if (entry) markers.push({ time: entry, position: buy ? "belowBar" : "aboveBar", color: buy ? CHART.candleUp : CHART.candleDown,
          shape: buy ? "arrowUp" : "arrowDown", text: SETUP_ABBR[tr.setup] ?? tr.setup });
        const exit = tr.exit_time ? place(isoSeconds(tr.exit_time) + TZ_OFFSET) : null;
        if (exit) markers.push({ time: exit, position: buy ? "aboveBar" : "belowBar", shape: "circle",
          color: tr.r_multiple > 0 ? CHART.positive : CHART.negative, text: `${tr.r_multiple > 0 ? "+" : ""}${tr.r_multiple.toFixed(2)}R` });
      }
    }
    if (overlays.news) {
      for (const ev of news.data?.events ?? []) {
        const t = place(ev.time + TZ_OFFSET);
        if (t) markers.push({ time: t, position: "aboveBar", shape: "square", text: ev.title.slice(0, 18),
          color: ev.gold === "BUY" ? CHART.positive : ev.gold === "SELL" ? CHART.negative : CHART.warn });
      }
    }
    if (overlays.setups) {
      for (const s of bot.data?.setups ?? []) {
        const t = place(s.breakout + TZ_OFFSET);
        if (t) markers.push({ time: t, position: s.direction === "BUY" ? "belowBar" : "aboveBar", shape: "square", size: 0.6,
          color: s.accepted ? SETUP_COLOR[s.direction] : CHART.axis, text: s.accepted ? s.key.split(":")[1] ?? "" : "" });
      }
    }
    if (overlays.smc) {
      for (const w of smc.data?.sweeps ?? []) {
        const t = place(w.time + TZ_OFFSET);
        const sell = w.direction === "SELL";  // quét đỉnh → có thể giảm
        if (t) markers.push({ time: t, position: sell ? "aboveBar" : "belowBar", shape: sell ? "arrowDown" : "arrowUp",
          color: SMC.liquidity, size: 0.6, text: "Sweep" });
      }
    }
    if (overlays.swings && analysis.data?.overlays) {
      for (const s of analysis.data.overlays.swings) {
        const t = place(s.time + TZ_OFFSET);
        if (t) markers.push({ time: t, position: s.kind === "high" ? "aboveBar" : "belowBar", color: CHART.axis, shape: "circle", size: 0.4 });
      }
    }
    markers.sort((a, b) => (a.time as number) - (b.time as number));
    series.setMarkers(markers);
  }, [trades.data, news.data, analysis.data, bot.data, smc.data, overlays.trades, overlays.news, overlays.swings,
    overlays.setups, overlays.smc, history.bars, tf]);

  // Đường giá của lệnh đang mở.
  useEffect(() => {
    const series = candleRef.current;
    if (!series) return;
    linesRef.current.forEach((l) => series.removePriceLine(l));
    linesRef.current = [];
    if (!overlays.trades) return;
    const add = (price: number | null | undefined, color: string, title: string) => {
      if (price) linesRef.current.push(series.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title }));
    };
    for (const leg of positions.data?.legs ?? []) {
      add(leg.entry, CHART.axis, `${leg.leg} entry`);
      add(leg.broker?.sl ?? leg.sl, CHART.candleDown, `SL ${leg.leg}`);
      add(leg.broker?.tp ?? leg.tp, CHART.candleUp, `TP ${leg.leg}`);
    }
  }, [positions.data, overlays.trades]);

  // Điểm vào tiềm năng (bản đồ thị trường của bot đang chọn): bot sẽ vào = nét đứt đậm + SL; bị chặn = chấm mờ.
  // Đang chọn một điểm vào: chỉ vẽ điểm đó với Vào / SL / mục tiêu.
  useEffect(() => {
    const series = candleRef.current;
    if (!series) return;
    entryLinesRef.current.forEach((l) => series.removePriceLine(l));
    entryLinesRef.current = [];
    if (focused) {
      const add = (price: number | null, color: string, style: LineStyle, title: string, width: 1 | 2 = 1) => {
        if (price != null) entryLinesRef.current.push(series.createPriceLine({ price, color, lineWidth: width, lineStyle: style, axisLabelVisible: true, title }));
      };
      add(focused.level, SETUP_COLOR[focused.direction], LineStyle.Solid, `Vào ${focused.direction}`, 2);
      add(focused.sl, CHART.candleDown, LineStyle.Dashed, "SL");
      add(focused.target, CHART.candleUp, LineStyle.Dashed, `Mục tiêu${focused.rr != null ? ` ${focused.rr.toFixed(1)}R` : ""}`);
      return;
    }
    if (!overlays.entries) return;
    for (const e of map.data?.entries ?? []) {
      const ready = e.status === "ready";
      const name = `${e.direction} ${kindLabel(`${e.kind}@${e.tf}`)}`;
      entryLinesRef.current.push(series.createPriceLine({
        price: e.level, color: ready ? SETUP_COLOR[e.direction] : ENTRY_FADED[e.direction], lineWidth: ready ? 2 : 1,
        lineStyle: ready ? LineStyle.Dashed : LineStyle.SparseDotted, axisLabelVisible: ready, title: ready ? name : "",
      }));
      if (ready) entryLinesRef.current.push(series.createPriceLine({
        price: e.sl, color: CHART.candleDown, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false,
        title: `SL ${name}`,
      }));
    }
  }, [map.data, overlays.entries, focused]);

  // Chọn điểm vào: cuộn tới từ điểm đầu mẫu hình / trendline tới nến hiện tại (một lần, sau khi nến của khung đã nạp).
  useEffect(() => {
    const chart = chartRef.current;
    const bars = barsRef.current;
    if (!focused) { scrolledRef.current = null; return; }
    if (!chart || !bars.length || lastTfRef.current !== tf) return;
    const key = `${focused.id}:${tf}`;
    if (scrolledRef.current === key) return;
    scrolledRef.current = key;
    const start = Math.min(focused.start ?? Infinity, ...focused.lines.map((l) => l.points[0][0])) + TZ_OFFSET;
    const first = Math.max(0, bars.findIndex((b) => b.time >= start)) - FOCUS_PAD_BARS;
    const to = bars.length + Math.max(FOCUS_PAD_BARS, gutterBars(chart, (bars.length - first) / (1 - FOCUS_CARD_SHARE)));
    setView(chart, { from: first - ((to - first) * FOCUS_CARD_SHARE) / (1 - FOCUS_CARD_SHARE), to });
  }, [focused, history.bars, tf]);

  // Vùng S/R, FVG, OB, setup.
  useEffect(() => {
    zonesRef.current = zonesToDraw(analysis.data, barsRef.current, overlays, smc.data);
    requestAnimationFrame(drawZones);
  }, [analysis.data, smc.data, history.bars, overlays, drawZones]);

  // Đang xem một điểm vào: chỉ giữ vùng S/R của bot làm nền, bỏ trendline / setup khác cho khỏi lẫn với cạnh mẫu hình.
  const lastT = history.bars[history.bars.length - 1]?.time;
  const smcFixed = useMemo(() => (overlays.smc ? smcShapes(smc.data, lastT) : []), [overlays.smc, smc.data, lastT]);
  const fixed = useMemo(() => [...(focused
    ? [...botShapes(bot.data, { ...overlays, trendlines: false, setups: false }), ...focusShapes(focused)]
    : botShapes(bot.data, overlays)), ...smcFixed], [bot.data, overlays, focused, smcFixed]);

  const axis = useMemo(() => ({
    times: history.bars.map((c) => c.time + TZ_OFFSET), step: TF_SECONDS[tf ?? "H1"] ?? 3600,
  }), [history.bars, tf]);

  const error = candles.error?.message;
  return (
    <div className="chart-box" ref={boxRef}>
      <div className="chart-overlay" ref={overlayRef} />
      {drawing && <DrawingLayer api={api} axis={axis} offset={TZ_OFFSET} fixed={fixed} tf={tf ?? undefined} {...drawing} />}
      {error && <div className="chart-msg">{error}</div>}
      {history.loading && <div className="chart-loading">Đang nạp nến cũ…</div>}
      {focused && <EntryFocusCard entry={focused} notes={map.data?.notes ?? []} onClose={() => setFocus(null)} />}
    </div>
  );
}
