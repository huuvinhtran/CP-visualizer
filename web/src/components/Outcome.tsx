// Kết quả một lượt chạy: màn hình lỗi + nhãn kỹ thuật + trình xem trace.
import type { RunView, Trace } from "../lib/types";
import { ExplainPanel } from "../features/explain/ExplainPanel";
import { ResultBanner } from "./ResultBanner";
import { Techniques } from "./Techniques";
import { Viewer } from "./Viewer";

export function Outcome({ run, trace, feedbackTarget, syncUrl = true }: { run: RunView; trace: Trace | null; feedbackTarget?: { run_id?: string; share_slug?: string }; syncUrl?: boolean }) {
  return (
    <div className="outcome">
      <Techniques detection={run.techniques} status={run.detection_status} feedbackTarget={feedbackTarget} />
      <ResultBanner run={run} trace={trace} />
      {trace && <ExplainPanel target={feedbackTarget} runKey={feedbackTarget?.run_id ?? feedbackTarget?.share_slug ?? ""} />}
      {trace && trace.steps.length > 0 && <Viewer syncUrl={syncUrl} />}
    </div>
  );
}
