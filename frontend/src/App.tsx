import type { ReactNode } from "react";
import { ConfigPanel } from "./components/bottom/ConfigPanel";
import { LogsPanel } from "./components/bottom/LogsPanel";
import { BacktestPanel } from "./components/bottom/BacktestPanel";
import { NavRail } from "./components/layout/NavRail";
import { Panel } from "./components/layout/Panel";
import { TopBar } from "./components/layout/TopBar";
import { TradesTable } from "./components/trades/TradesTable";
import { LinesPage } from "./pages/LinesPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReversalPage } from "./pages/ReversalPage";
import { StatsPage } from "./pages/StatsPage";
import { TelegramPage } from "./pages/TelegramPage";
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
  return (
    <div className="shell">
      <NavRail />
      <div className="shell-main">
        <TopBar />
        <main className="page">{PAGES[page]()}</main>
      </div>
    </div>
  );
}
