// Nút "Giải thích bằng AI": xin đồng ý một lần, stream từng đoạn đã kiểm tra trích dẫn, 👍/👎/Báo cáo.
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../lib/api";
import type { AppConfig } from "../../lib/types";
import { errorText, useI18n } from "../../i18n";
import { giveConsent, hasConsent } from "./consent";
import { streamExplain, type ExplainTarget, type Explanation } from "./explainApi";
import { RichText } from "./RichText";

let configPromise: Promise<AppConfig | null> | null = null;
const loadConfig = () => (configPromise ??= api.config().catch(() => null));

type State =
  | { kind: "idle" }
  | { kind: "consent" }
  | { kind: "streaming"; paragraphs: string[] }
  | { kind: "done"; paragraphs: string[]; result: Explanation }
  | { kind: "error"; paragraphs: string[]; code: string; message: string; retryAfter: number | null };

export function ExplainPanel({ target, runKey }: { target?: ExplainTarget; runKey: string }) {
  const { t, locale } = useI18n();
  const [enabled, setEnabled] = useState(false);
  const [state, setState] = useState<State>({ kind: "idle" });
  const [vote, setVote] = useState<"ai_up" | "ai_down" | "ai_report" | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let live = true;
    loadConfig().then((c) => live && setEnabled(!!c?.ai_enabled));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    abortRef.current?.abort();
    setState({ kind: "idle" });
    setVote(null);
  }, [runKey, locale]);

  useEffect(() => () => abortRef.current?.abort(), []);

  if (!enabled || !target) return null;

  const start = async () => {
    if (!hasConsent()) return setState({ kind: "consent" });
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    const paragraphs: string[] = [];
    setState({ kind: "streaming", paragraphs: [] });
    setVote(null);
    try {
      const result = await streamExplain(
        target,
        locale,
        (p) => {
          paragraphs.push(p);
          if (!ac.signal.aborted) setState({ kind: "streaming", paragraphs: [...paragraphs] });
        },
        ac.signal,
      );
      if (ac.signal.aborted) return;
      setState({ kind: "done", paragraphs: result.explanation.split(/\n\s*\n/), result });
    } catch (e) {
      if (ac.signal.aborted) return;
      const err = e instanceof ApiError ? e : new ApiError(0, "unknown", String(e));
      setState({ kind: "error", paragraphs, code: err.code, message: err.message, retryAfter: err.retryAfter });
    }
  };

  const send = async (kind: "ai_up" | "ai_down" | "ai_report") => {
    if (state.kind !== "done" || vote) return;
    setVote(kind);
    try {
      await api.feedback({ kind, explanation_id: state.result.id, ...target });
    } catch {
      /* phản hồi là phụ: bỏ qua lỗi */
    }
  };

  const paragraphs = state.kind === "streaming" || state.kind === "done" || state.kind === "error" ? state.paragraphs : [];

  return (
    <div className="panel explain" data-testid="explain">
      <h2>
        {t("ai.title")} <span className="badge">{t("ai.badge")}</span>
      </h2>
      {state.kind === "idle" && (
        <div className="explain-start">
          <button className="primary" onClick={start}>
            {t("ai.button")}
          </button>
          <span className="muted small">{t("ai.hint")}</span>
        </div>
      )}
      {state.kind === "consent" && (
        <div className="consent" role="dialog" aria-label={t("ai.consent_title")}>
          <p>{t("ai.consent_body")}</p>
          <p className="muted small">{t("ai.consent_minor")}</p>
          <div className="row">
            <button
              className="primary"
              onClick={() => {
                giveConsent();
                void start();
              }}
            >
              {t("ai.consent_yes")}
            </button>
            <button onClick={() => setState({ kind: "idle" })}>{t("ai.consent_no")}</button>
          </div>
        </div>
      )}
      {paragraphs.length > 0 && (
        <div className="explain-text" aria-live="polite">
          {paragraphs.map((p, i) => (
            <RichText key={i} text={p} />
          ))}
        </div>
      )}
      {state.kind === "streaming" && <div className="status small">{t(paragraphs.length ? "ai.writing" : "ai.thinking")}</div>}
      {state.kind === "error" && (
        <div className="banner err" role="alert">
          {errorText(t, state.code, state.message)}
          {state.retryAfter && state.code === "ai_quota" ? <div>{t("err.retry_after", { s: state.retryAfter })}</div> : null}
        </div>
      )}
      {state.kind === "done" && (
        <div className="explain-foot">
          {!state.result.cited_lines_ok && <span className="muted small">{t("ai.hidden_parts")}</span>}
          <span className="muted small">{t("ai.disclaimer")}</span>
          <span className="votes">
            <button className="mini" onClick={() => send("ai_up")} disabled={!!vote} aria-pressed={vote === "ai_up"} title={t("ai.up")} aria-label={t("ai.up")}>
              👍
            </button>
            <button className="mini" onClick={() => send("ai_down")} disabled={!!vote} aria-pressed={vote === "ai_down"} title={t("ai.down")} aria-label={t("ai.down")}>
              👎
            </button>
            <button className="mini" onClick={() => send("ai_report")} disabled={!!vote} aria-pressed={vote === "ai_report"}>
              {t("ai.report")}
            </button>
            {vote && <span className="muted small">{t("ai.thanks")}</span>}
          </span>
        </div>
      )}
    </div>
  );
}
