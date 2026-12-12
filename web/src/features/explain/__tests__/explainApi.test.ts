import { afterEach, describe, expect, it, vi } from "vitest";
import { streamExplain } from "../explainApi";

const sse = (chunks: string[], status = 200) =>
  new Response(
    new ReadableStream({
      start(c) {
        for (const ch of chunks) c.enqueue(new TextEncoder().encode(ch));
        c.close();
      },
    }),
    { status, headers: { "Content-Type": "text/event-stream" } },
  );
const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

afterEach(() => vi.unstubAllGlobals());

describe("streamExplain", () => {
  it("đọc đoạn và sự kiện done kể cả khi bị cắt giữa chừng", async () => {
    const done = { id: 7, explanation: "A [L1].\n\nB", cited_lines: [1], cited_lines_ok: true, model: "fake", language: "vi", cached: false };
    const body = `event: paragraph\r\ndata: {"text":"A [L1]."}\r\n\r\nevent: paragraph\ndata: {"text":"B"}\n\nevent: done\ndata: ${JSON.stringify(done)}\n\n`;
    const fetchMock = vi.fn().mockResolvedValue(sse([body.slice(0, 13), body.slice(13, 60), body.slice(60)]));
    vi.stubGlobal("fetch", fetchMock);
    const paras: string[] = [];
    const res = await streamExplain({ run_id: "r1" }, "vi", (p) => paras.push(p), new AbortController().signal);
    expect(paras).toEqual(["A [L1].", "B"]);
    expect(res.id).toBe(7);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/runs/r1/explain");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ language: "vi" });
  });

  it("link chia sẻ dùng endpoint của slug", async () => {
    const fetchMock = vi.fn().mockResolvedValue(sse(['event: done\ndata: {"id":1,"explanation":"x","cited_lines":[],"cited_lines_ok":true,"model":"m","language":"en","cached":true}\n\n']));
    vi.stubGlobal("fetch", fetchMock);
    await streamExplain({ share_slug: "abc" }, "en", () => {}, new AbortController().signal);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/shares/abc/explain");
  });

  it("sự kiện error thành ApiError có mã", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sse(['event: error\ndata: {"code":"ai_paused","message":"m"}\n\n'])));
    await expect(streamExplain({ run_id: "r" }, "vi", () => {}, new AbortController().signal)).rejects.toMatchObject({ code: "ai_paused" });
  });

  it("429 trả mã và Retry-After", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(429, { error: { code: "ai_quota", message: "m" } }, { "Retry-After": "120" })));
    await expect(streamExplain({ run_id: "r" }, "vi", () => {}, new AbortController().signal)).rejects.toMatchObject({ code: "ai_quota", retryAfter: 120 });
  });

  it("thiếu phiên thì xin phiên rồi thử lại một lần", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(401, { error: { code: "session_required" } }))
      .mockResolvedValueOnce(json(200, { ok: true }))
      .mockResolvedValueOnce(sse(['event: done\ndata: {"id":2,"explanation":"x","cited_lines":[],"cited_lines_ok":true,"model":"m","language":"vi","cached":false}\n\n']));
    vi.stubGlobal("fetch", fetchMock);
    const res = await streamExplain({ run_id: "r" }, "vi", () => {}, new AbortController().signal);
    expect(res.id).toBe(2);
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(["/api/v1/runs/r/explain", "/api/v1/session", "/api/v1/runs/r/explain"]);
  });

  it("stream đóng mà không có done là lỗi mạng", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sse(['event: paragraph\ndata: {"text":"A"}\n\n'])));
    await expect(streamExplain({ run_id: "r" }, "vi", () => {}, new AbortController().signal)).rejects.toMatchObject({ code: "network" });
  });
});
