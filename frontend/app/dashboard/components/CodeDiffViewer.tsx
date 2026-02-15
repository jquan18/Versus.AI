'use client';

interface CodeDiffViewerProps {
  language: string;
  original: string;
  modified: string;
  filePath: string;
  lineNumber?: number;
}

// ── Diff types ──
type DiffType = 'unchanged' | 'removed' | 'added';
interface DiffEntry { type: DiffType; content: string; oldIdx?: number; newIdx?: number; }
interface SplitRow {
  leftNum: number | null; leftContent: string | null; leftType: DiffType;
  rightNum: number | null; rightContent: string | null; rightType: DiffType;
}

// ── LCS-based line diff ──
function computeDiff(original: string, modified: string): DiffEntry[] {
  const a = original.split('\n');
  const b = modified.split('\n');
  const m = a.length, n = b.length;

  // Build LCS table
  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++)
      dp[i][j] = a[i - 1] === b[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);

  // Backtrack to produce diff entries
  const result: DiffEntry[] = [];
  let i = m, j = n;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && a[i - 1] === b[j - 1]) {
      result.unshift({ type: 'unchanged', content: a[i - 1], oldIdx: i, newIdx: j });
      i--; j--;
    } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
      result.unshift({ type: 'added', content: b[j - 1], newIdx: j });
      j--;
    } else {
      result.unshift({ type: 'removed', content: a[i - 1], oldIdx: i });
      i--;
    }
  }
  return result;
}

// ── Build split-view rows (pair adjacent removed+added) ──
function buildRows(entries: DiffEntry[]): SplitRow[] {
  const rows: SplitRow[] = [];
  let i = 0;
  while (i < entries.length) {
    const e = entries[i];
    if (e.type === 'unchanged') {
      rows.push({
        leftNum: e.oldIdx ?? null, leftContent: e.content, leftType: 'unchanged',
        rightNum: e.newIdx ?? null, rightContent: e.content, rightType: 'unchanged',
      });
      i++;
    } else if (e.type === 'removed') {
      // Collect consecutive removed lines
      const removedBlock: DiffEntry[] = [];
      while (i < entries.length && entries[i].type === 'removed') {
        removedBlock.push(entries[i]);
        i++;
      }
      // Collect consecutive added lines
      const addedBlock: DiffEntry[] = [];
      while (i < entries.length && entries[i].type === 'added') {
        addedBlock.push(entries[i]);
        i++;
      }
      // Pair them row by row
      const maxLen = Math.max(removedBlock.length, addedBlock.length);
      for (let k = 0; k < maxLen; k++) {
        const rm = removedBlock[k];
        const ad = addedBlock[k];
        rows.push({
          leftNum: rm?.oldIdx ?? null,
          leftContent: rm?.content ?? null,
          leftType: rm ? 'removed' : 'unchanged',
          rightNum: ad?.newIdx ?? null,
          rightContent: ad?.content ?? null,
          rightType: ad ? 'added' : 'unchanged',
        });
      }
    } else {
      // added without preceding removed
      rows.push({
        leftNum: null, leftContent: null, leftType: 'unchanged',
        rightNum: e.newIdx ?? null, rightContent: e.content, rightType: 'added',
      });
      i++;
    }
  }
  return rows;
}

// ── Highlight word-level differences within a changed line pair ──
function highlightWords(
  oldText: string,
  newText: string,
): { oldSegments: { text: string; changed: boolean }[]; newSegments: { text: string; changed: boolean }[] } {
  // Simple character-level LCS for word highlighting
  const oldChars = oldText.split('');
  const newChars = newText.split('');
  const m = oldChars.length, n = newChars.length;

  // For very long lines, skip word highlighting to avoid performance issues
  if (m > 500 || n > 500) {
    return {
      oldSegments: [{ text: oldText, changed: true }],
      newSegments: [{ text: newText, changed: true }],
    };
  }

  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++)
      dp[i][j] = oldChars[i - 1] === newChars[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);

  // Backtrack to find common characters
  const oldMatch = new Set<number>();
  const newMatch = new Set<number>();
  let i = m, j = n;
  while (i > 0 && j > 0) {
    if (oldChars[i - 1] === newChars[j - 1]) {
      oldMatch.add(i - 1);
      newMatch.add(j - 1);
      i--; j--;
    } else if (dp[i - 1][j] >= dp[i][j - 1]) {
      i--;
    } else {
      j--;
    }
  }

  // Build segments
  const buildSegments = (chars: string[], matched: Set<number>) => {
    const segs: { text: string; changed: boolean }[] = [];
    let cur = '', curChanged = false;
    for (let k = 0; k < chars.length; k++) {
      const changed = !matched.has(k);
      if (changed !== curChanged && cur) {
        segs.push({ text: cur, changed: curChanged });
        cur = '';
      }
      cur += chars[k];
      curChanged = changed;
    }
    if (cur) segs.push({ text: cur, changed: curChanged });
    return segs;
  };

  return {
    oldSegments: buildSegments(oldChars, oldMatch),
    newSegments: buildSegments(newChars, newMatch),
  };
}

// ── Line content renderer with optional word-level highlights ──
function LineContent({
  content,
  type,
  pairedContent,
}: {
  content: string | null;
  type: DiffType;
  pairedContent?: string | null;
}) {
  if (content === null) return null;

  // Only highlight words if this is a changed line paired with another
  if ((type === 'removed' || type === 'added') && pairedContent != null) {
    const { oldSegments, newSegments } = highlightWords(
      type === 'removed' ? content : pairedContent,
      type === 'added' ? content : pairedContent,
    );
    const segments = type === 'removed' ? oldSegments : newSegments;
    return (
      <>
        {segments.map((seg, i) => (
          <span
            key={i}
            className={seg.changed ? (
              type === 'removed' ? 'bg-red-500/30 rounded-sm' : 'bg-green-500/30 rounded-sm'
            ) : ''}
          >
            {seg.text}
          </span>
        ))}
      </>
    );
  }

  return <>{content}</>;
}

// ── Main component ──
export default function CodeDiffViewer({ original, modified, filePath, lineNumber }: CodeDiffViewerProps) {
  const entries = computeDiff(original, modified);
  const rows = buildRows(entries);

  // Count changes
  const removedCount = entries.filter((e) => e.type === 'removed').length;
  const addedCount = entries.filter((e) => e.type === 'added').length;

  return (
    <div className="flex flex-col">
      {/* File header */}
      <div className="flex items-center justify-between px-3 py-2 bg-surface-dark border-b border-primary/10">
        <div className="flex items-center gap-2 text-sm">
          <span className="material-icons text-primary text-sm">description</span>
          <span className="font-mono text-text-secondary">{filePath}</span>
          {lineNumber != null && lineNumber > 0 && (
            <span className="text-text-faint text-xs">Line {lineNumber}</span>
          )}
        </div>
        <div className="flex items-center gap-3 text-xs font-mono">
          {removedCount > 0 && (
            <span className="text-red-400">−{removedCount}</span>
          )}
          {addedCount > 0 && (
            <span className="text-green-400">+{addedCount}</span>
          )}
        </div>
      </div>

      {/* Split diff table */}
      <div className="overflow-x-auto">
        <table className="w-full font-mono text-[13px] leading-6 border-collapse table-fixed">
          <colgroup>
            <col className="w-10" />
            <col className="w-5" />
            <col />
            <col className="w-10" />
            <col className="w-5" />
            <col />
          </colgroup>
          <tbody>
            {rows.map((row, idx) => (
              <tr key={idx} className="border-0">
                {/* ── Left side (original) ── */}
                <td
                  className={`text-right pr-2 pl-1 select-none border-r border-gray-700/30 ${
                    row.leftType === 'removed'
                      ? 'bg-red-900/25 text-red-300/70'
                      : row.leftContent === null
                        ? 'bg-surface-darker/60'
                        : 'text-text-faint/50'
                  }`}
                >
                  {row.leftNum ?? ''}
                </td>
                <td
                  className={`text-center select-none font-bold ${
                    row.leftType === 'removed'
                      ? 'bg-red-900/25 text-red-400'
                      : row.leftContent === null
                        ? 'bg-surface-darker/60'
                        : ''
                  }`}
                >
                  {row.leftType === 'removed' ? '−' : ''}
                </td>
                <td
                  className={`px-3 whitespace-pre-wrap break-all border-r border-gray-700/40 ${
                    row.leftType === 'removed'
                      ? 'bg-red-900/15 text-red-100'
                      : row.leftContent === null
                        ? 'bg-surface-darker/60'
                        : 'text-gray-300'
                  }`}
                >
                  <LineContent
                    content={row.leftContent}
                    type={row.leftType}
                    pairedContent={row.leftType === 'removed' ? row.rightContent : undefined}
                  />
                </td>

                {/* ── Right side (modified) ── */}
                <td
                  className={`text-right pr-2 pl-1 select-none border-r border-gray-700/30 ${
                    row.rightType === 'added'
                      ? 'bg-green-900/25 text-green-300/70'
                      : row.rightContent === null
                        ? 'bg-surface-darker/60'
                        : 'text-text-faint/50'
                  }`}
                >
                  {row.rightNum ?? ''}
                </td>
                <td
                  className={`text-center select-none font-bold ${
                    row.rightType === 'added'
                      ? 'bg-green-900/25 text-green-400'
                      : row.rightContent === null
                        ? 'bg-surface-darker/60'
                        : ''
                  }`}
                >
                  {row.rightType === 'added' ? '+' : ''}
                </td>
                <td
                  className={`px-3 whitespace-pre-wrap break-all ${
                    row.rightType === 'added'
                      ? 'bg-green-900/15 text-green-100'
                      : row.rightContent === null
                        ? 'bg-surface-darker/60'
                        : 'text-gray-300'
                  }`}
                >
                  <LineContent
                    content={row.rightContent}
                    type={row.rightType}
                    pairedContent={row.rightType === 'added' ? row.leftContent : undefined}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
