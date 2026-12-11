import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { flushSync } from 'react-dom';
import {
  applyPresentation,
  readLocale,
  readTheme,
  type Locale,
} from '../locales';

export function usePresentation() {
  const [lang, setLang] = useState(readLocale);
  const [light, setLight] = useState(() => readTheme() === 'light');
  const requestedLocale = useRef(lang);
  const requestedTheme = useRef(light);
  const transition = useRef<ViewTransition | null>(null);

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

  return { lang, light, changeLanguage, changeTheme };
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
