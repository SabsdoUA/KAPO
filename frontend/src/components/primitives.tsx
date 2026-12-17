import type { ReactNode } from 'react';
import { Glyph } from './Glyph';

export function PagePending({ children }: { children: string }) {
  return (
    <div data-page-pending role="status">
      <span className="sr-only">{children}</span>
      <div className="pending-lines" aria-hidden="true">
        <div className="skeleton placeholder-title" />
        <div className="skeleton placeholder-line" />
      </div>
    </div>
  );
}

export function StatusNotice({
  children,
  dismissLabel,
  onDismiss,
}: {
  children: ReactNode;
  dismissLabel: string;
  onDismiss: () => void;
}) {
  return (
    <div className="notice">
      <span role="status">{children}</span>
      <button
        type="button"
        className="icon-button"
        aria-label={dismissLabel}
        onClick={onDismiss}
      >
        <Glyph name="close" />
      </button>
    </div>
  );
}
