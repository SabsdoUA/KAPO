import { accountCsrf } from './api/accounts';
import { persist } from './storage';
import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { flushSync } from 'react-dom';
import {
  applyPresentation,
  readLocale,
  readTheme,
  type Locale,
} from '../locales';

export function usePresentation() {
  const [lang, setLang] = useState(readLocale);
  const [light, setLight] = useState(false);
  const requestedLocale = useRef(lang);
  const requestedTheme = useRef(light);
  const transition = useRef<ViewTransition | null>(null);

  const identity = useRef<string | null>(null);
  const version = useRef<number | undefined>(undefined);
  const csrf = useRef('');
  const pending = useRef(false);
  const generation = useRef(0);
  const writes = useRef(Promise.resolve());
  const [themeError, setThemeError] = useState(false);

  const restoreTheme = useCallback(
    (owner: string | null, theme: unknown, revision?: number) => {
      if (owner === identity.current && pending.current) return;
      if (
        owner &&
        owner === identity.current &&
        revision !== undefined &&
        version.current !== undefined &&
        revision < version.current
      )
        return;
      identity.current = owner;
      version.current = revision;
      csrf.current = accountCsrf();
      generation.current++;
      pending.current = false;
      setThemeError(false);
      const next = (owner ? theme : readTheme()) === 'light';
      transition.current?.skipTransition();
      transition.current = null;
      delete document.documentElement.dataset.themeReveal;
      requestedTheme.current = next;
      setLight(next);
    },
    [],
  );

  function saveTheme(next: boolean) {
    const theme = next ? 'light' : 'dark';
    const owner = identity.current;
    setThemeError(false);
    if (!owner) {
      persist('kapo.theme', theme);
      pending.current = readTheme() !== theme;
      setThemeError(pending.current);
      return;
    }
    const change = ++generation.current;
    pending.current = true;
    // Serialize toggles and read the current version shared with privacy settings.
    writes.current = writes.current
      .then(async () => {
        if (change !== generation.current) return;
        if (version.current === undefined) {
          const session = await fetch('/api/v1/me', { cache: 'no-store' });
          if (!session.ok) throw new Error();
          const user = await session.json();
          if (change !== generation.current) return;
          if ((user.id ?? user.email) !== owner) throw new Error();
          version.current = user.preferences.version;
        }
        if (csrf.current !== accountCsrf()) throw new Error();
        const result = await fetch('/api/v1/me/preferences', {
          method: 'PATCH',
          keepalive: true,
          headers: {
            'Content-Type': 'application/json',
            'If-Match': String(version.current),
            'X-CSRF-Token': csrf.current,
          },
          body: JSON.stringify({ theme }),
        });
        if (!result.ok) throw new Error();
        const saved = await result.json();
        if (identity.current === owner) version.current = saved.version;
        if (change === generation.current) pending.current = false;
      })
      .catch(() => {
        if (identity.current === owner) version.current = undefined;
        if (change === generation.current) setThemeError(true);
      });
  }

  useLayoutEffect(() => {
    applyPresentation(lang, light ? 'light' : 'dark');
  }, [lang, light]);

  function changeLanguage(locale: Locale) {
    if (requestedLocale.current === locale) return;
    requestedLocale.current = locale;
    transition.current?.skipTransition();
    transition.current = null;
    delete document.documentElement.dataset.themeReveal;
    setLight(requestedTheme.current);
    setLang(locale);
  }

  function changeTheme(next: boolean, origin: HTMLElement) {
    if (requestedTheme.current === next) return;
    saveTheme(next);
    requestedTheme.current = next;
    transition.current?.skipTransition();
    transition.current = null;
    delete document.documentElement.dataset.themeReveal;

    if (
      !document.startViewTransition ||
      !CSS.supports('clip-path', 'circle(10px at 10px 10px)') ||
      matchMedia('(prefers-reduced-motion: reduce)').matches ||
      document.visibilityState !== 'visible'
    ) {
      setLight(next);
      return;
    }

    const { left, top, width, height } = origin.getBoundingClientRect();
    const x = left + width / 2;
    const y = top + height / 2;
    const radius = Math.hypot(
      Math.max(x, innerWidth - x),
      Math.max(y, innerHeight - y),
    );
    const root = document.documentElement;
    root.dataset.themeReveal = '';
    const current: ViewTransition = document.startViewTransition(() => {
      if (transition.current === current) flushSync(() => setLight(next));
    });
    transition.current = current;
    void current.finished
      .catch(() => {})
      .then(() => {
        if (transition.current !== current) return;
        transition.current = null;
        delete root.dataset.themeReveal;
      });
    void current.ready
      .then(() => {
        if (transition.current !== current) return;
        root.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${radius}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: 240,
            easing: 'ease-out',
            pseudoElement: '::view-transition-new(root)',
          },
        );
      })
      .catch(() => current.skipTransition());
  }

  const themeNotice = themeError && (
    <div
      role="alert"
      style={{
        position: 'fixed',
        top: 8,
        left: '50%',
        transform: 'translateX(-50%)',
        zIndex: 9999,
        background: '#222',
        color: 'white',
        padding: 12,
      }}
    >
      {lang === 'sk' ? 'Tému sa nepodarilo uložiť.' : 'Could not save theme.'}{' '}
      <button type="button" onClick={() => saveTheme(requestedTheme.current)}>
        {lang === 'sk' ? 'Skúsiť znova' : 'Retry'}
      </button>
    </div>
  );
  return {
    lang,
    light,
    changeLanguage,
    changeTheme,
    restoreTheme,
    themeNotice,
  };
}

export function LanguageLabel({
  lang,
  sk,
  en,
}: {
  lang: Locale;
  sk: ReactNode;
  en: ReactNode;
}) {
  return (
    <span className="language-label">
      <span lang="sk" aria-hidden={lang !== 'sk'}>
        {sk}
      </span>
      <span lang="en" aria-hidden={lang !== 'en'}>
        {en}
      </span>
    </span>
  );
}

export function LanguageSwitch({
  className,
  flags,
  lang,
  label,
  onChange,
}: {
  className: string;
  flags: Record<Locale, string>;
  lang: Locale;
  label: string;
  onChange: (locale: Locale) => void;
}) {
  return (
    <div
      className={className + ' language-switch'}
      role="group"
      aria-label={label}
      data-locale={lang}
    >
      <button
        type="button"
        lang="sk"
        aria-label="slovenčina"
        aria-pressed={lang === 'sk'}
        onClick={() => onChange('sk')}
      >
        <img className="language-flag" src={flags.sk} alt="" />
        SK
      </button>
      <button
        type="button"
        lang="en"
        aria-label="English"
        aria-pressed={lang === 'en'}
        onClick={() => onChange('en')}
      >
        <img className="language-flag" src={flags.en} alt="" />
        EN
      </button>
    </div>
  );
}
