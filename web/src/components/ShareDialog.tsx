// Hộp thoại sau khi tạo link: link + mã xoá (chỉ hiện MỘT lần, giải thích rõ).
import { useEffect, useRef, useState } from "react";
import type { ShareCreated } from "../lib/types";
import { useI18n } from "../i18n";
import { Check, Copy, ExternalLink } from "lucide-react";

function CopyButton({ text }: { text: string }) {
  const { t } = useI18n();
  const [ok, setOk] = useState(false);
  return (
    <button
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setOk(true);
          setTimeout(() => setOk(false), 1500);
        } catch {
          /* trình duyệt chặn clipboard: người dùng tự chọn và chép */
        }
      }}
    >
      {ok ? <Check size={16} strokeWidth={1.75} aria-hidden /> : <Copy size={16} strokeWidth={1.75} aria-hidden />}
      {ok ? t("share.copied") : t("share.copy")}
    </button>
  );
}

export function ShareDialog({ share, onClose }: { share: ShareCreated; onClose: () => void }) {
  const { t, locale } = useI18n();
  const ref = useRef<HTMLDialogElement>(null);
  const path = share.url_path.replace(/^\/vi\//, `/${locale}/`);
  const url = location.origin + path;
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} className="dialog" onClose={onClose} aria-labelledby="share-title">
      <h3 id="share-title">{t("share.title")}</h3>
      <p>{t("share.body")}</p>
      <div className="copyrow">
        <input readOnly value={url} onFocus={(e) => e.target.select()} aria-label={t("share.link")} />
        <CopyButton text={url} />
      </div>
      <h4>{t("share.token_title")}</h4>
      <p className="warn-text">{t("share.token_body")}</p>
      <div className="copyrow">
        <input readOnly value={share.delete_token} onFocus={(e) => e.target.select()} aria-label={t("share.token_title")} className="mono" />
        <CopyButton text={share.delete_token} />
      </div>
      <p className="muted small">{t("share.token_saved")}</p>
      <div className="dialog-actions">
        <a className="button" href={path} target="_blank" rel="noopener">
          <ExternalLink size={16} strokeWidth={1.75} aria-hidden />
          {t("share.open")}
        </a>
        <button className="primary" onClick={() => ref.current?.close()}>
          {t("share.close")}
        </button>
      </div>
    </dialog>
  );
}
