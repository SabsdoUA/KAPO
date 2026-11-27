import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import type { Lang } from './HomeChrome';
import { accountCsrf } from './api/accounts';
import './profile.css';

export type Account = {
  username: string;
  email: string;
  avatar_url: string | null;
};
export function sessionAccount(value: unknown): Account | null {
  if (
    !value ||
    typeof value !== 'object' ||
    !('email' in value) ||
    typeof value.email !== 'string' ||
    !value.email
  )
    return null;
  return {
    email: value.email,
    username:
      'username' in value &&
      typeof value.username === 'string' &&
      value.username.trim()
        ? value.username
        : value.email.split('@')[0] || 'KAPO',
    avatar_url:
      'avatar_url' in value && typeof value.avatar_url === 'string'
        ? value.avatar_url
        : null,
  };
}
const fields = {
  username: ['Používateľské meno', 'Username', 'username'],
  first_name: ['Meno', 'First name', 'given-name'],
  last_name: ['Priezvisko', 'Last name', 'family-name'],
  phone: ['Telefón', 'Phone number', 'tel'],
  country: ['Krajina', 'Country', 'country-name'],
  city: ['Mesto', 'City', 'address-level2'],
  shipping_address: [
    'Ulica a číslo domu',
    'Street and house number',
    'address-line1',
  ],
  postal_code: ['PSČ', 'Postal code', 'postal-code'],
} as const;
type Field = keyof typeof fields;
type Profile = Account & Record<Field, string> & { revision: number };
const identityProfile = '/api/v1/me/profile';
export function Avatar({ account }: { account: Account }) {
  return (
    <span className="profile-avatar" aria-hidden="true">
      {account.avatar_url ? (
        <img src={account.avatar_url} alt="" />
      ) : (
        account.username.slice(0, 1).toUpperCase()
      )}
    </span>
  );
}

export function ProfilePage({
  lang,
  onSave,
}: {
  lang: Lang;
  onSave: (account: Account) => void;
}) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [failure, setFailure] = useState(0);
  const [attempt, retry] = useState(0);
  const sk = lang === 'sk';
  const t = (a: string, b: string) => (sk ? a : b);
  useEffect(() => {
    const controller = new AbortController();
    const options: RequestInit = {
      signal: controller.signal,
      cache: 'no-store',
    };
    fetch(identityProfile, options)
      .then(async (r) => {
        if (!r.ok) throw r.status;
        const data = await r.json();
        if (!controller.signal.aborted) {
          setProfile(data);
          setFailure(0);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setFailure(Number(e) || 500);
      });
    return () => controller.abort();
  }, [attempt]);
  if (!profile)
    return (
      <section className="profile-page">
        <h1>{t('Môj profil', 'My profile')}</h1>
        {failure === 401 ? (
          <Link to="/sign-in">{t('Prihlásiť sa', 'Sign in')}</Link>
        ) : failure ? (
          <button onClick={() => retry(attempt + 1)}>
            {t(
              'Načítanie zlyhalo. Skúsiť znova',
              'Could not load profile. Retry',
            )}
          </button>
        ) : (
          <p role="status">{t('Načítava sa…', 'Loading…')}</p>
        )}
      </section>
    );
  return (
    <ProfileEditor
      profile={profile}
      lang={lang}
      onUpdate={(next) => {
        setProfile(next);
        onSave(next);
      }}
      onExpired={() => {
        setProfile(null);
        setFailure(401);
      }}
    />
  );
}

export function ProfileEditor({
  profile,
  lang,
  onUpdate,
  onExpired,
}: {
  profile: Profile;
  lang: Lang;
  onUpdate: (value: Profile) => void;
  onExpired: () => void;
}) {
  const sk = lang === 'sk';
  const t = (a: string, b: string) => (sk ? a : b);
  const [draft, setDraft] = useState<Partial<Record<Field, string>>>({});
  const [message, setMessage] = useState('');
  const [bad, setBad] = useState<Field | null>(null);
  const [busy, setBusy] = useState(false);
  const current = profile;
  async function change(url: string, options: RequestInit, form = false) {
    setBusy(true);
    setMessage('');
    setBad(null);
    try {
      const headers = new Headers(options.headers);
      headers.set('X-CSRF-Token', accountCsrf());
      const r = await fetch(identityProfile + url, { ...options, headers });
      if (r.status === 401) {
        onExpired();
        return;
      }
      const data = await r.json();
      if (!r.ok) {
        const errors: Record<string, string> = {
          taken: t('Toto meno sa už používa.', 'This username is taken.'),
          username: t(
            'Použi 3–30 písmen A–Z, číslic alebo znakov . _ -',
            'Use 3–30 letters A–Z, digits, dots, underscores or hyphens.',
          ),
          phone: t(
            'Skontroluj telefónne číslo (7–15 číslic).',
            'Enter a phone number with 7–15 digits.',
          ),
          image: t(
            'Vyber obrázok JPEG, PNG alebo WebP.',
            'Choose a JPEG, PNG or WebP image.',
          ),
          size: t(
            'Súbor je príliš veľký. Maximum sú 4 MiB.',
            'File too large. Maximum size is 4 MiB.',
          ),
          stale: t(
            'Profil sa zmenil. Obnov stránku pred ďalším uložením.',
            'Your profile changed. Reload before saving again.',
          ),
        };
        setBad(data.field);
        setMessage(
          errors[data.code] ||
            (data.field
              ? t('Skontroluj označené pole.', 'Check the highlighted field.')
              : t(
                  'Uloženie zlyhalo. Skús znova.',
                  'Could not save. Please retry.',
                )),
        );
        return;
      }
      onUpdate(data);
      if (form) setDraft({});
      setMessage(t('Zmeny boli uložené.', 'Changes saved.'));
    } catch {
      setMessage(
        t('Uloženie zlyhalo. Skús znova.', 'Could not save. Please retry.'),
      );
    } finally {
      setBusy(false);
    }
  }
  function save(event: FormEvent) {
    event.preventDefault();
    const values = Object.fromEntries(
      (Object.keys(fields) as Field[]).map((k) => [k, draft[k] ?? current[k]]),
    );
    void change(
      '',
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...values, revision: current.revision }),
      },
      true,
    );
  }
  function inputs(keys: Field[]) {
    return (
      <div className="profile-fields">
        {keys.map((k) => (
          <label key={k}>
            {fields[k][sk ? 0 : 1]}
            <input
              autoComplete={fields[k][2]}
              type={k === 'phone' ? 'tel' : 'text'}
              value={draft[k] ?? current[k]}
              aria-invalid={bad === k}
              onChange={(e) => {
                setDraft({ ...draft, [k]: e.target.value });
                setMessage('');
              }}
            />
          </label>
        ))}
      </div>
    );
  }
  return (
    <article className="profile-page">
      <header>
        <Avatar account={profile} />
        <div>
          <h1>{profile.username}</h1>
          <span>{profile.email}</span>
        </div>
      </header>
      <nav className="profile-tabs">
        <Link aria-current="page" to="/profile">
          {t('Môj profil', 'My profile')}
        </Link>
        <Link to="/account/settings">
          {t('Nastavenia účtu', 'Account settings')}
        </Link>
      </nav>
      <section>
        <h2>{t('Profilová fotografia', 'Profile picture')}</h2>
        <p>JPEG, PNG, WebP · 4 MiB</p>
        <div className="photo-actions">
          <label className="photo-picker">
            {profile.avatar_url
              ? t('Nahradiť fotku', 'Replace picture')
              : t('Nahrať fotku', 'Upload picture')}
            <input
              type="file"
              disabled={busy}
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                if (file)
                  void change('/avatar', {
                    method: 'PUT',
                    body: file,
                    headers: { 'If-Match': String(profile.revision) },
                  });
              }}
            />
          </label>
          {profile.avatar_url && (
            <button
              disabled={busy}
              onClick={() =>
                void change('/avatar', {
                  method: 'DELETE',
                  headers: { 'If-Match': String(profile.revision) },
                })
              }
            >
              {t('Odstrániť', 'Remove')}
            </button>
          )}
        </div>
      </section>
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <section>
            <h2>{t('Osobné údaje', 'Personal information')}</h2>
            {inputs(['username', 'phone', 'first_name', 'last_name'])}
          </section>
          <section>
            <h2>{t('Doručovacia adresa', 'Shipping address')}</h2>
            {inputs(['shipping_address', 'city', 'postal_code', 'country'])}
          </section>
          <button
            className="profile-save"
            disabled={!Object.keys(draft).length}
          >
            {busy
              ? t('Ukladá sa…', 'Saving…')
              : t('Uložiť zmeny', 'Save changes')}
          </button>
        </fieldset>
      </form>
      <p role="status" aria-live="polite">
        {message}
      </p>
    </article>
  );
}
