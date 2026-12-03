import { useEffect, useState } from "react";
import { ActionIcon, Badge, Button, Chip, Group, NumberInput, SegmentedControl, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconX } from "@tabler/icons-react";
import { actions, useAction, useBias, useBots, useStatus } from "../../api/hooks";
import type { BiasItem, BiasRequest } from "../../api/types";
import { fmt, isoLocal } from "../../lib/format";
import { BOT_LABEL, label } from "../../lib/labels";

const BLOCK_LABEL = { BUY: "Chặn BUY", SELL: "Chặn SELL", BOTH: "Đứng ngoài" } as const;
const ENDED_LABEL: Record<string, string> = {
  expired: "hết giờ", price_above: "giá đã đóng cửa trên mốc", price_below: "giá đã đóng cửa dưới mốc", manual: "kết thúc tay",
};

export interface BiasDraft { note?: string; source?: string | null }

function conditions(item: BiasItem): string {
  const parts = [];
  if (item.release_above != null) parts.push(`tới khi đóng cửa > ${fmt(item.release_above)}`);
  if (item.release_below != null) parts.push(`tới khi đóng cửa < ${fmt(item.release_below)}`);
  if (item.expires) parts.push(`hết hạn ${isoLocal(item.expires)}`);
  return parts.join(" · ");
}

function BiasRow({ item }: { item: BiasItem }) {
  const end = useAction(actions.endBias, { success: () => "Đã kết thúc điều chỉnh", invalidate: [["bias"]] });
  const live = item.active && !item.ended_by;
  return (
    <Group gap={6} wrap="nowrap" align="flex-start" style={{ opacity: live ? 1 : 0.55 }}>
      <Badge size="sm" variant={live ? "filled" : "outline"} color={item.block === "BUY" ? "red" : item.block === "SELL" ? "teal" : "gray"}>
        {BLOCK_LABEL[item.block]}
      </Badge>
      <Stack gap={0} style={{ flex: 1, minWidth: 0 }}>
        <Text size="xs">{label(BOT_LABEL, item.bot)} · {conditions(item)}</Text>
        {item.note && <Text size="xs" c="dimmed" lineClamp={2}>{item.note}</Text>}
        {!live && <Text size="xs" c="dimmed">Đã kết thúc: {ENDED_LABEL[item.ended_by ?? "expired"] ?? item.ended_by}</Text>}
      </Stack>
      {live && (
        <Tooltip label="Kết thúc sớm">
          <ActionIcon size="sm" variant="subtle" color="gray" loading={end.isPending}
            onClick={() => end.mutate({ bot: item.bot, id: item.id })}><IconX size={14} /></ActionIcon>
        </Tooltip>
      )}
    </Group>
  );
}

/** Form tạo điều chỉnh: chặn chiều nào, cho bot nào, kết thúc khi nào (phá mốc giá và/hoặc số giờ). */
export function BiasForm({ draft, onDone }: { draft?: BiasDraft; onDone?: () => void }) {
  const bots = useBots().data ?? [];
  const price = useStatus().data?.mt5.quote?.bid;
  const [form, setForm] = useState<BiasRequest>({ bots: [], block: "BUY", release_above: null, release_below: null, hours: 48, note: "" });
  useEffect(() => {
    setForm((f) => ({ ...f, bots: f.bots.length ? f.bots : bots.map((b) => b.name), note: draft?.note ?? f.note, source: draft?.source ?? null }));
  }, [bots.length, draft?.note, draft?.source]);  // eslint-disable-line react-hooks/exhaustive-deps
  const add = useAction(actions.addBias, { success: () => "Đã lưu điều chỉnh — bot áp dụng từ tín hiệu kế tiếp", invalidate: [["bias"]] });
  const set = (patch: Partial<BiasRequest>) => setForm((f) => ({ ...f, ...patch }));
  const valid = form.bots.length > 0 && (form.release_above != null || form.release_below != null || !!form.hours);
  return (
    <Stack gap={6}>
      <SegmentedControl size="xs" fullWidth value={form.block} onChange={(v) => set({ block: v as BiasRequest["block"] })}
        data={[{ value: "BUY", label: "Chặn BUY" }, { value: "SELL", label: "Chặn SELL" }, { value: "BOTH", label: "Đứng ngoài" }]} />
      <Chip.Group multiple value={form.bots} onChange={(v) => set({ bots: v })}>
        <Group gap={4}>{bots.map((b) => <Chip key={b.name} size="xs" value={b.name}>{label(BOT_LABEL, b.name)}</Chip>)}</Group>
      </Chip.Group>
      <Group gap={6} grow>
        <NumberInput size="xs" label="Hết khi đóng cửa trên" placeholder={price ? fmt(price) : "giá"} decimalScale={2} hideControls
          value={form.release_above ?? ""} onChange={(v) => set({ release_above: v === "" ? null : Number(v) })} />
        <NumberInput size="xs" label="Hết khi đóng cửa dưới" placeholder={price ? fmt(price) : "giá"} decimalScale={2} hideControls
          value={form.release_below ?? ""} onChange={(v) => set({ release_below: v === "" ? null : Number(v) })} />
        <NumberInput size="xs" label="Hoặc sau (giờ)" min={1} max={24 * 30} hideControls
          value={form.hours ?? ""} onChange={(v) => set({ hours: v === "" ? null : Number(v) })} />
      </Group>
      <TextInput size="xs" placeholder="Lý do (vd: đỉnh D1 cũ, chờ phá rồi mới BUY)" value={form.note}
        onChange={(e) => set({ note: e.currentTarget.value })} />
      <Button size="xs" disabled={!valid} loading={add.isPending}
        onClick={() => add.mutate(form, { onSuccess: () => { set({ note: "", source: null }); onDone?.(); } })}>
        Lưu điều chỉnh
      </Button>
    </Stack>
  );
}

/** Điều chỉnh xu hướng bằng tay: chỉ chặn lệnh, không bao giờ tự mở lệnh. */
export function BiasPanel() {
  const { data } = useBias();
  const items = data ?? [];
  const active = items.filter((i) => i.active && !i.ended_by);
  const recent = items.filter((i) => !(i.active && !i.ended_by)).slice(0, 5);
  return (
    <div className="card">
      <Text fw={600} size="sm" mb={4}>Điều chỉnh xu hướng</Text>
      <Text size="xs" c="dimmed" mb="xs">Giá tới vùng đỉnh/đáy quan trọng mà bot chưa thấy: chặn một chiều tới khi giá phá mốc hoặc hết giờ.</Text>
      <Stack gap={6} mb="sm">
        {active.length ? active.map((i) => <BiasRow key={`${i.bot}-${i.id}`} item={i} />)
          : <Text size="xs" c="dimmed">Không có điều chỉnh nào đang chạy — bot tự theo xu hướng.</Text>}
        {recent.map((i) => <BiasRow key={`${i.bot}-${i.id}`} item={i} />)}
      </Stack>
      <BiasForm />
    </div>
  );
}
