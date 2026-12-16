import { lazy, type ComponentType } from "react";

/** Trang tải riêng khi cần (gói JS đầu tiên chỉ chứa khung app + Tổng quan). */
const LOADERS = {
  ReversalPage: () => import("./ReversalPage").then((m) => ({ default: m.ReversalPage as ComponentType })),
  LinesPage: () => import("./LinesPage").then((m) => ({ default: m.LinesPage as ComponentType })),
  StatsPage: () => import("./StatsPage").then((m) => ({ default: m.StatsPage as ComponentType })),
  TelegramPage: () => import("./TelegramPage").then((m) => ({ default: m.TelegramPage as ComponentType })),
  TradesTable: () => import("../components/trades/TradesTable").then((m) => ({ default: m.TradesTable as ComponentType })),
  BacktestPanel: () => import("../components/bottom/BacktestPanel").then((m) => ({ default: m.BacktestPanel as ComponentType })),
  ConfigPanel: () => import("../components/bottom/ConfigPanel").then((m) => ({ default: m.ConfigPanel as ComponentType })),
  LogsPanel: () => import("../components/bottom/LogsPanel").then((m) => ({ default: m.LogsPanel as ComponentType })),
};

export const ReversalPage = lazy(LOADERS.ReversalPage);
export const LinesPage = lazy(LOADERS.LinesPage);
export const StatsPage = lazy(LOADERS.StatsPage);
export const TelegramPage = lazy(LOADERS.TelegramPage);
export const TradesTable = lazy(LOADERS.TradesTable);
export const BacktestPanel = lazy(LOADERS.BacktestPanel);
export const ConfigPanel = lazy(LOADERS.ConfigPanel);
export const LogsPanel = lazy(LOADERS.LogsPanel);

/** Tải trước mọi trang lúc rảnh (sau khi trang đầu đã hiện) → chuyển trang không phải chờ. */
export function preloadPages(delayMs = 2000): () => void {
  const timer = window.setTimeout(() => Object.values(LOADERS).forEach((load) => void load().catch(() => undefined)), delayMs);
  return () => window.clearTimeout(timer);
}
