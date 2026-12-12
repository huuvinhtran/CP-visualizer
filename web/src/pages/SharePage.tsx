// Link chia sẻ: snapshot chỉ đọc. "Sửa và chạy lại" mở editor với code + input này; link cũ không đổi.
import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import type { ShareView, Trace } from "../lib/types";
import { useViewer } from "../lib/store";
import { navigate } from "../lib/router";
import { forgetShare, myShares, setHandoff } from "../lib/storage";
import { parseStepParam } from "../lib/trace";
import { errorText, useI18n } from "../i18n";
import { FooterLinks, Header } from "../components/Header";
import { Outcome } from "../components/Outcome";

type State = { kind: "loading" } | { kind: "ok"; share: ShareView; trace: Trace | null } | { kind: "error"; code: string; message: string } | { kind: "deleted" };

export function SharePage({ slug }: { slug: string }) {
  const { t, locale } = useI18n();
  const [st, setSt] = useState<State>({ kind: "loading" });
  const load = useViewer((s) => s.load);
  const clear = useViewer((s) => s.clear);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const share = await api.getShare(slug);
        const trace = share.run.trace_url ? await api.trace(share.run.trace_url) : null;
        if (!alive) return;
        load(trace, share.run, trace ? parseStepParam(new URLSearchParams(location.search).get("step"), trace.steps.length) : 0);
        setSt({ kind: "ok", share, trace });
      } catch (e) {
        if (!alive) return;
        const err = e instanceof ApiError ? e : new ApiError(0, "unknown", String(e));
        setSt({ kind: "error", code: err.code, message: err.message });
      }
    })();
    return () => {
      alive = false;
      clear();
    };
  }, [slug, load, clear]);

  const edit = () => {
    if (st.kind !== "ok") return;
    setHandoff({ code: st.share.run.code ?? "", stdin: st.share.run.stdin ?? "", std: st.share.run.std });
    navigate(`/${locale}/`);
  };

  return (
    <div className="page">
      <Header>
        {st.kind === "ok" && (
          <button className="primary" onClick={edit}>
            {t("sharepage.edit")}
          </button>
        )}
      </Header>
      <main className="single">
        {st.kind === "loading" && <div className="status">{t("status.loading_share")}</div>}
        {st.kind === "error" && (
          <div className="banner err" role="alert">
            <b>{errorText(t, st.code, st.message)}</b>
          </div>
        )}
        {st.kind === "deleted" && <div className="banner info">{t("sharepage.deleted")}</div>}
        {st.kind === "ok" && (
          <>
            <div className="banner info">
              {t("sharepage.banner", { date: new Date(st.share.created_at).toLocaleDateString(locale) })}
            </div>
            <Outcome run={st.share.run} trace={st.trace} feedbackTarget={{ share_slug: slug }} />
            {/* lỗi dịch / không có trace: vẫn cho xem code */}
            {!st.trace?.steps.length && st.share.run.code && <pre className="codeblock">{st.share.run.code}</pre>}
            <DeleteBox slug={slug} onDeleted={() => setSt({ kind: "deleted" })} />
          </>
        )}
        <FooterLinks />
      </main>
    </div>
  );
}

function DeleteBox({ slug, onDeleted }: { slug: string; onDeleted: () => void }) {
  const { t } = useI18n();
  const saved = myShares().find((s) => s.slug === slug)?.token ?? "";
  const [open, setOpen] = useState(false);
  const [token, setToken] = useState(saved);
  const [err, setErr] = useState<string | null>(null);
  if (!open)
    return (
      <div className="delete-link">
        <button className="mini link" onClick={() => setOpen(true)}>
          {t("sharepage.delete_open")}
        </button>
      </div>
    );
  return (
    <div className="panel pad delete-box">
      <p>{t("sharepage.delete_body")}</p>
      <div className="copyrow">
        <input value={token} onChange={(e) => setToken(e.target.value.trim())} placeholder={t("sharepage.token_placeholder")} className="mono" aria-label={t("share.token_title")} />
        <button
          className="danger"
          disabled={!token}
          onClick={async () => {
            try {
              await api.deleteShare(slug, token);
              forgetShare(slug);
              onDeleted();
            } catch (e) {
              setErr(e instanceof ApiError ? errorText(t, e.code, e.message) : t("err.unknown"));
            }
          }}
        >
          {t("sharepage.delete")}
        </button>
      </div>
      {err && <div className="banner err">{err}</div>}
    </div>
  );
}
