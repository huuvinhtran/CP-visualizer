// Trang chính: editor + stdin bên trái, kết quả/trình xem bên phải.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, watchRun } from "../lib/api";
import type { AppConfig, RunView, ShareCreated, Trace } from "../lib/types";
import { useViewer } from "../lib/store";
import { parseGccErrors } from "../lib/diagnostics";
import { loadDraft, rememberShare, saveDraft, takeHandoff } from "../lib/storage";
import { EXAMPLES } from "../examples";
import { errorText, useI18n, type MessageKey } from "../i18n";
import { CodeEditor } from "../components/CodeEditor";
import { FooterLinks, Header } from "../components/Header";
import { Outcome } from "../components/Outcome";
import { ShareDialog } from "../components/ShareDialog";
import { JudgeStatus } from "../features/motion/JudgeStatus";
import { ArrowRight, Link2, PanelLeftClose, PanelLeftOpen, Play } from "lucide-react";

type Phase =
  | { kind: "idle" }
  | { kind: "submitting" }
  | { kind: "waiting"; run: RunView | null }
  | { kind: "loading_trace"; run: RunView }
  | { kind: "done"; run: RunView; trace: Trace | null; code: string; stdin: string }
  | { kind: "error"; code: string; message: string; retryAfter: number | null };

const utf8Len = (s: string) => new TextEncoder().encode(s).length;

export function EditorPage() {
  const { t } = useI18n();
  const initial = useMemo(() => takeHandoff() ?? loadDraft() ?? { code: EXAMPLES[0].code, stdin: EXAMPLES[0].stdin }, []);
  const [code, setCode] = useState(initial.code);
  const [stdin, setStdin] = useState(initial.stdin);
  const [std, setStd] = useState<string | undefined>(initial.std);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [share, setShare] = useState<ShareCreated | null>(null);
  const [sharing, setSharing] = useState(false);
  const [wide, setWide] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const rightRef = useRef<HTMLElement>(null);
  const load = useViewer((s) => s.load);
  const clear = useViewer((s) => s.clear);

  useEffect(() => {
    api.config().then(setConfig, () => setConfig(null));
    return () => {
      abortRef.current?.abort();
      clear();
    };
  }, [clear]);

  // Lưu nháp trễ 400 ms, chỉ khi người dùng đã sửa: ghi lại bản vừa đọc lúc mở trang sẽ đè bản
  // nháp mà tab khác (hoặc test) vừa ghi. Đóng/tải lại trang khi còn chờ thì ghi ngay.
  const edited = useRef(false);
  useEffect(() => {
    if (!edited.current) {
      edited.current = code !== initial.code || stdin !== initial.stdin || std !== initial.std;
      if (!edited.current) return;
    }
    const flush = () => {
      window.removeEventListener("pagehide", flush);
      saveDraft({ code, stdin, std });
    };
    const id = window.setTimeout(flush, 400);
    window.addEventListener("pagehide", flush);
    return () => {
      clearTimeout(id);
      window.removeEventListener("pagehide", flush);
    };
  }, [code, stdin, std, initial]);

  // Màn hình hẹp: kết quả nằm dưới editor, cuộn tới đó sau khi kết quả đã vẽ xong. Cuộn trong
  // requestAnimationFrame ngay sau setPhase thì đôi khi chạy trước lúc React vẽ, trang còn ngắn
  // nên gần như không cuộn được (test mobile.spec lúc đỏ lúc xanh).
  const scrollToResult = useRef(false);
  useLayoutEffect(() => {
    if (phase.kind !== "done" || !scrollToResult.current) return;
    scrollToResult.current = false;
    if (window.matchMedia("(max-width: 820px)").matches) rightRef.current?.scrollIntoView({ block: "start" });
  }, [phase]);

  const run = useCallback(async () => {
    if (phase.kind === "submitting" || phase.kind === "waiting" || phase.kind === "loading_trace") return;
    const maxCode = config?.max_code_bytes ?? 65536;
    const maxIn = config?.max_stdin_bytes ?? 65536;
    if (!code.trim()) return setPhase({ kind: "error", code: "empty_code", message: "", retryAfter: null });
    if (utf8Len(code) > maxCode) return setPhase({ kind: "error", code: "code_too_large", message: "", retryAfter: null });
    if (utf8Len(stdin) > maxIn) return setPhase({ kind: "error", code: "stdin_too_large", message: "", retryAfter: null });
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    setShare(null);
    setPhase({ kind: "submitting" });
    const sentCode = code;
    const sentStdin = stdin;
    // lượt bị huỷ (Huỷ chờ, đổi ví dụ, chạy lượt mới) không được đổi màn hình nữa
    const live = () => !ac.signal.aborted;
    try {
      const created = await api.createRun(code, stdin, std);
      if (!live()) return;
      let view: RunView;
      if (created.state === "done") view = await api.getRun(created.id);
      else {
        setPhase({ kind: "waiting", run: null });
        view = await watchRun(created.id, (v) => live() && setPhase({ kind: "waiting", run: v }), ac.signal);
      }
      if (!live()) return;
      let trace: Trace | null = null;
      if (view.trace_url) {
        setPhase({ kind: "loading_trace", run: view });
        trace = await api.trace(view.trace_url);
      }
      if (!live()) return;
      load(trace, view, 0);
      scrollToResult.current = true;
      setPhase({ kind: "done", run: view, trace, code: sentCode, stdin: sentStdin });
    } catch (e) {
      if (ac.signal.aborted) return;
      const err = e instanceof ApiError ? e : new ApiError(0, "unknown", String(e));
      clear();
      setPhase({ kind: "error", code: err.code, message: err.message, retryAfter: err.retryAfter });
    }
  }, [code, stdin, std, config, phase.kind, load, clear]);

  const cancel = () => {
    abortRef.current?.abort();
    setPhase({ kind: "idle" });
  };

  const doShare = async () => {
    if (phase.kind !== "done" || !phase.run.id) return;
    setSharing(true);
    try {
      const s = await api.share(phase.run.id);
      rememberShare({ slug: s.slug, token: s.delete_token, created: new Date().toISOString() });
      setShare(s);
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, "unknown", String(e));
      setPhase({ kind: "error", code: err.code, message: err.message, retryAfter: err.retryAfter });
    } finally {
      setSharing(false);
    }
  };

  const busy = phase.kind === "submitting" || phase.kind === "waiting" || phase.kind === "loading_trace";
  const diagnostics = useMemo(
    () => (phase.kind === "done" && phase.run.result?.trace_status === "compile_error" ? parseGccErrors(phase.run.result.error ?? phase.trace?.error) : []),
    [phase],
  );
  const stale = phase.kind === "done" && (phase.code !== code || phase.stdin !== stdin);
  const readOnly = config?.read_only ?? false;

  return (
    <div className="page">
      <Header>
        <label className="sel">
          <span className="sr-only">{t("editor.examples")}</span>
          <select
            value=""
            onChange={(e) => {
              const ex = EXAMPLES.find((x) => x.id === e.target.value);
              if (!ex) return;
              abortRef.current?.abort();
              setCode(ex.code);
              setStdin(ex.stdin);
              setPhase({ kind: "idle" });
              clear();
            }}
          >
            <option value="">{t("editor.examples")}</option>
            {EXAMPLES.map((ex) => (
              <option key={ex.id} value={ex.id}>
                {t(`example.${ex.id}` as MessageKey)}
              </option>
            ))}
          </select>
        </label>
        {config && config.std_options.length > 1 && (
          <label className="sel">
            <span className="sr-only">{t("editor.std")}</span>
            <select value={std ?? config.default_std} onChange={(e) => setStd(e.target.value)} title={t("editor.std")}>
              {config.std_options.map((s) => (
                <option key={s} value={s}>
                  {s.replace("c++", "C++")}
                </option>
              ))}
            </select>
          </label>
        )}
        <span className="sep" aria-hidden />
        <button onClick={doShare} disabled={phase.kind !== "done" || sharing || readOnly || stale}>
          <Link2 size={16} strokeWidth={1.75} aria-hidden />
          {t("editor.share")}
        </button>
        {busy ? (
          <button onClick={cancel}>{t("editor.cancel")}</button>
        ) : (
          <button className="primary" onClick={run} disabled={readOnly} title={t("editor.run_title")}>
            <Play size={16} strokeWidth={1.75} aria-hidden />
            {t("editor.run")}
          </button>
        )}
      </Header>

      {readOnly && <div className="banner warn">{t("err.read_only")}</div>}

      <main className={"split" + (wide ? " wide" : "")}>
        <section className="left">
          <div className="panel field editor-panel">
            <h2>
              {t("panel.editor")}
              <button className="icon" onClick={() => setWide(!wide)} title={t(wide ? "editor.expand" : "editor.collapse")} aria-label={t(wide ? "editor.expand" : "editor.collapse")}>
                {wide ? <PanelLeftOpen size={16} strokeWidth={1.75} aria-hidden /> : <PanelLeftClose size={16} strokeWidth={1.75} aria-hidden />}
              </button>
            </h2>
            <div className="editor-box">
              <CodeEditor value={code} onChange={setCode} diagnostics={diagnostics} onRun={run} />
            </div>
          </div>
          <div className="panel field">
            <h2>{t("panel.stdin")}</h2>
            <textarea className="stdin" value={stdin} onChange={(e) => setStdin(e.target.value)} spellCheck={false} aria-label={t("panel.stdin")} placeholder={t("editor.stdin_placeholder")} />
          </div>
          <FooterLinks />
        </section>

        <section className="right" ref={rightRef}>
          {wide && (
            <div>
              <button onClick={() => setWide(false)}>
                <PanelLeftOpen size={16} strokeWidth={1.75} aria-hidden />
                {t("editor.expand")}
              </button>
            </div>
          )}
          {stale && <div className="banner info">{t("editor.stale")}</div>}
          <Status phase={phase} />
          {phase.kind === "done" && <Outcome syncUrl={false} run={phase.run} trace={phase.trace} feedbackTarget={phase.run.id ? { run_id: phase.run.id } : undefined} />}
        </section>
      </main>
      {share && <ShareDialog share={share} onClose={() => setShare(null)} />}
    </div>
  );
}

function Status({ phase }: { phase: Phase }) {
  const { t } = useI18n();
  switch (phase.kind) {
    case "idle":
      return (
        <div className="empty">
          <div>
            <h3>{t("home.title")}</h3>
            <p>{t("home.body")}</p>
            <ul>
              <li>{t("home.tip1")}</li>
              <li>{t("home.tip2")}</li>
              <li>{t("home.tip3")}</li>
            </ul>
          </div>
          <Preview />
        </div>
      );
    case "submitting":
      return <JudgeStatus stage="send" />;
    case "waiting":
      return phase.run?.state === "running" ? <JudgeStatus stage="run" /> : <JudgeStatus stage="queue" queuePos={phase.run?.queue_position} />;
    case "loading_trace":
      return <JudgeStatus stage="load" />;
    case "error":
      return (
        <div className="banner err" role="alert">
          <b>{errorText(t, phase.code, phase.message)}</b>
          {phase.retryAfter ? <div>{t("err.retry_after", { s: phase.retryAfter })}</div> : null}
        </div>
      );
    default:
      return null;
  }
}

// Hình minh hoạ là một bước thật của ví dụ mặc định (sum): vòng lặp ở i = 2, dòng 13 vừa chạy, sắp
// chạy dòng 14. Lấy dòng code và mảng từ chính file ví dụ để hình không bao giờ lệch khỏi code.
const PREVIEW_FROM = 12;
const PREVIEW_AT = 2;
const PREVIEW_CODE = (() => {
  const lines = EXAMPLES[0].code.split("\n").slice(PREVIEW_FROM - 1, PREVIEW_FROM + 2);
  const indent = Math.min(...lines.map((l) => l.length - l.trimStart().length));
  return lines.map((l) => l.slice(indent));
})();
const PREVIEW_CELLS = EXAMPLES[0].stdin.trim().split(/\s+/).slice(1);

function Preview() {
  return (
    <div className="preview" aria-hidden>
      {PREVIEW_CODE.map((src, i) => (
        <div key={i} className={"ln" + (i === 2 ? " cur" : i === 1 ? " prev" : "")}>
          <span className="arrow">
            {i === 2 ? (
              <span className="a-next">
                <ArrowRight size={12} strokeWidth={2.25} />
              </span>
            ) : i === 1 ? (
              <span className="a-prev">
                <ArrowRight size={12} strokeWidth={2.25} />
              </span>
            ) : null}
          </span>
          <span className="no">{PREVIEW_FROM + i}</span>
          <span>{src}</span>
        </div>
      ))}
      <div className="arr">
        {PREVIEW_CELLS.map((v, i) => (
          <span key={i} className={"cell" + (i === PREVIEW_AT ? " hl" : "")}>
            <i>{i}</i>
            {v}
            {i === PREVIEW_AT ? <span className="ptr">↑i</span> : <i>&nbsp;</i>}
          </span>
        ))}
      </div>
    </div>
  );
}
