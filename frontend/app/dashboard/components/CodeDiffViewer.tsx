'use client';

import { DiffEditor } from '@monaco-editor/react';

interface CodeDiffViewerProps {
  language: string;
  original: string;
  modified: string;
  filePath: string;
  lineNumber?: number;
}

export default function CodeDiffViewer({ language, original, modified, filePath, lineNumber }: CodeDiffViewerProps) {
  // Map common extensions to Monaco languages
  const langMap: Record<string, string> = {
    css: 'css', js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
    html: 'html', json: 'json', py: 'python', md: 'markdown',
  };
  const monacoLang = langMap[language] || language;

  return (
    <div className="flex flex-col h-full">
      {/* File header */}
      <div className="flex items-center justify-between px-3 py-2 bg-surface-dark border-b border-primary/10">
        <div className="flex items-center gap-2 text-sm">
          <span className="material-icons text-primary text-sm">description</span>
          <span className="font-mono text-text-secondary">{filePath}</span>
          {lineNumber && (
            <span className="text-text-faint text-xs">Line {lineNumber}</span>
          )}
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="text-danger flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-danger" />
            Before
          </span>
          <span className="text-success flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-success" />
            After
          </span>
        </div>
      </div>
      {/* Monaco Diff Editor */}
      <div className="flex-1 min-h-[300px]">
        <DiffEditor
          original={original}
          modified={modified}
          language={monacoLang}
          theme="vs-dark"
          options={{
            readOnly: true,
            renderSideBySide: true,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            fontSize: 13,
            lineNumbers: 'on',
            renderOverviewRuler: false,
            automaticLayout: true,
          }}
          onMount={(editor) => {
            if (lineNumber) {
              // Scroll to the relevant line
              const modEditor = editor.getModifiedEditor();
              modEditor.revealLineInCenter(lineNumber);
            }
          }}
        />
      </div>
    </div>
  );
}
