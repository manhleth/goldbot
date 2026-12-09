import { Badge, Group, Loader, SegmentedControl, Stack, Table, Text, Tooltip } from "@mantine/core";
import { useBots, useMarketMap } from "../../api/hooks";
import type { MarketMap, MarketMapZone } from "../../api/types";
import { fmt, isoLocal } from "../../lib/format";
import { BOT_LABEL, label } from "../../lib/labels";
import { useUi } from "../../state/ui";
import { DirBadge } from "../common/badges";
import { DrawingPlansSection } from "./DrawingPlansSection";
import { EntryItem } from "./EntryItem";

const TREND_COLOR: Record<number, string> = { 1: "teal", [-1]: "red", 0: "gray" };
const ENV_TEXT: Record<string, string> = { trend: "có xu hướng", range: "đi ngang", transition: "chuyển tiếp" };
const ROLE: Record<MarketMapZone["role"], { text: string; color: string }> = {
  resistance: { text: "Kháng cự", color: "red" }, support: { text: "Hỗ trợ", color: "teal" }, inside: { text: "Giá đang trong vùng", color: "yellow" },
};
function TrendSection({ map }: { map: MarketMap }) {
  const { frames, environment, gates, allowed } = map.trend;
  return (
    <Stack gap={4}>
      <Text size="xs" c="dimmed" fw={600}>XU HƯỚNG</Text>
      <Group gap={6}>
        {frames.map((f) => (
          <Tooltip key={f.tf} label={`Giá ${fmt(f.close)} · EMA50 ${fmt(f.ema_fast)} · EMA200 ${fmt(f.ema_slow)}`}>
            <Badge variant="light" color={TREND_COLOR[f.state]} size="sm">{f.tf} {f.text}</Badge>
          </Tooltip>
        ))}
        <Tooltip label="ADX ≥ 25: có xu hướng · < 20: đi ngang">
          <Text size="xs" c="dimmed" className="num">ADX {environment.tf} {fmt(environment.adx, 1)} ({ENV_TEXT[environment.state] ?? environment.state})</Text>
        </Tooltip>
      </Group>
      <Group gap={6} wrap="nowrap" align="flex-start">
        <Text size="xs" fw={600}>Bot được vào:</Text>
        {allowed.length ? allowed.map((d) => <DirBadge key={d} dir={d} size="xs" />) : <Badge size="xs" color="gray" variant="light">Không chiều nào</Badge>}
      </Group>
      {gates.map((g) => (
        <Text key={g.name} size="xs" c="dimmed">
          {g.name}: {g.allow.length === 2 ? "không chặn" : g.allow.length ? `chỉ ${g.allow[0] > 0 ? "BUY" : "SELL"}` : "chặn cả hai"}
          {g.detail ? ` — ${g.detail}` : ""}
        </Text>
      ))}
    </Stack>
  );
}

function ZoneRow({ z }: { z: MarketMapZone }) {
  const role = ROLE[z.role];
  return (
    <Table.Tr>
      <Table.Td><Badge size="xs" variant="light" color={role.color}>{role.text}</Badge></Table.Td>
      <Table.Td className="num">{fmt(z.low)} – {fmt(z.high)}</Table.Td>
      <Table.Td>{z.tf}</Table.Td>
      <Table.Td className="num">{z.touches}</Table.Td>
      <Table.Td className="num">{z.role === "inside" ? "—" : `${fmt(z.distance)} (${fmt(z.distance_atr, 1)} ATR)`}</Table.Td>
    </Table.Tr>
  );
}

function ZonesSection({ map }: { map: MarketMap }) {
  if (!map.zones.length) return null;
  const above = map.zones.filter((z) => z.role === "resistance");
  const rest = map.zones.filter((z) => z.role !== "resistance");
  return (
    <Stack gap={4}>
      <Tooltip multiline w={340} label="Vùng gom từ đỉnh/đáy swing W1/D1/H4 (cùng vùng tím trên chart), gần giá nhất mỗi phía. Cách giá tính theo ATR(14) D1.">
        <Text size="xs" c="dimmed" fw={600}>VÙNG S/R MẠNH</Text>
      </Tooltip>
      <Table withRowBorders={false} verticalSpacing={2} horizontalSpacing={6} fz="xs">
        <Table.Thead>
          <Table.Tr><Table.Th /><Table.Th>Vùng</Table.Th><Table.Th>Khung</Table.Th><Table.Th>Chạm</Table.Th><Table.Th>Cách giá</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {above.map((z) => <ZoneRow key={`${z.tf}${z.low}`} z={z} />)}
          <Table.Tr><Table.Td colSpan={5}><Text size="xs" fw={600} className="num">— Giá {fmt(map.price)} —</Text></Table.Td></Table.Tr>
          {rest.map((z) => <ZoneRow key={`${z.tf}${z.low}`} z={z} />)}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}

function EntriesSection({ map }: { map: MarketMap }) {
  return (
    <Stack gap={4}>
      <Tooltip multiline w={360} label="Mẫu hình đang hình thành (nến kế tiếp đóng cửa vượt mức là tín hiệu) và trendline ≥ 3 chạm còn hiệu lực, tính bằng đúng code bot trên nến đã đóng. Bot chỉ vào khi điều kiện xảy ra thật. Bấm một điểm vào để xem trên biểu đồ kèm lý do.">
        <Text size="xs" c="dimmed" fw={600}>ĐIỂM VÀO TIỀM NĂNG · bấm để xem trên biểu đồ</Text>
      </Tooltip>
      {map.entries.length
        ? map.entries.map((e) => <EntryItem key={e.id} e={e} />)
        : <Text size="xs" c="dimmed">Chưa có mẫu hình / trendline nào đang hình thành</Text>}
    </Stack>
  );
}

/** Bản đồ thị trường theo từng bot (cùng bot với nguồn lệnh của biểu đồ): xu hướng + bộ lọc chiều, vùng S/R mạnh,
 * điểm vào tiềm năng (web/services/market_map.py) — biểu đồ vẽ các điểm vào này thành đường giá (lớp "Điểm vào"). */
export function MarketMapPanel() {
  const bots = useBots().data ?? [];
  const { source, setSource } = useUi();  // cùng bot với biểu đồ: đổi ở đây thì nguồn lệnh của chart đổi theo
  const bot = source.startsWith("bot:") ? source.slice(4) : bots[0]?.name ?? "";
  const setBot = (name: string) => setSource(`bot:${name}`);
  const { data, isLoading, isFetching } = useMarketMap(bot);
  return (
    <Stack gap="sm">
      <Group justify="space-between" wrap="nowrap">
        <SegmentedControl size="xs" value={bot} onChange={setBot}
          data={bots.map((b) => ({ value: b.name, label: label(BOT_LABEL, b.name) }))} />
        {data && !data.error && (
          <Group gap={6} wrap="nowrap">
            {isFetching && <Loader size={12} />}
            <Text size="xs" c="dimmed" className="num">Giá {fmt(data.price)} · nến đóng {isoLocal(data.time)}</Text>
          </Group>
        )}
      </Group>
      {isLoading || !data ? <Text size="xs" c="dimmed">Đang tính (lần đầu có thể mất ~15 giây)…</Text>
        : data.error ? <Text size="xs" c="red">{data.error}</Text>
          : (
            <>
              <TrendSection map={data} />
              <ZonesSection map={data} />
              <EntriesSection map={data} />
              <DrawingPlansSection bot={bot} />
            </>
          )}
    </Stack>
  );
}

