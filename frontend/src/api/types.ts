export type Dir = "BUY" | "SELL" | "NEUTRAL";

export interface Account {
  login: number; server: string; name: string; currency: string; balance: number; equity: number;
  margin_free: number; margin: number; margin_level: number; profit: number; leverage: number;
  demo: boolean; hedging: boolean;
}

export interface BotSummary {
  name: string; method: string; title: string; magic: number; running: boolean; heartbeat: string | null;
  open: number; risk_pct: number | null; max_per_day: number | null;
  /** Số lệnh mở cùng lúc tối đa đang dùng (đặt tay hoặc playbook) + giá trị playbook. */
  max_positions: number | null; max_positions_custom: boolean; max_positions_default: number | null;
  trades: number; wins: number; pnl_total: number; pnl_today: number; r_total: number; floating: number;
  last_signal: { time: string; setup_key: string; direction: Dir; accepted: number; reject_reason: string | null } | null;
  initial_equity: number | null; experience: Record<string, [number, number]>;
  /** Vốn hiện tại của bot (đặt tay hoặc mặc định) + % rủi ro đang dùng. */
  capital: number; capital_custom: boolean; risk_custom: boolean; risk_default: number | null;
  risk_now: number | null; max_lot: number | null; risk_caps: [number, number][];
  /** Lot tính ra < lot tối thiểu: vẫn vào lot tối thiểu nếu lỗ tại SL ≤ % vốn bot này (null = bỏ lệnh). */
  min_lot_risk: number | null; min_lot_risk_custom: boolean; min_lot_risk_default: number | null;
  /** Tín hiệu bị lỡ còn vào trễ được (bot kiểm tra mỗi chu kỳ, playbook/late_entry.py). */
  late: LateSignal[];
  /** Chặn mở lệnh quanh tin mạnh / spread rộng (news/guard.py), cập nhật mỗi chu kỳ bot. */
  news_guard: NewsGuard | null;
}
export interface NewsGuard {
  checked_at: string;
  block: { reason: string; detail: string; title: string | null; time: string | null; until: string | null } | null;
  next: { time: string; titles: string[] } | null;
  pending: string[];
}
export interface LateSignal {
  key: string; direction: Dir; time: string; sl: number | null; ref_entry: number | null; price: number;
  chase_r: number | null; expires: string; reasons: string[]; checked_at: string | null;
  /** TP tuyệt đối của tín hiệu (null = không đặt TP, dời SL theo swing); meta = hình học mẫu hình + bối cảnh. */
  tp: number | null; meta: Record<string, unknown> | null;
  /** id dòng `signals` trong journal bot (null = bot chưa ghi) → chart tương tác `/api/review-chart/signal/bot:<tên>/<id>`. */
  signal_id?: number | null;
}
export interface LateResult { id: string; key: string; ok: boolean; reason: string | null }
export interface CloseResult { id: string; ticket: number; ok: boolean; reason: string | null }
export interface Quote { bid: number; ask: number; spread_points: number }
export interface Timeframes { bias: string[]; setup: string; trigger: string }

export interface Status {
  symbol: string;
  /** account.require_demo: true = bot từ chối tài khoản thật. */
  require_demo: boolean;
  mt5: { connected: boolean; error: string | null; account: Account | null; quote: Quote | null };
  bot: { running: boolean; heartbeat: string | null };
  bots: BotStatus[];
  kill_switch: boolean;
  backtest_running: boolean;
  news: { blackout: string | null; next: { title: string; time: number } | null };
  timeframes: Timeframes;
  /** Khung chọn được trên chart chính (web.chart_timeframes). */
  chart_timeframes: string[];
}

export interface BotStatus { name: string; method: string; running: boolean; heartbeat: string | null; open: number }

export interface Candle { time: number; open: number; high: number; low: number; close: number }
export interface CandlesResp { source: "mt5" | "cache"; candles: Candle[]; ema: Record<string, { time: number; value: number }[]> }

export interface ZoneOverlay { low: number; high: number; start: number; direction?: Dir; touches?: number }
/** Chỉ báo SMC của khung chart (GET /api/smc, web/services/smc.py) — chỉ hiển thị. Thời gian = giây Unix UTC. */
export interface SmcPoint { price: number; time: number; label: string }
export interface Smc {
  source: string; tf: string; error?: string;
  structure?: { scope: "swing" | "internal"; kind: "BOS" | "CHOCH"; direction: Dir; level: number; from: number; to: number }[];
  range?: { direction: Dir; start: number; broken: boolean; top: SmcPoint; bottom: SmcPoint; equilibrium: number;
    ote: { low: number; high: number; from: number; to: number } } | null;
  equal?: { kind: "EQH" | "EQL"; side: "high" | "low"; level: number; a: { t: number; p: number }; b: { t: number; p: number };
    status: "active" | "swept" | "broken"; end: number | null }[];
  sweeps?: { direction: Dir; level: number; from: number; time: number; extreme: number }[];
  breakers?: { direction: Dir; low: number; high: number; start: number }[];
  levels?: { name: string; price: number; start: number }[];
}
export interface SetupInfo { name: string; direction: Dir; low: number; high: number; invalidation: number; score: number; reasons: string[]; key: string }
export interface Analysis {
  source: string; ready: boolean; message?: string; time: number; direction: Dir;
  biases: Record<string, { direction: Dir; score: number; reasons: string[] }>;
  setups: SetupInfo[];
  signals: { setup: string; direction: Dir; trigger: string; close: number; key: string }[];
  overlays: {
    sr_zones: ZoneOverlay[]; fvgs: ZoneOverlay[]; order_blocks: ZoneOverlay[];
    swings: { time: number; price: number; kind: "high" | "low" }[]; atr: number | null;
  } | null;
}

export interface Trade {
  /** JSON: hình học mẫu hình + bối cảnh lúc vào lệnh (context.lines). */
  meta?: string | null;
  id: number; run_id: string; setup: string; direction: Dir; bias: string; score: number;
  entry_time: string; exit_time: string; entry: number; sl: number; tp1: number; tp2: number | null;
  volume: number; r_multiple: number; pnl: number | null; exit_reason: string; mae_r: number; mfe_r: number;
  spread_entry: number; news: string | null; chart?: string | null; reasons?: string | null; setup_key?: string;
  levels?: Levels;
}

export interface SignalRow {
  /** JSON: hình học mẫu hình + bối cảnh lúc vào lệnh (context.lines). */
  meta?: string | null;
  id: number; run_id?: string; time: string; setup: string; direction: Dir; trigger: string; score: number; bias: string;
  entry: number | null; sl: number | null; tp1: number | null; rr_tp1: number | null; news: string | null;
  accepted: number; reject_reason: string | null; setup_key?: string | null; reasons?: string | null;
  /** Kết quả lệnh của tín hiệu đã vào: closed = đã đóng (R, lãi/lỗ, lý do thoát), open = đang mở (lãi/lỗ thả nổi). */
  outcome_state?: "open" | "closed"; outcome_r?: number | null; outcome_pnl?: number | null;
  outcome_exit?: string | null; outcome_exit_time?: string | null;
}

/** Giá + số tiền lời (>0) / lỗ (<0) nếu giá chạm mức đó. */
export interface MoneyLevel { price: number; money: number }
export type Levels = Record<string, MoneyLevel | null>;

export interface BrokerPosition {
  ticket: number; volume: number; price_open: number; price_current: number; sl: number; tp: number; profit: number;
  swap: number; buy: boolean; comment: string; time: number; magic: number; bot: string;
}
export interface Leg {
  /** JSON: hình học mẫu hình + bối cảnh lúc vào lệnh (context.lines). */
  meta?: string | null;
  ticket: number; setup: string; setup_key: string; leg: string; direction: number; volume: number; entry: number;
  sl: number; initial_sl: number; tp: number | null; opened_at: string; news: string | null; bot: string;
  reasons: string | null; chart: string | null; exit_at: string | null; broker: BrokerPosition | null;
  levels?: Levels;
}
export interface PositionsResp { legs: Leg[]; unmanaged: BrokerPosition[] }

export interface NewsEvent { time: number; title: string; country: string; impact: string; forecast: string; previous: string; gold: Dir; past: boolean; source: string }
export interface NewsResp {
  enabled: boolean; rule: string; lookahead_hours: number; last_refresh: string | null; blackout: string | null;
  outlook: { direction: Dir; score: number }; events: NewsEvent[];
}

export interface Run { run_id: string; created_at: string; config_hash: string; params: string; trades: number; total_r: number | null }

export interface RSummary {
  trades: number; wins: number; winrate: number; winrate_ci_low: number; winrate_ci_high: number;
  avg_win_r: number; avg_loss_r: number; expectancy_r: number; profit_factor: number | null; total_r: number;
  max_dd_r: number; longest_losing_streak: number;
}
export interface MoneySummary {
  initial_equity: number; final_equity: number; net_profit: number; return_pct: number | null; gross_profit: number;
  gross_loss: number; profit_factor: number | null; avg_win: number; avg_loss: number; largest_win: number;
  largest_loss: number; expectancy: number; max_drawdown: number; max_drawdown_pct: number; avg_hold_hours: number;
}
export interface BreakdownRow extends Omit<RSummary, "wins"> { key: string; pnl: number }
export interface Report {
  run: string; verdict: string; summary: RSummary | null; money: MoneySummary | null;
  breakdowns: Record<string, BreakdownRow[]>;
  equity_curve: { time: number; equity: number; drawdown_pct: number }[];
  monthly: { month: string; pnl: number; r: number; trades: number; winrate: number }[];
  r_histogram: { from: number; to: number; count: number }[];
  signals: { total: number; accepted: number; rejected: Record<string, number> };
  max_drawdown_floating_pct: number | null;
  text: string;
}

export interface BacktestStatus { running: boolean; exit_code: number | null; run_id: string | null; run_ids?: string[]; log: string }
export interface BacktestMethod {
  name: string; title: string; risk_pct: number | null; capital_share: number; bot: string | null;
  max_lot: number | null; risk_caps: [number, number][] | null;
}
export type RiskCaps = [number, number][];
export interface BacktestRequest {
  start: string; end: string; methods: string[]; capital: Record<string, number>; risk: Record<string, number>;
  max_lot: Record<string, number>; risk_caps: Record<string, RiskCaps>; refresh: boolean; cent: boolean;
}

/** Vẽ tay + nhận xét lệnh (config.yaml mục review). */
export interface ReviewOption { key: string; label: string; color?: string }
export interface ReviewOptions { roles: ReviewOption[]; verdicts: ReviewOption[]; error_tags: ReviewOption[] }

export interface Annotation {
  scope: string;
  shapes: import("../lib/drawing").Shape[] | null;
  verdict: string | null;
  errors: string[] | null;
  note: string | null;
  updated_at?: string;
}

/** Lệnh/tín hiệu cần nhận xét: loại + journal (mode) + khóa (id hoặc ticket). */
export interface ReviewItem { kind: "trade" | "leg" | "signal"; mode: string; key: number }
/** Tín hiệu đảo chiều (trang "Đảo chiều"): không nằm trong journal nên gửi kèm tóm tắt để lưu cùng nhận xét. */
export interface ReversalReviewItem { kind: "reversal"; mode: string; key: string; snapshot: Record<string, unknown> }
/** Kênh / trendline (trang "Kênh & trendline"): gửi kèm tóm tắt để lưu cùng nhận xét. */
export interface LineReviewItem { kind: "line"; mode: string; key: string; snapshot: Record<string, unknown> }
export type AnnotationItem = ReviewItem | ReversalReviewItem | LineReviewItem;

/** Dữ liệu chart nhận xét của một lệnh (thời gian Unix giây UTC). */
export interface ReviewChartData {
  tf: string;
  candles: Candle[];
  direction: number;
  open: boolean;
  entry_time: number;
  entry: number | null;
  sl: number | null;
  sl_now: number | null;
  tp: number | null;
  target: number | null;
  exit_time: number | null;
  /** lãi/lỗ tiền (ưu tiên hiện thay cho R) */
  pnl?: number | null;
  exit_price: number | null;
  r: number | null;
  edges: [number, number, number, number][];
  breakout_time: number | null;
}

/** Lớp vẽ của bot trên chart chính (GET /api/bot-overlays). Thời gian: Unix giây UTC. */
export interface BotTouch { t: number; p: number; kind?: "high" | "low" }
/** tests = lần "thử": râu xuyên qua mép vùng rồi nến đóng cửa quay lại (vùng mạnh hơn). */
export interface BotZone {
  tf: string; low: number; high: number; role: "resistance" | "support" | "inside";
  touches: BotTouch[]; tests?: BotTouch[]; start: number; extend_to: number;
}
/** channel = đường kênh song song (offset = giá kênh − giá trendline) qua đỉnh / đáy xa nhất. */
export interface BotTrendline {
  tf: string; swing: number; side: number; state: "active" | "broken"; touches: number;
  points: [number, number][]; extend_to: number; marks: BotTouch[];
  channel?: { offset: number; touches: number; marks: BotTouch[] } | null;
}
/** Kênh giá tích lũy ngắn hạn (mẫu hình hai cạnh của bot) trên khung chart; range = khoảng giá đã bỏ vùng S/R. */
export interface BotChannel {
  tf: string; shape: string; state: "active" | "broken"; range: [number, number];
  edges: { side: number; touches: number; points: [number, number][]; extend_to: number; marks: BotTouch[] }[];
}
export interface BotSetup {
  id: number; time: number; direction: Dir; key: string; tf: string | null; accepted: boolean; reject: string | null;
  breakout: number; edges: [number, number, number, number][];
}
/** Đường Ichimoku khung của bot: [Unix giây giờ ĐÓNG nến, giá]; mây gồm phần vẽ tới trước 26 nến. */
export interface BotIchimoku {  // own = nguồn đang chọn có vào lệnh theo Ichimoku
  tf: string; own: boolean; tenkan: [number, number][]; kijun: [number, number][]; span_a: [number, number][];
  span_b: [number, number][]; chikou: [number, number][];
}
export interface BotOverlays {
  /** tf = khung tính vùng/trendline (khung chart; nhỏ hơn M15 → M15), null = gộp các khung bot dùng. */
  method: string; tf?: string | null; sr: BotZone[]; trendlines: BotTrendline[]; channels?: BotChannel[]; setups: BotSetup[];
  ichimoku?: BotIchimoku | null;
  error?: string;
}

/** Điều chỉnh xu hướng bằng tay (execution/manual_bias.py); `force` = ép chiều (bỏ qua bộ lọc chiều của bot). */
export interface BiasItem {
  id: string; bot: string; block: "BUY" | "SELL" | "BOTH"; created_at: string;
  release_above: number | null; release_below: number | null; expires: string | null;
  note: string; source: string | null; ended_at: string | null; ended_by: string | null; active: boolean;
  force?: "BUY" | "SELL"; risk_ack_at?: string; against?: string[];
}
export interface BiasRequest {
  bots: string[]; block: "BUY" | "SELL" | "BOTH" | null; release_above: number | null; release_below: number | null;
  hours: number | null; note: string; source?: string | null; force?: "BUY" | "SELL" | null; risk_ack?: boolean;
}
/** Xu hướng EMA các khung + bộ lọc chiều sẽ bị bỏ qua khi ép (GET /api/bias/trends). */
export interface BiasTrends {
  bot: string; error?: string; price?: number; time?: string;
  frames?: { tf: string; state: number; text: string; close: number; ema_fast: number; ema_slow: number }[];
  gates?: MarketMapGate[]; bypass?: string[];
}
export interface FeedChannel { name: string; from_config: boolean; posts: number; last_sync: string | null; last_error: string | null }
export interface FeedPost {
  channel: string; post_id: number; time: string; text: string; views: string | null; photos: number[]; photo_count: number;
  analysis: FeedAnalysis | null;
}
export interface FeedAnalysis {
  analyzed_at: string; channel_view: string; my_view: string; stance: "agree" | "disagree" | "neutral" | "not_analysis";
  /** Chiều vàng channel nghiêng theo nhận xét (bài cũ: null). */
  direction?: "BUY" | "SELL" | "NEUTRAL" | null;
  proposal: { block: "BUY" | "SELL" | "BOTH"; release_above: number | null; release_below: number | null; hours: number | null; note: string } | null;
  levels: { kind: string; price: number; price2: number | null; label: string }[];
  lessons: string[]; status: "pending" | "approved" | "dismissed";
}

/** Menu "Tin & kênh" (GET /api/outlook): nhận xét chung sau mỗi lần cập nhật tin Mỹ / bài channel. */
export interface OutlookVote { source: string; label: string; direction: number; weight: number; detail: string }
export type OutlookChoice = "auto" | "block:BUY" | "block:SELL" | "block:BOTH" | "force:BUY" | "force:SELL";
export interface OutlookDecision {
  id: number; fingerprint: string; decided_at: string; choice: OutlookChoice; proposal: "BUY" | "SELL" | null;
  comment: string; bias_id: string | null; note: string;
}
export interface Outlook {
  score: number; proposal: "BUY" | "SELL" | null; against: string[]; comment: string; votes: OutlookVote[];
  unread: number; fingerprint: string; checked_at: string; news_refreshed: string | null;
  /** true = có cập nhật mới chưa được người dùng quyết định. */
  pending: boolean; decisions: OutlookDecision[]; decision_hours: number;
  /** "Để bot tự quyết": chiều mỗi bot được vào theo bộ lọc chiều của chính nó (nến đã đóng gần nhất). */
  own: OwnDirection[];
}
export interface OwnDirection {
  bot: string; allow: ("BUY" | "SELL")[]; error?: string;
  gates: { name: string; allow: ("BUY" | "SELL")[]; detail: string }[];
}

/** Trang "Đảo chiều" (GET /api/reversals…). Thời gian: Unix giây UTC. */
export interface ReversalOptions {
  methods: { key: string; title: string }[];
  default_method: string;
  periods: number[];
  default_period: number;
  chart_tfs: string[];
  /** bộ lệnh cần vẽ lại + nhận xét (config web.reversal_lab.review_set) */
  review_set: { days: number | null; keys: string[] };
}
export interface ReversalSignal {
  key: string; time: number; tf: string; kind: string; direction: "BUY" | "SELL";
  entry: number; sl: number; extreme: number; line: number; target: number; tp: number; tp_source: string;
  rr: number; sl_atr: number; status: string; status_label: string; blocked: boolean;
  zone: [number, number] | null; choch: { tf: string; time: number }[];
  edges: [number, number, number, number][]; breakout_time: number; reasons: string[];
  /** trendline nén: lệnh phá vùng sau nén, hoặc nén ngược chiều đã chặn tín hiệu này */
  squeeze: { line: [number, number, number, number]; touches: number; zone: [number, number] | null } | null;
}
export interface ReversalList {
  method: string; title: string; days: number; items: ReversalSignal[]; data_end: number;
  rules: { trade: Record<string, number>; zone: Record<string, unknown>; choch: unknown; kinds: string[]; timeframes: string[] };
  variants: { entry: Record<string, string>; sl: Record<string, string>; tp: Record<string, string>; plan: string };
}
/** Một cách trade = một tài khoản mô phỏng: vốn đầu → vốn cuối. */
export interface MoneyRow {
  key: string; entry: string; sl: string; tp: string; signals: number; trades: number; missed: number; skipped: number;
  winrate: number | null; wr_lo: number | null; wr_hi: number | null; start: number; end: number; return_pct: number;
  min_equity: number; max_dd_pct: number; profit_factor: number | null;
}
export interface MoneyTrade {
  pnl: number; reason: string; entry_time: number; exit_time: number; lot: number; entry: number; sl: number; tp: number | null;
}
export interface ReversalBacktest {
  signals: number;
  settings: { capital: number; risk_pct: number | null; risk_money: number | null; risk_mult: number; cent: boolean;
    max_positions: number; max_hold: string; retest_bars: number };
  rows: MoneyRow[];
  /** cách trade → tín hiệu → lệnh đã khớp */
  trades: Record<string, Record<string, MoneyTrade>>;
}
/** Lý do vào lệnh có số liệu (web/services/reversal_story.py). */
export interface StoryCheck { key: string; title: string; ok: boolean; text: string; warn: string[] }
export interface StoryPoint { t: number; p: number; text: string; below: boolean }
export interface ReversalStory {
  checks: StoryCheck[];
  points: StoryPoint[];
  touches: { tf: string; t: number; p: number; kind: string }[];
  choch: { tf: string; time: number; bar_time: number; close: number; level: number | null; swing_time: number | null; broke: boolean }[];
  tp_zone: [number, number] | null;
  zones: [number, number][];
}
export interface ReversalChartData extends ReviewChartData {
  zone: { low: number; high: number; from: number; to: number } | null;
  choch: { tf: string; time: number }[];
  story: ReversalStory;
}
export interface ReviewedRow { scope: string; verdict: string | null; updated_at: string }

/** Bản đồ thị trường của một bot (trang Tổng quan, /api/market-map, web/services/market_map.py). */
export interface MarketMapGate { key?: string; name: string; state: number; allow: number[]; detail: string; bypassed?: boolean }
export interface MarketMapZone {
  tf: string; low: number; high: number; role: "resistance" | "support" | "inside"; touches: number;
  distance: number; distance_atr: number | null;
}
/** Đường để vẽ khi bấm điểm vào: side +1 nối đáy, −1 nối đỉnh; broken = cạnh sẽ bị phá; giờ = UTC giây. */
export interface MarketMapLine {
  label: string; side: number; broken: boolean; points: [number, number][]; extend_to: number; marks: { t: number; p: number }[];
}
/** Một lý do: ok true = đạt, false = chặn (block = mã lý do bot bỏ), null = thông tin. */
export interface MarketMapReason { ok: boolean | null; text: string; block: string | null }
export type EntryStatus = "ready" | "against_filter" | "learning" | "sl_too_far" | "line_used" | "sr_room" | "weak_rr";
export interface MarketMapEntry {
  id: string; source: "pattern" | "trendline" | "drawing"; tf: string; kind: string; direction: Dir; level: number; line: number;
  sl: number; target: number | null; rr: number | null; atr: number; condition: string; status: EntryStatus;
  distance: number; distance_atr: number | null; lines: MarketMapLine[]; reasons: MarketMapReason[];
  /** Mốc thời gian đầu tiên (unix giây) khi điểm vào không có đường nào, vd vùng/mức bạn vẽ. */
  start?: number;
}
export interface MarketMap {
  bot: string; method: string; price: number; time: string; error?: string;
  trend: {
    frames: { tf: string; state: number; text: string; close: number; ema_fast: number; ema_slow: number }[];
    environment: { tf: string; adx: number; state: string };
    gates: MarketMapGate[]; allowed: Dir[];
  };
  zones: MarketMapZone[];
  entries: MarketMapEntry[];
  /** Quy tắc chung của bot cho mọi điểm vào (thoát lệnh, kiểm tra lúc nến đóng). */
  notes: string[];
}

/** Kết quả theo dõi một phương án từ nét vẽ (nến đã đóng sau lúc lập). */
export type PlanOutcomeStatus = "pending" | "open" | "win" | "loss" | "timeout" | "expired" | "invalidated" | "withdrawn";
export interface PlanOutcome {
  status: PlanOutcomeStatus; entry_time?: string | null; entry_real?: number | null; sl_real?: number | null;
  exit_time?: string | null; exit?: number | null; r?: number | null; outcome_note?: string | null;
}
export type PlanVerdict = "agree" | "disagree";
interface PlanReviewFields { outcome: PlanOutcome; verdict: PlanVerdict | null; note: string | null; created_at: string | null }
/** Phương án từ nét vẽ tay (web/services/drawing_plans.py): cùng dạng điểm vào để vẽ/mô tả trên chart. */
export interface DrawingPlan extends MarketMapEntry, PlanReviewFields { plan_id: number | null }
export interface PlanHistoryRow extends PlanReviewFields {
  plan_id: number; kind: string; tf: string; direction: Dir; level: number; sl: number; tp: number;
}
export interface PlanStat {
  kind: string; total: number; done: number; wins: number; avg_r: number | null; expired: number;
  agree: { n: number; avg_r: number | null }; disagree: { n: number; avg_r: number | null };
}
export interface DrawingPlans {
  bot: string; error?: string; price: number; drawings: number; state: "empty" | "waiting" | "ready";
  drawn_at: string | null; ready_at: string | null; batch_at: string | null; quiet_minutes: number;
  plans: DrawingPlan[]; history: PlanHistoryRow[]; stats: PlanStat[];
}

/** Trang "Kênh & trendline" (/api/lines, web/services/line_replay.py). side 1 = cạnh trên (nối đỉnh), −1 = cạnh dưới. */
export interface LineTouch { t: number; p: number; side: number; hold: boolean }
export interface LineItem {
  id: string; kind: "channel" | "trendline"; shape: string; tf: string;
  /** lúc bot vẽ (mở nến đầu tiên sau nến đóng phát hiện), Unix giây UTC */
  time: number;
  edges: [number, number, number, number][]; anchor_touches: number[]; clean: boolean; reacted: boolean;
  /** nến cuối theo dõi */
  end: number; state: "broken" | "expired" | "running"; touches: LineTouch[]; holds: number; fails: number;
}
export interface LineSummary { lines: number; touches: number; holds: number; hold_rate: number | null }
export interface LineList { tf: string; since: string; items: LineItem[]; summary: Record<string, LineSummary>; data_end: number }
export interface LineOptions {
  timeframes: string[]; since: string; rules: { horizon: number; bounce_atr: number; fwd: number; clean_atr: number };
  verdicts: ReviewOption[]; error_tags: ReviewOption[];
}
