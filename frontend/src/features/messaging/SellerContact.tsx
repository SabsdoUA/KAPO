import { useEffect, useRef, useState } from 'react';
import { Glyph } from '../../components/Glyph';
import { Link } from 'react-router-dom';
import type {
  ApiOperations,
  ListingDetail,
  ConversationPage,
} from '../../app/api/generated';
import { authPaths } from '../../app/authPaths';
import type { Locale } from '../../locales';
import { ChatError, sendMessage, startChat } from './api';
import { orderRequest } from '../orders/api';
import {
  composeTurn,
  withoutOpening,
  type Review,
  type SellerTurn,
} from './sellerTurn';
import { chatError } from './text';
import './sellerContact.css';

export type HistoryEntry = {
  question: string;
  text: string;
  sent: boolean;
};

export function SellerHistory({
  entries,
  lang,
}: {
  entries: HistoryEntry[];
  lang: Locale;
}) {
  if (!entries.length) return null;
  const sk = lang === 'sk';
  return (
    <ol
      className="seller-history"
      aria-label={sk ? 'História chatu' : 'Chat history'}
    >
      {entries.map((entry, index) => (
        <li key={index}>
          <p className="seller-request">{entry.question}</p>
          {entry.text && (
            <>
              <div className="seller-history-label">
                <strong className="seller-byline">KAPO AI</strong>
                <span>
                  {entry.sent
                    ? sk
                      ? 'Odoslané'
                      : 'Sent'
                    : sk
                      ? 'Neodoslané'
                      : 'Not sent'}
                </span>
              </div>
              <p className="seller-history-text">{entry.text}</p>
            </>
          )}
        </li>
      ))}
    </ol>
  );
}

export function SellerContact({
  item,
  lang,
  accountId,
  turn,
  entries,
  onReview,
  onPending,
  onSent,
  close,
}: {
  item: ListingDetail;
  lang: Locale;
  accountId: string | undefined;
  turn: SellerTurn;
  entries: HistoryEntry[];
  onReview: (review: Review | undefined) => void;
  onPending: (pending: boolean) => void;
  onSent: (text: string) => void;
  close: () => void;
}) {
  const sk = lang === 'sk';
  const thread = useRef<HTMLElement>(null);
  const [review, setReview] = useState<Review>();
  const draft = review?.text;
  const [generation, regenerate] = useState(0);
  const [generating, setGenerating] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState('');
  const sending = useRef(false);
  const attempt = useRef<ApiOperations['sendMessage']['body'] | null>(null);
  const denied = !accountId
    ? 'AUTHENTICATION_REQUIRED'
    : item.seller.id === accountId
      ? 'OWN_LISTING'
      : !item.purchase_eligible
        ? 'LISTING_UNAVAILABLE'
        : '';
  const blocked =
    denied ||
    ([
      'AUTHENTICATION_REQUIRED',
      'LISTING_UNAVAILABLE',
      'LISTING_NOT_FOUND',
      'OWN_LISTING',
      'USER_BLOCKED',
    ].includes(error)
      ? error
      : '');
  const [retry, setRetry] = useState(false);
  const reviewing = draft !== undefined;
  useEffect(() => {
    const compact = matchMedia('(max-width: 1050px)').matches;
    const stage = thread.current?.closest('.seller-stage');
    if (stage) stage.scrollTop = stage.scrollHeight;
    const target = compact
      ? thread.current
          ?.closest('.assistant')
          ?.querySelector('.assistant-footer')
      : thread.current?.querySelector('.seller-reply');
    target?.scrollIntoView({ block: 'nearest' });
  }, [reviewing, sent, blocked, error]);
  useEffect(() => {
    if (denied) return;
    const controller = new AbortController();
    const { signal } = controller;
    async function prepare() {
      onPending(true);
      try {
        const page = await orderRequest<ConversationPage>(
          '/api/v1/conversations?listing_id=' + encodeURIComponent(item.id),
          { signal },
        );
        const context = page.items.find(
          (chat) =>
            chat.buyer_id === accountId &&
            chat.seller_id === item.seller.id &&
            chat.listing_id === item.id,
        );
        const next = await composeTurn(
          turn,
          item.title,
          lang,
          context,
          async (request, previous, language = 'sk') => {
            const chat = context ?? (await startChat(item.id));
            signal.throwIfAborted();
            if (
              !('seller_id' in chat) &&
              (chat.listing_id !== item.id ||
                chat.role !== 'buyer' ||
                chat.counterpart_id !== item.seller.id)
            )
              throw new ChatError(409, 'LISTING_UNAVAILABLE');
            const body: ApiOperations['assistMessage']['body'] = {
              draft: request,
              purpose: previous ? 'write' : 'translate',
              target_language: language,
              ...(previous ? { previous_draft: previous } : {}),
              ...(context?.recent_messages?.length
                ? {
                    recent_messages: context.recent_messages
                      .slice(0, 4)
                      .map(({ mine, text }) => ({
                        mine,
                        text: text.slice(0, 1000),
                      })),
                  }
                : {}),
              consent: true,
            };
            const result = await orderRequest<
              ApiOperations['assistMessage']['responses']['200']
            >(
              '/api/v1/conversations/' +
                encodeURIComponent(chat.id) +
                '/assist',
              { method: 'POST', body, signal },
            );
            return result.suggestion;
          },
        );
        if (signal.aborted) return;
        setReview(next);
        onReview(next);
      } catch (reason) {
        if (!signal.aborted)
          setError(
            reason instanceof ChatError &&
              reason.status < 500 &&
              reason.status !== 0
              ? reason.status === 401
                ? 'AUTHENTICATION_REQUIRED'
                : reason.code
              : 'TRANSLATION_FAILED',
          );
      } finally {
        if (!signal.aborted) {
          setGenerating(false);
          onPending(false);
        }
      }
    }
    void prepare();
    return () => controller.abort();
  }, [
    turn,
    denied,
    accountId,
    item.id,
    item.seller.id,
    item.title,
    lang,
    generation,
    onPending,
    onReview,
  ]);
  function edit(text: string, automatic = review?.automatic ?? '') {
    const next = {
      text,
      automatic: text.startsWith(automatic) ? automatic : '',
    };
    setReview(next);
    onReview(next);
    setError('');
  }
  async function send() {
    if (!accountId || sending.current || !draft?.trim() || blocked) return;
    sending.current = true;
    setBusy(true);
    onPending(true);
    setError('');
    try {
      const body = (attempt.current ??= {
        client_id: crypto.randomUUID(),
        buyer_id: accountId,
        listing_id: item.id,
        text: draft.trim(),
        explicit_confirmation: true,
        automatic_greeting: !!review?.automatic,
      });
      const chat = await startChat(item.id);
      if (!thread.current) return;
      if (
        chat.listing_id !== item.id ||
        chat.role !== 'buyer' ||
        (chat.counterpart_id && chat.counterpart_id !== item.seller.id)
      )
        throw new ChatError(409, 'LISTING_UNAVAILABLE');
      const message = await sendMessage(chat.id, body);
      if (message.status === 'rejected') {
        attempt.current = null;
        setRetry(false);
        setError('REJECTED');
      } else if (
        message.status === 'sent' ||
        message.status === 'delivered' ||
        message.status === 'read'
      ) {
        if (!thread.current) return;
        setSent(chat.id);
        onSent(body.text);
      } else throw new ChatError(503, 'NETWORK');
    } catch (reason) {
      if (!thread.current) return;
      if (
        reason instanceof ChatError &&
        reason.code === 'GREETING_ALREADY_SENT' &&
        review
      ) {
        attempt.current = null;
        setRetry(false);
        edit(withoutOpening(review), '');
        setError(reason.code);
        return;
      }
      setRetry(true);
      setError(
        reason instanceof ChatError
          ? reason.status === 401
            ? 'AUTHENTICATION_REQUIRED'
            : reason.code
          : 'NETWORK',
      );
    } finally {
      sending.current = false;
      setBusy(false);
      if (thread.current) onPending(false);
    }
  }
  return (
    <section
      ref={thread}
      tabIndex={-1}
      aria-label={sk ? 'Správa predajcovi' : 'Message seller'}
      className="seller-contact"
      onKeyDown={(e) => {
        if (e.key === 'Escape' && !busy) {
          e.preventDefault();
          close();
        }
      }}
    >
      <header>
        <span className="seller-icon">
          <Glyph name="chat" />
        </span>
        <span className="seller-label">
          <strong>{item.title}</strong>
          <span>{item.seller.display_name}</span>
        </span>
        <button
          type="button"
          className="seller-close"
          disabled={busy}
          aria-label={
            sent || blocked
              ? sk
                ? 'Zavrieť'
                : 'Close'
              : sk
                ? 'Zrušiť'
                : 'Cancel'
          }
          onClick={close}
        >
          <Glyph name="close" />
        </button>
      </header>
      <SellerHistory entries={entries} lang={lang} />
      <p className="seller-request">{turn.request}</p>
      <div className="seller-reply">
        <strong className="seller-byline">KAPO AI</strong>
        {sent ? (
          <>
            <p className="seller-sent">{draft}</p>
            <p role="status">
              <Glyph name="check" /> {sk ? 'Správa odoslaná.' : 'Message sent.'}
            </p>
            <Link to={'/messages/' + sent}>
              {sk ? 'Otvoriť rozhovor' : 'Open conversation'}
            </Link>
          </>
        ) : blocked ? (
          <p role="alert">
            {!accountId
              ? sk
                ? 'Ak chceš napísať predajcovi, prihlás sa.'
                : 'Sign in to contact the seller.'
              : chatError(lang, blocked)}{' '}
            {blocked === 'AUTHENTICATION_REQUIRED' && (
              <Link to={authPaths.login + '?next=listing&listing=' + item.id}>
                {sk ? 'Prihlásiť sa' : 'Sign in'}
              </Link>
            )}
          </p>
        ) : (
          <>
            {!reviewing && turn.previous && (
              <p className="seller-sent">{turn.previous.text}</p>
            )}
            {generating && (
              <p role="status">
                {sk ? 'Pripravujem správu…' : 'Drafting your message…'}
              </p>
            )}
            {reviewing && (
              <label>
                <span>
                  <Glyph name="edit" />
                  {sk
                    ? 'Skontroluj a uprav správu'
                    : 'Review and edit your message'}
                </span>
                <textarea
                  rows={6}
                  maxLength={4000}
                  value={draft}
                  readOnly={busy || retry}
                  onChange={(e) => {
                    edit(e.target.value);
                  }}
                />
              </label>
            )}
            {draft && draft.length > 4000 && (
              <p role="alert">
                {sk
                  ? 'Skráť správu na 4 000 znakov.'
                  : 'Shorten the message to 4,000 characters.'}
              </p>
            )}
            {error && (
              <p role="alert">
                {error === 'GREETING_ALREADY_SENT'
                  ? sk
                    ? 'Pozdrav už bol odoslaný. Skontroluj správu bez pozdravu.'
                    : 'You already sent a greeting. Review the message without it.'
                  : error === 'TRANSLATION_FAILED' ||
                      error === 'CHECK_TRANSLATION'
                    ? sk
                      ? 'Preklad sa nepodarilo overiť. Skús to znova.'
                      : 'Could not verify the translation. Try again.'
                    : error === 'REJECTED'
                      ? sk
                        ? 'Správa neprešla kontrolou. Uprav ju.'
                        : 'Message rejected. Please edit it.'
                      : chatError(lang, error)}
              </p>
            )}
            {reviewing ? (
              <>
                <button
                  type="button"
                  className="button button-primary"
                  disabled={busy || !draft.trim() || draft.length > 4000}
                  onClick={(event) => {
                    if (event.detail <= 1) void send();
                  }}
                >
                  <Glyph name="check" />
                  {busy
                    ? sk
                      ? 'Odosielam…'
                      : 'Sending…'
                    : retry
                      ? sk
                        ? 'Skúsiť znova'
                        : 'Retry'
                      : sk
                        ? 'Potvrdiť a odoslať'
                        : 'Confirm and send'}
                </button>
                <small>
                  {sk
                    ? 'Predajca uvidí iba potvrdenú správu.'
                    : 'The seller sees only the confirmed message.'}
                </small>
              </>
            ) : (
              !generating && (
                <button
                  className="button"
                  onClick={() => {
                    setError('');
                    setGenerating(true);
                    regenerate((n) => n + 1);
                  }}
                >
                  {sk ? 'Skúsiť znova' : 'Retry'}
                </button>
              )
            )}
          </>
        )}
      </div>
    </section>
  );
}
