import { useEffect, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { SavedSearch, SearchCriteria } from '../../app/api/generated';
import type { Locale } from '../../locales';
import { Glyph } from '../../components/Glyph';
import { request } from './SaveSearchButton';

export function Thumbnail({
  image,
  locale,
}: {
  image: string;
  locale: Locale;
}) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const bytes = Uint8Array.from(atob(image), (char) => char.charCodeAt(0));
    const src = URL.createObjectURL(new Blob([bytes], { type: 'image/jpeg' }));
    setUrl(src);
    return () => URL.revokeObjectURL(src);
  }, [image]);
  return url ? (
    <img
      className="watch-photo"
      src={url}
      alt={locale === 'sk' ? 'Vzorová fotka' : 'Reference image'}
    />
  ) : null;
}

async function prepare(file: File) {
  if (
    !['image/jpeg', 'image/webp', 'image/png'].includes(file.type) ||
    file.size > 4194304
  )
    throw new Error();
  const bitmap = await createImageBitmap(file);
  try {
    const canvas = document.createElement('canvas');
    const scale = Math.min(1, 320 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d');
    if (!context) throw new Error();
    context.fillStyle = 'white';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    for (const quality of [0.86, 0.7, 0.5, 0.32]) {
      const value = canvas.toDataURL('image/jpeg', quality).split(',')[1];
      if (value && value.length <= 56000) return value;
    }
    throw new Error();
  } finally {
    bitmap.close();
  }
}

function cents(value: string) {
  const parts = value.trim().replace(',', '.').split('.');
  if (!/^\d+([.,]\d{1,2})?$/.test(value.trim())) return NaN;
  const amount = Number(parts[0] + (parts[1] ?? '').padEnd(2, '0'));
  return Number.isSafeInteger(amount) ? amount : NaN;
}

type Props = {
  locale: Locale;
  existing?: SavedSearch;
  emailDefault: boolean;
  canEmail: boolean;
  close: (saved: boolean) => void;
};
export function WatchForm({
  locale,
  existing,
  emailDefault,
  canEmail,
  close,
}: Props) {
  const sk = locale === 'sk';
  const initial = existing?.criteria;
  const [query, setQuery] = useState(initial?.query ?? '');
  const [min, setMin] = useState(
    initial?.min_cents === undefined ? '' : String(initial.min_cents / 100),
  );
  const [max, setMax] = useState(
    initial?.max_cents === undefined ? '' : String(initial.max_cents / 100),
  );
  const [kapo, setKapo] = useState(
    existing?.channels?.includes('kapo') ?? true,
  );
  const [email, setEmail] = useState(
    existing?.channels?.includes('email') ?? (!!existing && emailDefault),
  );
  const [changed, setChanged] = useState(!existing);
  const [image, setImage] = useState(existing?.reference_image ?? '');
  const [photoError, setPhotoError] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState('');
  const key = useRef({ body: '', value: '' });
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => field.current?.focus(), []);
  const save = useMutation({
    mutationFn: async (withoutPhoto: boolean) => {
      const criteria: SearchCriteria = initial
        ? { ...initial }
        : { condition: [], fulfillment: [], attributes: {}, sort: 'relevance' };
      if (query.trim()) criteria.query = query.trim();
      else delete criteria.query;
      if (min.trim()) criteria.min_cents = cents(min);
      else delete criteria.min_cents;
      if (max.trim()) criteria.max_cents = cents(max);
      else delete criteria.max_cents;
      const body = {
        criteria,
        ...(!existing ? { explicit_confirmation: true } : {}),
        ...(changed
          ? {
              channels: [
                ...(kapo ? ['kapo'] : []),
                ...(email ? ['email'] : []),
              ],
            }
          : {}),
        ...(withoutPhoto
          ? existing?.reference_image
            ? { reference_image: null }
            : {}
          : image !== (existing?.reference_image ?? '')
            ? { reference_image: image || null }
            : {}),
      };
      const fingerprint = JSON.stringify(body);
      if (key.current.body !== fingerprint)
        key.current = { body: fingerprint, value: crypto.randomUUID() };
      return existing
        ? request<SavedSearch>('saved-searches/' + existing.id, 'PATCH', body, {
            'If-Match': String(existing.version),
          })
        : request<SavedSearch>('saved-searches', 'POST', body, {
            'Idempotency-Key': key.current.value,
          });
    },
    onSuccess: () => close(true),
    onError: (err, withoutPhoto) => {
      if (
        !withoutPhoto &&
        image &&
        image !== existing?.reference_image &&
        ['422', '500', '502', '503', '504', '413'].includes(err.message)
      )
        setPhotoError(true);
      else
        setError(
          err.message === '412'
            ? sk
              ? 'Vyhľadávanie sa zmenilo. Obnov stránku a skús to znova.'
              : 'This search changed. Reload and try again.'
            : sk
              ? 'Uloženie zlyhalo. Skús to znova.'
              : 'Could not save your search. Try again.',
        );
    },
  });
  const [attempted, setAttempted] = useState(false);
  const missing = !query.trim() && (!initial || !!initial.query);
  const noChannels = !kapo && !email;
  const invalidPrice = [min, max].some(
    (val) => val.trim() && !Number.isFinite(cents(val)),
  );
  const priceError = invalidPrice
    ? sk
      ? 'Zadaj nezápornú cenu s najviac dvoma desatinnými miestami.'
      : 'Enter a nonnegative price with up to two decimal places.'
    : min.trim() && max.trim() && cents(min) > cents(max)
      ? sk
        ? 'Minimálna cena nesmie byť vyššia ako maximálna.'
        : 'Minimum price cannot exceed maximum price.'
      : '';
  function submit(withoutPhoto = false) {
    setError('');
    setAttempted(true);
    if (missing || priceError || noChannels) return;
    save.mutate(withoutPhoto);
  }
  const busy = processing || save.isPending;
  return (
    <form
      className="watch-card watch-editor"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <h2>
        <Glyph name="edit" />
        {existing
          ? sk
            ? 'Upraviť vyhľadávanie'
            : 'Edit search'
          : sk
            ? 'Vytvoriť vyhľadávanie'
            : 'Create search'}
      </h2>
      <fieldset disabled={busy}>
        <label>
          {sk ? 'Čo hľadáš?' : 'What are you looking for?'}
          <input
            className="input"
            ref={field}
            aria-invalid={attempted && missing}
            aria-describedby={
              attempted && missing ? 'watch-description-error' : undefined
            }
            maxLength={300}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={sk ? 'Napr. skladací bicykel' : 'e.g. folding bike'}
          />
        </label>
        {attempted && missing && (
          <p role="alert" id="watch-description-error">
            {sk ? 'Opíš, čo hľadáš.' : 'Describe what you are looking for.'}
          </p>
        )}
        <div className="watch-budget">
          <label>
            {sk ? 'Minimálna cena (€)' : 'Minimum price (€)'}
            <input
              className="input"
              inputMode="decimal"
              aria-invalid={attempted && !!priceError}
              aria-describedby={
                attempted && priceError ? 'watch-price-error' : undefined
              }
              value={min}
              onChange={(e) => setMin(e.target.value)}
              placeholder={sk ? 'Bez limitu' : 'No limit'}
            />
          </label>
          <label>
            {sk ? 'Maximálna cena (€)' : 'Maximum price (€)'}
            <input
              className="input"
              inputMode="decimal"
              aria-invalid={attempted && !!priceError}
              aria-describedby={
                attempted && priceError ? 'watch-price-error' : undefined
              }
              value={max}
              onChange={(e) => setMax(e.target.value)}
              placeholder={sk ? 'Bez limitu' : 'No limit'}
            />
          </label>
        </div>
        {attempted && priceError && (
          <p role="alert" id="watch-price-error">
            {priceError}
          </p>
        )}
        <div className="watch-actions">
          {image && <Thumbnail image={image} locale={locale} />}
          <label className="button watch-picker">
            <Glyph name="camera" />
            {image
              ? sk
                ? 'Nahradiť fotku'
                : 'Replace image'
              : sk
                ? 'Pridať vzorovú fotku'
                : 'Add reference image'}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={async (event) => {
                const file = event.target.files?.[0];
                event.target.value = '';
                if (!file) return;
                setProcessing(true);
                setPhotoError(false);
                setError('');
                try {
                  setImage(await prepare(file));
                } catch {
                  setPhotoError(true);
                } finally {
                  setProcessing(false);
                }
              }}
            />
          </label>
          {image && (
            <button
              type="button"
              className="button"
              onClick={() => {
                setImage('');
                setPhotoError(false);
              }}
            >
              {sk ? 'Odstrániť fotku' : 'Remove image'}
            </button>
          )}
        </div>
        <p>
          {sk
            ? 'Voliteľná súkromná fotka (JPG, PNG, WebP do 4 MB). Ponuka musí zodpovedať aj rozpoznanému produktu alebo modelu.'
            : 'Optional private image (JPG, PNG, WebP up to 4 MB). Listings must also match the detected product or model.'}
        </p>
        <fieldset
          className="watch-channels"
          aria-describedby={
            attempted && noChannels ? 'watch-channel-error' : undefined
          }
        >
          <legend>
            {sk ? 'Kam posielať upozornenia?' : 'Where should alerts arrive?'}
          </legend>
          <label>
            <input
              type="checkbox"
              checked={kapo}
              onChange={(e) => {
                setKapo(e.target.checked);
                setChanged(true);
              }}
            />
            {sk ? 'Na KAPO' : 'On KAPO'}
          </label>
          <label>
            <input
              type="checkbox"
              checked={email}
              disabled={!canEmail && !email}
              onChange={(e) => {
                setEmail(e.target.checked);
                setChanged(true);
              }}
            />
            {sk ? 'E-mailom' : 'By email'}
          </label>
        </fieldset>
        {attempted && noChannels && (
          <p role="alert" id="watch-channel-error">
            {sk
              ? 'Vyber spôsob upozornenia.'
              : 'Choose at least one alert channel.'}
          </p>
        )}
        {!canEmail && (
          <p>
            {sk
              ? 'E-mailové upozornenia vyžadujú aktívny účet s overenou adresou.'
              : 'Email alerts require an active account with a verified address.'}
          </p>
        )}
        {photoError && (
          <p role="alert">
            {sk
              ? 'Fotku sa nepodarilo spracovať. Skús inú alebo ulož vyhľadávanie bez fotky.'
              : 'Could not process the image. Try another or save without an image.'}
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="watch-actions">
          <button className="button button-primary" type="submit">
            {busy
              ? sk
                ? 'Spracúvam…'
                : 'Working…'
              : sk
                ? 'Uložiť vyhľadávanie'
                : 'Save search'}
          </button>
          {photoError && (
            <button
              type="button"
              className="button"
              onClick={() => submit(true)}
            >
              {sk ? 'Uložiť bez fotky' : 'Save without image'}
            </button>
          )}
          <button type="button" className="button" onClick={() => close(false)}>
            {sk ? 'Zrušiť' : 'Cancel'}
          </button>
        </div>
      </fieldset>
    </form>
  );
}
