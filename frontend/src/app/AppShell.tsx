import type { ReactNode } from 'react';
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
  return (
    <div className="shell">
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
      <main key={routeKey} id="main-content" tabIndex={0}>
        {children}
      </main>
      {assistant}
      {notice}
    </div>
  );
}
