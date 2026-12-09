import { Stack, Tabs, Text } from "@mantine/core";
import { useBots } from "../api/hooks";
import { BiasPanel } from "../components/bots/BiasPanel";
import { BotCard } from "../components/bots/BotCard";
import { ChartPanel } from "../components/chart/ChartPanel";
import { Panel } from "../components/layout/Panel";
import { Split } from "../components/layout/Split";
import { MarketMapPanel } from "../components/market/MarketMapPanel";
import { PositionsTable } from "../components/positions/PositionsTable";
import { SignalFeed } from "../components/signals/SignalFeed";
import { NewsPanel } from "../components/side/NewsPanel";

function Bots() {
  const { data, isLoading } = useBots();
  if (isLoading) return <Text c="dimmed" size="sm">Đang tải…</Text>;
  return (
    <Stack gap="sm">
      {(data ?? []).map((bot) => <BotCard key={bot.name} bot={bot} />)}
      <BiasPanel />
    </Stack>
  );
}

/** Trang tổng quan (gộp trang Biểu đồ cũ): bot | biểu đồ + bản đồ thị trường dạng chữ (cùng bot, biểu đồ vẽ vùng S/R và
 *  điểm vào tiềm năng) | lệnh đang mở, tín hiệu, tin. Mọi vùng kéo đổi kích thước được. */
export function OverviewPage() {
  return (
    <Split id="overview.layout" direction="row" initial={[25, 75]} min={300}>
      <Panel title="Bot">
        <Bots />
      </Panel>
      <Split id="overview.main" direction="column" initial={[64, 36]} min={140}>
        <Split id="overview.top" direction="row" initial={[66, 34]} min={320}>
          <section className="panel chart-host">
            <ChartPanel />
          </section>
          <Panel title="Bản đồ thị trường">
            <MarketMapPanel />
          </Panel>
        </Split>
        <Split id="overview.bottom" direction="row" initial={[58, 42]} min={260}>
          <Panel title="Lệnh đang mở">
            <PositionsTable />
          </Panel>
          <section className="panel">
            <Tabs defaultValue="signals" className="tabs-fill">
              <Tabs.List>
                <Tabs.Tab value="signals">Tín hiệu mới</Tabs.Tab>
                <Tabs.Tab value="news">Tin kinh tế Mỹ</Tabs.Tab>
              </Tabs.List>
              <Tabs.Panel value="signals"><SignalFeed /></Tabs.Panel>
              <Tabs.Panel value="news"><NewsPanel /></Tabs.Panel>
            </Tabs>
          </section>
        </Split>
      </Split>
    </Split>
  );
}
