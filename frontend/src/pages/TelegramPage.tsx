import { useState } from "react";
import { ActionIcon, Anchor, Badge, Button, Chip, Group, Image, Modal, ScrollArea, Stack, Tabs, Text, TextInput, Tooltip } from "@mantine/core";
import { IconExternalLink, IconPlus, IconRefresh, IconScale, IconTrash } from "@tabler/icons-react";
import { actions, useAction, useBots, useFeedChannels, useFeedPosts } from "../api/hooks";
import type { FeedAnalysis, FeedPost } from "../api/types";
import { BiasForm, type BiasDraft } from "../components/bots/BiasPanel";
import { Panel } from "../components/layout/Panel";
import { Split } from "../components/layout/Split";
import { NewsPanel } from "../components/side/NewsPanel";
import { OutlookCard } from "../components/side/OutlookCard";
import { fmt, isoLocal } from "../lib/format";

const STANCE = { agree: ["Đồng thuận", "teal"], disagree: ["Không đồng thuận", "red"], neutral: ["Trung lập", "gray"],
  not_analysis: ["Không phải nhận định", "gray"] } as const;
const BLOCK = { BUY: "chặn BUY", SELL: "chặn SELL", BOTH: "đứng ngoài" } as const;
const LEAN = { BUY: ["nghiêng ▲ vàng", "teal"], SELL: ["nghiêng ▼ vàng", "red"], NEUTRAL: ["không rõ chiều", "gray"] } as const;

/** Nhận xét của Claude (đọc local) cho một bài: nhận định của channel, nhận xét so với bot, đề xuất chờ duyệt. */
function AnalysisBox({ post, a }: { post: FeedPost; a: FeedAnalysis }) {
  const bots = (useBots().data ?? []).map((b) => b.name);
  const approve = useAction(actions.approveAnalysis, { success: () => "Đã duyệt — bot áp dụng điều chỉnh xu hướng", invalidate: [["feed-posts"], ["bias"], ["outlook"]] });
  const dismiss = useAction(actions.dismissAnalysis, { success: () => "Đã bỏ qua đề xuất", invalidate: [["feed-posts"], ["outlook"]] });
  const [label, color] = STANCE[a.stance];
  const p = a.proposal;
  return (
    <div className="analysis-box">
      <Group gap={6} mb={4}><Badge size="sm" color={color} variant="light">{label}</Badge>
        {a.direction && <Badge size="sm" color={LEAN[a.direction][1]} variant="outline">{LEAN[a.direction][0]}</Badge>}
        <Text size="xs" c="dimmed">Claude nhận xét {isoLocal(a.analyzed_at)}</Text></Group>
      <Text size="xs"><b>Channel:</b> {a.channel_view}</Text>
      <Text size="xs" mt={2}><b>Nhận xét:</b> {a.my_view}</Text>
      {a.levels.length > 0 && (
        <Text size="xs" mt={2}><b>Mốc giá:</b> {a.levels.map((l) => `${l.label} ${fmt(l.price)}${l.price2 ? `–${fmt(l.price2)}` : ""}`).join(" · ")}</Text>
      )}
      {a.lessons.length > 0 && <Text size="xs" mt={2} c="dimmed"><b>Bài học (chờ backtest):</b> {a.lessons.join(" · ")}</Text>}
      {p && (
        <Group gap={6} mt={6} wrap="nowrap">
          <Text size="xs" style={{ flex: 1 }}><b>Đề xuất:</b> {BLOCK[p.block]}
            {p.release_above != null ? ` tới khi đóng cửa > ${fmt(p.release_above)}` : ""}
            {p.release_below != null ? ` tới khi đóng cửa < ${fmt(p.release_below)}` : ""}
            {p.hours ? ` (tối đa ${p.hours} giờ)` : ""}</Text>
          {a.status === "pending" ? (
            <>
              <Button size="compact-xs" loading={approve.isPending}
                onClick={() => approve.mutate({ channel: post.channel, postId: post.post_id, bots })}>Duyệt cho cả 2 bot</Button>
              <Button size="compact-xs" variant="subtle" color="gray" loading={dismiss.isPending}
                onClick={() => dismiss.mutate({ channel: post.channel, postId: post.post_id })}>Bỏ qua</Button>
            </>
          ) : <Badge size="sm" variant="outline">{a.status === "approved" ? "Đã duyệt" : "Đã bỏ qua"}</Badge>}
        </Group>
      )}
    </div>
  );
}

function Channels({ current, onPick }: { current: string | null; onPick: (c: string | null) => void }) {
  const { data } = useFeedChannels();
  const [name, setName] = useState("");
  const add = useAction(actions.addFeedChannel, { success: (r) => `Đã thêm ${r.name} — đang đọc bài`, invalidate: [["feed-channels"], ["outlook"]] });
  const remove = useAction(actions.removeFeedChannel, { success: () => "Đã ngừng theo dõi", invalidate: [["feed-channels"]] });
  const sync = useAction(actions.syncFeeds, { success: () => "Đang đồng bộ, bài mới hiện sau ít phút", invalidate: [["feed-posts"], ["outlook"]] });
  return (
    <Stack gap="sm">
      <Group gap={6} wrap="nowrap">
        <TextInput size="xs" style={{ flex: 1 }} placeholder="t.me/tenchannel hoặc @tenchannel" value={name}
          onChange={(e) => setName(e.currentTarget.value)}
          onKeyDown={(e) => e.key === "Enter" && name && add.mutate(name, { onSuccess: () => setName("") })} />
        <Button size="xs" leftSection={<IconPlus size={14} />} disabled={!name} loading={add.isPending}
          onClick={() => add.mutate(name, { onSuccess: () => setName("") })}>Thêm</Button>
      </Group>
      <Button size="xs" variant="default" leftSection={<IconRefresh size={14} />} loading={sync.isPending}
        onClick={() => sync.mutate(undefined)}>Đọc bài mới ngay</Button>
      <Chip.Group value={current ?? "__all"} onChange={(v) => onPick(v === "__all" ? null : (v as string))}>
        <Stack gap={4}>
          <Chip size="xs" value="__all">Tất cả channel</Chip>
          {(data ?? []).map((c) => (
            <Group key={c.name} gap={4} wrap="nowrap" justify="space-between">
              <Chip size="xs" value={c.name}>{c.name} · {c.posts} bài</Chip>
              <Group gap={2} wrap="nowrap">
                {c.last_error && <Tooltip label={c.last_error}><Badge size="xs" color="orange">lỗi</Badge></Tooltip>}
                {!c.from_config && (
                  <ActionIcon size="sm" variant="subtle" color="gray" onClick={() => remove.mutate(c.name)}><IconTrash size={13} /></ActionIcon>
                )}
              </Group>
            </Group>
          ))}
        </Stack>
      </Chip.Group>
      <Text size="xs" c="dimmed">
        Đọc bản công khai t.me/s/… mỗi 30 phút (channel riêng tư/VIP không đọc được). Nhắn Claude "đọc channel" để có nhận xét
        từng bài + đề xuất; bot chỉ áp dụng khi bạn bấm Duyệt. Ẩn sẵn các bài đã đánh giá không phải nhận định vàng.
      </Text>
    </Stack>
  );
}

function Post({ post, onBias }: { post: FeedPost; onBias: (p: FeedPost) => void }) {
  return (
    <div className="card">
      <Group justify="space-between" mb={4} wrap="nowrap">
        <Text size="xs" c="dimmed">{post.channel} · {isoLocal(post.time)}{post.views ? ` · ${post.views} lượt xem` : ""}</Text>
        <Group gap={4} wrap="nowrap">
          <Button size="compact-xs" variant="light" leftSection={<IconScale size={12} />} onClick={() => onBias(post)}>Điều chỉnh xu hướng</Button>
          <Anchor href={`https://t.me/${post.channel}/${post.post_id}`} target="_blank" rel="noreferrer"><IconExternalLink size={14} /></Anchor>
        </Group>
      </Group>
      {post.text && <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{post.text}</Text>}
      {post.photos.length > 0 && (
        <Group gap={6} mt={6}>
          {post.photos.map((i) => (
            <Anchor key={i} href={`/api/feeds/media/${post.channel}/${post.post_id}/${i}`} target="_blank">
              <Image src={`/api/feeds/media/${post.channel}/${post.post_id}/${i}`} h={220} w="auto" fit="contain" radius="sm" />
            </Anchor>
          ))}
        </Group>
      )}
      {post.photo_count > post.photos.length && <Text size="xs" c="dimmed" mt={4}>{post.photo_count - post.photos.length} ảnh chưa tải — xem trên Telegram</Text>}
      {post.analysis && <AnalysisBox post={post} a={post.analysis} />}
    </div>
  );
}

/** Tin & kênh: tin kinh tế Mỹ + bài channel Telegram công khai, nhận xét chung về xu hướng sau mỗi lần cập nhật và câu
 *  hỏi chốt chiều cho bot. Bot không vào lệnh theo bài/tin — chỉ áp dụng điều chỉnh xu hướng bạn chọn. */
export function TelegramPage() {
  const [channel, setChannel] = useState<string | null>(null);
  const [draft, setDraft] = useState<BiasDraft | null>(null);
  const { data, isLoading } = useFeedPosts(channel);
  const openBias = (p: FeedPost) => setDraft({ note: `${p.channel}: ${p.text.slice(0, 160)}`, source: `tg:${p.channel}/${p.post_id}` });
  return (
    <>
      <Split id="telegram.cols" direction="row" initial={[28, 72]} min={280}>
        <section className="panel">
          <Tabs defaultValue="news" className="tabs-fill">
            <Tabs.List>
              <Tabs.Tab value="news">Tin kinh tế Mỹ</Tabs.Tab>
              <Tabs.Tab value="channels">Channel Telegram</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="news"><ScrollArea h="100%"><NewsPanel /></ScrollArea></Tabs.Panel>
            <Tabs.Panel value="channels"><ScrollArea h="100%"><Channels current={channel} onPick={setChannel} /></ScrollArea></Tabs.Panel>
          </Tabs>
        </section>
        <Panel title="Nhận xét chung & bài mới">
          <ScrollArea h="100%">
            <Stack gap="sm">
              <OutlookCard />
              {isLoading && <Text size="sm" c="dimmed">Đang tải…</Text>}
              {!isLoading && !(data ?? []).length && <Text size="sm" c="dimmed">Chưa có bài — bấm "Đọc bài mới ngay" ở tab Channel.</Text>}
              {(data ?? []).map((p) => <Post key={`${p.channel}-${p.post_id}`} post={p} onBias={openBias} />)}
            </Stack>
          </ScrollArea>
        </Panel>
      </Split>
      <Modal opened={draft !== null} onClose={() => setDraft(null)} title="Điều chỉnh xu hướng theo bài này" size="lg">
        {draft && <BiasForm draft={draft} onDone={() => setDraft(null)} />}
      </Modal>
    </>
  );
}
