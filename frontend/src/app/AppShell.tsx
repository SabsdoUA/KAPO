import { Fragment, type ReactNode } from 'react';
import type { Locale } from '../locales';

export function AppShell({
  sidebar,
  assistant,
  routeKey,
  locale,
  notice,
  children,
}: {
  sidebar: ReactNode;
  assistant: ReactNode;
  routeKey: string;
  locale: Locale;
  notice: ReactNode;
  children: ReactNode;
}) {
  const isHome = routeKey === '/';
  const isSeller = routeKey === '/sell' || routeKey.startsWith('/my-listings');
  const isChat = routeKey === '/messages' || routeKey.startsWith('/messages/');
  const assistantPane = <Fragment key="assistant">{assistant}</Fragment>;
  const main = (
    <main key={routeKey} id="main-content" tabIndex={0}>
      {children}
    </main>
  );
  return (
    <div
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
