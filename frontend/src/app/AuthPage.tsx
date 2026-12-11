import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import type { Lang } from './HomeChrome';
import { pendingNewListing } from './newListingShortcut';
import {
  accountGooglePath,
  sendAccountCommand,
  type AccountCommand,
} from './api/accounts';
import { authPaths } from './authPaths';
import { LanguageLabel, LanguageSwitch } from './presentation';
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
  setLight: (value: boolean, origin: HTMLElement) => void;
}) {
  const t = copy[lang];
  const registration = mode === 'register';
  const standard = mode === 'login' || registration;
  const sk = lang === 'sk';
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
  // The address the last verification or recovery email went to.
  const [sentTo, setSentTo] = useState('');
  // A verification or reset link that was used up, or the action it completed.
  const [outcome, setOutcome] = useState<'' | 'invalid' | 'done'>('');
  const recoveryMail = mode === 'recovery' || mode === 'reset';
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
      } else if (
        response.status === 400 &&
        (mode === 'verify' || mode === 'reset')
      ) {
        setOutcome('invalid');
      } else if (response.status === 422 && mode === 'reset') {
        setNotice(
          sk
            ? 'Heslo musí mať 12 až 256 znakov.'
            : 'Use a password between 12 and 256 characters.',
        );
      } else if (!response.ok) {
        setNotice(
          mode === 'login'
            ? sk
              ? 'Prihlásenie sa nepodarilo. Skontroluj údaje alebo obnov heslo. Nový účet najprv potvrď odkazom z e-mailu.'
              : 'Could not sign in. Check your details or reset your password. Verify a new account with the emailed link first.'
            : sk
              ? 'Požiadavku sa nepodarilo dokončiť. Skús znova.'
              : 'Could not complete the request. Try again.',
        );
      } else if (mode === 'login') {
        location.assign(next === 'link' ? authPaths.link : loginDestination);
      } else if (mode === 'register' || mode === 'recovery') {
        setSentTo(email);
      } else {
        window.history.replaceState(
          null,
          '',
          location.pathname + location.search,
        );
        setOutcome('done');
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

  async function sendAgain(email: string) {
    if (busy || !email) return;
    setBusy(true);
    setNotice('');
    try {
      const response = await sendAccountCommand(
        recoveryMail ? 'recovery' : 'verify-email/resend',
        { email },
      );
      if (response.ok) {
        setSentTo(email);
        setNotice(sk ? 'Poslali sme nový e-mail.' : 'We sent a new email.');
      } else {
        setNotice(
          response.status === 429
            ? sk
              ? 'Príliš veľa pokusov. Skús to znova o 15 minút.'
              : 'Too many attempts. Try again in 15 minutes.'
            : sk
              ? 'E-mail sa nepodarilo vyžiadať. Skús znova o chvíľu.'
              : 'Could not request the email. Try again in a moment.',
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

  const sentCopy = recoveryMail
    ? sk
      ? [
          'Ak k adrese existuje účet, poslali sme na ňu odkaz na nové heslo:',
          'Odkaz platí 1 hodinu a dá sa použiť iba raz. Po zmene hesla ťa odhlásime zo všetkých zariadení.',
          'Ak odkaz vypršal alebo už bol použitý, pošli si nový.',
        ]
      : [
          'If an account uses this address, we sent a link to set a new password to:',
          'The link is valid for 1 hour and works once. After the change, we’ll sign you out on every device.',
          'If the link has expired or was already used, send a new one.',
        ]
    : sk
      ? [
          'Potvrdzovací odkaz posielame na adresu:',
          'Odkaz platí 24 hodín a dá sa použiť iba raz. Po potvrdení sa prihlásiš heslom.',
          'Ak odkaz vypršal alebo už bol použitý a e-mail ešte nie je potvrdený, pošli si nový. Ak už potvrdený je, jednoducho sa prihlás.',
        ]
      : [
          'We’re sending a verification link to:',
          'The link is valid for 24 hours and works once. After verifying, sign in with your password.',
          'If the link has expired or was already used and your email isn’t verified yet, send a new one. If it’s verified, just sign in.',
        ];
  const sentPanel = sentTo && (
    <div className="auth-sent" aria-live="polite">
      <p>
        {sentCopy[0]} <strong>{sentTo}</strong>
      </p>
      <p className="auth-hint">{sentCopy[1]}</p>
      <p className="auth-hint">
        {sk
          ? 'Nič neprišlo do pár minút? Pozri priečinok spam. '
          : 'Nothing after a few minutes? Check your spam folder. '}
        {sentCopy[2]}
      </p>
      <button
        className="auth-secondary"
        type="button"
        disabled={busy || !authReady}
        aria-busy={busy}
        onClick={() => void sendAgain(sentTo)}
      >
        {sk ? 'Poslať e-mail znova' : 'Send the email again'}
      </button>
      <button
        className="auth-link-button"
        type="button"
        onClick={() => {
          setSentTo('');
          setNotice('');
        }}
      >
        {sk ? 'Použiť inú adresu' : 'Use a different address'}
      </button>
    </div>
  );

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
            <LanguageSwitch
              className="auth-switch"
              flags={{
                sk: '/auth/imgFlagSlovakia.svg',
                en: '/auth/imgFlagUnitedKingdom.svg',
              }}
              lang={lang}
              label={t.language}
              onChange={setLang}
            />
            <div
              className="auth-switch theme-preference"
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
            {standard ? (
              <LanguageLabel
                lang={lang}
                sk={registration ? copy.sk.join : copy.sk.welcome}
                en={registration ? copy.en.join : copy.en.welcome}
              />
            ) : (
              titles[mode]
            )}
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
          {registration && sentPanel}
          {standard && !(registration && sentTo) && (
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
          {mode === 'recovery' && sentPanel}
          {outcome === 'done' && (
            <div className="auth-sent" aria-live="polite">
              <p>
                {mode === 'verify'
                  ? sk
                    ? 'E-mail je potvrdený. Teraz sa môžeš prihlásiť heslom.'
                    : 'Your email is verified. You can now sign in with your password.'
                  : sk
                    ? 'Heslo je zmenené a odhlásili sme ťa zo všetkých zariadení. Prihlás sa novým heslom.'
                    : 'Your password is changed and you’re signed out on every device. Sign in with the new password.'}
              </p>
              <Link className="auth-submit" to={authPaths.login}>
                {t.signIn}
              </Link>
            </div>
          )}
          {(mode === 'verify' || mode === 'reset') &&
            !outcome &&
            !token &&
            !sentTo && (
              <p className="auth-hint">
                {sk
                  ? 'Otvor odkaz z e-mailu, ktorý sme ti poslali.'
                  : 'Open the link from the email we sent you.'}
              </p>
            )}
          {outcome === 'invalid' && !sentTo && (
            <p className="auth-hint">
              {mode === 'verify'
                ? sk
                  ? 'Tento odkaz je neplatný, vypršal alebo už bol použitý. Ak si e-mail už potvrdil/-a, prihlás sa. Inak si nechaj poslať nový odkaz.'
                  : 'This link is invalid, has expired or was already used. If you already verified your email, sign in. Otherwise, request a new link.'
                : sk
                  ? 'Tento odkaz je neplatný, vypršal alebo už bol použitý. Požiadaj o nový odkaz na obnovenie hesla.'
                  : 'This link is invalid, has expired or was already used. Request a new password reset link.'}
            </p>
          )}
          {mode === 'reset' && (outcome === 'invalid' || !token) && (
            <Link className="auth-secondary" to={authPaths.recovery}>
              {sk ? 'Poslať nový odkaz' : 'Send a new link'}
            </Link>
          )}
          {mode === 'verify' && (outcome === 'invalid' || !token) && (
            <>
              {sentPanel}
              {!sentTo && (
                <form
                  method="post"
                  className="auth-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void sendAgain(
                      String(new FormData(event.currentTarget).get('email')),
                    );
                  }}
                >
                  <label htmlFor="auth-email">{t.email}</label>
                  <input
                    id="auth-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                  />
                  <button
                    className="auth-submit"
                    type="submit"
                    disabled={busy || !authReady}
                    aria-busy={busy}
                  >
                    {sk ? 'Poslať nový odkaz' : 'Send a new link'}
                  </button>
                </form>
              )}
            </>
          )}
          {((mode === 'recovery' && !sentTo) ||
            ((mode === 'verify' || mode === 'reset') && token && !outcome)) && (
            <form method="post" onSubmit={submit} className="auth-form">
              {mode === 'recovery' && (
                <>
                  <p className="auth-hint">
                    {sk
                      ? 'Zadaj e-mail svojho účtu a pošleme ti odkaz na nastavenie nového hesla.'
                      : 'Enter your account email and we’ll send you a link to set a new password.'}
                  </p>
                  <label htmlFor="auth-email">{t.email}</label>
                  <input
                    id="auth-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    placeholder={t.example}
                    required
                  />
                </>
              )}
              {mode === 'verify' && (
                <p className="auth-hint">
                  {sk
                    ? 'Potvrď, že táto e-mailová adresa patrí tebe.'
                    : 'Confirm that this email address belongs to you.'}
                </p>
              )}
              {mode === 'reset' && (
                <>
                  <label htmlFor="auth-password">
                    {sk ? 'Nové heslo' : 'New password'}
                  </label>
                  <input
                    id="auth-password"
                    name="password"
                    type="password"
                    autoComplete="new-password"
                    minLength={12}
                    maxLength={256}
                    aria-describedby="auth-password-hint"
                    required
                  />
                  <p id="auth-password-hint" className="auth-hint">
                    {t.passwordHint}
                  </p>
                </>
              )}
              <button
                className="auth-submit"
                type="submit"
                disabled={busy || !authReady}
                aria-busy={busy}
              >
                {mode === 'verify'
                  ? sk
                    ? 'Potvrdiť e-mail'
                    : 'Verify email'
                  : mode === 'reset'
                    ? sk
                      ? 'Nastaviť nové heslo'
                      : 'Set a new password'
                    : sk
                      ? 'Poslať odkaz'
                      : 'Send link'}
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
