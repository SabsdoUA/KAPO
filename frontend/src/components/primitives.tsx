import type { ReactNode } from 'react';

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
      <button type="button" aria-label={dismissLabel} onClick={onDismiss}>
        ×
      </button>
    </div>
  );
}
