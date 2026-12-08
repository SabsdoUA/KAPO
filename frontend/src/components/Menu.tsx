import {
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from 'react';

/**
 * A button that opens a menu of actions. Opening focuses the first item;
 * arrow keys, Home and End move between items; Escape closes and returns
 * focus to the button; Tab or a pointer press outside closes it. The menu
 * opens upward when there is not enough room below. The parent element
 * positions both (it should be `position: relative`).
 */
export function MenuButton({
  label,
  title,
  className = 'icon-button',
  disabled,
  icon,
  menuLabel,
  onOpenChange,
  children,
}: {
  label: string;
  title?: string;
  className?: string;
  disabled?: boolean;
  icon: ReactNode;
  menuLabel?: string;
  onOpenChange?: (open: boolean) => void;
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpenState] = useState(false);
  const [above, setAbove] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  function setOpen(next: boolean) {
    setOpenState(next);
    onOpenChange?.(next);
  }

  useLayoutEffect(() => {
    if (!open) return;
    const bounds = trigger.current?.getBoundingClientRect();
    setAbove(!!bounds && window.innerHeight - bounds.bottom < 180);
    list.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    function outside(event: PointerEvent) {
      const target = event.target as Node;
      if (
        !list.current?.contains(target) &&
        !trigger.current?.contains(target)
      ) {
        setOpenState(false);
        onOpenChange?.(false);
      }
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open, onOpenChange]);

  function onKey(event: KeyboardEvent<HTMLDivElement>) {
    const items = [
      ...(list.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ??
        []),
    ];
    const index = items.indexOf(document.activeElement as HTMLElement);
    const move = (to: number) =>
      items[(to + items.length) % items.length]?.focus();
    if (event.key === 'ArrowDown') move(index + 1);
    else if (event.key === 'ArrowUp') move(index - 1);
    else if (event.key === 'Home') move(0);
    else if (event.key === 'End') move(items.length - 1);
    else if (event.key === 'Escape' || event.key === 'Tab') {
      setOpen(false);
      if (event.key === 'Escape') {
        event.preventDefault();
        trigger.current?.focus();
      }
      return;
    } else return;
    event.preventDefault();
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        className={className}
        aria-label={label}
        title={title}
        aria-haspopup="menu"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen(!open)}
      >
        {icon}
      </button>
      {open && (
        <div
          ref={list}
          role="menu"
          aria-label={menuLabel ?? label}
          className="menu"
          data-placement={above ? 'above' : 'below'}
          onKeyDown={onKey}
        >
          {children(() => {
            // Focus returns to the button first, so a dialog opened by the
            // chosen item can hand focus back to it when it closes.
            setOpen(false);
            trigger.current?.focus();
          })}
        </div>
      )}
    </>
  );
}
