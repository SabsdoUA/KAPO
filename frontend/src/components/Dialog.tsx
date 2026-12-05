import { useEffect, useRef, type ReactNode } from 'react';

/**
 * A modal dialog on the native <dialog> element. Render it while it should
 * be open: it opens on mount, asks to close on Escape or a backdrop click
 * through `onClose`, and returns focus to the element that opened it.
 * Pass `dismissible={false}` while an action inside it is running.
 */
export function Dialog({
  onClose,
  dismissible = true,
  wide,
  labelledBy,
  describedBy,
  label,
  children,
}: {
  onClose: () => void;
  dismissible?: boolean;
  wide?: boolean;
  labelledBy?: string;
  describedBy?: string;
  label?: string;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    const opener = document.activeElement;
    if (!node.open) node.showModal();
    return () => {
      if (node.open) node.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      className={wide ? 'dialog dialog-wide' : 'dialog'}
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      aria-label={label}
      onCancel={(event) => {
        event.preventDefault();
        if (dismissible) onClose();
      }}
      onClick={(event) => {
        // Only a press on the backdrop itself, not on the dialog's padding.
        const box = dialog.current?.getBoundingClientRect();
        if (
          dismissible &&
          box &&
          event.target === dialog.current &&
          (event.clientX < box.left ||
            event.clientX > box.right ||
            event.clientY < box.top ||
            event.clientY > box.bottom)
        )
          onClose();
      }}
    >
      {children}
    </dialog>
  );
}
