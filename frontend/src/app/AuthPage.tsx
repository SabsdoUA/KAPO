import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import type { Lang } from './HomeChrome';
import './auth.css';

const copy = {
  sk: {
    back: 'Späť na ponuky',
    tagline: ['Tvoje miesto.', 'Tvoje nové objavy.'],
    login: 'Prihlásenie',
    register: 'Registrácia',
    welcome: 'Vitaj späť.',
    join: 'Vitaj v KAPO.',
    google: 'Pokračovať cez Google',
    divider: 'alebo e-mailom',
    email: 'E-mail',
    example: 'tvoj@email.sk',
    password: 'Heslo',
    enterPassword: 'Zadaj heslo',
    showPassword: 'Zobraziť heslo',
    hidePassword: 'Skryť heslo',
    passwordHint: 'Použi aspoň 12 znakov.',
    forgot: 'Zabudol/-la si heslo?',
    signIn: 'Prihlásiť sa',
    create: 'Vytvoriť účet',
    consent: [
      'Vytvorením účtu súhlasíš s podmienkami používania.',
      'Ako chránime tvoje údaje, nájdeš v zásadách súkromia.',
    ],
    help: 'Potrebuješ pomoc?',
    privacy: 'Súkromie',
    dark: 'Tmavá',
    light: 'Svetlá',
    language: 'Jazyk',
    theme: 'Téma',
    account: 'Účet',
    unavailable: 'Táto funkcia ešte nie je dostupná v lokálnej Alpha verzii.',
  },
  en: {
    back: 'Back to listings',
    tagline: ['Your place.', 'Your new discoveries.'],
    login: 'Sign in',
    register: 'Register',
    welcome: 'Welcome back.',
    join: 'Welcome to KAPO.',
    google: 'Continue with Google',
    divider: 'or use email',
    email: 'Email',
    example: 'your@email.com',
    password: 'Password',
    enterPassword: 'Enter your password',
    showPassword: 'Show password',
    hidePassword: 'Hide password',
    passwordHint: 'Use at least 12 characters.',
    forgot: 'Forgot your password?',
    signIn: 'Sign in',
    create: 'Create account',
    consent: [
      'By creating an account, you agree to the terms of use.',
      'See our privacy policy to learn how we protect your data.',
    ],
    help: 'Need help?',
    privacy: 'Privacy',
    dark: 'Dark',
    light: 'Light',
    language: 'Language',
    theme: 'Theme',
    account: 'Account',
    unavailable: 'This feature is currently unavailable in the local Alpha.',
  },
};

const assets = {
  art: '/auth/imgKapaZrkadlenaIlustracia.png',
  google: '/auth/imgOficialneLogoGoogle.png',
  sk: '/auth/imgFlagSlovakia.svg',
  en: '/auth/imgFlagUnitedKingdom.svg',
  dark: '/auth/imgFrame.svg',
  light: '/auth/imgFrame1.svg',
  eye: '/auth/imgIkonaViditelnostHesla.svg',
};

export const authPaths = { login: '/sign-in', register: '/sign-up' } as const;

export function AuthPage({
  mode,
  lang,
  light,
  setLang,
  setLight,
}: {
  mode: keyof typeof authPaths;
  lang: Lang;
  light: boolean;
  setLang: (value: Lang) => void;
  setLight: (value: boolean) => void;
}) {
  const t = copy[lang];
  const registration = mode === 'register';
  const [visible, setVisible] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const previous = document.title;
    document.title = t[mode] + ' · KAPO';
    return () => {
      document.title = previous;
    };
  }, [mode, t]);

  function unavailable(label: string) {
    setNotice(label + '. ' + t.unavailable);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    unavailable(t[mode]);
  }

  return (
    <div className="auth-page">
      <aside className="auth-art">
        <img src={assets.art} alt="" />
        <div>
          <p className="auth-brand">kapo.</p>
          <p className="auth-tagline">
            {t.tagline[0]}
            <br />
            {t.tagline[1]}
          </p>
        </div>
      </aside>
      <main className="auth-main">
        <header className="auth-header">
          <Link to="/">
            <span aria-hidden="true">← </span>
            {t.back}
          </Link>
          <div className="auth-preferences">
            <div className="auth-switch" role="group" aria-label={t.language}>
              <button
                type="button"
                aria-pressed={lang === 'sk'}
                onClick={() => setLang('sk')}
              >
                <img src={assets.sk} alt="" /> SK
              </button>
              <button
                type="button"
                aria-pressed={lang === 'en'}
                onClick={() => setLang('en')}
              >
                <img src={assets.en} alt="" /> EN
              </button>
            </div>
            <div className="auth-switch" role="group" aria-label={t.theme}>
              <button
                type="button"
                aria-pressed={!light}
                onClick={() => setLight(false)}
              >
                <img src={assets.dark} alt="" /> {t.dark}
              </button>
              <button
                type="button"
                aria-pressed={light}
                onClick={() => setLight(true)}
              >
                <img src={assets.light} alt="" /> {t.light}
              </button>
            </div>
          </div>
        </header>
        <div className="auth-content">
          <nav className="auth-tabs" aria-label={t.account}>
            <Link
              to={authPaths.login}
              aria-current={!registration ? 'page' : undefined}
            >
              {t.login}
            </Link>
            <Link
              to={authPaths.register}
              aria-current={registration ? 'page' : undefined}
            >
              {t.register}
            </Link>
          </nav>
          <h1>{registration ? t.join : t.welcome}</h1>
          <button
            className="auth-google"
            type="button"
            onClick={() => unavailable(t.google)}
          >
            <img src={assets.google} width={24} height={24} alt="" />
            {t.google}
          </button>
          <p className="auth-divider">{t.divider}</p>
          <form method="post" onSubmit={submit} className="auth-form">
            <label htmlFor="auth-email">{t.email}</label>
            <input
              id="auth-email"
              type="email"
              name="email"
              autoComplete="email"
              placeholder={t.example}
              required
            />
            <label htmlFor="auth-password">{t.password}</label>
            <div className="auth-password">
              <input
                id="auth-password"
                name="password"
                type={visible ? 'text' : 'password'}
                autoComplete={
                  registration ? 'new-password' : 'current-password'
                }
                placeholder={t.enterPassword}
                minLength={registration ? 12 : undefined}
                aria-describedby={
                  registration ? 'auth-password-hint' : undefined
                }
                required
              />
              <button
                type="button"
                aria-label={visible ? t.hidePassword : t.showPassword}
                onClick={() => setVisible(!visible)}
              >
                <img src={assets.eye} alt="" />
              </button>
            </div>
            {registration ? (
              <p id="auth-password-hint" className="auth-hint">
                {t.passwordHint}
              </p>
            ) : (
              <button
                className="auth-forgot"
                type="button"
                onClick={() => unavailable(t.forgot)}
              >
                {t.forgot}
              </button>
            )}
            <button className="auth-submit" type="submit">
              {registration ? t.create : t.signIn}
            </button>
          </form>
          {registration && (
            <p className="auth-hint">
              {t.consent[0]}
              <br />
              {t.consent[1]}
            </p>
          )}
          <p className="auth-hint" role="status">
            {notice}
          </p>
        </div>
        <footer className="auth-footer">
          <button type="button" onClick={() => unavailable(t.help)}>
            {t.help}
          </button>
          <button type="button" onClick={() => unavailable(t.privacy)}>
            {t.privacy}
          </button>
        </footer>
      </main>
    </div>
  );
}
