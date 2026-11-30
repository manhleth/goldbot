import { useMemo, useState } from "react";
import { Group, SegmentedControl, Stack, Text } from "@mantine/core";
import { sourceMode } from "../../api/client";
import { useSignals } from "../../api/hooks";
import type { SignalRow } from "../../api/types";
import { isoLocal, signed, signedMoney } from "../../lib/format";
import { REJECT_LABEL, SETUP_LABEL, exitLabel, kindLabel, label } from "../../lib/labels";
import { useUi } from "../../state/ui";
import { DataTable } from "../common/DataTable";
import { DirBadge } from "../common/badges";
import { SourceSelect } from "../common/SourceSelect";
import { reasonsOf, TradeDrawer, type TradeDetail } from "../trades/TradeDrawer";
import { signalDetail } from "../signals/signalDetail";

/** Kết quả tín hiệu: bị bỏ (lý do) / đang mở (lãi thả nổi) / đã đóng (R + tiền, rê chuột xem lý do thoát). */
function Outcome({ s }: { s: SignalRow }) {
  if (!s.accepted) return <Text size="xs" c="dimmed">{label(REJECT_LABEL, s.reject_reason)}</Text>;
  if (s.outcome_state === "open") {
    const pnl = s.outcome_pnl ?? 0;
    return <Text size="xs">Đang mở · <b className={pnl >= 0 ? "up" : "down"}>{signedMoney(pnl)}</b></Text>;
  }
  if (s.outcome_state !== "closed") return <Text size="xs" c="dimmed">Vào lệnh (chưa có kết quả)</Text>;
  const r = s.outcome_r ?? 0;
  return (
    <Text size="xs" title={`${exitLabel(s.outcome_exit)}${s.outcome_exit_time ? ` · ${isoLocal(s.outcome_exit_time)}` : ""}`}>
      <b className={r > 0 ? "up" : "down"}>{signed(r)}R · {signedMoney(s.outcome_pnl)}</b>
      <Text span size="xs" c="dimmed"> · {exitLabel(s.outcome_exit)}</Text>
    </Text>
  );
}

/** Tổng của các tín hiệu đang hiển thị đã có kết quả. */
function Totals({ rows }: { rows: SignalRow[] }) {
  const done = rows.filter((s) => s.outcome_state === "closed");
  if (!done.length) return null;
  const r = done.reduce((a, s) => a + (s.outcome_r ?? 0), 0);
  const pnl = done.reduce((a, s) => a + (s.outcome_pnl ?? 0), 0);
  const wins = done.filter((s) => (s.outcome_r ?? 0) > 0).length;
  return (
    <Text size="xs" className="num">
      {done.length} lệnh đã đóng · thắng {Math.round((wins / done.length) * 100)}% · tổng{" "}
      <b className={r >= 0 ? "up" : "down"}>{signed(r)}R · {signedMoney(pnl)}</b>
    </Text>
  );
}

const nameOf = (s: SignalRow) => (s.setup_key?.includes("@") ? kindLabel(s.setup_key) : label(SETUP_LABEL, s.setup));

/** Mọi tín hiệu của một nguồn (bot hoặc lần backtest); bấm một dòng để xem lý do vào lệnh và chart.
 *  `showSource=false` khi trang đã có ô chọn nguồn (vd dưới Thống kê). */
export function SignalsPanel({ showSource = true }: { showSource?: boolean }) {
  const { source } = useUi();
  const { data = [] } = useSignals(source);
  const [filter, setFilter] = useState("all");
  const [detail, setDetail] = useState<TradeDetail | null>(null);
  const rows = useMemo(() => data.filter((s) => filter === "all" || (filter === "accepted") === Boolean(s.accepted)), [data, filter]);
  const mode = sourceMode(source);
  const bot = mode.startsWith("bot:") ? mode.slice(4) : undefined;
  return (
    <Stack gap="sm">
      <Group gap="sm">
        {showSource && <SourceSelect width={460} />}
        <SegmentedControl size="xs" value={filter} onChange={setFilter}
          data={[{ value: "all", label: "Tất cả" }, { value: "accepted", label: "Vào lệnh" }, { value: "rejected", label: "Bị bỏ" }]} />
        <Text size="xs" c="dimmed">{rows.length} tín hiệu (tối đa 1000 gần nhất) · bấm một dòng để xem lý do và chart</Text>
        <Totals rows={rows} />
      </Group>
      <DataTable<SignalRow> rows={rows} rowKey={(r) => r.id} empty="Chưa có tín hiệu nào"
        onRowClick={(s) => setDetail(signalDetail(s, mode, bot))} columns={[
          { key: "time", label: "Thời gian", render: (r) => isoLocal(r.time) },
          { key: "setup", label: "Mẫu hình", render: nameOf },
          { key: "direction", label: "Chiều", render: (r) => <DirBadge dir={r.direction} size="xs" /> },
          { key: "why", label: "Lý do vào lệnh", render: (r) => (
            <Text size="xs" truncate maw={420}>{reasonsOf(r.reasons).slice(1).join(" · ") || "—"}</Text>) },
          { key: "result", label: "Kết quả / lãi lỗ", render: (r) => <Outcome s={r} /> },
        ]} />
      <TradeDrawer detail={detail} onClose={() => setDetail(null)} />
    </Stack>
  );
}
