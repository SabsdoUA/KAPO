import { en, sk } from '../app/messages';
import { persist, recall } from '../app/storage';

export type Locale = 'sk' | 'en';
export type Theme = 'dark' | 'light';
const messages = { sk, en };

export function readLocale(): Locale {
  return recall('kapo.lang') === 'en' ? 'en' : 'sk';
}

export function readTheme(): Theme {
  return recall('kapo.theme') === 'light' ? 'light' : 'dark';
}

export function applyPresentation(locale: Locale, theme: Theme) {
  document.documentElement.lang = locale;
  document.documentElement.dataset.theme = theme;
  persist('kapo.lang', locale);
  persist('kapo.theme', theme);
}

export function messagesFor(locale: Locale) {
  return messages[locale];
}
