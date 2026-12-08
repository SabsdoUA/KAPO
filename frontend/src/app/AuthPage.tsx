import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { languages, type Lang } from './HomeChrome';
import { useSegmentMarker } from './motion';
import { pendingNewListing } from './newListingShortcut';
import {
  accountGooglePath,
  sendAccountCommand,
  type AccountCommand,
} from './api/accounts';
import { authPaths } from './authPaths';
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
  art: '/auth/imgKapaZrkadlenaIlustracia.webp',
  google: '/auth/imgOficialneLogoGoogle.png',
  sk: '/auth/imgFlagSlovakia.svg',
  en: '/auth/imgFlagUnitedKingdom.svg',
  dark: '/auth/imgFrame.svg',
  light: '/auth/imgFrame1.svg',
  eye: '/auth/imgIkonaViditelnostHesla.svg',
};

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
  setLight: (value: boolean, origin?: Element | null) => void;
}) {
  const t = copy[lang];
  const registration = mode === 'register';
  const standard = mode === 'login' || registration;
  const sk = lang === 'sk';
  const languageGroup = useRef<HTMLDivElement>(null);
  const themeGroup = useRef<HTMLDivElement>(null);
  useSegmentMarker(languageGroup, lang);
  useSegmentMarker(themeGroup, light);
  const titles = {
    login: t.login,
    register: t.register,
    recovery: sk ? 'Obnovenie účtu' : 'Recover your account',
    verify: sk ? 'Overenie e-mailu' : 'Verify your email',
    reset: sk ? 'Nastavenie nového hesla' : 'Set a new password',
    link: sk ? 'Prepojenie účtu Google' : 'Link your Google account',
  };
  const [visible, setVisible] = useState(false);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [authMode, setAuthMode] = useState<'loading' | 'ready' | 'error'>(
    'loading',
  );
  const [authAttempt, setAuthAttempt] = useState(0);
  const checkingAuth = authMode === 'loading';
  const authReady = authMode === 'ready';
  const [token] = useState(
    () => new URLSearchParams(location.hash.slice(1)).get('token') ?? '',
  );
  const authError = new URLSearchParams(window.location.search).get('error');
  const next = new URLSearchParams(window.location.search).get('next');
  const checkoutListing =
    new URLSearchParams(window.location.search).get('listing') ?? '';
  const loginDestination =
    next === 'new-listing'
      ? pendingNewListing()
      : next === 'my-listings'
        ? '/my-listings'
        : next === 'checkout' &&
            /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
              checkoutListing,
            )
          ? '/checkout/' + checkoutListing.toLowerCase()
          : next === 'listing' &&
              /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
                checkoutListing,
              )
            ? '/listings/' + checkoutListing.toLowerCase()
            : next === 'messages'
              ? '/messages'
              : next === 'purchases'
                ? '/purchases'
                : '/';
  const errorMessage =
    authError === 'ownership'
      ? lang === 'sk'
        ? 'Použi pôvodný spôsob prihlásenia do účtu.'
        : 'Use the original sign-in method for this account.'
      : authError === 'google-unavailable'
        ? lang === 'sk'
          ? 'Prihlásenie cez Google je momentálne nedostupné.'
          : 'Google sign-in is currently unavailable.'
        : lang === 'sk'
          ? 'Prihlásenie cez Google sa nepodarilo. Skús znova.'
          : 'Google sign-in did not finish. Please try again.';

  useEffect(() => {
    const previous = document.title;
    document.title = titles[mode] + ' · KAPO';
    return () => {
      document.title = previous;
    };
  }, [mode, titles[mode]]);

  useEffect(() => {
    const controller = new AbortController();
    const options: RequestInit = {
      cache: 'no-store',
      signal: controller.signal,
    };
    async function checkAuth() {
      try {
        const identity = await fetch('/api/v1/me', options);
        if (controller.signal.aborted) return;
        setAuthMode(identity.ok || identity.status === 401 ? 'ready' : 'error');
      } catch {
        if (!controller.signal.aborted) setAuthMode('error');
      }
    }
    void checkAuth();
    return () => controller.abort();
  }, [authAttempt]);

  function unavailable(label: string) {
    setNotice(label + '. ' + t.unavailable);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authReady) return;
    if (mode === 'link' || busy) return;
    const fields = new FormData(event.currentTarget);
    const email = String(fields.get('email') ?? '');
    const password = String(fields.get('password') ?? '');
    const commands: Record<Exclude<typeof mode, 'link'>, AccountCommand> = {
      login: 'login',
      register: 'register',
      recovery: 'recovery',
      verify: 'verify-email',
      reset: 'reset-password',
    };
    const payload =
      mode === 'verify'
        ? { token }
        : mode === 'reset'
          ? { token, new_password: password }
          : mode === 'recovery'
            ? { email }
            : registration
              ? { email, password, locale: lang }
              : { email, password };
    setBusy(true);
    setNotice('');
    try {
      const response = await sendAccountCommand(
        commands[mode],
        Object.fromEntries(
          Object.entries(payload).filter(([, value]) => value !== undefined),
        ),
      );
      if (response.status === 429) {
        setNotice(
          sk
            ? 'Príliš veľa pokusov. Skús to znova o 15 minút.'
            : 'Too many attempts. Try again in 15 minutes.',
        );
      } else if (response.status >= 500) {
        setNotice(
          sk
            ? 'Služba účtov je dočasne nedostupná. Skús to znova o chvíľu.'
            : 'The account service is temporarily unavailable. Try again in a moment.',
        );
      } else if (!response.ok) {
        setNotice(
          mode === 'login'
            ? sk
              ? 'Prihlásenie sa nepodarilo. Skontroluj údaje alebo obnov heslo.'
              : 'Could not sign in. Check your details or reset your password.'
            : sk
              ? 'Požiadavku sa nepodarilo dokončiť. Skús znova.'
              : 'Could not complete the request. Try again.',
        );
      } else if (mode === 'login') {
        location.assign(next === 'link' ? authPaths.link : loginDestination);
      } else if (mode === 'register' || mode === 'recovery') {
        setNotice(
          sk
            ? 'Ak požiadavku môžeme vybaviť, pošleme ti e-mail.'
            : 'If we can complete your request, we’ll email you.',
        );
      } else {
        window.history.replaceState(
          null,
          '',
          location.pathname + location.search,
        );
        setNotice(
          sk ? 'Hotovo. Môžeš sa prihlásiť.' : 'Done. You can now sign in.',
        );
      }
    } catch {
      setNotice(
        sk
          ? 'Pripojenie zlyhalo. Skús znova.'
          : 'Connection failed. Try again.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <aside className="auth-art">
        <img src={assets.art} alt="" />
        <div>
          <Link
            className="auth-brand"
            aria-label="KAPO"
            to="/"
            state={{ showHomeCatalog: true }}
          >
            kapo.
          </Link>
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
            <div
              ref={languageGroup}
              className="auth-switch"
              role="group"
              aria-label={t.language}
            >
              {languages.map(([code, name]) => (
                <button
                  key={code}
                  type="button"
                  lang={code}
                  aria-pressed={lang === code}
                  onClick={() => setLang(code)}
                >
                  <img src={assets[code]} alt="" /> {name}
                </button>
              ))}
            </div>
            <div
              ref={themeGroup}
              data-theme-toggle
              className="auth-switch"
              role="group"
              aria-label={t.theme}
            >
              <button
                type="button"
                aria-pressed={!light}
                onClick={(event) => setLight(false, event.currentTarget)}
              >
                <img src={assets.dark} alt="" /> {t.dark}
              </button>
              <button
                type="button"
                aria-pressed={light}
                onClick={(event) => setLight(true, event.currentTarget)}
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
          <h1>
            {standard ? (registration ? t.join : t.welcome) : titles[mode]}
          </h1>
          {(standard || mode === 'link') && (
            <button
              className="auth-google"
              type="button"
              disabled={!authReady}
              onClick={() =>
                window.location.assign(
                  accountGooglePath(
                    mode === 'link' ? 'link' : 'login',
                    loginDestination,
                  ),
                )
              }
            >
              <img src={assets.google} width={24} height={24} alt="" />
              {t.google}
            </button>
          )}
          {authReady && mode === 'login' && authError === 'ownership' && (
            <Link to={authPaths.login + '?next=link'}>{titles.link}</Link>
          )}
          {mode === 'link' && (
            <Link to={authPaths.login + '?next=link'}>{t.signIn}</Link>
          )}
          {standard && (
            <>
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
                  <Link className="auth-forgot" to={authPaths.recovery}>
                    {t.forgot}
                  </Link>
                )}
                <button
                  className="auth-submit"
                  type="submit"
                  disabled={busy || !authReady}
                  aria-busy={busy}
                >
                  {registration ? t.create : t.signIn}
                </button>
              </form>
            </>
          )}
          {!standard && mode !== 'link' && (
            <form method="post" onSubmit={submit} className="auth-form">
              {mode === 'recovery' && (
                <>
                  <label htmlFor="auth-email">{t.email}</label>
                  <input
                    id="auth-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                  />
                </>
              )}
              {mode === 'reset' && (
                <>
                  <label htmlFor="auth-password">{t.password}</label>
                  <input
                    id="auth-password"
                    name="password"
                    type="password"
                    autoComplete="new-password"
                    minLength={12}
                    maxLength={256}
                    required
                  />
                  <p className="auth-hint">{t.passwordHint}</p>
                </>
              )}
              {(mode === 'verify' || mode === 'reset') && !token && (
                <Link to={authPaths.recovery}>{titles.recovery}</Link>
              )}
              <button
                className="auth-submit"
                type="submit"
                disabled={busy || !authReady || (mode !== 'recovery' && !token)}
                aria-busy={busy}
              >
                {titles[mode]}
              </button>
            </form>
          )}
          {registration && (
            <p className="auth-hint">
              {t.consent[0]}
              <br />
              {t.consent[1]}
            </p>
          )}
          <p className="auth-hint" role="status">
            {notice ||
              (checkingAuth &&
                (sk
                  ? 'Overujem dostupnosť prihlásenia…'
                  : 'Checking sign-in availability…')) ||
              (authMode === 'error' &&
                (sk
                  ? 'Prihlásenie sa nepodarilo načítať.'
                  : 'Could not load sign-in.')) ||
              (authError && errorMessage)}
          </p>
          {authMode === 'error' && (
            <button
              type="button"
              onClick={() => {
                setAuthMode('loading');
                setAuthAttempt((attempt) => attempt + 1);
              }}
            >
              {sk ? 'Skúsiť znova' : 'Retry'}
            </button>
          )}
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
