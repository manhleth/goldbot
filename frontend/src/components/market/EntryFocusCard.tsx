import { useEffect, useState } from "react";
import { ActionIcon, Badge, Button, CloseButton, Group, Stack, Text, Textarea } from "@mantine/core";
import { actions, useAction } from "../../api/hooks";
import type { DrawingPlan, MarketMapEntry, PlanVerdict } from "../../api/types";
import { fmt, isoLocal } from "../../lib/format";
import { kindLabel } from "../../lib/labels";
import { DirBadge } from "../common/badges";
import { OUTCOME, outcomeText, reasonMark, statusView } from "./entryStatus";

const PLAN_NOTES = [
  "Chỉ là đề xuất: bot không tự vào lệnh theo nét vẽ.",
  "Đánh giá + ghi chú của bạn được lưu cùng kết quả theo dõi để thống kê \"Bot đã học\".",
];

const isPlan = (e: MarketMapEntry): e is DrawingPlan => e.source === "drawing";

/** Kết quả theo dõi + đánh giá của người dùng cho một phương án từ nét vẽ (lưu ngay khi bấm / khi rời ô ghi chú). */
function PlanReview({ plan }: { plan: DrawingPlan }) {
  const [note, setNote] = useState(plan.note ?? "");
  useEffect(() => setNote(plan.note ?? ""), [plan.plan_id, plan.note]);
  const review = useAction(actions.reviewPlan, { invalidate: [["drawing-plans"]], success: () => "Đã lưu đánh giá" });
  const save = (verdict: PlanVerdict | null) => {
    if (plan.plan_id != null) review.mutate({ id: plan.plan_id, verdict, note: note.trim() || null });
  };
  const o = plan.outcome;
  const pick = (v: PlanVerdict) => save(plan.verdict === v ? null : v);
  return (
    <Stack gap={4} mt={6}>
      <Group gap={6} wrap="nowrap">
        <Text size="xs" fw={600}>Theo dõi:</Text>
        <Badge size="xs" variant="light" color={OUTCOME[o.status].color}>{outcomeText(o)}</Badge>
        {o.entry_time && <Text size="xs" c="dimmed" className="num">vào {isoLocal(o.entry_time)} @ {fmt(o.entry_real)}</Text>}
      </Group>
      {o.outcome_note && <Text size="xs" c="dimmed">{o.outcome_note}</Text>}
      <Group gap={6}>
        <Button size="compact-xs" color="teal" variant={plan.verdict === "agree" ? "filled" : "light"} onClick={() => pick("agree")}
          loading={review.isPending} disabled={plan.plan_id == null}>Đồng ý</Button>
        <Button size="compact-xs" color="red" variant={plan.verdict === "disagree" ? "filled" : "light"} onClick={() => pick("disagree")}
          loading={review.isPending} disabled={plan.plan_id == null}>Không đồng ý</Button>
      </Group>
      <Textarea size="xs" autosize minRows={1} maxRows={4} value={note} disabled={plan.plan_id == null}
        placeholder="Ghi chú: vì sao đồng ý / không, bạn sẽ vào ở đâu…" onChange={(e) => setNote(e.currentTarget.value)}
        onBlur={() => { if (note.trim() !== (plan.note ?? "")) save(plan.verdict); }} />
    </Stack>
  );
}

/** Thẻ mô tả điểm vào / phương án đang chọn, nổi trên biểu đồ: mức vào/SL/mục tiêu, từng lý do (đạt / chặn / thông tin),
 *  quy tắc chung; phương án từ nét vẽ có thêm kết quả theo dõi + đánh giá. Thu gọn được để xem nến phía sau. */
export function EntryFocusCard({ entry, notes, onClose }: { entry: MarketMapEntry; notes: string[]; onClose: () => void }) {
  const [open, setOpen] = useState(true);
  const st = statusView(entry);
  const footer = isPlan(entry) ? PLAN_NOTES : notes;
  return (
    <div className="entry-card">
      <Group gap={6} wrap="nowrap">
        <DirBadge dir={entry.direction} size="xs" />
        <Text size="sm" fw={700}>{kindLabel(`${entry.kind}@${entry.tf}`)}</Text>
        <Badge size="xs" variant="light" color={st.color}>{st.text}</Badge>
        <div style={{ flex: 1 }} />
        <ActionIcon size="sm" variant="subtle" color="gray" onClick={() => setOpen((v) => !v)}
          aria-label={open ? "Thu gọn" : "Mở rộng"} title={open ? "Thu gọn" : "Xem lý do"}>
          {open ? "▴" : "▾"}
        </ActionIcon>
        <CloseButton size="sm" onClick={onClose} aria-label="Đóng" />
      </Group>
      <Text size="xs" fw={600}>{entry.condition}</Text>
      <Text size="xs" c="dimmed" className="num">
        Vào {fmt(entry.level)} · SL {fmt(entry.sl)}
        {entry.target != null ? ` · mục tiêu ${fmt(entry.target)} (${fmt(entry.rr, 1)}R)` : " · không TP, gồng"}
      </Text>
      {open && (
        <>
          <Stack gap={2} mt={6}>
            {entry.reasons.map((r) => {
              const mark = reasonMark(r.ok);
              return (
                <Group key={r.text} gap={6} wrap="nowrap" align="flex-start">
                  <Text size="xs" fw={700} c={mark.color} w={10} ta="center">{mark.icon}</Text>
                  <Text size="xs" c={r.ok === false ? "red.4" : undefined} style={{ flex: 1 }}>{r.text}</Text>
                </Group>
              );
            })}
          </Stack>
          {isPlan(entry) && <PlanReview plan={entry} />}
          {footer.length > 0 && (
            <Stack gap={0} mt={6}>
              {footer.map((n) => <Text key={n} size="xs" c="dimmed">{n}</Text>)}
            </Stack>
          )}
        </>
      )}
    </div>
  );
}
