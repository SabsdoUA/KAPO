import { PagePending } from '../../components/primitives';
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { authPaths } from '../../app/authPaths';
import { ListingPhoto, price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import {
  loadCheckout,
  OrderError,
  requestQuote,
  searchPoints,
  submitOrder,
  type CheckoutOptions,
  type DeliveryOffer,
  type DeliveryPoint,
  type Quote,
  type RecipientField,
} from './api';
import {
  carrierName,
  errorMessage,
  fieldError,
  fieldLabel,
  serviceLabel,
  without,
} from './labels';
import { SimulatedBanner, Summary } from './OrderParts';
import './orders.css';

const autocomplete: Record<RecipientField, string> = {
  first_name: 'given-name',
  last_name: 'family-name',
  phone: 'tel',
  email: 'email',
  street: 'address-line1',
  house_number: 'address-line2',
  city: 'address-level2',
  postal_code: 'postal-code',
};

const unavailableText: Record<string, [string, string]> = {
  OWN_LISTING: ['Toto je tvoj inzerát.', 'This is your own listing.'],
  RESERVED: [
    'Predmet je rezervovaný pre iného kupujúceho.',
    'The item is reserved for another buyer.',
  ],
  SOLD: ['Predmet je predaný.', 'The item has been sold.'],
  REVIEW_PENDING: [
    'Inzerát sa práve kontroluje.',
    'The listing is being reviewed.',
  ],
  UNAVAILABLE: ['Predmet nie je na predaj.', 'The item is not for sale.'],
  NO_SHIPPING: [
    'Predajca neponúka doručenie. Osobný odber pripravujeme.',
    'The seller does not ship this item. In-person pickup is coming later.',
  ],
  NO_DELIVERY_SERVICE: [
    'Pre tento predmet zatiaľ nie je dostupný žiadny spôsob doručenia so známou cenou.',
    'No delivery method with a known price is available for this item yet.',
  ],
};

const offerKey = (offer: { carrier: string; service: string }) =>
  `${offer.carrier}.${offer.service}`;

export function CheckoutPage({
  lang,
  signedIn,
  email,
}: {
  lang: Locale;
  signedIn: boolean;
  email?: string | undefined;
}) {
  const { id = '' } = useParams();
  const nav = useNavigate();
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const [options, setOptions] = useState<CheckoutOptions>();
  const [loadError, setLoadError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!signedIn) return;
    const controller = new AbortController();
    loadCheckout(id, controller.signal)
      .then((value) => {
        setOptions(value);
        setLoadError('');
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof OrderError && error.status === 401) {
          nav(
            `${authPaths.login}?next=checkout&listing=${encodeURIComponent(id)}`,
            { replace: true },
          );
          return;
        }
        setLoadError(
          error instanceof OrderError &&
            (error.status === 404 || error.code === 'LISTING_NOT_FOUND')
            ? 'missing'
            : error instanceof OrderError
              ? error.code
              : 'NETWORK',
        );
      });
    return () => controller.abort();
  }, [id, signedIn, nav, attempt]);

  if (!signedIn) {
    return (
      <section className="checkout checkout-state">
        <h1>{t('Prihlás sa a pokračuj', 'Sign in to continue')}</h1>
        <p>
          {t(
            'Žiadosť o kúpu môže poslať iba prihlásený používateľ.',
            'Only signed-in users can send a purchase request.',
          )}
        </p>
        <Link
          className="button button-primary"
          to={`${authPaths.login}?next=checkout&listing=${encodeURIComponent(id)}`}
        >
          {t('Prihlásiť sa', 'Sign in')}
        </Link>
      </section>
    );
  }
  if (loadError) {
    return (
      <section className="checkout checkout-state" role="alert">
        <h1>
          {loadError === 'missing'
            ? t('Inzerát nie je dostupný', 'Listing unavailable')
            : t(
                'Objednávku sa nepodarilo načítať',
                'Checkout could not be loaded',
              )}
        </h1>
        <p>{loadError === 'missing' ? '' : errorMessage(lang, loadError)}</p>
        <div className="checkout-actions">
          {loadError !== 'missing' && (
            <button
              type="button"
              className="button"
              onClick={() => setAttempt((n) => n + 1)}
            >
              {t('Skúsiť znova', 'Try again')}
            </button>
          )}
          <Link className="button button-quiet" to="/">
            {t('Späť na trhovisko', 'Back to the marketplace')}
          </Link>
        </div>
      </section>
    );
  }
  if (!options) return <PagePending>{t('Načítavam…', 'Loading…')}</PagePending>;
  return (
    <CheckoutForm
      key={options.listing.revision_id}
      options={options}
      lang={lang}
      email={email}
      reload={() => setAttempt((n) => n + 1)}
    />
  );
}

type Profile = Partial<
  Record<
    | 'first_name'
    | 'last_name'
    | 'phone'
    | 'city'
    | 'shipping_address'
    | 'postal_code',
    string
  >
>;

function profileValues(
  profile: Profile,
  email?: string,
): Partial<Record<RecipientField, string>> {
  const address = (profile.shipping_address ?? '').trim();
  const match = /^(.*?)[\s,]+(\d+[A-Za-z]?(?:\/\d+[A-Za-z]?)?)$/.exec(address);
  return {
    first_name: profile.first_name ?? '',
    last_name: profile.last_name ?? '',
    phone: profile.phone ?? '',
    email: email ?? '',
    street: match ? match[1]! : address,
    house_number: match ? match[2]! : '',
    city: profile.city ?? '',
    postal_code: profile.postal_code ?? '',
  };
}

function CheckoutForm({
  options,
  lang,
  email,
  reload,
}: {
  options: CheckoutOptions;
  lang: Locale;
  email?: string | undefined;
  reload: () => void;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const nav = useNavigate();
  const formId = useId();
  const { listing } = options;
  const [selected, setSelected] = useState<string>(
    options.services.length === 1 ? offerKey(options.services[0]!) : '',
  );
  const offer = options.services.find((row) => offerKey(row) === selected);
  const [values, setValues] = useState<Partial<Record<RecipientField, string>>>(
    { email: email ?? '' },
  );
  const [points, setPoints] = useState<
    Record<string, DeliveryPoint | undefined>
  >({});
  const point = offer ? points[selected] : undefined;
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [quote, setQuote] = useState<Quote>();
  const [quoteError, setQuoteError] = useState('');
  const [changedQuote, setChangedQuote] = useState<Quote>();
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);
  const [existing, setExisting] = useState(options.open_order);
  const submission = useRef<{ key: string; body: string } | undefined>(
    undefined,
  );
  const fieldRefs = useRef<Record<string, HTMLElement | null>>({});

  useEffect(() => {
    // Prefill from the private profile; only empty fields are filled.
    const controller = new AbortController();
    fetch('/api/v1/me/profile', {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((profile: Profile | null) => {
        if (!profile) return;
        const prefill = profileValues(profile, email);
        setValues((current) => {
          const next = { ...current };
          for (const [name, value] of Object.entries(prefill) as [
            RecipientField,
            string,
          ][]) {
            if (!next[name] && value) next[name] = value;
          }
          return next;
        });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [email]);

  useEffect(() => {
    if (!offer) {
      setQuote(undefined);
      return;
    }
    let active = true;
    setQuoteError('');
    requestQuote(listing.id, offer.carrier, offer.service)
      .then((value) => active && setQuote(value))
      .catch((error: unknown) => {
        if (!active) return;
        setQuote(undefined);
        setQuoteError(error instanceof OrderError ? error.code : 'NETWORK');
      });
    return () => {
      active = false;
    };
  }, [listing.id, offer]);

  function update(name: RecipientField, value: string) {
    setValues((current) => ({ ...current, [name]: value }));
    if (errors[name]) setErrors((current) => without(current, name));
    setFormError('');
  }

  function focusFirst(found: Record<string, string>) {
    const order = ['delivery', 'point_id', ...(offer?.required_fields ?? [])];
    const first = order.find((name) => found[name]);
    if (first) requestAnimationFrame(() => fieldRefs.current[first]?.focus());
  }

  function validate(): Record<string, string> {
    const found: Record<string, string> = {};
    if (!offer) found.delivery = 'required';
    if (offer?.needs_point && !point) found.point_id = 'required';
    for (const name of offer?.required_fields ?? []) {
      if (!values[name]?.trim()) found[name] = 'required';
    }
    if (
      values.email &&
      offer?.required_fields.includes('email') &&
      !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(values.email.trim())
    )
      found.email = 'invalid_email';
    return found;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const found = validate();
    setErrors(found);
    if (Object.keys(found).length || !offer || !quote) {
      if (!quote && offer)
        setFormError(
          t('Počkaj na prepočet ceny.', 'Wait for the price to be calculated.'),
        );
      focusFirst(found);
      return;
    }
    const recipient = Object.fromEntries(
      offer.required_fields.map((name) => [name, values[name]?.trim() ?? '']),
    );
    const body = {
      listing_id: listing.id,
      quote_hash: quote.quote_hash,
      delivery: {
        carrier: offer.carrier,
        service: offer.service,
        ...(point ? { point_id: point.id } : {}),
      },
      recipient,
    };
    const serialized = JSON.stringify(body);
    // The same input keeps its key, so a double click or a retry after a timeout
    // replays the request instead of sending a second one.
    if (submission.current?.body !== serialized) {
      submission.current = { key: crypto.randomUUID(), body: serialized };
    }
    setBusy(true);
    setFormError('');
    try {
      const order = await submitOrder(submission.current.key, body);
      nav(`/orders/${order.id}`, { state: { created: true } });
    } catch (error) {
      if (!(error instanceof OrderError)) {
        setFormError(errorMessage(lang, 'NETWORK'));
      } else if (error.code === 'TERMS_CHANGED' && error.action?.quote) {
        setChangedQuote(error.action.quote as Quote);
      } else if (
        error.code === 'REQUEST_ALREADY_SENT' &&
        error.action?.order_id
      ) {
        setExisting({
          id: String(error.action.order_id),
          number: String(error.action.number ?? ''),
        });
      } else if (
        error.code === 'INVALID_FIELDS' ||
        error.code === 'DELIVERY_UNAVAILABLE'
      ) {
        const fields = { ...error.fields };
        setErrors(fields);
        setFormError(errorMessage(lang, error.code));
        focusFirst(fields);
      } else if (error.code === 'LISTING_UNAVAILABLE') {
        reload();
      } else {
        setFormError(errorMessage(lang, error.code));
      }
    } finally {
      setBusy(false);
    }
  }

  const unavailable = !options.purchase_possible;
  return (
    <article className="checkout" aria-labelledby={`${formId}-title`}>
      <header className="checkout-header">
        <Link className="text-link" to={`/listings/${listing.id}`}>
          {t('← Späť na inzerát', '← Back to the listing')}
        </Link>
        <h1 id={`${formId}-title`}>
          {t('Žiadosť o kúpu', 'Purchase request')}
        </h1>
        <p>
          {t(
            'Predajca dostane žiadosť v Správach a potvrdí ju alebo odmietne. Platba zatiaľ neprebieha.',
            'The seller receives the request in Messages and accepts or declines it. No payment is taken yet.',
          )}
        </p>
      </header>
      {options.simulated_carriers && <SimulatedBanner lang={lang} />}
      <section className="checkout-item" aria-label={t('Predmet', 'Item')}>
        <div className="checkout-photo">
          <ListingPhoto
            src={listing.image_url}
            alt={listing.title}
            lang={lang}
          />
        </div>
        <div>
          <strong>{listing.title}</strong>
          <span className="checkout-price">
            {price(listing.price_cents, lang)}
          </span>
          <small>
            {t('Predajca', 'Seller')}: {options.seller_name || '—'}
          </small>
        </div>
      </section>
      {existing ? (
        <section className="inline-notice" data-tone="info" role="status">
          <p>
            {t(
              'Žiadosť o kúpu tohto predmetu si už poslal',
              'You already sent a purchase request for this item',
            )}
            {existing.number ? ` (${existing.number})` : ''}.
          </p>
          <Link className="button button-sm" to={`/orders/${existing.id}`}>
            {t('Zobraziť žiadosť', 'View request')}
          </Link>
        </section>
      ) : unavailable ? (
        <section className="inline-notice" data-tone="error" role="alert">
          <p>
            {(sk
              ? unavailableText[
                  options.unavailable_reason ?? 'UNAVAILABLE'
                ]?.[0]
              : unavailableText[
                  options.unavailable_reason ?? 'UNAVAILABLE'
                ]?.[1]) ?? errorMessage(lang, 'LISTING_UNAVAILABLE')}
          </p>
        </section>
      ) : (
        <form
          className="checkout-form"
          noValidate
          onSubmit={(event) => void submit(event)}
        >
          <fieldset
            className="checkout-section"
            aria-invalid={!!errors.delivery}
            aria-describedby={
              errors.delivery ? `${formId}-delivery-error` : undefined
            }
          >
            <legend>{t('Spôsob doručenia', 'Delivery method')}</legend>
            <div className="delivery-options">
              {options.services.map((row, index) => {
                const key = offerKey(row);
                return (
                  <label
                    key={key}
                    className="delivery-option"
                    data-selected={key === selected || undefined}
                  >
                    <input
                      ref={
                        index === 0
                          ? (node) => void (fieldRefs.current.delivery = node)
                          : undefined
                      }
                      type="radio"
                      name="delivery"
                      value={key}
                      checked={key === selected}
                      onChange={() => {
                        setSelected(key);
                        setErrors((current) =>
                          without(current, 'delivery', 'point_id'),
                        );
                        setFormError('');
                      }}
                    />
                    <span>
                      <strong>
                        {serviceLabel(lang, row.carrier, row.service)}
                      </strong>
                      <small>{deliveryHint(lang, row)}</small>
                    </span>
                    <span className="delivery-price">
                      {price(row.price_cents, lang)}
                    </span>
                  </label>
                );
              })}
            </div>
            {errors.delivery && (
              <p className="field-error" id={`${formId}-delivery-error`}>
                {fieldError(lang, errors.delivery)}
              </p>
            )}
          </fieldset>
          {offer?.needs_point && (
            <PointPicker
              key={selected}
              lang={lang}
              offer={offer}
              selected={point}
              error={errors.point_id}
              inputRef={(node) => void (fieldRefs.current.point_id = node)}
              onSelect={(value) => {
                setPoints((current) => ({ ...current, [selected]: value }));
                setErrors((current) => without(current, 'point_id'));
              }}
            />
          )}
          {offer && (
            <fieldset className="checkout-section">
              <legend>
                {offer.service === 'address'
                  ? t('Adresa doručenia', 'Delivery address')
                  : t('Kontakt na príjemcu', 'Recipient contact')}
              </legend>
              <p className="checkout-hint">{contactHint(lang, offer)}</p>
              <div className="checkout-fields">
                {offer.required_fields.map((name) => (
                  <label key={name} className={`checkout-field field-${name}`}>
                    <span>{fieldLabel[name][sk ? 0 : 1]}</span>
                    <input
                      ref={(node) => void (fieldRefs.current[name] = node)}
                      className="input"
                      name={name}
                      type={
                        name === 'email'
                          ? 'email'
                          : name === 'phone'
                            ? 'tel'
                            : 'text'
                      }
                      inputMode={
                        name === 'phone'
                          ? 'tel'
                          : name === 'postal_code'
                            ? 'numeric'
                            : undefined
                      }
                      autoComplete={autocomplete[name]}
                      required
                      value={values[name] ?? ''}
                      aria-invalid={!!errors[name]}
                      aria-describedby={
                        errors[name] ? `${formId}-${name}-error` : undefined
                      }
                      onChange={(event) => update(name, event.target.value)}
                    />
                    {errors[name] && (
                      <small
                        className="field-error"
                        id={`${formId}-${name}-error`}
                      >
                        {fieldError(lang, errors[name])}
                      </small>
                    )}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <section
            className="checkout-section"
            aria-labelledby={`${formId}-summary`}
          >
            <h2 id={`${formId}-summary`}>{t('Súhrn', 'Summary')}</h2>
            {quote ? (
              <Summary lang={lang} values={quote} />
            ) : offer ? (
              quoteError ? (
                <p className="field-error" role="alert">
                  {errorMessage(lang, quoteError)}
                </p>
              ) : (
                <p role="status">
                  {t('Prepočítavam cenu…', 'Calculating the price…')}
                </p>
              )
            ) : (
              <p className="checkout-hint">
                {t(
                  'Vyber spôsob doručenia a zobrazíme celkovú cenu.',
                  'Choose a delivery method to see the total.',
                )}
              </p>
            )}
          </section>
          {changedQuote && quote && (
            <section
              className="inline-notice terms-changed"
              data-tone="error"
              role="alert"
            >
              <div>
                <strong>
                  {t('Podmienky sa zmenili', 'The terms changed')}
                </strong>
                <p>
                  {t(
                    'Cena predmetu alebo doručenia sa medzitým zmenila. Skontroluj nový súhrn a potvrď ho.',
                    'The item or delivery price changed in the meantime. Review the new summary and confirm it.',
                  )}
                </p>
                <Summary lang={lang} values={changedQuote} previous={quote} />
              </div>
              <div className="checkout-actions">
                <button
                  type="button"
                  className="button button-primary"
                  onClick={() => {
                    setQuote(changedQuote);
                    setChangedQuote(undefined);
                  }}
                >
                  {t('Potvrdiť nový súhrn', 'Confirm the new summary')}
                </button>
                <Link
                  className="button button-quiet"
                  to={`/listings/${listing.id}`}
                >
                  {t('Zrušiť', 'Cancel')}
                </Link>
              </div>
            </section>
          )}
          {formError && (
            <p className="field-error" role="alert">
              {formError}
            </p>
          )}
          <button
            type="submit"
            className="button button-primary button-lg checkout-submit"
            disabled={busy || !!changedQuote}
            aria-busy={busy}
          >
            {busy
              ? t('Odosielam…', 'Sending…')
              : t('Odoslať žiadosť o kúpu', 'Send purchase request')}
          </button>
          <p className="checkout-hint">
            {t(
              'Odoslaním žiadosti predmet ešte nekupuješ. Predajca ju musí potvrdiť.',
              'Sending the request does not complete the purchase. The seller must confirm it.',
            )}
          </p>
        </form>
      )}
    </article>
  );
}

function deliveryHint(lang: Locale, offer: DeliveryOffer) {
  const sk = lang === 'sk';
  if (offer.service === 'address')
    return sk
      ? 'Kuriér doručí na tvoju adresu'
      : 'A courier delivers to your address';
  if (offer.service === 'locker')
    return sk
      ? `Vyzdvihneš si v boxe ${carrierName[offer.carrier]} s kódom z SMS`
      : `Collect from a ${carrierName[offer.carrier]} locker with an SMS code`;
  return sk
    ? `Vyzdvihneš si na výdajnom mieste ${carrierName[offer.carrier]}`
    : `Collect at a ${carrierName[offer.carrier]} pickup point`;
}

function contactHint(lang: Locale, offer: DeliveryOffer) {
  const sk = lang === 'sk';
  const names = offer.required_fields.map((name) =>
    fieldLabel[name][sk ? 0 : 1].toLowerCase(),
  );
  return sk
    ? `${carrierName[offer.carrier]} pre tento spôsob doručenia potrebuje: ${names.join(', ')}.`
    : `${carrierName[offer.carrier]} needs these details for this delivery method: ${names.join(', ')}.`;
}

export function PointPicker({
  lang,
  offer,
  selected,
  error,
  inputRef,
  onSelect,
}: {
  lang: Locale;
  offer: DeliveryOffer;
  selected: DeliveryPoint | undefined;
  error: string | undefined;
  inputRef: (node: HTMLInputElement | null) => void;
  onSelect: (point: DeliveryPoint) => void;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const id = useId();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<DeliveryPoint[]>();
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle');
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(!selected);
  const term = query.trim();
  useEffect(() => {
    if (term.length < 2) {
      setResults(undefined);
      setState('idle');
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setState('loading');
      searchPoints(offer.carrier, offer.service, term, controller.signal)
        .then((value) => {
          setResults(value.items);
          setActive(-1);
          setState('idle');
        })
        .catch(() => {
          if (!controller.signal.aborted) setState('error');
        });
    }, 250);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [term, offer.carrier, offer.service]);
  const items = useMemo(() => results ?? [], [results]);
  function choose(point: DeliveryPoint) {
    onSelect(point);
    setOpen(false);
    setQuery('');
  }
  const kind =
    offer.service === 'locker'
      ? t('box', 'locker')
      : t('výdajné miesto', 'pickup point');
  return (
    <fieldset className="checkout-section" aria-invalid={!!error}>
      <legend>
        {offer.service === 'locker'
          ? t('Box na vyzdvihnutie', 'Collection locker')
          : t('Výdajné miesto', 'Pickup point')}
      </legend>
      {selected && !open ? (
        <div className="point-selected">
          <div>
            <strong>{selected.name}</strong>
            <span>{selected.address}</span>
          </div>
          <button
            type="button"
            className="button button-sm"
            onClick={() => setOpen(true)}
          >
            {t('Zmeniť', 'Change')}
          </button>
        </div>
      ) : (
        <div className="point-search">
          <label htmlFor={`${id}-q`}>
            {t(
              `Hľadaj ${kind} podľa mesta alebo PSČ`,
              `Search for a ${kind} by city or postal code`,
            )}
          </label>
          <input
            ref={inputRef}
            id={`${id}-q`}
            className="input"
            type="search"
            role="combobox"
            autoComplete="off"
            aria-expanded={items.length > 0}
            aria-controls={`${id}-list`}
            aria-activedescendant={
              active >= 0 ? `${id}-opt-${active}` : undefined
            }
            aria-invalid={!!error}
            aria-describedby={error ? `${id}-error` : undefined}
            placeholder={t(
              'napr. Košice alebo 040 01',
              'e.g. Košice or 040 01',
            )}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown' && items.length) {
                event.preventDefault();
                setActive((value) => Math.min(items.length - 1, value + 1));
              } else if (event.key === 'ArrowUp' && items.length) {
                event.preventDefault();
                setActive((value) => Math.max(0, value - 1));
              } else if (
                event.key === 'Enter' &&
                active >= 0 &&
                items[active]
              ) {
                event.preventDefault();
                choose(items[active]);
              } else if (event.key === 'Escape' && selected) {
                setOpen(false);
              }
            }}
          />
          {error && (
            <small className="field-error" id={`${id}-error`}>
              {error === 'required'
                ? t(`Vyber ${kind}.`, `Choose a ${kind}.`)
                : fieldError(lang, error)}
            </small>
          )}
          <p className="sr-only" role="status">
            {state === 'loading'
              ? t('Hľadám…', 'Searching…')
              : results
                ? t(
                    `Nájdené miesta: ${items.length}`,
                    `${items.length} locations found`,
                  )
                : ''}
          </p>
          {state === 'error' && (
            <small className="field-error">
              {errorMessage(lang, 'POINTS_UNAVAILABLE')}
            </small>
          )}
          {results && items.length === 0 && state === 'idle' && (
            <small className="checkout-hint">
              {t(
                'Nič sme nenašli. Skús iné mesto alebo PSČ.',
                'Nothing found. Try another city or postal code.',
              )}
            </small>
          )}
          {items.length > 0 && (
            <ul
              className="point-results"
              id={`${id}-list`}
              role="listbox"
              aria-label={t('Nájdené miesta', 'Locations found')}
            >
              {items.map((row, index) => (
                <li
                  key={row.id}
                  id={`${id}-opt-${index}`}
                  role="option"
                  aria-selected={index === active || row.id === selected?.id}
                  data-active={index === active || undefined}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(row)}
                >
                  <strong>{row.name}</strong>
                  <span>{row.address}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </fieldset>
  );
}
