import { Badge, Group, Stack, Table, Text, Tooltip } from "@mantine/core";
import { useDrawingPlans } from "../../api/hooks";
import type { DrawingPlans, PlanHistoryRow, PlanStat } from "../../api/types";
import { fmt, isoLocal, signed } from "../../lib/format";
import { kindLabel } from "../../lib/labels";
import { DirBadge } from "../common/badges";
import { EntryItem } from "./EntryItem";
import { OUTCOME, outcomeText } from "./entryStatus";

const VERDICT_MARK = { agree: { icon: "👍", text: "Bạn đồng ý" }, disagree: { icon: "👎", text: "Bạn không đồng ý" } };

/** Trạng thái lập phương án: chưa vẽ / đang chờ bạn vẽ xong / đã lập lúc nào. */
function StateLine({ data }: { data: DrawingPlans }) {
  if (data.state === "empty") {
    return (
      <Text size="xs" c="dimmed">
        Chưa có nét vẽ. Vẽ trendline / vùng / đường ngang / mức Vào-SL-TP trên biểu đồ; sau {data.quiet_minutes} phút không
        vẽ thêm, bot đọc và lập phương án.
      </Text>
    );
  }
  if (data.state === "waiting" && data.ready_at) {
    const left = Math.max(0, Math.ceil((Date.parse(data.ready_at) - Date.now()) / 60000));
    return <Text size="xs" c="yellow">Bạn đang vẽ — bot lập lại phương án sau khi không có nét mới (~{left} phút nữa).</Text>;
  }
  return (
    <Text size="xs" c="dimmed">
      Lập lúc {isoLocal(data.batch_at)} từ {data.drawings} nét vẽ · chỉ đề xuất, bot không tự vào lệnh theo nét vẽ.
    </Text>
  );
}

const avg = (v: number | null) => (v == null ? "—" : `${signed(v, 2)}R`);

/** "Bot đã học": kết quả các phương án đã kết thúc theo loại, tách theo đánh giá của bạn. */
function LearnedTable({ stats }: { stats: PlanStat[] }) {
  return (
    <Stack gap={2}>
      <Tooltip multiline w={360} label="Mỗi phương án được theo dõi trên nến đã đóng sau lúc lập: kích hoạt → chạm TP (thắng) / SL (thua) / hết giờ giữ. Tách theo đánh giá của bạn để xem nhận định nào đúng hơn. Bot không tự đổi quy tắc từ đây — muốn đổi thì nhờ phân tích và backtest.">
        <Text size="xs" c="dimmed" fw={600}>BOT ĐÃ HỌC (phương án từ nét vẽ)</Text>
      </Tooltip>
      <Table withRowBorders={false} verticalSpacing={1} horizontalSpacing={6} fz="xs">
        <Table.Thead>
          <Table.Tr><Table.Th>Loại</Table.Th><Table.Th>Kết thúc</Table.Th><Table.Th>Thắng</Table.Th><Table.Th>TB</Table.Th>
            <Table.Th>Đồng ý</Table.Th><Table.Th>Không</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {stats.map((s) => (
            <Table.Tr key={s.kind}>
              <Table.Td>{kindLabel(s.kind)}</Table.Td>
              <Table.Td className="num">{s.done}/{s.total}</Table.Td>
              <Table.Td className="num">{s.done ? `${s.wins}/${s.done}` : "—"}</Table.Td>
              <Table.Td className="num">{avg(s.avg_r)}</Table.Td>
              <Table.Td className="num">{s.agree.n ? `${s.agree.n} · ${avg(s.agree.avg_r)}` : "—"}</Table.Td>
              <Table.Td className="num">{s.disagree.n ? `${s.disagree.n} · ${avg(s.disagree.avg_r)}` : "—"}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}

function HistoryRow({ r }: { r: PlanHistoryRow }) {
  const o = OUTCOME[r.outcome.status];
  return (
    <Group gap={6} wrap="nowrap">
      <DirBadge dir={r.direction} size="xs" />
      <Text size="xs" style={{ flex: 1 }}>{kindLabel(`${r.kind}@${r.tf}`)} · {fmt(r.level)}</Text>
      {r.verdict && <Tooltip label={VERDICT_MARK[r.verdict].text}><Text size="xs">{VERDICT_MARK[r.verdict].icon}</Text></Tooltip>}
      <Badge size="xs" variant="light" color={o.color}>{outcomeText(r.outcome)}</Badge>
      <Text size="xs" c="dimmed" className="num">{isoLocal(r.created_at)}</Text>
    </Group>
  );
}

/** Phương án trade bot lập từ nét vẽ tay trên biểu đồ chính (web/services/drawing_plans.py): bấm để xem trên biểu đồ,
 *  đánh giá Đồng ý / Không đồng ý + ghi chú trong thẻ lý do; kết quả theo dõi + đánh giá thành "Bot đã học". */
export function DrawingPlansSection({ bot }: { bot: string }) {
  const { data } = useDrawingPlans(bot);
  if (!data || data.error) return null;
  return (
    <Stack gap={4}>
      <Tooltip multiline w={360} label="Bot đọc từng nét bạn vẽ trên biểu đồ (trendline, vùng, đường ngang, mức Vào/SL/TP) và lập kịch bản bật / phá theo quy tắc cố định: vai trò hỗ trợ/kháng cự, số lần chạm, mức vào, SL, TP tới vùng S/R kế tiếp, R:R, bộ lọc chiều của bot.">
        <Text size="xs" c="dimmed" fw={600}>PHƯƠNG ÁN TỪ NÉT VẼ CỦA BẠN</Text>
      </Tooltip>
      <StateLine data={data} />
      {data.plans.map((e) => (
        <EntryItem key={e.id} e={e} extra={(
          <Group gap={4} wrap="nowrap">
            {e.verdict && <Text size="xs">{VERDICT_MARK[e.verdict].icon}</Text>}
            <Badge size="xs" variant="outline" color={OUTCOME[e.outcome.status].color}>{outcomeText(e.outcome)}</Badge>
          </Group>
        )} />
      ))}
      {data.stats.length > 0 && <LearnedTable stats={data.stats} />}
      {data.history.length > 0 && (
        <Stack gap={2}>
          <Text size="xs" c="dimmed" fw={600}>PHƯƠNG ÁN TRƯỚC</Text>
          {data.history.map((r) => <HistoryRow key={r.plan_id} r={r} />)}
        </Stack>
      )}
    </Stack>
  );
}
