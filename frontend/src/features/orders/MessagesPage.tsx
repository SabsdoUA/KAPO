import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { authPaths } from '../../app/authPaths';
import type { Locale } from '../../locales';
import {
  listConversations,
  loadConversation,
  markRead,
  OrderError,
  type ConversationMessage,
  type ConversationSummary,
} from './api';
import { errorMessage, reasonLabel, serviceLabel, statusLabel } from './labels';
import { OrderPanel } from './OrderParts';
import './orders.css';

const POLL_MS = 15000;

function usePolling(callback: () => void) {
  useEffect(() => {
    const run = () => {
      if (document.visibilityState === 'visible') callback();
    };
    const timer = window.setInterval(run, POLL_MS);
    window.addEventListener('focus', run);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', run);
    };
  }, [callback]);
}

export function MessagesPage({
  lang,
  signedIn,
}: {
  lang: Locale;
  signedIn: boolean;
}) {
  const { id } = useParams();
  const sk = lang === 'sk';
  const [items, setItems] = useState<ConversationSummary[]>();
  const [error, setError] = useState('');
  const refresh = useCallback(() => {
    listConversations()
      .then((value) => {
        setItems(value.items);
        setError('');
      })
      .catch((reason: unknown) =>
        setError(reason instanceof OrderError ? reason.code : 'NETWORK'),
      );
  }, []);
  useEffect(() => {
    if (signedIn) refresh();
  }, [signedIn, refresh]);
  usePolling(signedIn ? refresh : noop);
  if (!signedIn) {
    return (
      <section className="checkout checkout-state">
        <h1>
          {sk ? 'Prihlás sa a pozri si správy' : 'Sign in to see your messages'}
        </h1>
        <Link
          className="button button-primary"
          to={`${authPaths.login}?next=messages`}
        >
          {sk ? 'Prihlásiť sa' : 'Sign in'}
        </Link>
      </section>
    );
  }
  return (
    <section className="messages" data-thread-open={id ? true : undefined}>
      <aside
        className="messages-list"
        aria-label={sk ? 'Konverzácie' : 'Conversations'}
      >
        <h1>{sk ? 'Správy' : 'Messages'}</h1>
        {error && !items ? (
          <p role="alert" className="failure">
            {errorMessage(lang, error)}{' '}
            <button
              type="button"
              className="button button-sm"
              onClick={refresh}
            >
              {sk ? 'Skúsiť znova' : 'Try again'}
            </button>
          </p>
        ) : !items ? (
          <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>
        ) : items.length === 0 ? (
          <p className="checkout-hint">
            {sk
              ? 'Zatiaľ tu nič nie je. Žiadosti o kúpu a odpovede na ne sa zobrazia tu.'
              : 'Nothing here yet. Purchase requests and answers to them appear here.'}
          </p>
        ) : (
          <ul>
            {items.map((row) => (
              <li key={row.id}>
                <Link
                  to={`/messages/${row.id}`}
                  className="conversation-row"
                  aria-current={row.id === id ? 'page' : undefined}
                >
                  <span>
                    <strong>{row.listing_title}</strong>
                    <small>
                      {row.role === 'seller'
                        ? sk
                          ? 'Kupujúci'
                          : 'Buyer'
                        : sk
                          ? 'Predajca'
                          : 'Seller'}
                      : {row.counterpart_name || '—'}
                    </small>
                    {row.last_message && (
                      <small>{preview(lang, row.last_message)}</small>
                    )}
                  </span>
                  {row.unread_count > 0 && (
                    <span
                      className="unread-badge"
                      aria-label={
                        sk
                          ? `${row.unread_count} neprečítané`
                          : `${row.unread_count} unread`
                      }
                    >
                      {row.unread_count}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <div className="messages-thread">
        {id ? (
          <Thread key={id} id={id} lang={lang} onRead={refresh} />
        ) : (
          <p className="checkout-hint messages-empty">
            {sk ? 'Vyber konverzáciu.' : 'Choose a conversation.'}
          </p>
        )}
      </div>
    </section>
  );
}

function noop() {}

function preview(lang: Locale, message: ConversationMessage) {
  const sk = lang === 'sk';
  const card = message.card;
  if (message.kind === 'order_request')
    return card.status === 'awaiting_seller'
      ? sk
        ? `Nová žiadosť o kúpu ${card.number}`
        : `New purchase request ${card.number}`
      : statusLabel(lang, card.status);
  if (message.kind === 'order_sent')
    return sk
      ? `Žiadosť ${card.number}: ${statusLabel(lang, card.status)}`
      : `Request ${card.number}: ${statusLabel(lang, card.status)}`;
  if (message.kind === 'order_outcome') return outcomeText(lang, message);
  return message.text;
}

function outcomeText(lang: Locale, message: ConversationMessage) {
  const sk = lang === 'sk';
  const card = message.card;
  const status = card.status;
  if (status === 'accepted')
    return sk
      ? `Predajca prijal tvoju žiadosť ${card.number}. Pripravuje zásielku cez ${serviceLabel(lang, card.carrier, card.service)}.`
      : `The seller accepted your request ${card.number} and is preparing the shipment via ${serviceLabel(lang, card.carrier, card.service)}.`;
  if (status === 'cancelled')
    return sk
      ? `Predajca zrušil objednávku ${card.number}. Zásielka nebude odoslaná a nič sa neúčtuje.`
      : `The seller cancelled order ${card.number}. Nothing will be shipped or charged.`;
  if (status === 'declined')
    return sk
      ? `Predajca odmietol tvoju žiadosť ${card.number}. Nič sa neúčtuje.`
      : `The seller declined your request ${card.number}. Nothing is charged.`;
  return `${statusLabel(lang, status)} (${card.number}). ${reasonLabel(lang, card.status_reason)}`.trim();
}

function Thread({
  id,
  lang,
  onRead,
}: {
  id: string;
  lang: Locale;
  onRead: () => void;
}) {
  const sk = lang === 'sk';
  const [data, setData] = useState<{
    conversation: ConversationSummary;
    items: ConversationMessage[];
  }>();
  const [error, setError] = useState('');
  const load = useCallback(() => {
    loadConversation(id)
      .then((value) => {
        setData(value);
        setError('');
        const last = value.items.at(-1)?.sequence;
        if (last && value.conversation.unread_count > 0)
          void markRead(id, last).then(onRead, noop);
      })
      .catch((reason: unknown) =>
        setError(reason instanceof OrderError ? reason.code : 'NETWORK'),
      );
  }, [id, onRead]);
  useEffect(load, [load]);
  usePolling(load);
  if (error && !data) {
    return (
      <p role="alert">
        {error === 'CONVERSATION_NOT_FOUND'
          ? sk
            ? 'Konverzácia nie je dostupná.'
            : 'This conversation is unavailable.'
          : errorMessage(lang, error)}{' '}
        <Link to="/messages">{sk ? 'Späť' : 'Back'}</Link>
      </p>
    );
  }
  if (!data) return <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>;
  const { conversation } = data;
  return (
    <article className="thread" aria-labelledby={`thread-${id}`}>
      <header className="thread-header">
        <Link className="text-link messages-back" to="/messages">
          {sk ? '← Konverzácie' : '← Conversations'}
        </Link>
        <h2 id={`thread-${id}`}>
          <Link to={`/listings/${conversation.listing_id}`}>
            {conversation.listing_title}
          </Link>
        </h2>
        <small>
          {conversation.role === 'seller'
            ? sk
              ? 'Kupujúci'
              : 'Buyer'
            : sk
              ? 'Predajca'
              : 'Seller'}
          : {conversation.counterpart_name || '—'}
        </small>
      </header>
      <ol className="thread-messages">
        {data.items.map((message) => (
          <li
            key={message.id}
            className="thread-message"
            data-kind={message.kind}
          >
            <small className="thread-meta">
              {message.system ? 'KAPO' : ''} ·{' '}
              {new Date(message.created_at).toLocaleString(
                sk ? 'sk-SK' : 'en-IE',
                { dateStyle: 'short', timeStyle: 'short' },
              )}
            </small>
            {message.kind === 'order_request' ||
            message.kind === 'order_sent' ? (
              <>
                <p>
                  {message.kind === 'order_request'
                    ? sk
                      ? `${message.card.buyer_name || 'Kupujúci'} posiela žiadosť o kúpu.`
                      : `${message.card.buyer_name || 'A buyer'} sent a purchase request.`
                    : sk
                      ? 'Poslal si žiadosť o kúpu.'
                      : 'You sent a purchase request.'}
                </p>
                <OrderPanel
                  key={message.card.order_id + ':' + message.card_revision}
                  orderId={message.card.order_id}
                  fallback={message.card}
                  lang={lang}
                  compact
                  onChange={() => {
                    load();
                    onRead();
                  }}
                />
              </>
            ) : message.kind === 'order_outcome' ? (
              <p className="thread-outcome" data-status={message.card.status}>
                {outcomeText(lang, message)}{' '}
                <Link to={`/orders/${message.card.order_id}`}>
                  {sk ? 'Detail objednávky' : 'Order details'}
                </Link>
              </p>
            ) : (
              <p>{message.text}</p>
            )}
          </li>
        ))}
      </ol>
      <p className="checkout-hint">
        {sk
          ? 'Písanie správ a osobný odber pripravujeme. Zatiaľ tu vidíš žiadosti o kúpu a ich stav.'
          : 'Chat and in-person pickup are coming later. For now this shows purchase requests and their state.'}
      </p>
    </article>
  );
}
