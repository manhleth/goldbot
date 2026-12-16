import { useEffect, useMemo, useState } from "react";
import { ActionIcon, Badge, Group, ScrollArea, SegmentedControl, Stack, Switch, Table, Text, Tooltip } from "@mantine/core";
import { IconChevronLeft, IconChevronRight, IconPencil } from "@tabler/icons-react";
import { useLineChart, useLineOptions, useLines, useReviewed } from "../api/hooks";
import type { LineItem, LineOptions, LineReviewItem, LineSummary } from "../api/types";
import { useGrowingList } from "../components/common/useGrowingList";
import { Panel } from "../components/layout/Panel";
import { Split } from "../components/layout/Split";
import { ReviewWorkbench, type ChartMark } from "../components/trades/ReviewPanel";
import { dateShort, pct, timeLocal } from "../lib/format";

const HOLD_COLOR = "#26a69a";
const FAIL_COLOR = "#ef5350";
const DRAWN_COLOR = "#ffeb3b";
const SHAPE: Record<string, string> = {
  channel: "Kênh", wedge: "Nêm", triangle: "Tam giác", support: "Trendline nối đáy", resistance: "Trendline nối đỉnh",
};
const STATE: Record<LineItem["state"], string> = { broken: "bị phá", expired: "hết theo dõi", running: "đang theo dõi" };

type KindFilter = "all" | "channel" | "trendline";
type ResultFilter = "all" | "hold" | "fail" | "none";
type QualityFilter = "all" | "good" | "bad";
interface Filters { kind: KindFilter; result: ResultFilter; quality: QualityFilter; unreviewed: boolean }

const RESULT_TEST: Record<ResultFilter, (it: LineItem) => boolean> = {
  all: () => true, hold: (it) => it.holds > 0, fail: (it) => it.fails > 0, none: (it) => it.touches.length === 0,
};
const QUALITY_TEST: Record<QualityFilter, (it: LineItem) => boolean> = {
  all: () => true, good: (it) => it.clean && it.reacted, bad: (it) => !(it.clean && it.reacted),
};

const scopeOf = (it: LineItem) => `line:${it.id}`;

function summarize(items: LineItem[]): LineSummary {
  const touches = items.reduce((n, it) => n + it.touches.length, 0);
  const holds = items.reduce((n, it) => n + it.holds, 0);
  return { lines: items.length, touches, holds, hold_rate: touches ? holds / touches : null };
}

/** Tỉ lệ GIỮ trên các đường đang lọc, tách kênh / trendline. */
function SummaryLine({ items }: { items: LineItem[] }) {
  const part = (kind: LineItem["kind"], name: string) => {
    const s = summarize(items.filter((it) => it.kind === kind));
    return s.lines ? `${name}: ${s.lines} đường, GIỮ ${s.holds}/${s.touches} lần chạm (${pct(s.hold_rate, 0)})` : null;
  };
  const text = [part("channel", "Kênh"), part("trendline", "Trendline")].filter(Boolean).join(" · ");
  return <Text size="xs" c="dimmed">{text || "—"}</Text>;
}

function LineTable({ items, selected, onPick, reviewed }: {
  items: LineItem[]; selected: string | null; onPick: (id: string) => void; reviewed: Set<string>;
}) {
  const { visible, sentinel } = useGrowingList(items, items.findIndex((it) => it.id === selected));
  return (
    <>
    <Table striped highlightOnHover verticalSpacing={4} fz="xs" stickyHeader>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Bot vẽ lúc</Table.Th><Table.Th>Đường</Table.Th><Table.Th ta="right">Chạm</Table.Th>
          <Table.Th>Chất lượng</Table.Th><Table.Th>Sau đó</Table.Th><Table.Th />
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {visible.map((it) => (
          <Table.Tr key={it.id} onClick={() => onPick(it.id)} style={{ cursor: "pointer" }}
            bg={it.id === selected ? "var(--mantine-color-blue-light)" : undefined}>
            <Table.Td style={{ whiteSpace: "nowrap" }}>{dateShort(it.time)} {new Date(it.time * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</Table.Td>
            <Table.Td>{SHAPE[it.shape] ?? it.shape}</Table.Td>
            <Table.Td ta="right">{it.anchor_touches.join("/")}</Table.Td>
            <Table.Td>
              <Group gap={2} wrap="nowrap">
                <Badge size="xs" variant={it.clean ? "light" : "outline"} color={it.clean ? "teal" : "gray"}>{it.clean ? "gọn" : "râu xuyên"}</Badge>
                <Badge size="xs" variant={it.reacted ? "light" : "outline"} color={it.reacted ? "teal" : "gray"}>{it.reacted ? "bật tốt" : "bật yếu"}</Badge>
              </Group>
            </Table.Td>
            <Table.Td style={{ whiteSpace: "nowrap" }}>
              {it.touches.length === 0 ? <Text span size="xs" c="dimmed">chưa chạm</Text> : <>
                {it.holds > 0 && <Text span size="xs" c="teal" fw={600}>{it.holds} GIỮ </Text>}
                {it.fails > 0 && <Text span size="xs" c="red" fw={600}>{it.fails} PHÁ</Text>}
              </>}
              <Text span size="xs" c="dimmed"> · {STATE[it.state]}</Text>
            </Table.Td>
            <Table.Td>{reviewed.has(scopeOf(it)) && <Tooltip label="Đã nhận xét"><IconPencil size={12} /></Tooltip>}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
    {sentinel}
    </>
  );
}

/** Một đường: như lúc bot vẽ + nến sau đó, nhãn GIỮ / PHÁ từng lần chạm; vẽ + nhận xét để chấm đúng / sai. */
function LineView({ item, options, onStep }: { item: LineItem; options: LineOptions; onStep: (d: -1 | 1) => void }) {
  const chart = useLineChart(item.tf, item.id);
  const review = useMemo<LineReviewItem>(() => ({ kind: "line", mode: item.tf, key: item.id, snapshot: {
    line_kind: item.kind, shape: item.shape, tf: item.tf, time: item.time, edges: item.edges, holds: item.holds,
    fails: item.fails, clean: item.clean, reacted: item.reacted, state: item.state } }), [item]);
  const marks = useMemo<ChartMark[]>(() => [
    { t: item.time, text: "Vẽ", color: DRAWN_COLOR, above: true },
    ...item.touches.map((x) => ({ t: x.t, text: x.hold ? "GIỮ" : "PHÁ", color: x.hold ? HOLD_COLOR : FAIL_COLOR, above: x.side > 0 })),
  ], [item]);
  const r = options.rules;
  return (
    <Stack gap="xs">
      <Group gap="xs" wrap="wrap">
        <ActionIcon variant="subtle" size="sm" onClick={() => onStep(-1)} aria-label="Đường trước"><IconChevronLeft size={16} /></ActionIcon>
        <ActionIcon variant="subtle" size="sm" onClick={() => onStep(1)} aria-label="Đường sau"><IconChevronRight size={16} /></ActionIcon>
        <Text fw={600}>{SHAPE[item.shape] ?? item.shape} · {item.tf}</Text>
        <Text size="sm" c="dimmed">bot vẽ lúc {timeLocal(item.time)} · {item.anchor_touches.join("/")} chạm · {STATE[item.state]}</Text>
      </Group>
      <Text size="xs" c="dimmed">
        GIỮ = sau khi chạm cạnh, trong {r.horizon} nến giá bật ≥ {r.bounce_atr} ATR trước khi có nến đóng cửa phá cạnh ·
        theo dõi tối đa {r.fwd} nến hoặc tới khi đường bị phá · gọn = râu xuyên cạnh ≤ {r.clean_atr} ATR ·
        bật tốt = mọi lần chạm trước lúc vẽ đều bật ≥ {r.bounce_atr} ATR.
      </Text>
      <ReviewWorkbench scope={scopeOf(item)} item={review} chart={{ data: chart.data, error: chart.error }} marks={marks}
        leadBars={20} chartHeight={560} verdicts={options.verdicts} errorTags={options.error_tags}
        legend="vàng 'Vẽ': lúc bot vẽ đường (chỉ dùng nến trước đó) · xanh GIỮ / đỏ PHÁ: lần giá chạm cạnh sau đó" />
    </Stack>
  );
}

/** Kiểm chứng kênh giá / trendline bot vẽ trong quá khứ: danh sách + chart từng đường + nhận xét. */
export function LinesPage() {
  const { data: options } = useLineOptions();
  const [tf, setTf] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>({ kind: "all", result: "all", quality: "all", unreviewed: false });
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => { if (options && !tf) setTf(options.timeframes[0]); }, [options, tf]);
  const list = useLines(tf);
  const reviewedRows = useReviewed().data;
  const reviewed = useMemo(() => new Set((reviewedRows ?? []).map((r) => r.scope)), [reviewedRows]);
  const items = useMemo(() => (list.data?.items ?? []).filter((it) => (filters.kind === "all" || it.kind === filters.kind)
    && RESULT_TEST[filters.result](it) && QUALITY_TEST[filters.quality](it)
    && (!filters.unreviewed || !reviewed.has(scopeOf(it)))), [list.data, filters, reviewed]);
  useEffect(() => {
    if (items.length && !items.some((it) => it.id === selected)) setSelected(items[0].id);
  }, [items, selected]);
  const index = items.findIndex((it) => it.id === selected);
  const item = index >= 0 ? items[index] : null;
  const step = (d: -1 | 1) => { const next = items[index + d]; if (next) setSelected(next.id); };
  const set = <K extends keyof Filters>(k: K, v: Filters[K]) => setFilters({ ...filters, [k]: v });

  const head = options && tf && (
    <SegmentedControl size="xs" value={tf} onChange={setTf} data={options.timeframes} />
  );
  return (
    <Split id="lines.cols" direction="row" initial={[40, 60]} min={320}>
      <Panel title={`Kênh & trendline${list.data ? ` từ ${dateShort(Date.parse(list.data.since) / 1000)} (${items.length}/${list.data.items.length})` : ""}`}
        extra={head} padded={false} scroll={false}>
        <Stack gap={6} p={8}>
          <Group gap={6}>
            <SegmentedControl size="xs" value={filters.kind} onChange={(v) => set("kind", v as KindFilter)}
              data={[{ value: "all", label: "Tất cả" }, { value: "channel", label: "Kênh" }, { value: "trendline", label: "Trendline" }]} />
            <SegmentedControl size="xs" value={filters.result} onChange={(v) => set("result", v as ResultFilter)}
              data={[{ value: "all", label: "Mọi kết quả" }, { value: "hold", label: "Có GIỮ" }, { value: "fail", label: "Có PHÁ" },
                { value: "none", label: "Chưa chạm" }]} />
          </Group>
          <Group gap={6}>
            <SegmentedControl size="xs" value={filters.quality} onChange={(v) => set("quality", v as QualityFilter)}
              data={[{ value: "all", label: "Mọi chất lượng" }, { value: "good", label: "Gọn + bật tốt" }, { value: "bad", label: "Còn lại" }]} />
            <Switch size="xs" label="Chưa nhận xét" checked={filters.unreviewed} onChange={(e) => set("unreviewed", e.currentTarget.checked)} />
          </Group>
          <SummaryLine items={items} />
          {list.isLoading && <Text size="sm" c="dimmed">Đang dựng lại các đường (lần đầu mất vài giây)…</Text>}
          {list.error && <Text size="sm" c="red">{list.error.message}</Text>}
          {list.data && !items.length && <Text size="sm" c="dimmed">Không có đường khớp bộ lọc.</Text>}
        </Stack>
        {list.data && <ScrollArea style={{ flex: 1 }}>
          <LineTable items={items} selected={selected} onPick={setSelected} reviewed={reviewed} />
        </ScrollArea>}
      </Panel>
      <Panel title="Kiểm chứng — vẽ & nhận xét">
        {item && options
          ? <LineView item={item} options={options} onStep={step} />
          : <Text size="sm" c="dimmed">Chọn một đường bên trái.</Text>}
      </Panel>
    </Split>
  );
}
