import { PagePending } from '../../components/primitives';
import { SearchAlerts } from './SearchAlerts';
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { accountCsrf } from '../../app/api/accounts';
import type {
  Account,
  Preferences,
  SearchModels,
} from '../../app/api/generated';
import { authPaths } from '../../app/authPaths';
import { en as enText, sk as skText } from '../../app/messages';
import type { Locale } from '../../locales';
import { useNotificationPreference } from '../searches/notificationPreference';
import { MatchSchedule } from './MatchSchedule';
import { SettingToggle } from './SettingToggle';
import { PixelMeadow, PixelKey } from './SettingsArt';
import './privacySettings.css';

const symbols = {
  'sign-in':
    'M12 2 3.5 5.5V11c0 5 3.4 8.6 8.5 11 5.1-2.4 8.5-6 8.5-11V5.5L12 2Z M8.5 11.5l2.5 2.5 4.8-5',
  notifications:
    'M6 9a6 6 0 0 1 12 0c0 5 2.5 5.5 2.5 8h-17C3.5 14.5 6 14 6 9Z M10 20a2.5 2.5 0 0 0 4 0 M12 2v1',
  privacy:
    'M6 10h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z M7 10V7a5 5 0 0 1 10 0v3 M12 15v2',
  ai: 'M10 4c1.2 6.5 2.5 7.8 9 9-6.5 1.2-7.8 2.5-9 9-1.2-6.5-2.5-7.8-9-9 6.5-1.2 7.8-2.5 9-9Z M19 2v6 M16 5h6',
};

function SettingsIcon({ name }: { name: keyof typeof symbols }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={symbols[name]} />
    </svg>
  );
}
type Mode = 'loading' | 'ready' | 'guest' | 'error';
type RecommendationChange = Partial<
  Pick<Preferences, 'personalization_enabled' | 'conversation_opt_in'>
>;

export function PrivacySettings({ locale }: { locale: Locale }) {
  const [mode, setMode] = useState<Mode>('loading');
  const [preferences, setPreferences] = useState<Preferences>();
  const [owner, setOwner] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const sk = locale === 'sk';
  const t = sk ? skText : enText;
  const title = sk ? 'Nastavenia účtu' : 'Account settings';
  const { preference: alerts, update: updateAlerts } =
    useNotificationPreference(mode === 'ready' ? owner : undefined);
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
          <PagePending>
            {sk ? 'Načítavam nastavenia…' : 'Loading settings…'}
          </PagePending>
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
        <div className="settings-column">
          <section className="settings-card" aria-labelledby="settings-sign-in">
            <h2 id="settings-sign-in">
              <SettingsIcon name="sign-in" />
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
            <PixelKey />
            <div className="settings-row settings-links">
              <Link className="button settings-action" to={authPaths.link}>
                {sk ? 'Prepojiť účet Google' : 'Link your Google account'}
              </Link>
              <Link className="button settings-action" to={authPaths.recovery}>
                {sk ? 'Obnoviť heslo' : 'Reset password'}
              </Link>
            </div>
          </section>
          <section
            className="settings-card"
            aria-labelledby="settings-notifications"
          >
            <h2 id="settings-notifications">
              <SettingsIcon name="notifications" />
              {sk ? 'Upozornenia' : 'Notifications'}
            </h2>
            {alerts.data ? (
              <>
                <SettingToggle
                  label={t.inAppAlerts}
                  description={t.inAppAlertsHint}
                  checked={alerts.data.in_app_enabled}
                  onChange={(enabled) =>
                    updateAlerts.mutate({ in_app_enabled: enabled })
                  }
                />
                <SettingToggle
                  label={
                    sk
                      ? 'E-mail pre staršie vyhľadávania'
                      : 'Email for older searches'
                  }
                  description={
                    sk
                      ? 'Len ak vyhľadávanie nemá vlastné nastavenia.'
                      : 'Only for searches without their own alert settings.'
                  }
                  checked={alerts.data.saved_search_email_enabled}
                  onChange={(enabled) =>
                    updateAlerts.mutate({ saved_search_email_enabled: enabled })
                  }
                />
                <MatchSchedule
                  key={updateAlerts.isError ? 'retry' : 'ready'}
                  schedule={alerts.data}
                  t={t}
                  save={updateAlerts.mutate}
                />
              </>
            ) : alerts.isError ? (
              <p className="settings-row" aria-live="polite">
                {sk
                  ? 'Nastavenia upozornení sa nepodarilo načítať.'
                  : 'Could not load notification settings.'}
              </p>
            ) : (
              <PagePending>
                {sk
                  ? 'Načítavam nastavenia upozornení…'
                  : 'Loading notification settings…'}
              </PagePending>
            )}
            {updateAlerts.isError && (
              <p className="settings-message" role="alert">
                {sk
                  ? 'Nastavenia upozornení sa nepodarilo uložiť.'
                  : 'Could not save notification settings.'}
              </p>
            )}
            <div className="settings-row settings-links">
              <Link
                className="button settings-action"
                to="/saved-searches/alerts"
              >
                {sk ? 'Upozornenia' : 'View alerts'}
              </Link>
              {owner && <SearchAlerts owner={owner} sk={sk} />}
            </div>
          </section>
        </div>
        <div className="settings-column">
          {' '}
          <section
            className="settings-card settings-privacy"
            aria-labelledby="settings-privacy"
          >
            <h2 id="settings-privacy">
              <SettingsIcon name="privacy" />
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
          <section className="settings-card" aria-labelledby="settings-ai">
            <h2 id="settings-ai">
              <SettingsIcon name="ai" />
              {sk ? 'Modely KAPO AI' : 'KAPO AI models'}
            </h2>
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
            ) : models.isError ? (
              <p className="settings-row" aria-live="polite">
                {sk
                  ? 'Modely sa nepodarilo načítať.'
                  : 'Could not load the configured models.'}
              </p>
            ) : (
              <PagePending>
                {sk ? 'Načítavam modely…' : 'Loading models…'}
              </PagePending>
            )}
            <PixelMeadow />{' '}
          </section>
        </div>{' '}
      </div>
    </section>
  );
}
