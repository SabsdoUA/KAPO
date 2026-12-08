import { useEffect, useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { accountCsrf } from '../../app/api/accounts';
import type {
  Account,
  Preferences,
  SearchModels,
} from '../../app/api/generated';
import { authPaths } from '../../app/authPaths';
import type { Locale } from '../../locales';
import { useNotificationPreference } from '../searches/notificationPreference';
import './privacySettings.css';

type Mode = 'loading' | 'ready' | 'guest' | 'error';
type RecommendationChange = Partial<
  Pick<Preferences, 'personalization_enabled' | 'conversation_opt_in'>
>;

function SettingToggle({
  label,
  description,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (enabled: boolean) => void;
}) {
  const id = useId();
  return (
    <label className="settings-row settings-toggle">
      <span>
        <strong id={id}>{label}</strong>
        <small id={id + '-description'}>{description}</small>
      </span>
      <input
        type="checkbox"
        aria-labelledby={id}
        aria-describedby={id + '-description'}
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  );
}

export function PrivacySettings({ locale }: { locale: Locale }) {
  const [mode, setMode] = useState<Mode>('loading');
  const [preferences, setPreferences] = useState<Preferences>();
  const [owner, setOwner] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const sk = locale === 'sk';
  const title = sk ? 'Nastavenia účtu' : 'Account settings';
  const { preference: email, update: updateEmail } = useNotificationPreference(
    mode === 'ready' ? owner : undefined,
  );
  const models = useQuery({
    queryKey: ['search-models', owner],
    enabled: mode === 'ready',
    queryFn: async ({ signal }) => {
      const response = await fetch('/api/v1/search/models', {
        cache: 'no-store',
        signal,
      });
      if (!response.ok) throw new Error(String(response.status));
      return (await response.json()) as SearchModels;
    },
  });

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
      if (signal?.aborted) return;
      setPreferences(account.preferences);
      setOwner(account.email);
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

  async function save(change: RecommendationChange) {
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
      setPreferences({ ...preferences, ...change, version });
      setNotice(sk ? 'Nastavenia sú uložené.' : 'Settings saved.');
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

  if (mode !== 'ready' || !preferences) {
    return (
      <section className="privacy-settings">
        <header className="page-bar">
          <div className="page-title">
            <h1>{title}</h1>
          </div>
        </header>
        {mode === 'guest' ? (
          <Link className="button settings-action" to={authPaths.login}>
            {sk ? 'Prihlásiť sa' : 'Sign in'}
          </Link>
        ) : mode === 'error' ? (
          <div className="settings-message">
            <p role="status">
              {sk ? 'Nastavenia nie sú dostupné.' : 'Settings are unavailable.'}
            </p>
            <button
              type="button"
              className="button settings-action"
              onClick={() => {
                setMode('loading');
                void load();
              }}
            >
              {sk ? 'Skúsiť znova' : 'Try again'}
            </button>
          </div>
        ) : (
          <p role="status">
            {sk ? 'Načítavam nastavenia…' : 'Loading settings…'}
          </p>
        )}
      </section>
    );
  }
  return (
    <section className="privacy-settings">
      <header className="page-bar">
        <div className="page-title">
          <h1>{title}</h1>
        </div>
      </header>
      <div className="settings-grid">
        <section className="settings-card" aria-labelledby="settings-sign-in">
          <h2 id="settings-sign-in">
            {sk ? 'Prihlásenie a zabezpečenie' : 'Sign-in and security'}
          </h2>
          {owner && (
            <div className="settings-row">
              <span>
                <strong>{sk ? 'E-mail účtu' : 'Account email'}</strong>
                <small className="settings-email">{owner}</small>
              </span>
            </div>
          )}
          <div className="settings-row settings-links">
            <Link className="button settings-action" to={authPaths.link}>
              {sk ? 'Prepojiť účet Google' : 'Link your Google account'}
            </Link>
            <Link className="button settings-action" to={authPaths.recovery}>
              {sk ? 'Obnoviť heslo' : 'Reset password'}
            </Link>
          </div>
        </section>
        <section className="settings-card" aria-labelledby="settings-ai">
          <h2 id="settings-ai">{sk ? 'Modely KAPO AI' : 'KAPO AI models'}</h2>
          <p>
            {sk
              ? 'Modely určuje konfigurácia KAPO.'
              : 'Models are set by the KAPO configuration.'}
          </p>
          {models.data ? (
            <dl className="settings-models">
              <div className="settings-row">
                <dt>{sk ? 'Asistent' : 'Assistant'}</dt>
                <dd>
                  {models.data.assistant ??
                    (sk ? 'Bez jazykového modelu' : 'No language model')}
                </dd>
              </div>
              <div className="settings-row">
                <dt>{sk ? 'Vyhľadávanie v katalógu' : 'Catalog search'}</dt>
                <dd>
                  {models.data.catalog ??
                    (sk ? 'Lokálne spracovanie' : 'Local processing')}
                </dd>
              </div>
              <div className="settings-row">
                <dt>{sk ? 'Analýza fotografií' : 'Photo analysis'}</dt>
                <dd>
                  {models.data.vision ??
                    (sk ? 'Model nenastavený' : 'No model configured')}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="settings-row" aria-live="polite">
              {models.isError
                ? sk
                  ? 'Modely sa nepodarilo načítať.'
                  : 'Could not load the configured models.'
                : sk
                  ? 'Načítavam modely…'
                  : 'Loading models…'}
            </p>
          )}
        </section>
        <section
          className="settings-card"
          aria-labelledby="settings-notifications"
        >
          <h2 id="settings-notifications">
            {sk ? 'Upozornenia' : 'Notifications'}
          </h2>
          {email.data ? (
            <SettingToggle
              label={sk ? 'Zhody e-mailom' : 'Email me new matches'}
              description={
                sk
                  ? 'Pošli mi e-mail, keď sa objaví ponuka z uloženého vyhľadávania.'
                  : 'Send me an email when a new listing matches a saved search.'
              }
              checked={email.data.saved_search_email_enabled}
              disabled={updateEmail.isPending}
              onChange={(enabled) => updateEmail.mutate(enabled)}
            />
          ) : (
            <p className="settings-row" aria-live="polite">
              {email.isError
                ? sk
                  ? 'Predvoľbu e-mailu sa nepodarilo načítať.'
                  : 'Could not load the email preference.'
                : sk
                  ? 'Načítavam predvoľbu e-mailu…'
                  : 'Loading email preference…'}
            </p>
          )}
          {updateEmail.isError && (
            <p className="settings-message" role="alert">
              {sk
                ? 'Predvoľbu e-mailu sa nepodarilo uložiť.'
                : 'Could not save the email preference.'}
            </p>
          )}
          <Link className="button settings-action" to="/saved-searches/alerts">
            {sk ? 'Otvoriť upozornenia' : 'Open notifications'}
          </Link>
        </section>
        <section
          className="settings-card settings-privacy"
          aria-labelledby="settings-privacy"
        >
          <h2 id="settings-privacy">
            {sk ? 'Súkromie a odporúčania' : 'Privacy and recommendations'}
          </h2>
          <fieldset disabled={busy} aria-labelledby="settings-privacy">
            <SettingToggle
              label={
                sk
                  ? 'Povoliť prispôsobené odporúčania'
                  : 'Allow personalized recommendations'
              }
              description={
                sk
                  ? 'Prispôsobí budúce odporúčania podľa tvojej aktivity.'
                  : 'Use your activity to personalize future recommendations.'
              }
              checked={preferences.personalization_enabled}
              onChange={(enabled) =>
                void save({ personalization_enabled: enabled })
              }
            />
            <SettingToggle
              label={
                sk
                  ? 'Povoliť použitie konverzácií v budúcich odporúčaniach'
                  : 'Allow conversations to inform future recommendations'
              }
              description={
                sk
                  ? 'Zohľadní konverzácie s KAPO AI pri budúcich odporúčaniach.'
                  : 'Include your KAPO AI chats when personalizing future recommendations.'
              }
              checked={preferences.conversation_opt_in}
              onChange={(enabled) =>
                void save({ conversation_opt_in: enabled })
              }
            />
            <button
              className="button settings-action"
              type="button"
              onClick={() => void clearHistory()}
            >
              {sk
                ? 'Vymazať históriu odporúčaní'
                : 'Clear recommendation history'}
            </button>
          </fieldset>
          <p className="settings-message" role="status">
            {notice}
          </p>
        </section>
      </div>
    </section>
  );
}
