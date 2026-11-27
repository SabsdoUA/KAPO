import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { accountCsrf } from '../../app/api/accounts';
import type { Account, Preferences } from '../../app/api/generated';
import { authPaths } from '../../app/AuthPage';
import type { Locale } from '../../locales';

type Mode = 'loading' | 'ready' | 'guest' | 'error';

export function PrivacySettings({
  locale,
  onPresentation,
}: {
  locale: Locale;
  onPresentation: (prefs: Preferences) => void;
}) {
  const [mode, setMode] = useState<Mode>('loading');
  const [preferences, setPreferences] = useState<Preferences>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const sk = locale === 'sk';

  async function load(signal?: AbortSignal) {
    try {
      const response = await fetch('/api/v1/me', {
        cache: 'no-store',
        ...(signal ? { signal } : {}),
      });
      if (signal?.aborted) return;
      if (response.status === 401) return setMode('guest');
      if (!response.ok) return setMode('error');
      const account: Account = await response.json();
      setPreferences(account.preferences);
      setMode('ready');
    } catch {
      if (!signal?.aborted) setMode('error');
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, []);

  async function save(change: Partial<Omit<Preferences, 'version'>>) {
    if (!preferences || busy) return;
    setBusy(true);
    setNotice('');
    try {
      const response = await fetch('/api/v1/me/preferences', {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'If-Match': String(preferences.version),
          'X-CSRF-Token': accountCsrf(),
        },
        body: JSON.stringify(change),
      });
      if (response.status === 401) {
        setPreferences(undefined);
        setMode('guest');
        return;
      }
      if (response.status === 412) {
        await load();
        setNotice(
          sk
            ? 'Nastavenia sa zmenili. Skús to znova.'
            : 'Settings changed. Try again.',
        );
        return;
      }
      if (!response.ok) throw new Error('Save failed');
      const { version } = (await response.json()) as { version: number };
      const updated = { ...preferences, ...change, version };
      setPreferences(updated);
      onPresentation(updated);
    } catch {
      setNotice(
        sk ? 'Nastavenia sa nepodarilo uložiť.' : 'Could not save settings.',
      );
    } finally {
      setBusy(false);
    }
  }

  async function clearHistory() {
    if (busy) return;
    setBusy(true);
    setNotice('');
    try {
      const response = await fetch('/api/v1/me/recommendation-history', {
        method: 'DELETE',
        headers: { 'X-CSRF-Token': accountCsrf() },
      });
      if (response.status === 401) {
        setPreferences(undefined);
        setMode('guest');
        return;
      }
      if (response.status !== 202) throw new Error('Request failed');
      await load();
      setNotice(
        sk
          ? 'Žiadosť o vymazanie histórie bola prijatá.'
          : 'History deletion was requested.',
      );
    } catch {
      setNotice(
        sk ? 'Históriu sa nepodarilo vymazať.' : 'Could not clear history.',
      );
    } finally {
      setBusy(false);
    }
  }

  if (mode === 'guest') {
    return <Link to={authPaths.login}>{sk ? 'Prihlásiť sa' : 'Sign in'}</Link>;
  }
  if (mode !== 'ready' || !preferences) {
    return (
      <p role="status">
        {mode === 'error'
          ? sk
            ? 'Nastavenia nie sú dostupné.'
            : 'Settings are unavailable.'
          : sk
            ? 'Načítavam nastavenia…'
            : 'Loading settings…'}
      </p>
    );
  }
  return (
    <section className="profile-page privacy-settings">
      <h1>{sk ? 'Súkromie a nastavenia' : 'Privacy and settings'}</h1>
      <nav className="profile-tabs">
        <Link to="/profile">{sk ? 'Môj profil' : 'My profile'}</Link>
        <Link aria-current="page" to="/account/settings">
          {sk ? 'Nastavenia účtu' : 'Account settings'}
        </Link>
      </nav>
      <section>
        <h2>{sk ? 'Prihlásenie' : 'Sign-in'}</h2>
        <Link to={authPaths.link}>
          {sk ? 'Prepojiť účet Google' : 'Link your Google account'}
        </Link>
      </section>
      <fieldset disabled={busy}>
        <legend>{sk ? 'Odporúčania' : 'Recommendations'}</legend>
        <p>
          {sk
            ? 'Tieto voľby nemenia aktuálne vyhľadávanie.'
            : 'These controls leave your current search available.'}
        </p>
        <p>
          <label>
            <input
              type="checkbox"
              checked={preferences.personalization_enabled}
              onChange={(event) =>
                void save({ personalization_enabled: event.target.checked })
              }
            />
            {sk
              ? 'Povoliť prispôsobené odporúčania'
              : 'Allow personalized recommendations'}
          </label>
        </p>
        <p>
          <label>
            <input
              type="checkbox"
              checked={preferences.conversation_opt_in}
              onChange={(event) =>
                void save({ conversation_opt_in: event.target.checked })
              }
            />
            {sk
              ? 'Povoliť použitie konverzácií v budúcich odporúčaniach'
              : 'Allow conversations to inform future recommendations'}
          </label>
        </p>
        <button type="button" onClick={() => void clearHistory()}>
          {sk ? 'Vymazať históriu odporúčaní' : 'Clear recommendation history'}
        </button>
      </fieldset>
      <fieldset disabled={busy}>
        <legend>{sk ? 'Zobrazenie' : 'Display'}</legend>
        <p>
          <label>
            {sk ? 'Jazyk' : 'Language'}{' '}
            <select
              value={preferences.locale}
              onChange={(event) => {
                const locale = event.target.value;
                if (locale === 'sk' || locale === 'en') void save({ locale });
              }}
            >
              <option value="sk">Slovenčina</option>
              <option value="en">English</option>
            </select>
          </label>
        </p>
        <p>
          <label>
            {sk ? 'Téma' : 'Theme'}{' '}
            <select
              value={preferences.theme}
              onChange={(event) => {
                const theme = event.target.value;
                if (theme === 'dark' || theme === 'light') void save({ theme });
              }}
            >
              <option value="dark">{sk ? 'Tmavá' : 'Dark'}</option>
              <option value="light">{sk ? 'Svetlá' : 'Light'}</option>
            </select>
          </label>
        </p>
      </fieldset>
      <p role="status">{notice}</p>
    </section>
  );
}
