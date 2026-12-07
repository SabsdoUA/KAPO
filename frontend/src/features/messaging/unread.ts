import { useEffect, useState } from 'react';

/** Messages pages announce the current unread total with this event. */
export const UNREAD_EVENT = 'kapo:unread-messages';
const POLL_MS = 30000;

/** Unread direct and KAPO chat messages for the signed-in account. */
export function useUnreadMessages(enabled: boolean) {
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let stopped = false;
    const run = () => {
      if (document.visibilityState !== 'visible') return;
      fetch('/api/v1/conversations', {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
        cache: 'no-store',
      })
        .then((response) => (response.ok ? response.json() : null))
        .then((body: { unread_total?: unknown } | null) => {
          if (!stopped && typeof body?.unread_total === 'number')
            setCount(body.unread_total);
        })
        .catch(() => undefined);
    };
    const announced = (event: Event) => {
      const total = (event as CustomEvent<unknown>).detail;
      if (typeof total === 'number') setCount(total);
    };
    run();
    const timer = window.setInterval(run, POLL_MS);
    window.addEventListener('focus', run);
    window.addEventListener(UNREAD_EVENT, announced);
    return () => {
      stopped = true;
      window.clearInterval(timer);
      window.removeEventListener('focus', run);
      window.removeEventListener(UNREAD_EVENT, announced);
    };
  }, [enabled]);
  return enabled ? count : 0;
}
