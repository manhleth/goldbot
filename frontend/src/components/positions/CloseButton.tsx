import { useState } from "react";
import { Button, Popover, Stack, Text } from "@mantine/core";
import { IconX } from "@tabler/icons-react";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { actions } from "../../api/hooks";
import type { Leg } from "../../api/types";
import { fmt, signedMoney } from "../../lib/format";
import { BOT_LABEL, REJECT_LABEL, kindLabel, label } from "../../lib/labels";

/** Đóng tay một lệnh: xác nhận → bot đóng lệnh trên MT5 (web không tự gửi lệnh), ghi lý do thoát "Đóng tay". */
export function CloseButton({ leg }: { leg: Leg }) {
  const qc = useQueryClient();
  const [opened, setOpened] = useState(false);
  const close = useMutation({
    mutationFn: actions.closePosition,
    onSuccess: (r) => {
      setOpened(false);
      notifications.show(r.ok ? { color: "teal", message: `Đã đóng lệnh #${leg.ticket}` }
        : { color: "orange", title: "Không đóng được", message: label(REJECT_LABEL, r.reason ?? "") });
      ["positions", "bots", "status", "trades"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
    onError: (err: Error) => notifications.show({ color: "red", title: "Lỗi", message: err.message }),
  });
  if (leg.bot === "live") return null;  // bot cũ không nhận yêu cầu đóng tay
  const profit = leg.broker ? leg.broker.profit + (leg.broker.swap ?? 0) : null;
  return (
    <div onClick={(e) => e.stopPropagation()}>
      <Popover opened={opened} onChange={setOpened} position="bottom-end" shadow="md" withArrow>
        <Popover.Target>
          <Button size="compact-xs" variant="light" color="red" leftSection={<IconX size={12} />}
            onClick={() => setOpened((o) => !o)}>
            Đóng
          </Button>
        </Popover.Target>
        <Popover.Dropdown>
          <Stack gap={6} w={260}>
            <Text size="sm" fw={600}>Đóng #{leg.ticket} {leg.direction > 0 ? "BUY" : "SELL"} {kindLabel(leg.setup_key)}?</Text>
            <Text size="xs">{label(BOT_LABEL, leg.bot)} · {fmt(leg.volume)} lot · thả nổi{" "}
              <b className={profit == null ? "" : profit >= 0 ? "up" : "down"}>{signedMoney(profit)}</b></Text>
            <Text size="xs" c="dimmed">Bot đóng ngay theo giá thị trường; lệnh ghi lý do thoát "Đóng tay" để thống kê riêng.</Text>
            <Button size="xs" color="red" loading={close.isPending}
              onClick={() => close.mutate({ name: leg.bot, ticket: leg.ticket })}>
              Xác nhận đóng
            </Button>
          </Stack>
        </Popover.Dropdown>
      </Popover>
    </div>
  );
}
