import { useState } from "react";
import { Badge, Button, Collapse, Group, Modal, Stack, Text, UnstyledButton } from "@mantine/core";
import { IconChevronDown, IconChevronRight } from "@tabler/icons-react";
import { actions, useAction, useBias, useOutlook } from "../../api/hooks";
import type { BiasItem, Outlook, OutlookChoice, OwnDirection } from "../../api/types";
import { isoLocal } from "../../lib/format";
import { BOT_LABEL, label } from "../../lib/labels";
import { BIAS_COLOR, BIAS_LABEL, BiasForm, BiasRow, biasKind, ForceBanner, type BiasDraft } from "../bots/BiasPanel";

/** Cùng tên + màu với điều chỉnh xu hướng ở trang chính (BiasPanel). */
const CHOICE_LABEL: Record<OutlookChoice, string> = { auto: "Để bot tự quyết", ...BIAS_LABEL };
const CHOICE_COLOR: Record<OutlookChoice, string> = { auto: "blue", ...BIAS_COLOR };
const ARROW = (d: number) => (d > 0 ? <b className="up">▲ tăng</b> : d < 0 ? <b className="down">▼ giảm</b> : <Text span c="dimmed">– trung tính</Text>);

/** Lựa chọn hợp với đề xuất được tô đậm (BUY → chặn SELL / ép BUY; không đề xuất → để bot tự quyết). */
function recommended(o: Outlook, c: OutlookChoice): boolean {
  if (!o.proposal) return c === "auto";
  return c === `block:${o.proposal === "BUY" ? "SELL" : "BUY"}` || c === `force:${o.proposal}`;
}

function draftOf(o: Outlook, c: OutlookChoice): BiasDraft {
  const [mode, dir] = c.split(":") as ["block" | "force", "BUY" | "SELL" | "BOTH"];
  return { mode, block: mode === "block" ? dir : undefined, force: mode === "force" ? (dir as "BUY" | "SELL") : undefined,
    hours: o.decision_hours, note: `Tin & kênh: ${o.comment}`.slice(0, 300), source: `outlook:${o.fingerprint}` };
}

const allowText = (allow: string[]) => (allow.length === 2 ? "cả BUY và SELL" : allow.length ? `chỉ ${allow[0]}` : "đứng ngoài");

/** Hướng bot tự quyết chung cho mọi bot (vd "chỉ SELL"); null nếu các bot khác nhau. */
function ownSummary(own: OwnDirection[]): string | null {
  const texts = [...new Set(own.map((b) => allowText(b.allow)))];
  return texts.length === 1 ? texts[0] : null;
}

/** "Để bot tự quyết" nghĩa là gì lúc này: từng bot được vào chiều nào, theo bộ lọc nào. */
function OwnDirections({ own, active }: { own: OwnDirection[]; active: BiasItem[] }) {
  return (
    <div className="own-box">
      <Text size="xs" fw={600}>Nếu "Để bot tự quyết":</Text>
      {own.map((b) => (
        <Text key={b.bot} size="xs">
          • {label(BOT_LABEL, b.bot)}: <b className={b.allow.length === 1 ? (b.allow[0] === "BUY" ? "up" : "down") : undefined}>
            {b.error ?? allowText(b.allow)}</b>
          {b.gates.length > 0 && <Text span size="xs" c="dimmed"> — {b.gates.map((g) => `${g.name} cho ${allowText(g.allow)} (${g.detail})`).join("; ")}</Text>}
        </Text>
      ))}
      <Text size="xs" c="dimmed">
        Bot vẫn chỉ vào khi có tín hiệu của chính nó (phá mẫu hình, bật trendline…) và qua lớp học, vùng S/R, tin mạnh; bộ lọc
        tính lại mỗi nến nên chiều có thể đổi sau đó.
        {active.length > 0 && <b> Chọn sẽ kết thúc {active.length} điều chỉnh tay đang chạy.</b>}
      </Text>
    </div>
  );
}

/** Trạng thái thật của bot = điều chỉnh đang chạy (cùng danh sách, cùng nút kết thúc với trang chính). */
function ActiveBias({ items }: { items: BiasItem[] }) {
  const forcing = items.filter((i) => i.force);
  return (
    <div className="own-box">
      <Text size="xs" fw={600} mb={4}>Bot đang chạy theo (giống thẻ "Điều chỉnh xu hướng" ở trang chính):</Text>
      {forcing.length > 0 && <ForceBanner items={forcing} />}
      {items.length ? <Stack gap={6}>{items.map((i) => <BiasRow key={`${i.bot}-${i.id}`} item={i} />)}</Stack>
        : <Text size="xs" c="dimmed">Không có điều chỉnh tay — bot tự quyết theo bộ lọc chiều của nó.</Text>}
    </div>
  );
}

/** Nhãn trạng thái hiện tại: các điều chỉnh đang chạy (gộp theo loại) hoặc "Bot tự quyết". */
function stateBadges(items: BiasItem[]) {
  const kinds = [...new Set(items.map(biasKind))];
  if (!kinds.length) return <Badge variant="light" size="sm" color={CHOICE_COLOR.auto}>Bot tự quyết</Badge>;
  return kinds.map((k) => <Badge key={k} size="sm" color={BIAS_COLOR[k]}>{BIAS_LABEL[k]}</Badge>);
}

/** Nhận xét chung (tin Mỹ + channel + xu hướng EMA) và câu hỏi chốt xu hướng cho bot sau mỗi lần cập nhật. */
export function OutlookCard() {
  const { data: o } = useOutlook();
  const active = (useBias().data ?? []).filter((i) => i.active && !i.ended_by);
  const [choice, setChoice] = useState<OutlookChoice | null>(null);
  const [redo, setRedo] = useState(false);
  const [history, setHistory] = useState(false);
  const decide = useAction(actions.decideOutlook, { success: (r) => `Đã chốt: ${CHOICE_LABEL[r.choice]}`, invalidate: [["outlook"], ["bias"]] });
  if (!o) return <div className="card"><Text size="sm" c="dimmed">Đang tổng hợp nhận xét…</Text></div>;
  const asking = o.pending || redo;
  const own = ownSummary(o.own);
  const choiceLabel = (c: OutlookChoice) => (c === "auto" && own ? `${CHOICE_LABEL.auto} (${own})` : CHOICE_LABEL[c]);
  const pick = (c: OutlookChoice) => {
    if (c === "auto") decide.mutate({ fingerprint: o.fingerprint, choice: c }, { onSuccess: () => setRedo(false) });
    else setChoice(c);
  };
  return (
    <div className="card outlook-card">
      <Group justify="space-between" mb={6} wrap="nowrap">
        <Text fw={600} size="sm">Nhận xét chung về xu hướng</Text>
        <Group gap={6} wrap="nowrap">
          {o.pending && <Badge color="red" size="sm" variant="outline">Cần quyết định</Badge>}
          {stateBadges(active)}
          <Text size="xs" c="dimmed">{isoLocal(o.checked_at)}</Text>
        </Group>
      </Group>
      <Text size="sm" mb={6}>{o.comment}</Text>
      <Stack gap={2} mb="sm">
        {o.votes.map((v) => (
          <Text key={v.source} size="xs"><b>{v.label}</b> {ARROW(v.direction)} — {v.detail}</Text>
        ))}
      </Stack>
      <ActiveBias items={active} />
      {asking ? (
        <>
          <Text size="sm" fw={600} mt="sm" mb={4}>Thời gian tới bot nên vào lệnh theo chiều nào?</Text>
          <Group gap={6}>
            {(Object.keys(CHOICE_LABEL) as OutlookChoice[]).map((c) => (
              <Button key={c} size="xs" variant={recommended(o, c) ? "filled" : "light"}
                color={CHOICE_COLOR[c]} loading={decide.isPending && c === "auto"}
                onClick={() => pick(c)}>{choiceLabel(c)}</Button>
            ))}
            {redo && <Button size="xs" variant="subtle" color="gray" onClick={() => setRedo(false)}>Huỷ</Button>}
          </Group>
          <OwnDirections own={o.own} active={active} />
          <Text size="xs" c="dimmed" mt={4}>
            Nút tô đậm hợp với đề xuất. Chặn / ép mặc định {o.decision_hours} giờ (sửa được), bot vẫn chỉ vào khi có tín hiệu của
            chính nó. Câu hỏi hiện lại khi có tin, bài hoặc nhận xét mới, hay xu hướng EMA đổi chiều.
          </Text>
        </>
      ) : (
        <Group gap={6} mt="sm">
          <Text size="xs" c="dimmed" style={{ flex: 1 }}>Đã quyết cho cập nhật này (ở đây hoặc ở trang chính) — chưa có cập nhật mới.</Text>
          <Button size="xs" variant="default" onClick={() => setRedo(true)}>Quyết định lại</Button>
        </Group>
      )}
      {!asking && active.length === 0 && (
        <Text size="xs" mt={4}>Bot đang tự quyết: {o.own.map((b) => `${label(BOT_LABEL, b.bot)} ${b.error ?? allowText(b.allow)}`).join(" · ")}</Text>
      )}
      {o.decisions.length > 0 && (
        <>
          <UnstyledButton mt="sm" onClick={() => setHistory((v) => !v)}>
            <Group gap={4}>{history ? <IconChevronDown size={14} /> : <IconChevronRight size={14} />}
              <Text size="xs" c="dimmed">Các lần quyết định trước ({o.decisions.length})</Text></Group>
          </UnstyledButton>
          <Collapse in={history}>
            <Stack gap={4} mt={4}>
              {o.decisions.map((d) => (
                <Text key={d.id} size="xs" c="dimmed">
                  {isoLocal(d.decided_at)} · <b>{CHOICE_LABEL[d.choice]}</b> (đề xuất {d.proposal ?? "để bot tự quyết"}) — {d.comment}
                </Text>
              ))}
            </Stack>
          </Collapse>
        </>
      )}
      <Modal opened={choice !== null} onClose={() => setChoice(null)} title={choice ? `${CHOICE_LABEL[choice]} cho bot` : ""} size="lg">
        {choice && (
          <BiasForm draft={draftOf(o, choice)} onDone={(item) => {
            decide.mutate({ fingerprint: o.fingerprint, choice, bias_id: item.id });
            setChoice(null);
            setRedo(false);
          }} />
        )}
      </Modal>
    </div>
  );
}
