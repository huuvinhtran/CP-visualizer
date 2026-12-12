// Editor: Monaco trên máy tính; điện thoại (Monaco không hỗ trợ trình duyệt di động) và khi Monaco
// chưa tải xong thì dùng textarea thường.
import { lazy, Suspense, useEffect, useState } from "react";
import type { Diagnostic } from "../lib/diagnostics";
import { useI18n } from "../i18n";

const Monaco = lazy(() => import("./MonacoEditor"));

const isMobile = () => /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || window.matchMedia("(pointer: coarse)").matches;

export interface EditorProps {
  value: string;
  onChange: (v: string) => void;
  diagnostics: Diagnostic[];
  readOnly?: boolean;
  onRun?: () => void;
}

export function CodeEditor(props: EditorProps) {
  const { t } = useI18n();
  const [plain] = useState(isMobile);
  if (plain) return <PlainEditor {...props} />;
  return (
    <Suspense fallback={<PlainEditor {...props} />}>
      <Monaco {...props} ariaLabel={t("editor.aria")} />
    </Suspense>
  );
}

function PlainEditor({ value, onChange, readOnly, onRun }: EditorProps) {
  const { t } = useI18n();
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <textarea
      className="plain-editor"
      wrap="off"
      autoCapitalize="off"
      autoCorrect="off"
      value={v}
      readOnly={readOnly}
      spellCheck={false}
      aria-label={t("editor.aria")}
      onChange={(e) => {
        setV(e.target.value);
        onChange(e.target.value);
      }}
      onKeyDown={(e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") onRun?.();
      }}
    />
  );
}
