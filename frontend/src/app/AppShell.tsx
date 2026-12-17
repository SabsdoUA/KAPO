import { Fragment, useLayoutEffect, useRef, type ReactNode } from 'react';
import type { Locale } from '../locales';

export function AppShell({
  sidebar,
  assistant,
  pathname,
  locale,
  notice,
  children,
}: {
  sidebar: ReactNode;
  assistant: ReactNode;
  pathname: string;
  locale: Locale;
  notice: ReactNode;
  children: ReactNode;
}) {
  // The scrollport survives navigation. Query-only changes keep its position.
  const content = useRef<HTMLElement>(null);
  const previousPath = useRef(pathname);
  useLayoutEffect(() => {
    // Let the browser restore scroll on reload without forcing initial layout.
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    content.current?.scrollTo(0, 0);
  }, [pathname]);
  const isHome = pathname === '/';
  const isSeller = pathname === '/sell' || pathname.startsWith('/my-listings');
  const isChat = pathname === '/messages' || pathname.startsWith('/messages/');
  const assistantPane = <Fragment key="assistant">{assistant}</Fragment>;
  const main = (
    <main ref={content} key="main" id="main-content" tabIndex={0}>
      {children}
    </main>
  );
  return (
    <div
      data-form-route={
        pathname === '/profile' || pathname === '/sell' || undefined
      }
      className={
        isHome
          ? 'shell shell-home'
          : isSeller
            ? 'shell shell-seller'
            : isChat
              ? 'shell shell-chat'
              : 'shell'
      }
    >
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          const main = document.getElementById('main-content');
          if (main) {
            event.preventDefault();
            main.focus();
          }
        }}
      >
        {locale === 'sk' ? 'Preskočiť na obsah' : 'Skip to content'}
      </a>
      {sidebar}
      {isHome ? [assistantPane, main] : [main, assistantPane]}
      {notice}
    </div>
  );
}
