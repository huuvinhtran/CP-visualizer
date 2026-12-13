// Màn hình chờ kiểu online judge (Kattis, Codeforces): các giai đoạn theo thứ tự, giai đoạn xong có
// dấu tích, giai đoạn đang làm ghi rõ đang làm gì, kèm số giây đã chờ.
import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { useI18n, type MessageKey } from "../../i18n";

export type Stage = "send" | "queue" | "run" | "load";

const ORDER: Stage[] = ["send", "queue", "run", "load"];
const NAME: Record<Stage, MessageKey> = { send: "judge.send", queue: "judge.queue", run: "judge.run", load: "judge.load" };

export function JudgeStatus({ stage, queuePos }: { stage: Stage; queuePos?: number | null }) {
  const { t } = useI18n();
  const [since] = useState(() => Date.now());
  const [now, setNow] = useState(since);
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const at = ORDER.indexOf(stage);
  const doing: Record<Stage, string> = {
    send: t("status.submitting"),
    queue: queuePos ? t("status.queued_pos", { pos: queuePos }) : t("status.queued"),
    run: t("status.running"),
    load: t("status.loading_trace"),
  };
  return (
    <div className="status judge" role="status">
      <ol>
        {ORDER.map((s, i) => (
          <li key={s} className={i < at ? "done" : i === at ? "now" : undefined} aria-current={i === at ? "step" : undefined}>
            <span className="stage-mark" aria-hidden>
              {i < at ? <Check size={14} strokeWidth={2} /> : i > at ? i + 1 : null}
            </span>
            <span>{i === at ? doing[s] : t(NAME[s])}</span>
          </li>
        ))}
      </ol>
      <span className="elapsed">{t("judge.elapsed", { s: Math.floor((now - since) / 1000) })}</span>
    </div>
  );
}
