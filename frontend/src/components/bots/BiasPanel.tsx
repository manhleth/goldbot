import { useEffect, useState } from "react";
import { ActionIcon, Alert, Badge, Button, Checkbox, Chip, Group, Loader, NumberInput, SegmentedControl, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconAlertTriangle, IconX } from "@tabler/icons-react";
import { actions, useAction, useBias, useBiasTrends, useBots, useOutlook, useStatus } from "../../api/hooks";
import type { BiasItem, BiasRequest } from "../../api/types";
import { fmt, isoLocal } from "../../lib/format";
import { BOT_LABEL, label } from "../../lib/labels";
import { useUi } from "../../state/ui";

/** Tên + màu điều chỉnh dùng chung mọi trang (trang chính, Tin & kênh). */
export const BIAS_LABEL = { "block:BUY": "Chặn BUY", "block:SELL": "Chặn SELL", "block:BOTH": "Đứng ngoài", "force:BUY": "Ép BUY",
  "force:SELL": "Ép SELL" } as const;
export type BiasKind = keyof typeof BIAS_LABEL;
export const BIAS_COLOR: Record<BiasKind, string> = { "block:BUY": "red", "block:SELL": "teal", "block:BOTH": "gray",
  "force:BUY": "orange", "force:SELL": "orange" };
export const biasKind = (item: BiasItem): BiasKind => (item.force ? `force:${item.force}` : `block:${item.block}`);
const INVALIDATE = [["bias"], ["outlook"]];  // đổi điều chỉnh ở trang nào cũng cập nhật câu hỏi ở "Tin & kênh"
type Force = "BUY" | "SELL";
const OPPOSITE: Record<Force, Force> = { BUY: "SELL", SELL: "BUY" };
const ENDED_LABEL: Record<string, string> = {
  expired: "hết giờ", price_above: "giá đã đóng cửa trên mốc", price_below: "giá đã đóng cửa dưới mốc", manual: "kết thúc tay",
};

/** Giá trị điền sẵn (vd từ bài Telegram, từ quyết định ở "Tin & kênh"). */
export interface BiasDraft {
  note?: string; source?: string | null;
  mode?: "block" | "force"; block?: "BUY" | "SELL" | "BOTH"; force?: Force; hours?: number | null;
}

function conditions(item: BiasItem): string {
  const parts = [];
  if (item.release_above != null) parts.push(`tới khi đóng cửa > ${fmt(item.release_above)}`);
  if (item.release_below != null) parts.push(`tới khi đóng cửa < ${fmt(item.release_below)}`);
  if (item.expires) parts.push(`hết hạn ${isoLocal(item.expires)}`);
  return parts.join(" · ");
}

export function BiasRow({ item }: { item: BiasItem }) {
  const end = useAction(actions.endBias, { success: () => "Đã kết thúc điều chỉnh", invalidate: INVALIDATE });
  const live = item.active && !item.ended_by;
  return (
    <Group gap={6} wrap="nowrap" align="flex-start" style={{ opacity: live ? 1 : 0.55 }}>
      <Badge size="sm" variant={live ? "filled" : "outline"} color={BIAS_COLOR[biasKind(item)]}>
        {BIAS_LABEL[biasKind(item)]}
      </Badge>
      <Stack gap={0} style={{ flex: 1, minWidth: 0 }}>
        <Text size="xs">{label(BOT_LABEL, item.bot)} · {conditions(item)}</Text>
        {item.force && (
          <Text size="xs" c="orange">
            Bỏ qua bộ lọc chiều, chặn {item.block}{item.against?.length ? ` · lúc tạo ngược xu hướng ${item.against.join(", ")}` : ""}
          </Text>
        )}
        {item.note && <Text size="xs" c="dimmed" lineClamp={2}>{item.note}</Text>}
        {!live && <Text size="xs" c="dimmed">Đã kết thúc: {ENDED_LABEL[item.ended_by ?? "expired"] ?? item.ended_by}</Text>}
      </Stack>
      {live && item.force && (
        <Button size="compact-xs" variant="light" color="orange" loading={end.isPending}
          onClick={() => end.mutate({ bot: item.bot, id: item.id })}>Bỏ ép</Button>
      )}
      {live && !item.force && (
        <Tooltip label="Kết thúc sớm">
          <ActionIcon size="sm" variant="subtle" color="gray" loading={end.isPending}
            onClick={() => end.mutate({ bot: item.bot, id: item.id })}><IconX size={14} /></ActionIcon>
        </Tooltip>
      )}
    </Group>
  );
}

const STATE_COLOR = (state: number, d: number) => (state === d ? "teal" : state === -d ? "red" : "gray");

/** "EMA50/200 H4 (Bot swing, Bot trong ngày); Vĩ mô … (Bot swing)" — gộp bộ lọc trùng tên giữa các bot. */
function byGate(gates: { name: string; detail: string; bot: string }[], withDetail = false): string {
  const groups = new Map<string, string[]>();
  for (const g of gates) {
    const key = withDetail && g.detail ? `${g.name} ${g.detail}` : g.name;
    groups.set(key, [...(groups.get(key) ?? []), label(BOT_LABEL, g.bot)]);
  }
  return [...groups].map(([name, bots]) => `${name} (${bots.join(", ")})`).join("; ");
}

/** Cảnh báo khi ép chiều: khung nào đang ngược chiều ép, bộ lọc nào bot sẽ bỏ qua / vẫn chặn, ô xác nhận rủi ro. */
function ForceWarning({ bots, force, ack, onAck }: { bots: string[]; force: Force; ack: boolean; onAck: (v: boolean) => void }) {
  const { data, isLoading } = useBiasTrends(bots, true);
  const d = force === "BUY" ? 1 : -1;
  const frames = data?.find((b) => b.frames)?.frames ?? [];
  const against = frames.filter((f) => f.state === -d).map((f) => f.tf);
  const gates = (data ?? []).flatMap((b) => (b.gates ?? []).filter((g) => !g.allow.includes(d)).map((g) => ({ ...g, bot: b.bot })));
  const skipped = gates.filter((g) => g.bypassed);
  const still = gates.filter((g) => !g.bypassed);
  const errors = (data ?? []).filter((b) => b.error);
  return (
    <Alert color={against.length ? "red" : "yellow"} variant="light" icon={<IconAlertTriangle size={18} />} p="xs"
      title={isLoading ? "Đang đọc xu hướng các khung…"
        : against.length ? `Ép ${force} NGƯỢC xu hướng ${against.join(", ")}` : `Ép ${force}: chưa khung nào ngược chiều`}>
      <Stack gap={6}>
        {isLoading && <Loader size="xs" />}
        {frames.length > 0 && (
          <Group gap={4}>
            {frames.map((f) => (
              <Tooltip key={f.tf} label={`giá ${fmt(f.close)} · EMA50 ${fmt(f.ema_fast)} · EMA200 ${fmt(f.ema_slow)}`}>
                <Badge size="sm" variant="light" color={STATE_COLOR(f.state, d)}>{f.tf}: {f.text}</Badge>
              </Tooltip>
            ))}
          </Group>
        )}
        {errors.map((b) => <Text key={b.bot} size="xs" c="red">{label(BOT_LABEL, b.bot)}: {b.error}</Text>)}
        {skipped.length > 0 && <Text size="xs">Bỏ qua bộ lọc đang chặn {force}: {byGate(skipped)}</Text>}
        {still.length > 0 && <Text size="xs" c="red">Vẫn chặn {force} (không bỏ qua): {byGate(still, true)}</Text>}
        <Text size="xs" c="dimmed">
          Bot vẫn chỉ vào khi có tín hiệu {force} của chính nó (phá mẫu hình / bật trendline) và vẫn qua lọc vùng S/R, lớp học,
          số lệnh, tin mạnh. Trong lúc ép, mọi lệnh {OPPOSITE[force]} bị chặn. Lệnh ép chưa được backtest — đánh ngược xu hướng
          khung lớn thường thua nhiều hơn.
        </Text>
        <Checkbox size="xs" checked={ack} onChange={(e) => onAck(e.currentTarget.checked)}
          label={`Tôi hiểu rủi ro: lệnh ${force}${against.length ? ` ngược xu hướng ${against.join(", ")}` : ""} có thể thua lỗ, chưa được kiểm chứng, tôi tự chịu trách nhiệm.`} />
      </Stack>
    </Alert>
  );
}

/** Form tạo điều chỉnh: chặn / ép chiều nào, cho bot nào, kết thúc khi nào (phá mốc giá và/hoặc số giờ). */
export function BiasForm({ draft, onDone }: { draft?: BiasDraft; onDone?: (item: BiasItem) => void }) {
  const bots = useBots().data ?? [];
  const price = useStatus().data?.mt5.quote?.bid;
  const [form, setForm] = useState<BiasRequest>({ bots: [], block: draft?.block ?? "BUY", release_above: null, release_below: null,
    hours: draft?.hours ?? null, note: "" });
  const [mode, setMode] = useState<"block" | "force">(draft?.mode ?? "block");
  const [force, setForce] = useState<Force>(draft?.force ?? "BUY");
  const [ack, setAck] = useState(false);
  useEffect(() => {
    setForm((f) => ({ ...f, bots: f.bots.length ? f.bots : bots.map((b) => b.name), note: draft?.note ?? f.note, source: draft?.source ?? null }));
  }, [bots.length, draft?.note, draft?.source]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setAck(false), [mode, force, form.bots.join(",")]);  // đổi chiều / bot → xác nhận lại
  const add = useAction(actions.addBias, { success: () => "Đã lưu điều chỉnh — bot áp dụng từ tín hiệu kế tiếp", invalidate: INVALIDATE });
  const set = (patch: Partial<BiasRequest>) => setForm((f) => ({ ...f, ...patch }));
  const forcing = mode === "force";
  const hasEnd = form.release_above != null || form.release_below != null || !!form.hours;  // ít nhất một điều kiện kết thúc
  const valid = form.bots.length > 0 && hasEnd && (!forcing || ack);
  const body: BiasRequest = forcing ? { ...form, block: null, force, risk_ack: ack } : { ...form, force: null, risk_ack: false };
  return (
    <Stack gap={6}>
      <SegmentedControl size="xs" fullWidth value={mode} onChange={(v) => setMode(v as "block" | "force")}
        data={[{ value: "block", label: "Chặn chiều" }, { value: "force", label: "Ép chiều" }]} />
      {forcing ? (
        <SegmentedControl size="xs" fullWidth value={force} onChange={(v) => setForce(v as Force)} color="orange"
          data={[{ value: "BUY", label: "Ép BUY" }, { value: "SELL", label: "Ép SELL" }]} />
      ) : (
        <SegmentedControl size="xs" fullWidth value={form.block ?? "BUY"} onChange={(v) => set({ block: v as BiasRequest["block"] })}
          data={[{ value: "BUY", label: "Chặn BUY" }, { value: "SELL", label: "Chặn SELL" }, { value: "BOTH", label: "Đứng ngoài" }]} />
      )}
      <Chip.Group multiple value={form.bots} onChange={(v) => set({ bots: v })}>
        <Group gap={4}>{bots.map((b) => <Chip key={b.name} size="xs" value={b.name}>{label(BOT_LABEL, b.name)}</Chip>)}</Group>
      </Chip.Group>
      <Group gap={6} grow>
        <NumberInput size="xs" label="Hết khi đóng cửa trên" placeholder={price ? fmt(price) : "giá"} decimalScale={2} hideControls
          value={form.release_above ?? ""} onChange={(v) => set({ release_above: v === "" ? null : Number(v) })} />
        <NumberInput size="xs" label="Hết khi đóng cửa dưới" placeholder={price ? fmt(price) : "giá"} decimalScale={2} hideControls
          value={form.release_below ?? ""} onChange={(v) => set({ release_below: v === "" ? null : Number(v) })} />
        <NumberInput size="xs" label="Hoặc sau (giờ)" placeholder="không giới hạn" min={1} max={24 * 30} hideControls
          value={form.hours ?? ""} onChange={(v) => set({ hours: v === "" ? null : Number(v) })} />
      </Group>
      {!hasEnd && <Text size="xs" c="red">Điền ít nhất một điều kiện kết thúc: mức giá đóng cửa trên / dưới, hoặc số giờ.</Text>}
      <TextInput size="xs" placeholder={forcing ? "Lý do ép (vd: kỳ vọng hồi lên 4100)" : "Lý do (vd: đỉnh D1 cũ, chờ phá rồi mới BUY)"}
        value={form.note} onChange={(e) => set({ note: e.currentTarget.value })} />
      {forcing && <ForceWarning bots={form.bots} force={force} ack={ack} onAck={setAck} />}
      <Button size="xs" disabled={!valid} loading={add.isPending} color={forcing ? "orange" : undefined}
        onClick={() => add.mutate(body, { onSuccess: (item) => { set({ note: "", source: null }); setAck(false); onDone?.(item); } })}>
        {forcing ? `Xác nhận ép ${force}` : "Lưu điều chỉnh"}
      </Button>
    </Stack>
  );
}

/** Điều chỉnh xu hướng bằng tay: chỉ chặn lệnh, không bao giờ tự mở lệnh. */
/** Đang ép chiều: báo rõ ở đầu thẻ + nút bỏ ép trên mọi bot (bot quay lại bộ lọc chiều của chính nó). */
export function ForceBanner({ items }: { items: BiasItem[] }) {
  const endAll = useAction(actions.endForce, { success: () => "Đã bỏ ép chiều — bot quay lại theo xu hướng", invalidate: INVALIDATE });
  const dirs = [...new Set(items.map((i) => i.force))].join(" / ");
  const bots = [...new Set(items.map((i) => label(BOT_LABEL, i.bot)))].join(", ");
  return (
    <Alert color="orange" variant="light" p="xs" mb="sm" icon={<IconAlertTriangle size={18} />} title={`Đang ép ${dirs}`}>
      <Group justify="space-between" gap={6} wrap="nowrap">
        <Text size="xs">{bots} · {conditions(items[0])}</Text>
        <Button size="xs" color="orange" loading={endAll.isPending} onClick={() => endAll.mutate()}>Bỏ ép chiều</Button>
      </Group>
    </Alert>
  );
}

/** Có cập nhật tin / channel chưa chốt (menu "Tin & kênh") → nhắc ngay trên thẻ, cùng đề xuất. */
function OutlookNotice() {
  const o = useOutlook().data;
  const { setPage } = useUi();
  if (!o?.pending) return null;
  return (
    <Alert color="red" variant="light" p="xs" mb="sm" title="Có cập nhật tin / channel chưa chốt xu hướng">
      <Group justify="space-between" gap={6} wrap="nowrap">
        <Text size="xs">{o.proposal ? `Đề xuất ưu tiên ${o.proposal}` : "Đề xuất để bot tự quyết"} · điểm {o.score > 0 ? "+" : ""}{o.score}.
          Chặn / ép ở đây cũng tính là đã quyết.</Text>
        <Button size="xs" variant="light" color="red" onClick={() => setPage("telegram")}>Xem nhận xét</Button>
      </Group>
    </Alert>
  );
}

export function BiasPanel() {
  const { data } = useBias();
  const items = data ?? [];
  const active = items.filter((i) => i.active && !i.ended_by);
  const forcing = active.filter((i) => i.force);
  const recent = items.filter((i) => !(i.active && !i.ended_by)).slice(0, 5);
  return (
    <div className="card">
      <Text fw={600} size="sm" mb={4}>Điều chỉnh xu hướng</Text>
      <Text size="xs" c="dimmed" mb="xs">
        Chặn một chiều, hoặc ép bot chỉ vào theo chiều bạn chọn (bỏ qua bộ lọc chiều), tới khi giá đóng cửa phá mốc hoặc hết giờ.
      </Text>
      <OutlookNotice />
      {forcing.length > 0 && <ForceBanner items={forcing} />}
      <Stack gap={6} mb="sm">
        {active.length ? active.map((i) => <BiasRow key={`${i.bot}-${i.id}`} item={i} />)
          : <Text size="xs" c="dimmed">Không có điều chỉnh nào đang chạy — bot tự theo xu hướng.</Text>}
        {recent.map((i) => <BiasRow key={`${i.bot}-${i.id}`} item={i} />)}
      </Stack>
      <BiasForm />
    </div>
  );
}
