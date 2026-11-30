import { SignalsPanel } from "../components/bottom/SignalsPanel";
import { Panel } from "../components/layout/Panel";
import { Split } from "../components/layout/Split";
import { StatsDashboard } from "../components/stats/StatsDashboard";

/** Thống kê của nguồn đang chọn, bên dưới là danh sách tín hiệu của chính nguồn đó (chọn nguồn ở phần thống kê). */
export function StatsPage() {
  return (
    <Split id="stats.rows" direction="column" initial={[62, 38]} min={160}>
      <Panel title="Thống kê"><StatsDashboard /></Panel>
      <Panel title="Tín hiệu"><SignalsPanel showSource={false} /></Panel>
    </Split>
  );
}
