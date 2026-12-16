import { Suspense, useEffect, type ReactNode } from "react";
import { Text } from "@mantine/core";
import { NavRail } from "./components/layout/NavRail";
import { Panel } from "./components/layout/Panel";
import { TopBar } from "./components/layout/TopBar";
import {
  BacktestPanel, ConfigPanel, LinesPage, LogsPanel, preloadPages, ReversalPage, StatsPage, TelegramPage, TradesTable,
} from "./pages/lazyPages";
import { OverviewPage } from "./pages/OverviewPage";
import { useUi, type Page } from "./state/ui";

const PAGES: Record<Page, () => ReactNode> = {
  overview: () => <OverviewPage />,
  chart: () => <OverviewPage />,  // trang Biểu đồ cũ đã gộp vào Tổng quan (giá trị đã lưu trong trình duyệt)
  trades: () => <Panel title="Lịch sử lệnh"><TradesTable /></Panel>,
  signals: () => <StatsPage />,  // trang cũ (giá trị đã lưu trong trình duyệt) → tín hiệu nằm dưới Thống kê
  stats: () => <StatsPage />,
  reversal: () => <ReversalPage />,
  lines: () => <LinesPage />,
  telegram: () => <TelegramPage />,
  backtest: () => <Panel title="Backtest"><BacktestPanel /></Panel>,
  config: () => <Panel title="Cấu hình"><ConfigPanel /></Panel>,
  logs: () => <Panel title="Nhật ký"><LogsPanel /></Panel>,
};

/** Khung app kiểu nền tảng giao dịch desktop: menu icon trái, thanh tài khoản trên, trang nội dung chia vùng kéo được. */
export default function App() {
  const { page } = useUi();
  useEffect(() => preloadPages(), []);
  return (
    <div className="shell">
      <NavRail />
      <div className="shell-main">
        <TopBar />
        <main className="page">
          <Suspense fallback={<Text c="dimmed" size="sm" p="md">Đang tải…</Text>}>{PAGES[page]()}</Suspense>
        </main>
      </div>
    </div>
  );
}
