'use client';

import React from 'react';

interface FormattedTextProps {
  text: string;
  className?: string;
}

/** Lightweight markdown renderer for agent output text. */
export default function FormattedText({ text, className = '' }: FormattedTextProps) {
  const lines = text.split('\n');
  const elements: React.ReactNode[] = [];
  let listItems: React.ReactNode[] = [];
  let listType: 'ul' | 'ol' | null = null;

  const flushList = () => {
    if (listItems.length > 0 && listType) {
      const Tag = listType;
      elements.push(
        <Tag
          key={`list-${elements.length}`}
          className={`${listType === 'ul' ? 'list-disc' : 'list-decimal'} pl-4 space-y-0.5`}
        >
          {listItems}
        </Tag>,
      );
      listItems = [];
      listType = null;
    }
  };

  const formatInline = (str: string): React.ReactNode[] => {
    const parts: React.ReactNode[] = [];
    const regex = /\*\*(.+?)\*\*/g;
    let last = 0;
    let match;
    while ((match = regex.exec(str)) !== null) {
      if (match.index > last) parts.push(str.slice(last, match.index));
      parts.push(
        <strong key={match.index} className="text-text-primary font-semibold">
          {match[1]}
        </strong>,
      );
      last = regex.lastIndex;
    }
    if (last < str.length) parts.push(str.slice(last));
    return parts;
  };

  for (let i = 0; i < lines.length; i++) {
    const trimmed = lines[i].trim();
    if (!trimmed) { flushList(); continue; }

    const h4Match = trimmed.match(/^#{4,}\s+(.+)/);
    if (h4Match) {
      flushList();
      elements.push(
        <div key={i} className="text-xs font-semibold text-text-muted mt-2 mb-0.5">
          {formatInline(h4Match[1])}
        </div>,
      );
      continue;
    }

    const h3Match = trimmed.match(/^#{2,3}\s+(.+)/);
    if (h3Match) {
      flushList();
      elements.push(
        <div key={i} className="text-sm font-bold text-text-secondary mt-2.5 mb-1">
          {formatInline(h3Match[1])}
        </div>,
      );
      continue;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.+)/);
    if (ulMatch) {
      if (listType !== 'ul') flushList();
      listType = 'ul';
      listItems.push(<li key={i}>{formatInline(ulMatch[1])}</li>);
      continue;
    }

    const olMatch = trimmed.match(/^\d+[.)]\s+(.+)/);
    if (olMatch) {
      if (listType !== 'ol') flushList();
      listType = 'ol';
      listItems.push(<li key={i}>{formatInline(olMatch[1])}</li>);
      continue;
    }

    flushList();
    elements.push(
      <p key={i} className="leading-relaxed">{formatInline(trimmed)}</p>,
    );
  }
  flushList();

  return <div className={`space-y-1 ${className}`}>{elements}</div>;
}
