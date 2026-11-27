import type { ComponentPropsWithoutRef, ReactNode } from 'react';

export function Button({
  type = 'button',
  ...props
}: ComponentPropsWithoutRef<'button'>) {
  return <button type={type} {...props} />;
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
      <Button aria-label={dismissLabel} onClick={onDismiss}>
        ×
      </Button>
    </div>
  );
}
