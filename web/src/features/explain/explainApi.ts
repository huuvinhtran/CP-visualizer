// POST .../explain trả SSE; EventSource không gửi được POST nên đọc stream bằng fetch.
import { ApiError } from "../../lib/api";

export type ExplainTarget = { run_id?: string; share_slug?: string };

export interface Explanation {
  id: number;
  explanation: string;
  cited_lines: number[];
  cited_lines_ok: boolean;
  model: string;
  language: string;
  cached: boolean;
}

function url(target: ExplainTarget): string {
  if (target.share_slug) return `/api/v1/shares/${encodeURIComponent(target.share_slug)}/explain`;
  return `/api/v1/runs/${encodeURIComponent(target.run_id ?? "")}/explain`;
}

async function errorFrom(res: Response): Promise<ApiError> {
  let body: { error?: { code?: string; message?: string; retry_after?: number } } | null = null;
  try {
    body = await res.json();
  } catch {
    /* không phải JSON */
  }
  const ra = Number(res.headers.get("Retry-After")) || body?.error?.retry_after || null;
  const fallback = res.status === 502 || res.status === 504 ? "api_down" : `http_${res.status}`;
  return new ApiError(res.status, body?.error?.code ?? fallback, body?.error?.message ?? fallback, ra);
}

async function open(target: ExplainTarget, language: string, signal: AbortSignal): Promise<Response> {
  const post = () =>
    fetch(url(target), {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ language }),
      signal,
    });
  let res: Response;
  try {
    res = await post();
    if (res.status === 401) {
      const err = await errorFrom(res);
      if (err.code !== "session_required") throw err;
      // người mở link chia sẻ có thể chưa có cookie: xin phiên rồi thử lại một lần
      const s = await fetch("/api/v1/session", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: "{}", signal });
      if (!s.ok) throw await errorFrom(s);
      res = await post();
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (signal.aborted) throw e;
    throw new ApiError(0, "network", "network");
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

export async function streamExplain(
  target: ExplainTarget,
  language: string,
  onParagraph: (text: string) => void,
  signal: AbortSignal,
): Promise<Explanation> {
  const res = await open(target, language, signal);
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value.replace(/\r\n/g, "\n");
    let cut: number;
    while ((cut = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, cut);
      buf = buf.slice(cut + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (!data.length) continue;
      const payload = JSON.parse(data.join("\n"));
      if (event === "paragraph") onParagraph(String(payload.text ?? ""));
      else if (event === "done") return payload as Explanation;
      else if (event === "error") throw new ApiError(200, String(payload.code ?? "ai_error"), String(payload.message ?? ""));
    }
  }
  throw new ApiError(0, "network", "network");
}
