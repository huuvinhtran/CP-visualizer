import { useEffect, useRef, useState } from "react";
import Editor, { type BeforeMount, type OnMount } from "@monaco-editor/react";
import { monaco } from "../lib/monaco";
import type { EditorProps } from "./CodeEditor";

type IEditor = Parameters<OnMount>[0];

const THEME = "cpviz";

function cssToken(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// Monaco chỉ nhận màu dạng hex, còn token ở :root có cả rgba(): đổi qua canvas để mọi màu của editor
// vẫn lấy từ token (một nguồn với phần còn lại của app).
function tokenHex(name: string): string | undefined {
  const raw = cssToken(name);
  const cx = raw ? document.createElement("canvas").getContext("2d") : null;
  if (!cx) return undefined;
  cx.fillStyle = raw;
  const v = cx.fillStyle;
  if (v.startsWith("#")) return v;
  const m = /rgba?\(([^)]+)\)/.exec(v);
  if (!m) return undefined;
  const [r, g, b, a = 1] = m[1].split(",").map((x) => parseFloat(x));
  const h = (n: number) => Math.round(n).toString(16).padStart(2, "0");
  return "#" + h(r) + h(g) + h(b) + h(a * 255);
}

// Editor theo hệ màu của app: chữ trung tính, từ khoá màu nhấn đậm, chuỗi và số một màu, chú thích
// màu mờ; không tô ngoặc nhiều màu, không khung dòng hiện tại, không thước bên phải.
const defineTheme: BeforeMount = (m) => {
  const ink = tokenHex("--ink"), ink2 = tokenHex("--ink-2"), muted = tokenHex("--muted"), panel = tokenHex("--panel");
  const rule = (token: string, color: string | undefined) => (color ? [{ token, foreground: color.slice(1, 7) }] : []);
  const colors: Record<string, string | undefined> = {
    "editor.background": panel,
    "editor.foreground": ink,
    "editorGutter.background": panel,
    "editorLineNumber.foreground": muted,
    "editorLineNumber.activeForeground": ink,
    "editorCursor.foreground": ink,
    "editor.selectionBackground": tokenHex("--select"),
    "editor.inactiveSelectionBackground": tokenHex("--raised"),
    "editor.lineHighlightBackground": tokenHex("--raised"),
    "editor.lineHighlightBorder": panel && panel.slice(0, 7) + "00",
    "editorIndentGuide.background1": tokenHex("--line"),
    "editorIndentGuide.activeBackground1": tokenHex("--line-strong"),
    "editorBracketMatch.background": tokenHex("--accent-soft"),
    "editorBracketMatch.border": tokenHex("--line-hover"),
    "scrollbarSlider.background": tokenHex("--line-strong"),
    "scrollbarSlider.hoverBackground": tokenHex("--line-hover"),
    "scrollbarSlider.activeBackground": tokenHex("--line-field"),
    "editorError.foreground": tokenHex("--bad"),
    "editorWarning.foreground": tokenHex("--warn"),
    "editorWidget.background": panel,
    "editorWidget.border": tokenHex("--line-strong"),
    "editorHoverWidget.background": panel,
    "editorHoverWidget.border": tokenHex("--line-strong"),
  };
  m.editor.defineTheme(THEME, {
    base: "vs",
    inherit: true,
    rules: [
      ...rule("", ink),
      ...rule("keyword", tokenHex("--accent-ink")),
      ...rule("string", tokenHex("--str-ink")),
      ...rule("number", tokenHex("--str-ink")),
      ...rule("comment", muted),
      ...rule("delimiter", ink2),
    ],
    colors: Object.fromEntries(Object.entries(colors).filter((e): e is [string, string] => !!e[1])),
  });
};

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
      theme={THEME}
      beforeMount={defineTheme}
      value={value}
      onChange={(v) => onChange(v ?? "")}
      onMount={(ed) => {
        ref.current = ed;
        setMounted(true);
        // tô ngoặc nhiều màu là tuỳ chọn của model trong Monaco chạy riêng: tuỳ chọn cùng tên của editor không tắt được
        ed.getModel()?.updateOptions({ bracketColorizationOptions: { enabled: false, independentColorPoolPerBracketType: false } });
        ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runRef.current?.());
        // Monaco đo bề rộng ký tự lúc gắn; font tự host tải xong sau đó thì phải đo lại, nếu không con trỏ lệch chữ
        document.fonts?.ready.then(() => monaco.editor.remeasureFonts());
      }}
      options={{
        readOnly,
        minimap: { enabled: false },
        fontSize: 13,
        lineHeight: 20,
        fontFamily: cssToken("--mono") || undefined,
        padding: { top: 8 },
        tabSize: 4,
        scrollBeyondLastLine: false,
        automaticLayout: true,
        ariaLabel,
        renderWhitespace: "none",
        unicodeHighlight: { ambiguousCharacters: false }, // chú thích tiếng Việt không bị tô
        fixedOverflowWidgets: true,
        renderLineHighlight: "gutter",
        overviewRulerLanes: 0,
        overviewRulerBorder: false,
        hideCursorInOverviewRuler: true,
        scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10, useShadows: false },
      }}
    />
  );
}
