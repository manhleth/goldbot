import { Stack, Tooltip, UnstyledButton } from "@mantine/core";
import {
  IconArrowsExchange, IconNews, IconChartBar, IconChartLine, IconFlask, IconLayoutDashboard, IconListDetails, IconSettings, IconTerminal2,
  type Icon,
} from "@tabler/icons-react";
import { useOutlook } from "../../api/hooks";
import { useUi, type Page } from "../../state/ui";

const ITEMS: { page: Page; label: string; icon: Icon }[] = [
  { page: "overview", label: "Tổng quan", icon: IconLayoutDashboard },
  { page: "trades", label: "Lệnh", icon: IconListDetails },
  { page: "stats", label: "Thống kê & tín hiệu", icon: IconChartBar },
  { page: "reversal", label: "Đảo chiều", icon: IconArrowsExchange },
  { page: "lines", label: "Kênh & trendline", icon: IconChartLine },
  { page: "telegram", label: "Tin & kênh", icon: IconNews },
  { page: "backtest", label: "Backtest", icon: IconFlask },
];
const BOTTOM: { page: Page; label: string; icon: Icon }[] = [
  { page: "logs", label: "Log", icon: IconTerminal2 },
  { page: "config", label: "Cấu hình", icon: IconSettings },
];

/** Chấm đỏ trên menu: trang có việc chờ người dùng (Tin & kênh: cập nhật mới chưa chốt xu hướng). */
function useAlerts(): Partial<Record<Page, string>> {
  const outlook = useOutlook().data;
  return outlook?.pending ? { telegram: "Có cập nhật tin / channel chưa chốt xu hướng cho bot" } : {};
}

function Item({ page, label, icon: Ico, alert }: { page: Page; label: string; icon: Icon; alert?: string }) {
  const { page: current, setPage } = useUi();
  const active = current === page;
  return (
    <Tooltip label={alert ? `${label}: ${alert}` : label} position="right" withArrow openDelay={250}>
      <UnstyledButton className={`rail-item${active ? " active" : ""}`} onClick={() => setPage(page)} aria-label={label}
        aria-current={active ? "page" : undefined}>
        <Ico size={20} stroke={1.6} />
        {alert && <span className="rail-dot" aria-label={alert} />}
        <span>{label}</span>
      </UnstyledButton>
    </Tooltip>
  );
}

/** Menu icon dọc bên trái (kiểu TradingView/Binance desktop). */
export function NavRail() {
  const alerts = useAlerts();
  return (
    <nav className="rail">
      <div className="rail-logo" aria-hidden>G</div>
      <Stack gap={2} align="stretch">{ITEMS.map((it) => <Item key={it.page} {...it} alert={alerts[it.page]} />)}</Stack>
      <div style={{ flex: 1 }} />
      <Stack gap={2} align="stretch">{BOTTOM.map((it) => <Item key={it.page} {...it} />)}</Stack>
    </nav>
  );
}
