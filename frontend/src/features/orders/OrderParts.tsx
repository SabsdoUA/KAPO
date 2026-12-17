import { PagePending } from '../../components/primitives';
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ListingPhoto, price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import {
  cancelOrder,
  decideOrder,
  labelUrl,
  loadOrder,
  OrderError,
  packetaSendUrl,
  packetaTrackingUrl,
  shipmentAction,
  type Order,
  type OrderCardSnapshot,
  type Quote,
} from './api';
import {
  errorMessage,
  fieldError,
  handoverLabel,
  reasonLabel,
  registrationLabel,
  serviceLabel,
  statusLabel,
  without,
} from './labels';
import { ProtectionPanel } from './ProtectionPanel';
import { OrderReview } from './Reviews';

export function SimulatedBanner({ lang }: { lang: Locale }) {
  return (
    <p className="simulated-banner" role="note">
      <strong>TEST</strong>
      {lang === 'sk'
        ? 'Testovací profil: dopravcovia sú simulovaní. Nevzniká žiadna skutočná zásielka ani poplatok.'
        : 'Test profile: carriers are simulated. No real shipment or charge is created.'}
    </p>
  );
}

type SummaryValues = Pick<
  Quote,
  'item_cents' | 'shipping_cents' | 'fee_cents' | 'total_cents'
>;

export function Summary({
  lang,
  values,
  previous,
}: {
  lang: Locale;
  values: SummaryValues;
  previous?: SummaryValues | undefined;
}) {
  const sk = lang === 'sk';
  const rows: [keyof SummaryValues, string][] = [
    ['item_cents', sk ? 'Cena predmetu' : 'Item price'],
    ['shipping_cents', sk ? 'Doručenie' : 'Delivery'],
    ['fee_cents', sk ? 'Poplatok KAPO pre kupujúceho' : 'KAPO buyer fee'],
  ];
  return (
    <>
      <dl className="order-summary">
        {rows.map(([key, label]) => (
          <div
            key={key}
            data-changed={
              previous && previous[key] !== values[key] ? true : undefined
            }
          >
            <dt>{label}</dt>
            <dd>
              {previous && previous[key] !== values[key] && (
                <s>{price(previous[key], lang)}</s>
              )}{' '}
              {price(values[key], lang)}
            </dd>
          </div>
        ))}
        <div
          className="order-summary-total"
          data-changed={
            previous && previous.total_cents !== values.total_cents
              ? true
              : undefined
          }
        >
          <dt>{sk ? 'Spolu' : 'Total'}</dt>
          <dd>
            {previous && previous.total_cents !== values.total_cents && (
              <s>{price(previous.total_cents, lang)}</s>
            )}{' '}
            {price(values.total_cents, lang)}
          </dd>
        </div>
      </dl>
      <p className="checkout-hint">
        {sk
          ? 'Ceny sú v EUR. Províziu KAPO 3 % z ceny predmetu platí predajca, kupujúci neplatí žiadny poplatok.'
          : 'Prices are in EUR. KAPO’s 3% commission on the item price is paid by the seller; buyers pay no fee.'}
      </p>
    </>
  );
}

export function deliveryText(lang: Locale, order: Pick<Order, 'delivery'>) {
  const { carrier, service, point_name, point_address } = order.delivery;
  const label = serviceLabel(lang, carrier, service);
  if (service === 'address')
    return point_address ? `${label}: ${point_address}` : label;
  return point_name
    ? `${label}: ${point_name}${point_address ? ` (${point_address})` : ''}`
    : label;
}

function recipientText(recipient: NonNullable<Order['recipient']>) {
  const name = [recipient.first_name, recipient.last_name]
    .filter(Boolean)
    .join(' ');
  const street = [recipient.street, recipient.house_number]
    .filter(Boolean)
    .join(' ');
  const town = [recipient.postal_code, recipient.city]
    .filter(Boolean)
    .join(' ');
  return [name, street, town, recipient.phone, recipient.email]
    .filter(Boolean)
    .join(', ');
}

/** The order as stored by Commerce, loaded fresh so both sides see the current state. */
export function OrderPanel({
  orderId,
  lang,
  fallback,
  onChange,
  compact,
}: {
  orderId: string;
  lang: Locale;
  fallback?: OrderCardSnapshot | undefined;
  onChange?: () => void;
  compact?: boolean;
}) {
  const [order, setOrder] = useState<Order>();
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    loadOrder(orderId, controller.signal)
      .then((value) => {
        setOrder(value);
        setError('');
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(reason instanceof OrderError ? reason.code : 'NETWORK');
      });
    return () => controller.abort();
  }, [orderId, tick]);
  // While the carrier call is in flight, look again shortly.
  const pending = order?.shipment?.registration === 'submitting';
  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(() => setTick((n) => n + 1), 3000);
    return () => window.clearTimeout(timer);
  }, [pending, tick]);
  if (!order) {
    if (fallback)
      return (
        <SnapshotCard
          lang={lang}
          card={fallback}
          note={error ? errorMessage(lang, error) : undefined}
        />
      );
    return error ? (
      <p role="alert">{errorMessage(lang, error)}</p>
    ) : (
      <PagePending>{lang === 'sk' ? 'Načítavam…' : 'Loading…'}</PagePending>
    );
  }
  return (
    <OrderView
      order={order}
      lang={lang}
      compact={compact}
      onUpdate={(value) => {
        setOrder(value);
        onChange?.();
      }}
      reload={() => setTick((n) => n + 1)}
    />
  );
}

export function SnapshotCard({
  lang,
  card,
  note,
}: {
  lang: Locale;
  card: OrderCardSnapshot;
  note?: string | undefined;
}) {
  return (
    <div className="order-card" data-status={card.status}>
      <div className="order-card-head">
        <div className="order-card-photo">
          <ListingPhoto src={card.image_url} alt="" lang={lang} />
        </div>
        <div>
          <strong>{card.title}</strong>
          <small>
            {card.number} · {price(card.total_cents, lang)}
          </small>
          <span className="order-status" data-status={card.status}>
            {statusLabel(lang, card.status)}
          </span>
        </div>
      </div>
      {note && <small className="field-error">{note}</small>}
    </div>
  );
}

function OrderView({
  order,
  lang,
  compact,
  onUpdate,
  reload,
}: {
  order: Order;
  lang: Locale;
  compact?: boolean | undefined;
  onUpdate: (order: Order) => void;
  reload: () => void;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const seller = order.role === 'seller';
  return (
    <div className="order-card" data-status={order.status}>
      {order.simulated && <SimulatedBanner lang={lang} />}
      <div className="order-card-head">
        <div className="order-card-photo">
          <ListingPhoto src={order.listing.image_url} alt="" lang={lang} />
        </div>
        <div>
          <Link to={`/listings/${order.listing.id}`}>
            <strong>{order.listing.title}</strong>
          </Link>
          <small>
            {t('Objednávka', 'Order')} {order.number}
          </small>
          <span className="order-status" data-status={order.status}>
            {statusLabel(lang, order.status)}
          </span>
          {order.status_reason && (
            <small>{reasonLabel(lang, order.status_reason)}</small>
          )}
        </div>
      </div>
      <dl className="order-facts">
        <div>
          <dt>{seller ? t('Kupujúci', 'Buyer') : t('Predajca', 'Seller')}</dt>
          <dd>{(seller ? order.buyer_name : order.seller_name) || '—'}</dd>
        </div>
        <div>
          <dt>{t('Doručenie', 'Delivery')}</dt>
          <dd>{deliveryText(lang, order)}</dd>
        </div>
        <div>
          <dt>{t('Cena predmetu', 'Item price')}</dt>
          <dd>{price(order.item_cents, lang)}</dd>
        </div>
        <div>
          <dt>{t('Cena doručenia', 'Delivery price')}</dt>
          <dd>{price(order.shipping_cents, lang)}</dd>
        </div>
        <div className="order-facts-total">
          <dt>{t('Kupujúci platí spolu', 'Buyer pays in total')}</dt>
          <dd>{price(order.total_cents, lang)}</dd>
        </div>
        {seller && order.seller_amounts && (
          <div>
            <dt>
              {t(
                'Provízia KAPO 3 % / dostaneš',
                'KAPO 3% commission / you receive',
              )}
            </dt>
            <dd>
              {price(order.seller_amounts.commission_cents, lang)} /{' '}
              {price(order.seller_amounts.net_cents, lang)}
            </dd>
          </div>
        )}
        {order.recipient && Object.keys(order.recipient).length > 0 && (
          <div>
            <dt>{t('Príjemca', 'Recipient')}</dt>
            <dd>{recipientText(order.recipient)}</dd>
          </div>
        )}
      </dl>
      {seller && order.status === 'awaiting_seller' && (
        <SellerDecision
          order={order}
          lang={lang}
          onUpdate={onUpdate}
          reload={reload}
        />
      )}
      {order.status === 'accepted' && order.shipment && (
        <ShipmentView
          order={order}
          lang={lang}
          onUpdate={onUpdate}
          compact={compact}
        />
      )}
      <ProtectionPanel order={order} lang={lang} onUpdate={onUpdate} />
      <OrderReview order={order} lang={lang} onUpdate={onUpdate} />
      {!seller && order.status === 'awaiting_seller' && (
        <p className="checkout-hint">
          {t(
            'Dáme ti vedieť v Správach, keď predajca odpovie.',
            'We’ll let you know in Messages when the seller answers.',
          )}
        </p>
      )}
    </div>
  );
}

type ParcelField = 'weight_g' | 'length_cm' | 'width_cm' | 'height_cm';
type SenderField =
  'name' | 'phone' | 'street' | 'house_number' | 'city' | 'postal_code';

function SellerDecision({
  order,
  lang,
  onUpdate,
  reload,
}: {
  order: Order;
  lang: Locale;
  onUpdate: (order: Order) => void;
  reload: () => void;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const id = useId();
  const [mode, setMode] = useState<'idle' | 'accept' | 'decline'>('idle');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [parcel, setParcel] = useState<Record<ParcelField, string>>({
    weight_g: '',
    length_cm: '',
    width_cm: '',
    height_cm: '',
  });
  const [sender, setSender] = useState<Record<SenderField, string>>({
    name: '',
    phone: '',
    street: '',
    house_number: '',
    city: '',
    postal_code: '',
  });
  const firstField = useRef<HTMLInputElement>(null);
  const gls = order.delivery.carrier === 'gls';
  // Packeta asks for the parcel size itself when the seller creates the parcel there.
  const packeta = order.delivery.carrier === 'packeta';
  useEffect(() => {
    if (mode === 'accept') firstField.current?.focus();
  }, [mode]);

  async function send(
    decision: 'accept' | 'decline',
    body: Record<string, unknown>,
  ) {
    // A repeated identical decision returns the recorded one on the server.
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      onUpdate(await decideOrder(order.id, { decision, ...body }));
    } catch (reason) {
      if (reason instanceof OrderError) {
        setErrors(reason.fields);
        setError(errorMessage(lang, reason.code));
        if (
          reason.code === 'ITEM_NOT_AVAILABLE' ||
          reason.code === 'ALREADY_DECIDED'
        )
          reload();
      } else setError(errorMessage(lang, 'NETWORK'));
    } finally {
      setBusy(false);
    }
  }

  function accept(event: FormEvent) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (packeta) {
      void send('accept', {});
      return;
    }
    const numbers = Object.fromEntries(
      (Object.keys(parcel) as ParcelField[]).map((name) => {
        const value = Number.parseInt(parcel[name], 10);
        if (
          !Number.isFinite(value) ||
          value < 1 ||
          String(value) !== parcel[name].trim()
        )
          found[name] = 'required';
        return [name, value];
      }),
    );
    if (gls)
      for (const name of Object.keys(sender) as SenderField[])
        if (!sender[name].trim()) found[`sender.${name}`] = 'required';
    setErrors(found);
    if (Object.keys(found).length) {
      setError(errorMessage(lang, 'INVALID_FIELDS'));
      return;
    }
    void send('accept', { parcel: numbers, ...(gls ? { sender } : {}) });
  }

  const parcelLabels: Record<ParcelField, string> = {
    weight_g: t('Hmotnosť balíka (g)', 'Parcel weight (g)'),
    length_cm: t('Dĺžka (cm)', 'Length (cm)'),
    width_cm: t('Šírka (cm)', 'Width (cm)'),
    height_cm: t('Výška (cm)', 'Height (cm)'),
  };
  const senderLabels: Record<SenderField, string> = {
    name: t('Meno odosielateľa', 'Sender name'),
    phone: t('Telefón', 'Phone'),
    street: t('Ulica', 'Street'),
    house_number: t('Číslo domu', 'House number'),
    city: t('Mesto', 'City'),
    postal_code: t('PSČ', 'Postal code'),
  };
  const input = (
    name: string,
    label: string,
    value: string,
    change: (value: string) => void,
    ref?: React.Ref<HTMLInputElement>,
    numeric = false,
  ) => (
    <label key={name} className="checkout-field">
      <span>{label}</span>
      <input
        ref={ref}
        className="input"
        inputMode={numeric ? 'numeric' : undefined}
        value={value}
        aria-invalid={!!errors[name]}
        aria-describedby={errors[name] ? `${id}-${name}` : undefined}
        onChange={(event) => {
          change(event.target.value);
          if (errors[name]) setErrors((current) => without(current, name));
        }}
      />
      {errors[name] && (
        <small className="field-error" id={`${id}-${name}`}>
          {fieldError(lang, errors[name])}
        </small>
      )}
    </label>
  );

  if (mode === 'accept') {
    return (
      <form className="decision-form" noValidate onSubmit={accept}>
        <h3>
          {t(
            'Prijať žiadosť a pripraviť zásielku',
            'Accept and prepare the shipment',
          )}
        </h3>
        {packeta ? (
          <p className="checkout-hint">
            {t(
              'Po prijatí vytvoríš zásielku v Packete. Hmotnosť, rozmery a konečnú cenu dopravy vyplníš až tam.',
              'After accepting, you create the parcel in Packeta. Its weight, size and final shipping cost are handled there.',
            )}
          </p>
        ) : (
          <>
            <p className="checkout-hint">
              {t(
                'Rozmery a hmotnosť zabaleného balíka ovplyvňujú cenu dopravcu. Maximum je 5 kg a 60 × 40 × 35 cm.',
                'The packed parcel’s size and weight affect the carrier rate. The maximum is 5 kg and 60 × 40 × 35 cm.',
              )}
            </p>
            <div className="checkout-fields">
              {(Object.keys(parcel) as ParcelField[]).map((name, index) =>
                input(
                  name,
                  parcelLabels[name],
                  parcel[name],
                  (value) =>
                    setParcel((current) => ({ ...current, [name]: value })),
                  index === 0 ? firstField : undefined,
                  true,
                ),
              )}
            </div>
          </>
        )}
        {gls && (
          <>
            <p className="checkout-hint">
              {t(
                'Kuriér GLS si balík vyzdvihne na tejto adrese.',
                'The GLS courier collects the parcel from this address.',
              )}
            </p>
            <div className="checkout-fields">
              {(Object.keys(sender) as SenderField[]).map((name) =>
                input(
                  `sender.${name}`,
                  senderLabels[name],
                  sender[name],
                  (value) =>
                    setSender((current) => ({ ...current, [name]: value })),
                ),
              )}
            </div>
          </>
        )}
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        <div className="checkout-actions">
          <button
            type="submit"
            className="button button-primary"
            disabled={busy}
            aria-busy={busy}
          >
            {busy
              ? t('Prijímam…', 'Accepting…')
              : packeta
                ? t('Prijať žiadosť', 'Accept request')
                : t(
                    'Prijať a zaregistrovať zásielku',
                    'Accept and register the shipment',
                  )}
          </button>
          <button
            type="button"
            className="button button-quiet"
            disabled={busy}
            onClick={() => setMode('idle')}
          >
            {t('Späť', 'Back')}
          </button>
        </div>
      </form>
    );
  }
  if (mode === 'decline') {
    return (
      <div
        className="decision-form"
        role="group"
        aria-label={t('Odmietnuť žiadosť', 'Decline the request')}
      >
        <p>
          {t(
            'Naozaj chceš žiadosť odmietnuť? Predmet zostane dostupný pre ostatných.',
            'Decline this request? The item stays available to others.',
          )}
        </p>
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        <div className="checkout-actions">
          <button
            type="button"
            className="button button-danger"
            disabled={busy}
            aria-busy={busy}
            onClick={() => void send('decline', {})}
          >
            {t('Odmietnuť žiadosť', 'Decline request')}
          </button>
          <button
            type="button"
            className="button button-quiet"
            disabled={busy}
            onClick={() => setMode('idle')}
          >
            {t('Späť', 'Back')}
          </button>
        </div>
      </div>
    );
  }
  return (
    <div className="checkout-actions">
      <button
        type="button"
        className="button button-primary"
        onClick={() => setMode('accept')}
      >
        {t('Prijať', 'Accept')}
      </button>
      <button
        type="button"
        className="button"
        onClick={() => setMode('decline')}
      >
        {t('Odmietnuť', 'Decline')}
      </button>
    </div>
  );
}

function ShipmentView({
  order,
  lang,
  onUpdate,
  compact,
}: {
  order: Order;
  lang: Locale;
  onUpdate: (order: Order) => void;
  compact?: boolean | undefined;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const shipment = order.shipment!;
  const seller = order.role === 'seller';
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [fields, setFields] = useState<Record<string, string>>({});
  // Packeta parcels are created by the seller in Packeta, then confirmed here by number.
  const packeta = order.delivery.carrier === 'packeta';
  async function act(
    action: 'retry' | 'handover' | 'refresh',
    body?: Record<string, string>,
  ) {
    setBusy(action);
    setError('');
    setFields({});
    try {
      onUpdate(await shipmentAction(order.id, action, body));
    } catch (reason) {
      if (reason instanceof OrderError) setFields(reason.fields);
      setError(
        errorMessage(
          lang,
          reason instanceof OrderError ? reason.code : 'NETWORK',
        ),
      );
    } finally {
      setBusy('');
    }
  }
  const [confirmCancel, setConfirmCancel] = useState(false);
  async function cancel() {
    setBusy('cancel');
    setError('');
    try {
      onUpdate(await cancelOrder(order.id));
    } catch (reason) {
      setError(
        errorMessage(
          lang,
          reason instanceof OrderError ? reason.code : 'NETWORK',
        ),
      );
      setConfirmCancel(false);
    } finally {
      setBusy('');
    }
  }
  const registered = shipment.registration === 'registered';
  const cancellable =
    seller &&
    shipment.registration !== 'submitting' &&
    ['not_ready', 'awaiting_handover'].includes(shipment.handover);
  return (
    <section className="shipment" aria-label={t('Zásielka', 'Shipment')}>
      <h3>{t('Zásielka', 'Shipment')}</h3>
      <ol className="shipment-steps">
        <li data-done>
          {t('Kúpa potvrdená predajcom', 'Purchase confirmed by the seller')}
        </li>
        <li
          data-done={registered || undefined}
          data-problem={
            (!packeta &&
              ['failed', 'unknown'].includes(shipment.registration)) ||
            undefined
          }
        >
          {packeta
            ? registered
              ? t('Zásielka vytvorená v Packete', 'Parcel created in Packeta')
              : t('Zásielku vytvoríš v Packete', 'Create the parcel in Packeta')
            : registrationLabel(lang, shipment.registration)}
        </li>
        <li data-done={shipment.handover === 'carrier_confirmed' || undefined}>
          {handoverLabel(lang, shipment.handover)}
        </li>
      </ol>
      {seller &&
        packeta &&
        ['not_ready', 'awaiting_handover'].includes(shipment.handover) && (
          <PacketaHandoff
            lang={lang}
            current={shipment.tracking_number}
            busy={busy === 'retry'}
            fieldError={fields.tracking_number}
            onConfirm={(number) =>
              void act('retry', { tracking_number: number })
            }
          />
        )}
      {registered && (
        <dl className="order-facts">
          {shipment.tracking_number && (
            <div>
              <dt>{t('Číslo zásielky', 'Shipment number')}</dt>
              <dd>
                {packeta ? (
                  <a
                    href={packetaTrackingUrl(lang, shipment.tracking_number)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <code>{shipment.tracking_number}</code>
                  </a>
                ) : (
                  <code>{shipment.tracking_number}</code>
                )}
              </dd>
            </div>
          )}
          {seller && shipment.drop_off_code && (
            <div>
              <dt>{t('Kód na podanie', 'Drop-off code')}</dt>
              <dd>
                <code>{shipment.drop_off_code}</code>
              </dd>
            </div>
          )}
          {shipment.carrier_status && (
            <div>
              <dt>{t('Stav u dopravcu', 'Carrier status')}</dt>
              <dd>{shipment.carrier_status}</dd>
            </div>
          )}
        </dl>
      )}
      {seller && registered && shipment.handover !== 'carrier_confirmed' && (
        <div className="handover-help">
          <strong>
            {t('Ako odovzdať balík', 'How to hand over the parcel')}
          </strong>
          <p>
            {shipment.instructions === 'gls_courier_pickup'
              ? t(
                  'Vytlač štítok a nalep ho na balík. Kuriér GLS si balík vyzdvihne na adrese odosielateľa, prípadne ho odovzdaj v GLS ParcelShope.',
                  'Print the label and stick it on the parcel. The GLS courier collects it from the sender address, or hand it in at a GLS ParcelShop.',
                )
              : t(
                  'Napíš na balík podací kód z aplikácie Packeta a meno príjemcu. Do 5 dní ho vlož do Z-BOXu alebo odnes na podacie miesto Packeta.',
                  'Write the drop-off code from the Packeta app and the recipient’s name on the parcel. Within 5 days, put it in a Z-BOX or take it to a Packeta drop-off point.',
                )}
          </p>
        </div>
      )}
      {seller && !compact && !packeta && shipment.parcel && (
        <small className="checkout-hint">
          {t('Balík', 'Parcel')}: {shipment.parcel.weight_g} g,{' '}
          {shipment.parcel.length_cm} × {shipment.parcel.width_cm} ×{' '}
          {shipment.parcel.height_cm} cm
          {shipment.attempts
            ? ` · ${t('pokusy o registráciu', 'registration attempts')}: ${shipment.attempts}`
            : ''}
        </small>
      )}
      {seller && !packeta && shipment.last_error && !registered && (
        <small className="field-error">{shipment.last_error}</small>
      )}
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      <div className="checkout-actions">
        {seller && registered && shipment.label_available && (
          <a
            className="button button-primary"
            href={labelUrl(order.id)}
            target="_blank"
            rel="noreferrer"
          >
            {shipment.simulated
              ? t('Stiahnuť TESTOVACÍ štítok', 'Download TEST label')
              : t('Stiahnuť štítok (PDF)', 'Download label (PDF)')}
          </a>
        )}
        {seller &&
          !packeta &&
          ['failed', 'unknown', 'not_started'].includes(
            shipment.registration,
          ) && (
            <button
              type="button"
              className="button button-primary"
              disabled={!!busy}
              aria-busy={busy === 'retry'}
              onClick={() => void act('retry')}
            >
              {shipment.registration === 'unknown'
                ? t('Overiť a skúsiť znova', 'Check and try again')
                : t('Zaregistrovať znova', 'Register again')}
            </button>
          )}
        {seller && registered && shipment.handover === 'awaiting_handover' && (
          <button
            type="button"
            className="button"
            disabled={!!busy}
            aria-busy={busy === 'handover'}
            onClick={() => void act('handover')}
          >
            {t('Balík som odovzdal', 'I handed over the parcel')}
          </button>
        )}
        {registered && packeta && shipment.tracking_number && (
          <a
            className="button button-quiet"
            href={packetaTrackingUrl(lang, shipment.tracking_number)}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t('Sledovať v Packete', 'Track in Packeta')}
          </a>
        )}
        {registered &&
          (!packeta || shipment.simulated) &&
          shipment.handover !== 'carrier_confirmed' && (
            <button
              type="button"
              className="button button-quiet"
              disabled={!!busy}
              aria-busy={busy === 'refresh'}
              onClick={() => void act('refresh')}
            >
              {t('Overiť stav u dopravcu', 'Check carrier status')}
            </button>
          )}
        {cancellable && !confirmCancel && (
          <button
            type="button"
            className="button button-quiet"
            disabled={!!busy}
            onClick={() => setConfirmCancel(true)}
          >
            {t('Zrušiť objednávku', 'Cancel order')}
          </button>
        )}
      </div>
      {cancellable && confirmCancel && (
        <div
          className="decision-form"
          role="group"
          aria-label={t('Zrušiť objednávku', 'Cancel the order')}
        >
          <p>
            {packeta
              ? t(
                  'Zrušiť objednávku? Kupujúci dostane správu a predmet sa vráti do predaja. Zásielku, ktorú si už vytvoril v Packete, zruš v aplikácii Packeta.',
                  'Cancel this order? The buyer is told and the item goes back on sale. If you already created the parcel in Packeta, cancel it in the Packeta app.',
                )
              : t(
                  'Zrušiť objednávku? Zásielku stiahneme u dopravcu, kupujúci dostane správu a predmet sa vráti do predaja.',
                  'Cancel this order? The shipment is withdrawn at the carrier, the buyer is told and the item goes back on sale.',
                )}
          </p>
          <div className="checkout-actions">
            <button
              type="button"
              className="button button-danger"
              disabled={!!busy}
              aria-busy={busy === 'cancel'}
              onClick={() => void cancel()}
            >
              {t('Zrušiť objednávku', 'Cancel order')}
            </button>
            <button
              type="button"
              className="button button-quiet"
              disabled={!!busy}
              onClick={() => setConfirmCancel(false)}
            >
              {t('Späť', 'Back')}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

/** Packeta has no prefill or callback for private senders: link out, then take the number. */
function PacketaHandoff({
  lang,
  current,
  busy,
  fieldError: code,
  onConfirm,
}: {
  lang: Locale;
  current: string;
  busy: boolean;
  fieldError: string | undefined;
  onConfirm: (number: string) => void;
}) {
  const t = (skText: string, enText: string) =>
    lang === 'sk' ? skText : enText;
  const id = useId();
  const [number, setNumber] = useState(current);
  return (
    <div className="handover-help packeta-handoff">
      <strong>
        {current
          ? t('Zmeniť číslo zásielky', 'Change the shipment number')
          : t('Vytvor zásielku v Packete', 'Create the parcel in Packeta')}
      </strong>
      {!current && (
        <>
          <p>
            {t(
              'V aplikácii Packeta ťukni na Odoslať zásielku a vyplň príjemcu a miesto doručenia z tejto objednávky. Hmotnosť, rozmery a konečnú cenu dopravy vyplníš a zaplatíš priamo v Packete. Táto objednávka tu zostane otvorená, kým sa nevrátiš.',
              'In the Packeta app, tap Send a parcel and enter the recipient and delivery place from this order. You enter the weight and size and pay the final shipping cost in Packeta. This order stays open here until you come back.',
            )}
          </p>
          <a
            className="button button-primary"
            href={packetaSendUrl(lang)}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t('Pokračovať v Packete', 'Continue to Packeta')}
          </a>
        </>
      )}
      <form
        className="packeta-confirm"
        noValidate
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          onConfirm(number);
        }}
      >
        <label className="checkout-field">
          <span>
            {t(
              'Číslo zásielky z Packety (začína písmenom Z)',
              'Packeta shipment number (starts with Z)',
            )}
          </span>
          <input
            className="input"
            value={number}
            autoComplete="off"
            placeholder="Z1234567890"
            aria-invalid={!!code}
            aria-describedby={code ? `${id}-number` : undefined}
            onChange={(event) => setNumber(event.target.value)}
          />
          {code && (
            <small className="field-error" id={`${id}-number`}>
              {fieldError(lang, code)}
            </small>
          )}
        </label>
        <button
          type="submit"
          className="button"
          disabled={busy || number.trim() === current}
          aria-busy={busy}
        >
          {current
            ? t('Uložiť číslo', 'Save number')
            : t(
                'Potvrdiť vytvorenie zásielky',
                'Confirm the parcel is created',
              )}
        </button>
      </form>
    </div>
  );
}
