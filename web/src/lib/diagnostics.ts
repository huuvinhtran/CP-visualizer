// Đọc lỗi biên dịch của g++ ("main.cpp:3:10: error: ...") để đánh dấu dòng trong editor.
export interface Diagnostic {
  line: number;
  col: number;
  severity: "error" | "warning";
  message: string;
}

export function parseGccErrors(text: string | null | undefined, max = 50): Diagnostic[] {
  if (!text) return [];
  const out: Diagnostic[] = [];
  const seen = new Set<string>();
  const re = /^[^\n:]*:(\d{1,6}):(\d{1,6}):\s*(fatal error|error|warning):\s*([^\n]*)$/gm;
  for (const m of text.slice(0, 20000).matchAll(re)) {
    const d: Diagnostic = { line: +m[1], col: +m[2], severity: m[3] === "warning" ? "warning" : "error", message: m[4].slice(0, 500) };
    const k = `${d.line}:${d.col}:${d.message}`;
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(d);
    if (out.length >= max) break;
  }
  return out;
}

/** Tên tín hiệu trong thông báo lỗi khi chạy của engine (SIGSEGV, SIGFPE, ...). */
export function signalOf(text: string | null | undefined): string | null {
  const m = /\bSIG[A-Z]{2,6}\b/.exec(text ?? "");
  return m ? m[0] : null;
}

export type AbortReason = { kind: "exception"; type: string; what: string } | { kind: "assert"; expr: string };

/** Lý do SIGABRT mà engine (trace_cpp._add_abort_reason) nối vào cuối câu lỗi. */
export function abortReason(error: string | null | undefined): AbortReason | null {
  const m = /\. Lý do: (?:ngoại lệ ([^\n]+?)(?:: (.*))?|assert sai: (.*))$/s.exec(error ?? "");
  if (!m) return null;
  if (m[3] !== undefined) return { kind: "assert", expr: m[3] };
  return { kind: "exception", type: m[1], what: m[2] ?? "" };
}
