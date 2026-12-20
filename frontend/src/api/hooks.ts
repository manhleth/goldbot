import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { notifications } from "@mantine/notifications";
import { api, isLiveSource, send, sourceQuery, type Source } from "./client";
import type {
  Analysis, BacktestMethod, Smc, BiasItem, BiasRequest, BiasTrends, BotOverlays, BacktestRequest, BacktestStatus, BotSummary, CandlesResp,
  CloseResult, DrawingPlans, FeedChannel, FeedPost, LateResult, LineList, LineOptions, MarketMap, NewsResp, Outlook, OutlookChoice,
  OutlookDecision, PlanVerdict,
  PositionsResp, Report,
  ReversalBacktest, ReversalChartData, ReversalList, ReversalOptions, ReviewChartData, ReviewItem, ReviewOptions, ReviewedRow, Run,
  SignalRow, Status, Trade,
} from "./types";

const SECOND = 1000;

export const useStatus = () =>
  useQuery({ queryKey: ["status"], queryFn: () => api<Status>("/api/status"), refetchInterval: 5 * SECOND });

export const useCandles = (tf: string | null, enabled: boolean) =>
  useQuery({
    queryKey: ["candles", tf], enabled: enabled && !!tf, refetchInterval: 30 * SECOND,
    queryFn: () => api<CandlesResp>(`/api/candles?tf=${tf}&bars=800`),
  });

export const useSmc = (tf: string | null, enabled: boolean) =>
  useQuery({
    queryKey: ["smc", tf], enabled: !!tf && enabled, refetchInterval: 60 * SECOND, placeholderData: keepPreviousData,
    queryFn: () => api<Smc>(`/api/smc?tf=${tf}`),
  });

export const useAnalysis = (tf: string | null) =>
  useQuery({
    queryKey: ["analysis", tf], enabled: !!tf, refetchInterval: 30 * SECOND,
    queryFn: () => api<Analysis>(`/api/analysis?tf=${tf}`),
  });

export const useBots = () =>
  useQuery({ queryKey: ["bots"], queryFn: () => api<BotSummary[]>("/api/bots/summary"), refetchInterval: 10 * SECOND });

export const usePositions = () =>
  useQuery({ queryKey: ["positions"], queryFn: () => api<PositionsResp>("/api/positions"), refetchInterval: 10 * SECOND });

export const useBias = () =>
  useQuery({ queryKey: ["bias"], queryFn: () => api<BiasItem[]>("/api/bias"), refetchInterval: 30 * SECOND });

export const useBiasTrends = (bots: string[], enabled: boolean) =>
  useQuery({
    queryKey: ["bias-trends", bots], enabled: enabled && bots.length > 0, refetchInterval: 60 * SECOND,
    queryFn: () => api<BiasTrends[]>(`/api/bias/trends?${bots.map((b) => `bots=${encodeURIComponent(b)}`).join("&")}`),
  });

export const useFeedChannels = () =>
  useQuery({ queryKey: ["feed-channels"], queryFn: () => api<FeedChannel[]>("/api/feeds/channels"), refetchInterval: 60 * SECOND });

export const useFeedPosts = (channel: string | null) =>
  useQuery({
    queryKey: ["feed-posts", channel], refetchInterval: 120 * SECOND,
    queryFn: () => api<FeedPost[]>(`/api/feeds/posts?limit=40${channel ? `&channel=${encodeURIComponent(channel)}` : ""}`),
  });

export const useOutlook = () =>
  useQuery({ queryKey: ["outlook"], queryFn: () => api<Outlook>("/api/outlook"), refetchInterval: 60 * SECOND });

export const useNews = () =>
  useQuery({ queryKey: ["news"], queryFn: () => api<NewsResp>("/api/news"), refetchInterval: 300 * SECOND });

export const useRuns = () =>
  useQuery({ queryKey: ["runs"], queryFn: () => api<Run[]>("/api/runs?mode=backtest") });

const liveInterval = (source: Source) => (isLiveSource(source) ? 30 * SECOND : false);

export const useTrades = (source: Source) =>
  useQuery({
    queryKey: ["trades", source], refetchInterval: liveInterval(source),
    queryFn: () => api<Trade[]>(`/api/trades?${sourceQuery(source)}`).catch(() => [] as Trade[]),
  });

export const useSignals = (source: Source) =>
  useQuery({
    queryKey: ["signals", source], refetchInterval: liveInterval(source),
    queryFn: () => api<SignalRow[]>(`/api/signals?${sourceQuery(source)}&limit=1000`).catch(() => [] as SignalRow[]),
  });

/** Tín hiệu gần nhất của nhiều bot, gộp và sắp theo thời gian (mới nhất trước). */
export function useBotSignals(names: string[], limit = 60) {
  return useQueries({
    queries: names.map((name) => ({
      queryKey: ["signals", `bot:${name}`, limit], refetchInterval: 30 * SECOND,
      queryFn: () => api<SignalRow[]>(`/api/signals?mode=${encodeURIComponent(`bot:${name}`)}&limit=${limit}`)
        .then((rows) => rows.map((r) => ({ ...r, bot: name })))
        .catch(() => [] as (SignalRow & { bot: string })[]),
    })),
    combine: (results) => results.flatMap((r) => r.data ?? []).sort((a, b) => Date.parse(b.time) - Date.parse(a.time)),
  });
}

export const useReport = (source: Source) =>
  useQuery({
    queryKey: ["report", source], refetchInterval: liveInterval(source),
    queryFn: () => api<Report>(`/api/report?${sourceQuery(source)}`),
  });

export const useBacktestStatus = () =>
  useQuery({
    queryKey: ["backtest-status"],
    queryFn: () => api<BacktestStatus>("/api/backtest/status?lines=200"),
    refetchInterval: (q) => (q.state.data?.running ? 2 * SECOND : 15 * SECOND),
  });

export const useBacktestMethods = () =>
  useQuery({ queryKey: ["backtest-methods"], queryFn: () => api<BacktestMethod[]>("/api/backtest/methods"), staleTime: Infinity });

export const useConfigText = () =>
  useQuery({ queryKey: ["config"], queryFn: () => api<{ text: string }>("/api/config"), staleTime: Infinity });

export const useLog = (name: string, auto: boolean) =>
  useQuery({
    queryKey: ["log", name], refetchInterval: auto ? 5 * SECOND : false,
    queryFn: () => api<{ text: string }>(`/api/logs/${name}?lines=400`),
  });

/** Vùng S/R cứng, trendline đa tỉ lệ và setup đã quét của bot theo nguồn đang chọn; `since` = nến đầu trên chart,
 *  `tf` = khung chart (vùng/trendline tính trên đúng khung này khi bật `web.bot_overlays.follow_chart_tf`). */
export const useBotOverlays = (source: Source, since: number | null, tf: string | null, enabled: boolean) =>
  useQuery({
    queryKey: ["bot-overlays", source, since, tf], enabled: enabled && since !== null, refetchInterval: 60 * SECOND,
    // Nạp thêm nến (đổi `since`) → giữ lớp vẽ cũ; đổi khung → bỏ, khỏi vẽ đường của khung cũ lên khung mới.
    placeholderData: (prev, prevQuery) => (prevQuery?.queryKey[3] === tf ? prev : undefined),
    queryFn: () => api<BotOverlays>(`/api/bot-overlays?${sourceQuery(source)}&since=${since}${tf ? `&tf=${tf}` : ""}`),
  });

/** Bản đồ thị trường của bot: xu hướng + bộ lọc chiều, vùng S/R mạnh, điểm vào tiềm năng (tính lại mỗi nến M15). */
export const useMarketMap = (bot: string) =>
  useQuery({
    queryKey: ["market-map", bot], enabled: !!bot, refetchInterval: 60 * SECOND, placeholderData: keepPreviousData,
    queryFn: () => api<MarketMap>(`/api/market-map?bot=${encodeURIComponent(bot)}`),
  });

/** Phương án từ nét vẽ tay trên chart chính, đối chiếu bộ lọc của bot `bot` (lập lại khi nét vẽ đã yên vài phút). */
export const useDrawingPlans = (bot: string) =>
  useQuery({
    queryKey: ["drawing-plans", bot], enabled: !!bot, refetchInterval: 30 * SECOND, placeholderData: keepPreviousData,
    queryFn: () => api<DrawingPlans>(`/api/drawing-plans?bot=${encodeURIComponent(bot)}`),
  });

export const useReviewOptions = () =>
  useQuery({ queryKey: ["review-options"], queryFn: () => api<ReviewOptions>("/api/review/options"), staleTime: Infinity });

/** Nến + hình học bot quanh một lệnh (lệnh đang mở thì làm mới mỗi phút). */
export const useReviewChart = (item: ReviewItem, live: boolean) =>
  useQuery({
    queryKey: ["review-chart", item.kind, item.mode, item.key], refetchInterval: live ? 60 * SECOND : false,
    queryFn: () => api<ReviewChartData>(`/api/review-chart/${item.kind}/${encodeURIComponent(item.mode)}/${item.key}`),
  });

/** Trang "Đảo chiều": phương pháp/kỳ quét, danh sách tín hiệu + so sánh cách trade, chart nhiều nến của một tín hiệu. */
export const useReversalOptions = () =>
  useQuery({ queryKey: ["reversal-options"], queryFn: () => api<ReversalOptions>("/api/reversals/options"), staleTime: Infinity });

export const useReversals = (method: string | null, days: number | null) =>
  useQuery({
    queryKey: ["reversals", method, days], enabled: !!method && !!days, staleTime: 5 * 60 * SECOND,
    queryFn: () => api<ReversalList>(`/api/reversals?method=${encodeURIComponent(method!)}&days=${days}`),
  });

export interface ReversalFilter { direction: string | null; status: string | null; kind: string | null; review?: boolean }

export const useReversalBacktest = (method: string | null, days: number | null, f: ReversalFilter) =>
  useQuery({
    queryKey: ["reversal-backtest", method, days, f.direction, f.status, f.kind, f.review], enabled: !!method && !!days,
    staleTime: 5 * 60 * SECOND, placeholderData: keepPreviousData,
    queryFn: () => api<ReversalBacktest>(`/api/reversals/backtest?method=${encodeURIComponent(method!)}&days=${days}`
      + ["direction", "status", "kind"].map((k) => { const v = f[k as "direction" | "status" | "kind"]; return v ? `&${k}=${encodeURIComponent(v)}` : ""; }).join("")
      + (f.review ? "&review=true" : "")),
  });

export const useReversalChart = (method: string, days: number, key: string, tf: string | null) =>
  useQuery({
    queryKey: ["reversal-chart", method, days, key, tf], staleTime: 5 * 60 * SECOND,
    queryFn: () => api<ReversalChartData>(`/api/reversals/chart?method=${encodeURIComponent(method)}&days=${days}`
      + `&key=${encodeURIComponent(key)}${tf ? `&tf=${tf}` : ""}`),
  });

export const useLineOptions = () =>
  useQuery({ queryKey: ["line-options"], queryFn: () => api<LineOptions>("/api/lines/options"), staleTime: Infinity });

/** Mọi kênh / trendline bot vẽ trên khung `tf` từ `since` (lần đầu mất vài giây). */
export const useLines = (tf: string | null) =>
  useQuery({ queryKey: ["lines", tf], enabled: !!tf, staleTime: 5 * 60 * SECOND,
    queryFn: () => api<LineList>(`/api/lines?tf=${tf}`) });

export const useLineChart = (tf: string, id: string) =>
  useQuery({ queryKey: ["line-chart", tf, id], staleTime: 5 * 60 * SECOND,
    queryFn: () => api<ReviewChartData>(`/api/lines/chart?tf=${tf}&id=${encodeURIComponent(id)}`) });

/** Các scope đã nhận xét (để đánh dấu trong danh sách). */
export const useReviewed = () => useQuery({ queryKey: ["reviews"], queryFn: () => api<ReviewedRow[]>("/api/reviews") });

/** Mutation có thông báo thành công/lỗi và làm mới các query liên quan. */
export function useAction<TVars, TResult>(
  fn: (vars: TVars) => Promise<TResult>,
  opts: { success?: (r: TResult) => string; invalidate?: string[][] } = {},
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => {
      if (opts.success) notifications.show({ color: "blue", message: opts.success(result) });
      opts.invalidate?.forEach((key) => qc.invalidateQueries({ queryKey: key }));
    },
    onError: (err: Error) => notifications.show({ color: "red", title: "Lỗi", message: err.message }),
  });
}

export const actions = {
  startBot: () => send("POST", "/api/bot/start"),
  stopBot: () => send("POST", "/api/bot/stop"),
  startNamedBot: (name: string) => send("POST", `/api/bots/${name}/start`),
  stopNamedBot: (name: string) => send("POST", `/api/bots/${name}/stop`),
  reviewPlan: ({ id, verdict, note }: { id: number; verdict: PlanVerdict | null; note: string | null }) =>
    send<{ plan_id: number }>("PUT", `/api/drawing-plans/${id}/review`, { verdict, note }),
  lateEntry: ({ name, key }: { name: string; key: string }) =>
    send<LateResult>("POST", `/api/bots/${name}/late`, { key }),
  lateDismiss: ({ name, key }: { name: string; key: string }) =>
    send<{ key: string; dismissed: boolean }>("POST", `/api/bots/${name}/late/dismiss`, { key }),
  addBias: (body: BiasRequest) => send<BiasItem>("POST", "/api/bias", body),
  endBias: ({ bot, id }: { bot: string; id: string }) => send("DELETE", `/api/bias/${bot}/${id}`),
  endForce: (_: void) => send<{ ended: number }>("DELETE", "/api/bias/force"),
  addFeedChannel: (name: string) => send<{ name: string }>("POST", "/api/feeds/channels", { name }),
  removeFeedChannel: (name: string) => send("DELETE", `/api/feeds/channels/${encodeURIComponent(name)}`),
  syncFeeds: () => send("POST", "/api/feeds/sync"),
  approveAnalysis: ({ channel, postId, bots }: { channel: string; postId: number; bots: string[] }) =>
    send("POST", `/api/feeds/analysis/${channel}/${postId}/approve`, { bots }),
  dismissAnalysis: ({ channel, postId }: { channel: string; postId: number }) =>
    send("POST", `/api/feeds/analysis/${channel}/${postId}/dismiss`),
  closePosition: ({ name, ticket }: { name: string; ticket: number }) =>
    send<CloseResult>("POST", `/api/bots/${name}/close`, { ticket }),
  saveBotSettings: ({ name, ...body }: { name: string; capital: number | null; risk_pct: number | null;
    max_lot: number | null; risk_caps: [number, number][] | null; max_positions: number | null; min_lot_risk: number | null }) =>
    send("POST", `/api/bots/${name}/settings`, body),
  killSwitch: (enabled: boolean) => send<{ kill_switch: boolean }>("POST", "/api/killswitch", { enabled }),
  refreshNews: () => send<{ count: number }>("POST", "/api/news/refresh"),
  decideOutlook: (body: { fingerprint: string; choice: OutlookChoice; bias_id?: string | null; note?: string }) =>
    send<OutlookDecision>("POST", "/api/outlook/decide", body),
  importNews: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return send<{ count: number }>("POST", "/api/news/import", form);
  },
  runBacktest: (body: BacktestRequest) => send("POST", "/api/backtest", body),
  stopBacktest: () => send("POST", "/api/backtest/stop"),
  saveConfig: (text: string) => send<{ backup: string; bot_running: boolean }>("PUT", "/api/config", { text }),
};
