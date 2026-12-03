import { useEffect, useMemo, useState } from "react";
import { Badge, Group, ScrollArea, SegmentedControl, Select, Stack, Switch, Table, Text, Tooltip } from "@mantine/core";
import { IconPencil } from "@tabler/icons-react";
import { useReversalBacktest, useReversalChart, useReversalOptions, useReversals, useReviewed, type ReversalFilter } from "../api/hooks";
import type {
  MoneyTrade, ReversalBacktest, ReversalChartData, ReversalList, ReversalReviewItem, ReversalSignal, ReversalStory,
} from "../api/types";
import { Panel } from "../components/layout/Panel";
import { Split } from "../components/layout/Split";
import { ReviewWorkbench } from "../components/trades/ReviewPanel";
import { KIND_LABEL, label } from "../lib/labels";
import { dateShort, fmt, money, pct, pctValue, signed, signedMoney, timeLocal } from "../lib/format";
import type { Shape } from "../lib/drawing";

const ZONE_COLOR = "#ab47bc";     // vùng S/R chứa cực trị mô hình
const TP_ZONE_COLOR = "#26a69a";  // vùng cản phía trước (TP)
const OTHER_ZONE_COLOR = "#78909c";
const CHOCH_COLOR = "#29b6f6";
const PATTERN_COLOR = "#ffffff";
const SQUEEZE_COLOR = "#ff9800";  // trendline nén ngược chiều (chặn lệnh đảo chiều)
const OTHER_ZONES = 4;          // số vùng S/R khác (gần giá vào nhất) vẽ thêm cho bối cảnh
const FOCUS_MAX_BARS = 200;     // mở chart tối đa N nến (khung tín hiệu) trước tín hiệu
const TF_SEC: Record<string, number> = { M15: 900, H1: 3600, H2: 7200, H4: 14400, D1: 86400 };
const EXIT_TEXT: Record<string, string> = { sl: "SL", tp: "TP", time: "hết hạn", end_of_data: "đang chạy", breakeven: "hòa vốn" };

const scopeOf = (s: ReversalSignal) => `reversal:${s.key}`;
const tone = (v: number | null | undefined) => (v == null ? "dimmed" : v > 0 ? "teal" : v < 0 ? "red" : "dimmed");

type DirFilter = "all" | "BUY" | "SELL";
type StatusFilter = "all" | "ok" | "rejected" | "blocked" | "unblocked";

interface Filters { dir: DirFilter; status: StatusFilter; kind: string | null }

function applyFilters(items: ReversalSignal[], f: Filters): ReversalSignal[] {
  return items.filter((s) => (f.dir === "all" || s.direction === f.dir)
    && STATUS_TEST[f.status](s)
    && (!f.kind || s.kind === f.kind));
}

const STATUS_TEST: Record<StatusFilter, (s: ReversalSignal) => boolean> = {
  all: () => true, ok: (s) => s.status === "ok", rejected: (s) => s.status !== "ok",
  blocked: (s) => s.blocked, unblocked: (s) => !s.blocked,
};

const toQuery = (f: Filters): ReversalFilter => ({ direction: f.dir === "all" ? null : f.dir,
  status: f.status === "all" ? null : f.status, kind: f.kind });

/** Nhãn ngắn của một cách trade, vd "Phá / SL xa / 2R". */
function shortLabel(key: string): string {
  const [e, s, t] = key.split("|");
  const sl = s === "near" ? "SL gần" : s === "broken" ? "SL sau mức phá" : "SL xa";
  return `${e === "retest" ? "Retest" : "Phá"} / ${sl} / ${t === "r2" ? "2R" : t === "height" ? "chiều cao" : "plan"}`;
}

/** Danh sách tín hiệu: bấm một dòng để mở chart vẽ/nhận xét; cột lãi/lỗ theo cách trade đang chọn. */
function SignalTable({ items, selected, onPick, reviewed, trades, order }: {
  items: ReversalSignal[]; selected: string | null; onPick: (k: string) => void; reviewed: Set<string>;
  trades: Record<string, MoneyTrade> | undefined; order?: Map<string, number>;
}) {
  return (
    <Table striped highlightOnHover verticalSpacing={4} fz="xs" stickyHeader>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Thời gian</Table.Th><Table.Th>Mẫu hình</Table.Th><Table.Th>Chiều</Table.Th>
          <Table.Th ta="right">R:R</Table.Th><Table.Th ta="right">SL/ATR</Table.Th><Table.Th>Bot</Table.Th>
          <Table.Th ta="right">Lãi/lỗ</Table.Th><Table.Th />
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {items.map((s) => {
          const t = trades?.[s.key];
          return (
            <Table.Tr key={s.key} onClick={() => onPick(s.key)} style={{ cursor: "pointer" }}
              bg={s.key === selected ? "var(--mantine-color-blue-light)" : undefined}>
              <Table.Td>{order?.has(s.key) && <b>#{order.get(s.key)! + 1} </b>}{dateShort(s.time)} {new Date(s.time * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</Table.Td>
              <Table.Td>{label(KIND_LABEL, s.kind)} · {s.tf}</Table.Td>
              <Table.Td><Badge size="xs" variant="light" color={s.direction === "BUY" ? "teal" : "red"}>{s.direction}</Badge></Table.Td>
              <Table.Td ta="right">{fmt(s.rr)}</Table.Td>
              <Table.Td ta="right">{fmt(s.sl_atr, 1)}</Table.Td>
              <Table.Td><Badge size="xs" variant={s.status === "ok" ? "filled" : "outline"} color={s.status === "ok" ? "teal" : "gray"}>
                {s.status_label}</Badge></Table.Td>
              <Table.Td ta="right"><Text span size="xs" c={tone(t?.pnl)}>{t ? signedMoney(t.pnl) : "—"}</Text></Table.Td>
              <Table.Td>{reviewed.has(scopeOf(s)) && <Tooltip label="Đã nhận xét"><IconPencil size={12} /></Tooltip>}</Table.Td>
            </Table.Tr>
          );
        })}
      </Table.Tbody>
    </Table>
  );
}

/** Backtest bằng tiền: mỗi cách trade là một tài khoản riêng, vốn đầu → vốn cuối; bấm dòng để chọn cách trade. */
function MoneyTable({ list, bt, variant, onPick }: {
  list: ReversalList; bt: ReversalBacktest; variant: string; onPick: (k: string) => void;
}) {
  const v = list.variants;
  const st = bt.settings;
  const risk = st.risk_pct != null ? `${fmt(st.risk_pct * st.risk_mult, 1)}% vốn hiện có` : `${money((st.risk_money ?? 0) * st.risk_mult)}`;
  return (
    <Stack gap={6}>
      <Table striped highlightOnHover verticalSpacing={3} fz="xs">
        <Table.Thead>
          <Table.Tr><Table.Th>Cách trade</Table.Th><Table.Th ta="right">Lệnh</Table.Th><Table.Th ta="right">Thắng</Table.Th>
            <Table.Th ta="right" style={{ whiteSpace: "nowrap" }}>Vốn cuối</Table.Th><Table.Th ta="right">%</Table.Th>
            <Table.Th ta="right">DD</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {bt.rows.map((r) => (
            <Tooltip key={r.key} openDelay={400} label={`${v.entry[r.entry]} · ${v.sl[r.sl]} · ${v.tp[r.tp]} · ${r.signals} tín hiệu, `
              + `khớp ${r.trades}, lỡ ${r.missed}, bỏ ${r.skipped} · PF ${r.profit_factor == null ? "—" : fmt(r.profit_factor)}`
              + ` · thắng ${pct(r.wr_lo, 0)}–${pct(r.wr_hi, 0)} (95%) · ${money(r.start)} → ${money(r.end)}, thấp nhất ${money(r.min_equity)}`}>
              <Table.Tr onClick={() => onPick(r.key)} style={{ cursor: "pointer" }} fw={r.key === v.plan ? 700 : undefined}
                bg={r.key === variant ? "var(--mantine-color-blue-light)" : undefined}>
                <Table.Td style={{ whiteSpace: "nowrap" }}>{shortLabel(r.key)}
                  {r.key === v.plan && <Badge ml={4} size="xs" variant="outline">plan</Badge>}</Table.Td>
                <Table.Td ta="right">{r.trades}</Table.Td>
                <Table.Td ta="right">{pct(r.winrate, 0)}</Table.Td>
                <Table.Td ta="right"><Text span size="xs" fw={600} c={tone(r.end - r.start)}>{money(r.end)}</Text></Table.Td>
                <Table.Td ta="right"><Text span size="xs" c={tone(r.return_pct)}>{signed(r.return_pct, 1)}%</Text></Table.Td>
                <Table.Td ta="right">{pctValue(r.max_dd_pct, 0)}</Table.Td>
              </Table.Tr>
            </Tooltip>
          ))}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed">
        Vốn đầu {money(st.capital)} · {bt.signals} tín hiệu đang lọc · mỗi dòng là một tài khoản {money(st.capital)}{st.cent ? " (tài khoản cent)" : ""} riêng,
        rủi ro {risk} mỗi lệnh (lãi kép), tối đa {st.max_positions} lệnh cùng lúc · có spread + trượt giá, lot làm tròn ·
        không áp lọc SL xa / R:R của bot · SL và TP cùng nến tính SL · đóng sau {st.max_hold} · retest chờ
        {" "}{st.retest_bars} nến (lỡ = không khớp) · bỏ = đang có lệnh mở hoặc lot quá nhỏ. Dưới 30 lệnh: chưa kết luận được.
      </Text>
    </Stack>
  );
}

function snapshotOf(s: ReversalSignal, variant: string, t: MoneyTrade | undefined): Record<string, unknown> {
  return {
    setup_key: s.key, setup: s.kind, tf: s.tf, direction: s.direction, entry_time: new Date(s.time * 1000).toISOString(),
    entry: s.entry, sl: s.sl, tp: s.tp, pnl: t?.pnl ?? null, exit_reason: t?.reason ?? null, variant,
    reasons: s.reasons, context: [s.status_label, `R:R ${s.rr}`, `SL ${s.sl_atr} ATR`],
  };
}

/** Chart theo cách trade đang chọn: mức Vào/SL/TP thực tế + điểm thoát và lãi/lỗ tiền (không khớp → mức plan). */
function withTrade(d: ReversalChartData | undefined, t: MoneyTrade | undefined): ReversalChartData | undefined {
  if (!d || !t) return d;
  return { ...d, entry_time: t.entry_time, entry: t.entry, sl: t.sl, tp: t.tp, exit_time: t.exit_time, pnl: t.pnl };
}

/** Nét chỉ đọc vẽ lý do vào lệnh: mọi vùng S/R lúc tín hiệu, vùng chính + các lần chạm, vùng TP, zigzag mẫu hình,
 *  mức swing bị CHoCH phá. */
function storyShapes(d: ReversalChartData, signal: ReversalSignal): Shape[] {
  const st = d.story;
  const t0 = d.candles[0]?.time ?? signal.time;
  const t1 = d.candles[d.candles.length - 1]?.time ?? signal.time;
  const same = (z: [number, number] | null, w: [number, number] | null) => !!z && !!w && z[0] === w[0] && z[1] === w[1];
  const box = (id: string, z: [number, number], from: number, color: string, extra: Partial<Shape> = {}): Shape => ({
    id, kind: "zone", role: "bot", points: [{ t: Math.max(from, t0), p: z[1] }, { t: t1, p: z[0] }], style: { color }, ...extra });
  const mid = (z: [number, number]) => Math.abs((z[0] + z[1]) / 2 - signal.entry);
  const shapes: Shape[] = st.zones
    .filter((z) => !same(z, signal.zone) && !same(z, st.tp_zone))
    .sort((a, b) => mid(a) - mid(b)).slice(0, OTHER_ZONES)
    .map((z, i) => box(`z${i}`, z, t0, OTHER_ZONE_COLOR, { style: { color: OTHER_ZONE_COLOR, opacity: 0.45 } }));
  if (st.tp_zone) shapes.push(box("tpzone", st.tp_zone, t0, TP_ZONE_COLOR, { text: "Vùng cản phía trước" }));
  if (signal.zone) {
    const role = signal.direction === "SELL" ? "Kháng cự" : "Hỗ trợ";
    const tfs = [...new Set(st.touches.map((x) => x.tf))].join("/");
    shapes.push(box("keyzone", signal.zone, Math.min(...st.touches.map((x) => x.t), signal.time), ZONE_COLOR, {
      text: `${role} ${tfs} · ${st.touches.length} chạm`, style: { color: ZONE_COLOR, width: 2 },
      marks: st.touches.map((x) => ({ t: x.t, p: x.p, text: `${x.tf}`, below: x.kind === "đáy" })) }));
  }
  st.points.slice(1).forEach((b, i) => {
    const a = st.points[i];
    shapes.push({ id: `pat${i}`, kind: "trend", role: "bot", points: [{ t: a.t, p: a.p }, { t: b.t, p: b.p }],
      style: { color: PATTERN_COLOR, dash: "4 3", width: 1.5 },
      ...(i === 0 ? { marks: st.points.map((x) => ({ t: x.t, p: x.p, text: x.text, below: x.below })) } : {}) });
  });
  if (signal.squeeze && signal.kind !== "squeeze_break") {  // nén ngược chiều đã chặn tín hiệu
    const [a, pa, b, pb] = signal.squeeze.line;
    shapes.push({ id: "squeeze", kind: "trend", role: "bot", points: [{ t: a, p: pa }, { t: b, p: pb }], extendTo: signal.time,
      text: `${signal.direction === "SELL" ? "Đáy cao dần" : "Đỉnh thấp dần"} · ${signal.squeeze.touches} chạm → chặn`,
      style: { color: SQUEEZE_COLOR, width: 2 } });
  }
  st.choch.forEach((c, i) => {
    if (c.level == null || c.swing_time == null) return;
    shapes.push({ id: `choch${i}`, kind: "trend", role: "bot", points: [{ t: c.swing_time, p: c.level }, { t: c.bar_time, p: c.level }],
      text: `CHoCH ${c.tf}`, style: { color: CHOCH_COLOR, dash: "6 3", width: 1.5 } });
  });
  return shapes;
}

/** Điểm mở chart: bằng chứng sớm nhất (điểm mẫu hình, lần chạm vùng, swing bị CHoCH phá) nhưng không quá
 *  FOCUS_MAX_BARS nến trước tín hiệu. */
function focusOf(st: ReversalStory, signal: ReversalSignal): number {
  const times = [...st.points.map((p) => p.t), ...st.touches.map((x) => x.t),
    ...st.choch.map((c) => c.swing_time ?? c.bar_time)];
  return Math.max(Math.min(signal.time, ...times), signal.time - FOCUS_MAX_BARS * (TF_SEC[signal.tf] ?? 3600));
}

/** Danh sách điều kiện vào lệnh: đạt / không đạt + bằng chứng có số liệu + điểm yếu. */
function StoryChecks({ story }: { story: ReversalStory }) {
  return (
    <Stack gap={4}>
      {story.checks.map((c) => (
        <Group key={c.key} gap={6} wrap="nowrap" align="flex-start">
          <Text size="xs" fw={700} c={c.ok ? "teal" : "red"} w={14}>{c.ok ? "✓" : "✗"}</Text>
          <div style={{ flex: 1 }}>
            <Text size="xs"><b>{c.title}.</b> {c.text}</Text>
            {c.warn.map((w) => <Text key={w} size="xs" c="orange">⚠ {w}</Text>)}
          </div>
        </Group>
      ))}
    </Stack>
  );
}

/** Chi tiết một tín hiệu + lãi/lỗ từng cách trade + chart nhiều nến để vẽ / nhận xét. */
function SetupView({ method, days, signal, tfs, list, bt, variant, onVariant, showBot, onShowBot }: {
  method: string; days: number; signal: ReversalSignal; tfs: string[]; list: ReversalList;
  bt: ReversalBacktest | undefined; variant: string; onVariant: (k: string) => void;
  showBot: boolean; onShowBot: (v: boolean) => void;
}) {
  const [tf, setTf] = useState<string | null>(null);
  useEffect(() => setTf(null), [signal.key]);
  const chart = useReversalChart(method, days, signal.key, tf);
  const trade = bt?.trades[variant]?.[signal.key];
  const item = useMemo<ReversalReviewItem>(() => ({ kind: "reversal", mode: method, key: signal.key,
    snapshot: snapshotOf(signal, variant, trade) }), [method, signal, variant, trade]);
  const data = useMemo(() => withTrade(chart.data, trade), [chart.data, trade]);
  const extraFixed = useMemo(() => (chart.data ? storyShapes(chart.data, signal) : []), [chart.data, signal]);
  const story = chart.data?.story;
  const focus = useMemo(() => (story ? focusOf(story, signal) : undefined), [story, signal]);
  return (
    <Stack gap="xs">
      <Group gap="xs" wrap="wrap">
        <Text fw={600}>{label(KIND_LABEL, signal.kind)} · {signal.tf}</Text>
        <Badge variant="light" color={signal.direction === "BUY" ? "teal" : "red"}>{signal.direction}</Badge>
        <Text size="sm" c="dimmed">{timeLocal(signal.time)}</Text>
        <Badge variant={signal.status === "ok" ? "filled" : "outline"} color={signal.status === "ok" ? "teal" : "gray"}>{signal.status_label}</Badge>
        <div style={{ flex: 1 }} />
        <Switch size="xs" label="Hình bot vẽ" checked={showBot} onChange={(e) => onShowBot(e.currentTarget.checked)} />
        <SegmentedControl size="xs" value={tf ?? signal.tf} onChange={setTf} data={tfs} />
      </Group>
      {story ? <StoryChecks story={story} /> : <Text size="xs" c="dimmed">Đang tải lý do vào lệnh…</Text>}
      <Text size="xs" c="dimmed">
        Plan: vào {fmt(signal.entry)} · SL {fmt(signal.sl)} ({fmt(signal.sl_atr, 1)} ATR) · TP {fmt(signal.tp)} theo {signal.tp_source}
        {" "}· R:R {fmt(signal.rr)} · mục tiêu chiều cao {fmt(signal.target)}
        {signal.zone && <> · <Text span c={ZONE_COLOR} size="xs">vùng S/R {fmt(signal.zone[0])}–{fmt(signal.zone[1])}</Text></>}
        {signal.choch.length > 0 && <> · <Text span c={CHOCH_COLOR} size="xs">CHoCH {signal.choch.map((c) => `${c.tf} ${dateShort(c.time)}`).join(", ")}</Text></>}
      </Text>
      <Text size="xs">
        <b>{shortLabel(variant)}</b>:{" "}
        {trade ? <>vào {fmt(trade.entry)} · SL {fmt(trade.sl)} · TP {fmt(trade.tp)} · {fmt(trade.lot)} lot →{" "}
          <Text span size="xs" c={tone(trade.pnl)} fw={600}>{signedMoney(trade.pnl)}</Text> ({EXIT_TEXT[trade.reason] ?? trade.reason})</>
          : "không vào lệnh (retest không khớp / đang có lệnh khác mở / lot quá nhỏ)"}
      </Text>
      {bt && <Group gap={4}>
        {bt.rows.map((r) => {
          const t = bt.trades[r.key]?.[signal.key];
          return (
            <Tooltip key={r.key} label={`${list.variants.entry[r.entry]} · ${list.variants.sl[r.sl]} · ${list.variants.tp[r.tp]}`}>
              <Badge size="xs" style={{ cursor: "pointer" }} onClick={() => onVariant(r.key)}
                variant={r.key === variant ? "filled" : "light"} color={t ? (tone(t.pnl) === "dimmed" ? "gray" : tone(t.pnl)) : "gray"}>
                {shortLabel(r.key)}: {t ? signedMoney(t.pnl) : "—"}
              </Badge>
            </Tooltip>
          );
        })}
      </Group>}
      <ReviewWorkbench scope={scopeOf(signal)} item={item} chart={{ data, error: chart.error }}
        extraFixed={extraFixed} leadBars={20} focus={focus} showBot={showBot} chartHeight={560}
        legend="cam: trendline nén chặn lệnh · trắng đứt: các điểm mẫu hình · tím: vùng S/R chứa đỉnh/đáy mô hình (vòng tròn = các lần chạm) · xanh lá: vùng cản phía trước · xám: vùng S/R khác · xanh dương: mức swing bị CHoCH phá" />
    </Stack>
  );
}

/** Cùng làm việc với setup đảo chiều: xem tín hiệu bot nhận ra, so sánh cách trade, vẽ + nhận xét để chốt quy tắc. */
export function ReversalPage() {
  const { data: options } = useReversalOptions();
  const [method, setMethod] = useState<string | null>(null);
  const [days, setDays] = useState<number | null>(null);
  const [filters, setFilters] = useState<Filters>({ dir: "all", status: "all", kind: null });
  const [selected, setSelected] = useState<string | null>(null);
  const [variant, setVariant] = useState<string | null>(null);
  const [review, setReview] = useState(false);
  const [showBot, setShowBot] = useState(true);
  useEffect(() => {
    if (options && !method) {
      setMethod(options.default_method); setDays(options.default_period);
      setReview(options.review_set.keys.some((k) => k.startsWith(`${options.default_method}:`)));
    }
  }, [options, method]);
  const reviewOrder = useMemo(() => new Map((options?.review_set.keys ?? []).map((k, i) => [k, i])), [options]);
  const effDays = review && options?.review_set.days ? options.review_set.days : days;
  const list = useReversals(method, effDays);
  const bt = useReversalBacktest(method, effDays, { ...toQuery(filters), review });
  const plan = list.data?.variants.plan ?? "";
  const active = variant ?? plan;
  const reviewed = new Set((useReviewed().data ?? []).map((r) => r.scope));
  const items = useMemo(() => {
    const all = applyFilters(list.data?.items ?? [], filters);
    return review ? all.filter((s) => reviewOrder.has(s.key)).sort((a, b) => reviewOrder.get(a.key)! - reviewOrder.get(b.key)!) : all;
  }, [list.data, filters, review, reviewOrder]);
  useEffect(() => {
    if (items.length && !items.some((s) => s.key === selected)) setSelected(items[0].key);
  }, [items, selected]);
  const signal = items.find((s) => s.key === selected) ?? null;
  const kinds = useMemo(() => [...new Set((list.data?.items ?? []).map((s) => s.kind))], [list.data]);

  const head = options && (
    <>
      <Select size="xs" w={220} value={method} onChange={(v) => v && setMethod(v)} allowDeselect={false}
        data={options.methods.map((m) => ({ value: m.key, label: m.key }))} />
      {options.review_set.keys.length > 0 && <Switch size="xs" label={`Chỉ bộ nhận xét (${options.review_set.keys.length})`}
        checked={review} onChange={(e) => setReview(e.currentTarget.checked)} />}
      <SegmentedControl size="xs" value={String(days ?? "")} onChange={(v) => setDays(Number(v))} disabled={review}
        data={options.periods.map((p) => ({ value: String(p), label: p >= 365 ? `${Math.round(p / 365)} năm` : `${Math.round(p / 30)} tháng` }))} />
    </>
  );
  return (
    <Split id="reversal.cols" direction="row" initial={[38, 62]} min={320}>
      <Split id="reversal.left" direction="column" initial={[60, 40]} min={160}>
        <Panel title={`Tín hiệu đảo chiều${list.data ? ` (${items.length}/${list.data.items.length})` : ""}`} extra={head} padded={false} scroll={false}>
          <Stack gap={6} p={8}>
            <Group gap={6}>
              <SegmentedControl size="xs" value={filters.dir} onChange={(v) => setFilters({ ...filters, dir: v as DirFilter })}
                data={[{ value: "all", label: "Cả hai" }, { value: "BUY", label: "BUY" }, { value: "SELL", label: "SELL" }]} />
              <Select size="xs" w={160} allowDeselect={false} value={filters.status}
                onChange={(v) => v && setFilters({ ...filters, status: v as StatusFilter })}
                data={[{ value: "all", label: "Tất cả" }, { value: "unblocked", label: "Bỏ lệnh bị chặn" }, { value: "ok", label: "Bot vào" },
                  { value: "rejected", label: "Bị loại" }, { value: "blocked", label: "Bị chặn (nén / nêm / lọc phá)" }]} />
              <Select size="xs" w={170} placeholder="Mọi mẫu hình" clearable value={filters.kind}
                onChange={(v) => setFilters({ ...filters, kind: v })} data={kinds.map((k) => ({ value: k, label: label(KIND_LABEL, k) }))} />
            </Group>
            {list.isLoading && <Text size="sm" c="dimmed">Đang quét tín hiệu (lần đầu mất vài chục giây)…</Text>}
            {list.error && <Text size="sm" c="red">{list.error.message}</Text>}
            {list.data && !items.length && <Text size="sm" c="dimmed">Không có tín hiệu khớp bộ lọc.</Text>}
          </Stack>
          {list.data && <ScrollArea style={{ flex: 1 }}>
            <SignalTable items={items} selected={selected} onPick={setSelected} reviewed={reviewed} trades={bt.data?.trades[active]}
              order={review ? reviewOrder : undefined} />
          </ScrollArea>}
        </Panel>
        <Panel title="Backtest bằng tiền — so sánh cách trade">
          {list.data && bt.data ? <MoneyTable list={list.data} bt={bt.data} variant={active} onPick={setVariant} />
            : <Text size="sm" c={bt.error ? "red" : "dimmed"}>{bt.error ? bt.error.message : "Đang mô phỏng…"}</Text>}
        </Panel>
      </Split>
      <Panel title="Setup — vẽ & nhận xét">
        {signal && list.data && method && effDays
          ? <SetupView method={method} days={effDays} signal={signal} tfs={options?.chart_tfs ?? [signal.tf]} list={list.data}
              bt={bt.data} variant={active} onVariant={setVariant} showBot={showBot} onShowBot={setShowBot} />
          : <Text size="sm" c="dimmed">Chọn một tín hiệu bên trái.</Text>}
      </Panel>
    </Split>
  );
}
