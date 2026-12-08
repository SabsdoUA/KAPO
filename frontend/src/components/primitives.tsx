import type { ReactNode } from 'react';
import { Glyph } from './Glyph';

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
