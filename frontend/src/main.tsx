import React from "react";
import ReactDOM from "react-dom/client";
import { MantineProvider } from "@mantine/core";
import { Notifications } from "@mantine/notifications";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@mantine/core/styles.css";
import "@mantine/notifications/styles.css";
import "./styles.css";
import { theme } from "./theme";
import { UiProvider } from "./state/ui";
import App from "./App";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 3000 } },
});

// Tab mở từ trước lần build mới: file của trang chưa tải đã đổi tên → nạp lại app (tối đa một lần mỗi phút, tránh lặp).
const RELOADED_AT = "goldbot.reloaded-at";
window.addEventListener("vite:preloadError", () => {
  if (Date.now() - Number(sessionStorage.getItem(RELOADED_AT) ?? 0) < 60_000) return;
  sessionStorage.setItem(RELOADED_AT, String(Date.now()));
  window.location.reload();
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <MantineProvider theme={theme} defaultColorScheme="dark" forceColorScheme="dark">
      <Notifications position="bottom-center" />
      <QueryClientProvider client={queryClient}>
        <UiProvider>
          <App />
        </UiProvider>
      </QueryClientProvider>
    </MantineProvider>
  </React.StrictMode>,
);
