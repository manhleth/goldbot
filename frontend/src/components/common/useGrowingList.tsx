import { useEffect, useRef, useState, type ReactNode } from "react";

const CHUNK = 100;  // số dòng vẽ mỗi lần; cuộn gần tới cuối thì vẽ thêm

/** Bảng dài: chỉ vẽ phần đầu rồi thêm dần khi cuộn tới, để mở trang không bị khựng vì hàng nghìn dòng.
 *  `include` = vị trí dòng phải luôn có mặt (vd dòng đang chọn). Đặt `sentinel` ngay sau bảng. */
export function useGrowingList<T>(rows: T[], include = -1): { visible: T[]; sentinel: ReactNode } {
  const [limit, setLimit] = useState(CHUNK);
  const ref = useRef<HTMLDivElement>(null);
  const shown = Math.max(limit, include + 1);
  const more = shown < rows.length;
  useEffect(() => {
    const el = ref.current;
    if (!el || !more) return;
    const watcher = new IntersectionObserver(
      (entries) => { if (entries.some((e) => e.isIntersecting)) setLimit(shown + CHUNK); },
      { rootMargin: "600px" },
    );
    watcher.observe(el);
    return () => watcher.disconnect();
  }, [more, shown]);
  return { visible: more ? rows.slice(0, shown) : rows, sentinel: more ? <div ref={ref} style={{ height: 1 }} aria-hidden /> : null };
}
