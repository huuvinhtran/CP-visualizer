// Vạch dòng đang chạy kiểu con trỏ lệnh của debugger: một nền dưới chữ và một mép + mũi tên đỏ trên
// chữ, cùng trượt sang dòng mới bằng transform (transition chỉ bật dưới [data-motion="on"]).
import { useLayoutEffect, useRef } from "react";
import { ArrowRight } from "lucide-react";

// Nhảy xa hơn chừng này dòng (gọi hàm ở cuối file, quay về đầu vòng lặp dài) thì đổi ngay:
// vạch quét qua cả màn hình code trong một bước làm mắt mất dấu hơn là giúp theo dõi.
const FAR_LINES = 16;

export function ExecBar({ line, err }: { line: number | undefined; err: boolean }) {
  const bg = useRef<HTMLDivElement>(null);
  const fg = useRef<HTMLDivElement>(null);
  const lastLine = useRef<number | undefined>(undefined);
  useLayoutEffect(() => {
    // tìm dòng qua phần tử cha của chính mình: ref của khung code (component cha) chỉ được gắn sau
    // layout effect của component con, nên lần vẽ đầu (mở link ?step=N) sẽ không thấy dòng nào
    const row = line === undefined ? null : fg.current?.parentElement?.querySelector<HTMLElement>(`[data-line="${line}"]`);
    const far = lastLine.current === undefined || line === undefined || Math.abs(line - lastLine.current) > FAR_LINES;
    lastLine.current = line;
    for (const el of [bg.current, fg.current]) {
      if (!el) continue;
      el.hidden = !row;
      if (!row) continue;
      el.toggleAttribute("data-far", far);
      el.style.height = `${row.offsetHeight}px`;
      el.style.transform = `translateY(${row.offsetTop}px)`;
    }
  });
  return (
    <>
      <div ref={bg} className="exec-bg" aria-hidden />
      <div ref={fg} className={"exec" + (err ? " err" : "")} aria-hidden>
        <span className="a-next">
          <ArrowRight size={14} strokeWidth={2.25} />
        </span>
      </div>
    </>
  );
}
