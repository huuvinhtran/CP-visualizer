// Monaco đóng gói cùng app (không tải từ CDN, hợp CSP script-src 'self'). Chỉ nạp phần lõi,
// các tính năng editor và cú pháp C++; không nạp dịch vụ ngôn ngữ TS/CSS/HTML/JSON.
import * as monaco from "monaco-editor/editor/editor.api.js";
import "monaco-editor/features/register.all.js";
import "monaco-editor/languages/definitions/cpp/register.js";
import EditorWorker from "monaco-editor/editor/editor.worker.start.js?worker";
import { loader } from "@monaco-editor/react";

(self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = {
  getWorker: () => new EditorWorker(),
};

loader.config({ monaco });

export { monaco };
