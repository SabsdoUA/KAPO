import { PagePending } from '../components/primitives';
import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Glyph } from '../components/Glyph';
import type { Lang } from './HomeChrome';
import { accountCsrf } from './api/accounts';
import { Avatar, type Account } from './account';
import { SellerReviews } from '../features/orders/Reviews';
import './profile.css';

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
export function ProfilePage({
  lang,
  accountId,
  onSave,
}: {
  lang: Lang;
  accountId?: string | undefined;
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
      <section className="profile-page profile-state">
        <h1>{t('Môj profil', 'My profile')}</h1>
        {failure === 401 ? (
          <>
            <p>
              {t(
                'Prihlás sa, aby si mohol upraviť svoj profil a doručovaciu adresu.',
                'Sign in to edit your profile and shipping address.',
              )}
            </p>
            <Link className="button button-primary profile-save" to="/sign-in">
              {t('Prihlásiť sa', 'Sign in')}
            </Link>
          </>
        ) : failure ? (
          <>
            <p role="alert">
              {t('Profil sa nepodarilo načítať.', 'Could not load profile.')}
            </p>
            <button
              type="button"
              className="button"
              onClick={() => retry(attempt + 1)}
            >
              {t('Skúsiť znova', 'Retry')}
            </button>
          </>
        ) : (
          <PagePending>{t('Načítava sa…', 'Loading…')}</PagePending>
        )}
      </section>
    );
  return (
    <ProfileEditor
      profile={profile}
      lang={lang}
      accountId={accountId}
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
  accountId,
  onUpdate,
  onExpired,
}: {
  profile: Profile;
  lang: Lang;
  accountId?: string | undefined;
  onUpdate: (value: Profile) => void;
  onExpired: () => void;
}) {
  const sk = lang === 'sk';
  const t = (a: string, b: string) => (sk ? a : b);
  const [draft, setDraft] = useState<Partial<Record<Field, string>>>({});
  const [message, setMessage] = useState('');
  const [bad, setBad] = useState<Field | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  // Which area the last request and its message belong to.
  const [area, setArea] = useState<'form' | 'photo'>('form');
  const current = profile;
  const photoErrors = {
    image: t(
      'Vyber obrázok JPEG, PNG alebo WebP.',
      'Choose a JPEG, PNG or WebP image.',
    ),
    size: t(
      'Súbor je príliš veľký. Maximum sú 4 MiB.',
      'File too large. Maximum size is 4 MiB.',
    ),
  };
  async function change(url: string, options: RequestInit, form = false) {
    if (busy) return;
    setBusy(true);
    setMessage(
      form
        ? ''
        : options.method === 'DELETE'
          ? t('Odstraňuje sa fotka…', 'Removing picture…')
          : profile.avatar_url
            ? t('Nahrádza sa fotka…', 'Replacing picture…')
            : t('Nahráva sa fotka…', 'Uploading picture…'),
    );
    setBad(null);
    setError(false);
    setArea(form ? 'form' : 'photo');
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
          ...photoErrors,
          stale: t(
            'Profil sa zmenil. Obnov stránku pred ďalším uložením.',
            'Your profile changed. Reload before saving again.',
          ),
        };
        setBad(data.field);
        setError(true);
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
      setMessage(
        form
          ? t('Zmeny boli uložené.', 'Changes saved.')
          : options.method === 'DELETE'
            ? t('Fotka bola odstránená.', 'Picture removed.')
            : t('Fotka bola uložená.', 'Picture saved.'),
      );
    } catch {
      setError(true);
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
  const keys = Object.keys(fields) as Field[];
  const dirty = keys.some((k) => k in draft && draft[k] !== current[k]);
  const filled = keys.filter((k) => current[k]?.trim()).length;
  function inputs(group: Field[]) {
    return (
      <div className="profile-fields">
        {group.map((k) => (
          <label key={k}>
            <span>{fields[k][sk ? 0 : 1]}</span>
            <input
              className="input"
              autoComplete={fields[k][2]}
              type={k === 'phone' ? 'tel' : 'text'}
              inputMode={k === 'phone' ? 'tel' : undefined}
              value={draft[k] ?? current[k] ?? ''}
              aria-invalid={bad === k}
              aria-describedby={bad === k ? 'profile-message' : undefined}
              onChange={(e) => {
                setDraft({ ...draft, [k]: e.target.value });
                if (area === 'form') setMessage('');
                if (bad === k) setBad(null);
              }}
            />
          </label>
        ))}
      </div>
    );
  }
  return (
    <article className="profile-page profile-editor">
      <div className="profile-columns">
        <div className="profile-account">
          <div className="profile-header">
            <Avatar account={profile} />
            <div className="profile-identity">
              <h1>{profile.username}</h1>
              <span>{profile.email}</span>
              <div className="profile-progress">
                <meter
                  min={0}
                  max={keys.length}
                  value={filled}
                  aria-label={t('Vyplnenie profilu', 'Profile completeness')}
                />
                <small>
                  {filled === keys.length
                    ? t('Profil je kompletný', 'Profile complete')
                    : t(
                        `Vyplnené ${filled} z ${keys.length} údajov`,
                        `${filled} of ${keys.length} details filled in`,
                      )}
                </small>
              </div>
            </div>
            <div className="profile-photo">
              <div className="photo-actions">
                <label
                  className="button button-primary photo-picker"
                  aria-disabled={busy}
                >
                  <Glyph name="camera" />
                  {profile.avatar_url
                    ? t('Nahradiť fotku', 'Replace picture')
                    : t('Nahrať fotku', 'Upload picture')}
                  <input
                    type="file"
                    disabled={busy}
                    accept="image/png,image/jpeg,image/webp"
                    aria-describedby="profile-photo-message"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = '';
                      if (!file || busy) return;
                      const tooLarge = file.size > 4 * 1024 * 1024;
                      if (
                        tooLarge ||
                        !file.size ||
                        (file.type &&
                          !e.currentTarget.accept
                            .split(',')
                            .includes(file.type))
                      ) {
                        setArea('photo');
                        setError(true);
                        setMessage(
                          tooLarge ? photoErrors.size : photoErrors.image,
                        );
                        return;
                      }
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
                    type="button"
                    className="button"
                    disabled={busy}
                    onClick={() =>
                      void change('/avatar', {
                        method: 'DELETE',
                        headers: { 'If-Match': String(profile.revision) },
                      })
                    }
                  >
                    <Glyph name="remove" />
                    {t('Odstrániť fotku', 'Remove picture')}
                  </button>
                )}
              </div>
              <p
                id="profile-photo-message"
                role="status"
                className={error ? 'profile-error' : undefined}
              >
                {area === 'photo' && message}
              </p>
            </div>
          </div>

          <form onSubmit={save}>
            <fieldset disabled={busy}>
              <div className="profile-panels">
                <section aria-labelledby="profile-personal">
                  <div className="profile-section-head">
                    <h2 id="profile-personal">
                      <Glyph name="person" />
                      {t('Osobné údaje', 'Personal information')}
                    </h2>
                    <p>
                      {t(
                        'Meno a kontakt pre komunikáciu s kupujúcimi.',
                        'Your name and contact details for buyers.',
                      )}
                    </p>
                  </div>
                  {inputs(['first_name', 'last_name', 'username', 'phone'])}
                </section>
                <section aria-labelledby="profile-shipping">
                  <div className="profile-section-head">
                    <h2 id="profile-shipping">
                      <Glyph name="location" />
                      {t('Doručovacia adresa', 'Shipping address')}
                    </h2>
                    <p>
                      {t(
                        'Kam ti doručíme zakúpené predmety.',
                        'Where the items you buy are delivered.',
                      )}
                    </p>
                  </div>
                  {inputs([
                    'shipping_address',
                    'city',
                    'postal_code',
                    'country',
                  ])}
                </section>
              </div>
              <div className="profile-form-footer">
                <p
                  id="profile-message"
                  role="status"
                  className={
                    error && area === 'form' ? 'profile-error' : undefined
                  }
                >
                  {(area === 'form' && message) ||
                    (dirty
                      ? t('Máš neuložené zmeny.', 'You have unsaved changes.')
                      : '')}
                </p>
                <button
                  type="button"
                  className="button"
                  disabled={!Object.keys(draft).length}
                  onClick={() => {
                    setDraft({});
                    setBad(null);
                    if (area === 'form') setMessage('');
                  }}
                >
                  {t('Zrušiť', 'Discard')}
                </button>
                <button
                  type="submit"
                  className="button button-primary profile-save"
                  disabled={!dirty}
                >
                  {busy && area === 'form'
                    ? t('Ukladá sa…', 'Saving…')
                    : t('Uložiť zmeny', 'Save changes')}
                </button>
              </div>
            </fieldset>
          </form>
        </div>
        {accountId && (
          <section
            className="profile-reviews"
            aria-labelledby="profile-reviews"
          >
            <div className="profile-section-head">
              <h2 id="profile-reviews">
                <Glyph name="star" />
                {t('Prijaté recenzie', 'Received reviews')}
              </h2>
              <p>
                {t(
                  'Takto ťa vidia kupujúci pri tvojich ponukách.',
                  'This is how buyers see you on your listings.',
                )}
              </p>
            </div>
            <SellerReviews userId={accountId} lang={lang} own />
            <div className="profile-review-note">
              <svg
                aria-hidden="true"
                viewBox="0 0 100 56"
                fill="currentColor"
                shapeRendering="crispEdges"
              >
                <path
                  opacity=".18"
                  d="M22 51h56v2H22zM12 48h6v2h-6zm70 0h8v2h-8Z"
                />
                <path
                  opacity=".55"
                  d="M11 20h2v3h3v2h-3v3h-2v-3H8v-2h3zm70-9h2v3h3v2h-3v3h-2v-3h-3v-2h3zM20 9h2v2h-2zm68 23h2v2h-2zM16 38h3v3h-3Z"
                />
                <path
                  opacity=".65"
                  d="M26 26h4v-3h4v-3h4v-3h4v-3h4v-3h8v3h4v3h4v3h4v3h4v3h4v22H26Z"
                />
                <path fill="var(--panel)" d="M30 27h4V8h32v19h4v18H30Z" />
                <path fill="var(--accent-soft)" d="M34 6h32v2h2v29H32V8h2Z" />
                <path d="M48 10h4v4h2v2h6v2h-2v2h-2v2h-2v3h2v4h-3v-2h-6v2h-3v-4h2v-3h-2v-2h-2v-2h-2v-2h6v-2h2Z" />
                <path d="M26 26h4v3h5v3h5v3h5v3h10v-3h5v-3h5v-3h5v-3h4v21h-2v2H28v-2h-2Z" />
                <path
                  fill="var(--panel)"
                  opacity=".3"
                  d="M28 45h4v-3h5v-3h5v-2h4v3h-4v2h-5v3h-5v2h-4zm44 0h-4v-3h-5v-3h-5v-2h-4v3h4v2h5v3h5v2h4Z"
                />
              </svg>
              <p>
                {t(
                  'Tu sa zobrazia nové recenzie od kupujúcich.',
                  'New reviews from buyers will appear here.',
                )}
              </p>
            </div>
          </section>
        )}
      </div>
    </article>
  );
}
