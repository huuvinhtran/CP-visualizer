// Gọi API bước 4 (api/README.md). Cùng origin: Caddy (production) hoặc proxy của Vite (dev).
import type { AppConfig, CreateRunResponse, RunView, ShareCreated, ShareView, Trace } from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public retryAfter: number | null = null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      credentials: "same-origin",
      ...init,
      headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}), ...init.headers },
    });
  } catch {
    throw new ApiError(0, "network", "network");
  }
  if (res.status === 204) return undefined as T;
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* không phải JSON (vd. proxy trả HTML khi API chưa chạy) */
  }
  if (!res.ok) {
    const err = (body as { error?: { code?: string; message?: string; retry_after?: number } } | null)?.error;
    const ra = Number(res.headers.get("Retry-After")) || err?.retry_after || null;
    const fallback = res.status === 502 || res.status === 504 ? "api_down" : `http_${res.status}`;
    throw new ApiError(res.status, err?.code ?? fallback, err?.message ?? fallback, ra);
  }
  return body as T;
}

export const api = {
  config: () => request<AppConfig>("/config"),
  createRun: (code: string, stdin: string, std?: string) =>
    request<CreateRunResponse>("/runs", { method: "POST", body: JSON.stringify({ code, stdin, ...(std ? { std } : {}) }) }),
  getRun: (id: string) => request<RunView>(`/runs/${encodeURIComponent(id)}`),
  trace: (url: string) => {
    if (!url.startsWith(BASE + "/")) throw new ApiError(0, "bad_trace_url", "bad_trace_url");
    return request<Trace>(url.slice(BASE.length));
  },
  share: (runId: string) => request<ShareCreated>(`/runs/${encodeURIComponent(runId)}/share`, { method: "POST" }),
  getShare: (slug: string) => request<ShareView>(`/shares/${encodeURIComponent(slug)}`),
  deleteShare: (slug: string, token: string) =>
    request<void>(`/shares/${encodeURIComponent(slug)}`, { method: "DELETE", headers: { "X-Delete-Token": token } }),
  feedback: (body: Record<string, unknown>) => request<{ id: number }>("/feedback", { method: "POST", body: JSON.stringify(body) }),
};

/** Chờ lượt chạy xong: nghe SSE, mất kết nối hoặc hết 120 s thì hỏi GET mỗi giây. */
export function watchRun(id: string, onUpdate: (v: RunView) => void, signal: AbortSignal): Promise<RunView> {
  return new Promise((resolve, reject) => {
    let es: EventSource | null = null;
    let pollTimer: number | null = null;
    let finished = false;

    const finish = (v: RunView) => {
      if (finished) return;
      finished = true;
      cleanup();
      resolve(v);
    };
    const fail = (e: unknown) => {
      if (finished) return;
      finished = true;
      cleanup();
      reject(e);
    };
    const cleanup = () => {
      es?.close();
      if (pollTimer !== null) clearTimeout(pollTimer);
    };
    if (signal.aborted) return fail(new DOMException("aborted", "AbortError"));
    signal.addEventListener("abort", () => fail(new DOMException("aborted", "AbortError")));

    const poll = async () => {
      if (finished) return;
      try {
        const v = await api.getRun(id);
        onUpdate(v);
        if (v.state === "done") return finish(v);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return fail(e);
      }
      pollTimer = window.setTimeout(poll, 1000);
    };
    let polling = false;
    const startPolling = () => {
      es?.close();
      es = null;
      if (polling || finished) return;
      polling = true;
      poll();
    };

    if (typeof EventSource === "undefined") return startPolling();
    es = new EventSource(`${BASE}/runs/${encodeURIComponent(id)}/events`);
    const onState = (ev: MessageEvent) => {
      try {
        const v = JSON.parse(ev.data) as RunView;
        onUpdate(v);
        // sự kiện SSE không kèm code: lấy bản đầy đủ khi xong
        if (v.state === "done") {
          es?.close();
          api.getRun(id).then(finish, () => finish(v));
        }
      } catch {
        startPolling();
      }
    };
    for (const name of ["queued", "running", "done"]) es.addEventListener(name, onState as EventListener);
    es.addEventListener("timeout", startPolling);
    es.addEventListener("gone", () => fail(new ApiError(404, "run_not_found", "run_not_found")));
    es.onerror = () => startPolling();
  });
}
