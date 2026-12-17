import { PagePending } from '../../components/primitives';
import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { authPaths } from '../../app/authPaths';
import { ListingPhoto, price } from '../../app/listingUi';
import { Glyph } from '../../components/Glyph';
import type { Locale } from '../../locales';
import { listOrders, loadOrder, OrderError, type Order } from './api';
import { errorMessage, serviceLabel, statusLabel } from './labels';
import { deliveryText, OrderPanel } from './OrderParts';
import { PurchaseReview } from './Reviews';
import '../privacy/privacySettings.css';
import './orders.css';

function SignInPrompt({ lang, next }: { lang: Locale; next: string }) {
  const sk = lang === 'sk';
  return (
    <section className="checkout checkout-state">
      <h1>{sk ? 'Prihlás sa a pokračuj' : 'Sign in to continue'}</h1>
      <Link
        className="button button-primary"
        to={`${authPaths.login}?next=${next}`}
      >
        {sk ? 'Prihlásiť sa' : 'Sign in'}
      </Link>
    </section>
  );
}

export function OrderPage({
  lang,
  signedIn,
}: {
  lang: Locale;
  signedIn: boolean;
}) {
  const { id = '' } = useParams();
  const location = useLocation();
  const created =
    (location.state as { created?: boolean } | null)?.created === true;
  const sk = lang === 'sk';
  const [order, setOrder] = useState<Order>();
  const [error, setError] = useState('');
  useEffect(() => {
    if (!signedIn) return;
    const controller = new AbortController();
    loadOrder(id, controller.signal)
      .then(setOrder)
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(reason instanceof OrderError ? reason.code : 'NETWORK');
      });
    return () => controller.abort();
  }, [id, signedIn]);
  if (!signedIn) return <SignInPrompt lang={lang} next="purchases" />;
  return (
    <article className="checkout order-page">
      <header className="checkout-header">
        <Link
          className="text-link"
          to={order?.role === 'seller' ? '/messages' : '/purchases'}
        >
          {order?.role === 'seller'
            ? sk
              ? '← Správy'
              : '← Messages'
            : sk
              ? '← Moje nákupy'
              : '← My purchases'}
        </Link>
        {created && order ? (
          <>
            <h1>
              {sk ? 'Žiadosť o kúpu je odoslaná' : 'Purchase request sent'}
            </h1>
            <div role="status">
              <dl className="order-confirmation">
                <div>
                  <dt>{sk ? 'Číslo objednávky' : 'Order number'}</dt>
                  <dd>{order.number}</dd>
                </div>
                <div>
                  <dt>{sk ? 'Spôsob doručenia' : 'Delivery method'}</dt>
                  <dd>{deliveryText(lang, order)}</dd>
                </div>
                <div>
                  <dt>{sk ? 'Stav' : 'Status'}</dt>
                  <dd>{statusLabel(lang, order.status)}</dd>
                </div>
              </dl>
            </div>
          </>
        ) : (
          <h1>
            {order
              ? `${sk ? 'Objednávka' : 'Order'} ${order.number}`
              : sk
                ? 'Objednávka'
                : 'Order'}
          </h1>
        )}
      </header>
      {error ? (
        <p role="alert">{errorMessage(lang, error)}</p>
      ) : order ? (
        <OrderPanel
          key={order.id + order.version}
          orderId={order.id}
          lang={lang}
        />
      ) : (
        <PagePending>{sk ? 'Načítavam…' : 'Loading…'}</PagePending>
      )}
      {created && (
        <p className="checkout-hint">
          {sk
            ? 'Predajca dostal žiadosť v Správach. Jeho rozhodnutie uvidíš v Správach aj tu.'
            : 'The seller received the request in Messages. You will see the decision in Messages and here.'}{' '}
          <Link to="/messages">{sk ? 'Otvoriť Správy' : 'Open Messages'}</Link>
        </p>
      )}
    </article>
  );
}

export function PurchasesPage({
  lang,
  signedIn,
}: {
  lang: Locale;
  signedIn: boolean;
}) {
  const sk = lang === 'sk';
  const [items, setItems] = useState<Order[]>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!signedIn) return;
    const controller = new AbortController();
    listOrders('buyer', controller.signal)
      .then((value) => {
        setItems(value.items);
        setError('');
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(reason instanceof OrderError ? reason.code : 'NETWORK');
      });
    return () => controller.abort();
  }, [signedIn, attempt]);
  if (!signedIn) return <SignInPrompt lang={lang} next="purchases" />;
  return (
    <section className="orders-list">
      <h1 className="sr-only">{sk ? 'Moje nákupy' : 'My purchases'}</h1>
      {error ? (
        <p role="alert" className="failure">
          {errorMessage(lang, error)}{' '}
          <button
            type="button"
            className="button button-sm"
            onClick={() => setAttempt((n) => n + 1)}
          >
            {sk ? 'Skúsiť znova' : 'Try again'}
          </button>
        </p>
      ) : !items ? (
        <PagePending>{sk ? 'Načítavam…' : 'Loading…'}</PagePending>
      ) : items.length === 0 ? (
        <div className="settings-card empty-state">
          <h2>
            <Glyph name="package" />
            {sk ? 'Zatiaľ žiadne nákupy' : 'No purchases yet'}
          </h2>
          <p>
            {sk
              ? 'Keď pošleš žiadosť o kúpu, nájdeš ju tu.'
              : 'Purchase requests you send appear here.'}
          </p>
          <Link className="button settings-action" to="/">
            {sk ? 'Prehliadať ponuky' : 'Browse listings'}
          </Link>
        </div>
      ) : (
        <ul className="order-rows">
          {items.map((order) => (
            <li key={order.id}>
              <Link to={`/orders/${order.id}`} className="order-row">
                <span className="order-card-photo">
                  <ListingPhoto
                    src={order.listing.image_url}
                    alt=""
                    lang={lang}
                    lazy
                  />
                </span>
                <span>
                  <strong>{order.listing.title}</strong>
                  <small>
                    {order.number} ·{' '}
                    {serviceLabel(
                      lang,
                      order.delivery.carrier,
                      order.delivery.service,
                    )}
                  </small>
                </span>
                <span className="order-row-side">
                  <strong>{price(order.total_cents, lang)}</strong>
                  <span className="order-status" data-status={order.status}>
                    {statusLabel(lang, order.status)}
                  </span>
                </span>
              </Link>
              <PurchaseReview
                order={order}
                lang={lang}
                onUpdate={(updated) =>
                  setItems((rows) =>
                    rows?.map((row) => (row.id === updated.id ? updated : row)),
                  )
                }
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
