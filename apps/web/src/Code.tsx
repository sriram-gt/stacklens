import { useEffect, useRef } from "react";
import { editor } from "monaco-editor/editor/editor.api";
import "monaco-editor/languages/definitions/java/register";
import "monaco-editor/languages/definitions/python/register";
import "monaco-editor/languages/definitions/typescript/register";
import "monaco-editor/languages/definitions/javascript/register";
import "monaco-editor/languages/definitions/sql/register";
import "monaco-editor/languages/definitions/markdown/register";
import Worker from "monaco-editor/editor/editor.worker.js?worker";
Object.assign(self, { MonacoEnvironment: { getWorker: () => new Worker() } });
export default function Code({
  text,
  path,
  line,
}: {
  text: string;
  path: string;
  line: number;
}) {
  const div = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const ext = path.split(".").pop() || "";
    const language =
      (
        {
          java: "java",
          py: "python",
          js: "javascript",
          jsx: "javascript",
          ts: "typescript",
          tsx: "typescript",
          md: "markdown",
          sql: "sql",
        } as Record<string, string>
      )[ext] || "plaintext";
    const view = editor.create(div.current!, {
      value: text,
      language,
      readOnly: true,
      domReadOnly: true,
      automaticLayout: true,
      theme: "vs-dark",
      fontSize: 14,
      minimap: { enabled: false },
      links: false,
      scrollBeyondLastLine: false,
      contextmenu: false,
      ariaLabel: "Read-only source",
    });
    view.setPosition({ lineNumber: line, column: 1 });
    view.revealLineInCenter(line);
    view.createDecorationsCollection([
      {
        range: {
          startLineNumber: line,
          endLineNumber: line,
          startColumn: 1,
          endColumn: 1,
        },
        options: { className: "highlight", isWholeLine: true },
      },
    ]);
    return () => view.dispose();
  }, [text, path, line]);
  return <div ref={div} className="editor" />;
}
