import { useEffect, useRef, useState } from "react";
import Editor, { type OnMount } from "@monaco-editor/react";
import { monaco } from "../lib/monaco";
import type { EditorProps } from "./CodeEditor";

type IEditor = Parameters<OnMount>[0];

export default function MonacoEditor({ value, onChange, diagnostics, readOnly, onRun, ariaLabel }: EditorProps & { ariaLabel: string }) {
  const ref = useRef<IEditor | null>(null);
  // kết quả (vd. trúng cache) có thể về trước khi Monaco gắn xong: đặt lại dấu lỗi khi gắn
  const [mounted, setMounted] = useState(false);
  const runRef = useRef(onRun);
  runRef.current = onRun;

  // đánh dấu lỗi biên dịch
  useEffect(() => {
    const model = ref.current?.getModel();
    if (!model) return;
    monaco.editor.setModelMarkers(
      model,
      "gcc",
      diagnostics.map((d) => ({
        startLineNumber: d.line,
        startColumn: d.col,
        endLineNumber: d.line,
        endColumn: d.col + 1,
        message: d.message,
        severity: d.severity === "error" ? monaco.MarkerSeverity.Error : monaco.MarkerSeverity.Warning,
      })),
    );
    if (diagnostics[0]) ref.current?.revealLineInCenterIfOutsideViewport(diagnostics[0].line);
  }, [diagnostics, mounted]);

  return (
    <Editor
      language="cpp"
      value={value}
      onChange={(v) => onChange(v ?? "")}
      onMount={(ed) => {
        ref.current = ed;
        setMounted(true);
        ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runRef.current?.());
        // Monaco đo bề rộng ký tự lúc gắn; font tự host tải xong sau đó thì phải đo lại, nếu không con trỏ lệch chữ
        document.fonts?.ready.then(() => monaco.editor.remeasureFonts());
      }}
      options={{
        readOnly,
        minimap: { enabled: false },
        fontSize: 13,
        lineHeight: 20,
        fontFamily: '"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace',
        padding: { top: 8 },
        tabSize: 4,
        scrollBeyondLastLine: false,
        automaticLayout: true,
        ariaLabel,
        renderWhitespace: "none",
        unicodeHighlight: { ambiguousCharacters: false }, // chú thích tiếng Việt không bị tô
        fixedOverflowWidgets: true,
      }}
    />
  );
}
