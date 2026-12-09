import type { ReactNode } from "react";
import { Badge, Group, Stack, Text, Tooltip } from "@mantine/core";
import type { MarketMapEntry } from "../../api/types";
import { fmt } from "../../lib/format";
import { kindLabel } from "../../lib/labels";
import { useUi } from "../../state/ui";
import { DirBadge } from "../common/badges";
import { statusView } from "./entryStatus";

/** Một điểm vào / phương án dạng thẻ gọn (panel hẹp cạnh biểu đồ): loại + trạng thái / điều kiện / SL · mục tiêu ·
 *  khoảng cách. Bấm: vẽ lên biểu đồ (đường, mức vào / SL / mục tiêu) kèm thẻ lý do; bấm lại để bỏ chọn — biểu đồ tự
 *  chuyển sang khung của nó (ChartPanel). `extra` = huy hiệu thêm (vd kết quả theo dõi của phương án từ nét vẽ). */
export function EntryItem({ e, extra }: { e: MarketMapEntry; extra?: ReactNode }) {
  const { focus, setFocus } = useUi();
  const selected = focus?.id === e.id;
  const st = statusView(e);
  return (
    <Stack gap={0} className={`mm-entry${selected ? " selected" : ""}`} role="button"
      onClick={() => setFocus(selected ? null : { id: e.id, tf: e.tf })}
      style={{ opacity: e.status === "ready" || selected ? 1 : 0.6 }}>
      <Group gap={6} wrap="nowrap">
        <DirBadge dir={e.direction} size="xs" />
        <Text size="xs" fw={600}>{kindLabel(`${e.kind}@${e.tf}`)}</Text>
        <div style={{ flex: 1 }} />
        {extra}
        <Tooltip multiline w={300} label={st.hint}><Badge size="xs" variant="light" color={st.color}>{st.text}</Badge></Tooltip>
      </Group>
      <Text size="xs">{e.condition}</Text>
      <Text size="xs" c="dimmed" className="num">
        SL {fmt(e.sl)} · {e.target != null ? `mục tiêu ${fmt(e.target)} (${fmt(e.rr, 1)}R)` : "không TP, gồng"} · cách {fmt(e.distance_atr, 1)} ATR {e.tf}
      </Text>
    </Stack>
  );
}
