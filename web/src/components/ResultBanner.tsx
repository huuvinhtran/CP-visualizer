// Màn hình kết quả/lỗi riêng cho từng trường hợp (api/README.md, "Trạng thái một lượt chạy").
import type { ReactNode } from "react";
import type { RunView, Trace } from "../lib/types";
import { abortReason, signalOf } from "../lib/diagnostics";
import { useI18n, type MessageKey } from "../i18n";
import { useViewer } from "../lib/store";
import { findLine } from "../lib/trace";

export function ResultBanner({ run, trace }: { run: RunView; trace: Trace | null }) {
  const { t } = useI18n();
  const go = useViewer((s) => s.go);
  const r = run.result;
  if (!r) return null;
  const items: { kind: "err" | "warn" | "info"; title: string; body?: string | null; pre?: string | null; extra?: ReactNode }[] = [];

  const hotLines = (r.line_counts_top ?? []).slice(0, 3);
  const hot = hotLines.length ? (
    <div className="hot">
      {t("result.hot_lines")}{" "}
      {hotLines.map(([line, cnt], i) => {
        const at = trace ? findLine(trace.steps, -1, line, 1) : null;
        const label = t("result.hot_line", { line, cnt });
        return at === null ? (
          <span key={line}>
            {i > 0 && ", "}
            {label}
          </span>
        ) : (
          <button key={line} className="mini link" onClick={() => go(at)}>
            {label}
          </button>
        );
      })}
    </div>
  ) : null;

  if (r.status === "ok") {
    const ts = r.trace_status;
    if (ts === "compile_error") items.push({ kind: "err", title: t("result.compile_error"), pre: r.error ?? trace?.error });
    else if (ts === "runtime_error") {
      const sig = signalOf(r.error ?? trace?.error);
      const key = (sig ? `signal.${sig}` : "") as MessageKey;
      const sigText = sig ? t(key) : null;
      const title =
        sig === "SIGXFSZ"
          ? t("result.jail_output_limit") // in quá nhiều: không phải lỗi code theo nghĩa thường
          : r.stopped_line
            ? t("result.runtime_error_line", { line: r.stopped_line })
            : t("result.runtime_error");
      // Câu lỗi của engine là tiếng Việt và lặp lại tiêu đề + mô tả tín hiệu: chỉ hiện khi
      // không có mô tả theo ngôn ngữ, hoặc hiện riêng lý do (ngoại lệ / assert) nếu có.
      const known = !!sigText && sigText !== key;
      const reason = abortReason(r.error ?? trace?.error);
      const pre = reason
        ? reason.kind === "assert"
          ? t("result.abort_assert", { expr: reason.expr })
          : t("result.abort_exception", { type: reason.type }) + (reason.what ? "\n" + reason.what : "")
        : known
          ? null
          : r.error;
      items.push({ kind: "err", title, body: known ? sigText : null, pre });
    } else if (ts === "timeout")
      items.push({ kind: "err", title: r.stopped_line ? t("result.timeout_line", { line: r.stopped_line }) : t("result.timeout"), body: t("result.timeout_body"), extra: hot });
    else if (ts === "step_limit") items.push({ kind: "warn", title: t("result.step_limit", { steps: r.steps ?? trace?.steps.length ?? "?" }), body: t("result.step_limit_body") });
    else if (ts === "tracer_error") items.push({ kind: "err", title: t("result.tracer_error"), body: t("result.system_body") });
    if (ts === "finished" && r.exit_code) items.push({ kind: "warn", title: t("result.exit_code", { code: r.exit_code }) });
  } else if (r.status === "memory_limit") {
    items.push({
      kind: "err",
      title: r.stopped_line ? t("result.memory_limit_line", { line: r.stopped_line }) : t("result.memory_limit"),
      body: r.has_trace ? t("result.partial_trace") : null,
    });
  } else if (["timeout", "cpu_limit", "output_limit", "runtime_error"].includes(r.status)) {
    items.push({ kind: "err", title: t(`result.jail_${r.status}` as MessageKey), body: t("result.no_trace"), pre: r.program_stdout ? r.program_stdout.slice(0, 4000) : null, extra: hot });
  } else if (r.status === "invalid_trace") {
    items.push({ kind: "err", title: t("result.invalid_trace"), body: t("result.system_body") });
  } else {
    items.push({ kind: "err", title: t("result.system_error", { status: r.status }), body: t("result.system_body") });
  }
  if (r.stdout_truncated) items.push({ kind: "info", title: t("result.stdout_truncated") });
  for (const n of r.notes ?? trace?.notes ?? []) items.push({ kind: "info", title: n });

  // RE / TLE / MLE có trace một phần: nút tới bước cuối (nơi chương trình dừng)
  const stopped = !!trace && trace.steps.length > 1 && (["runtime_error", "timeout"].includes(trace.status) || r.status === "memory_limit");
  if (stopped && items[0]) items[0].extra = (
    <>
      {items[0].extra}
      <div>
        <button className="mini" onClick={() => go(trace!.steps.length - 1)}>
          {t("result.goto_stop")}
        </button>
      </div>
    </>
  );

  if (!items.length) return null;
  return (
    <div className="banners" role="status">
      {items.map((it, i) => (
        <div key={i} className={"banner " + it.kind}>
          <b>{it.title}</b>
          {it.body && <div>{it.body}</div>}
          {it.pre && <pre className="errpre">{it.pre}</pre>}
          {it.extra}
        </div>
      ))}
    </div>
  );
}
