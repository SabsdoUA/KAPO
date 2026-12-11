import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type Ref,
} from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { authPaths } from '../../app/authPaths';
import { Glyph } from '../../components/Glyph';
import { useListing } from '../../app/api/catalog';
import type { SavedSearchPage } from '../../app/api/generated';
import { request } from '../searches/SaveSearchButton';
import { price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import { reasonLabel, serviceLabel, statusLabel } from '../orders/labels';
import { OrderPanel } from '../orders/OrderParts';
import {
  ChatError,
  discardUpload,
  listChats,
  loadMessages,
  markChatRead,
  sendMessage,
  SYSTEM_CHAT,
  uploadAttachment,
  type Attachment,
  type ChatList,
  type ChatMessage,
  type ChatPage,
  type ChatSummary,
  type DeliveryState,
} from './api';
import { ProfilePopover } from './ProfilePopover';
import { UNREAD_EVENT } from './unread';
import {
  chatError,
  chatText,
  fileSize,
  STICKERS,
  stickerGlyph,
  stickerLabel,
  violationLabels,
  type ChatText,
} from './text';
import '../orders/orders.css';
import './messaging.css';

const LIST_POLL_MS = 10000;
const THREAD_POLL_MS = 4000;
const MAX_FILES = 10;
const ACCEPT =
  'image/jpeg,image/png,image/webp,image/gif,application/pdf,text/plain,text/csv,.txt,.csv,.docx,.xlsx,.pptx,.odt,.ods';

function noop() {}

/** Run `callback` now and then on an interval while the page is visible. */
function useVisiblePolling(callback: () => void, every: number) {
  useEffect(() => {
    const run = () => {
      if (document.visibilityState === 'visible') callback();
    };
    const timer = window.setInterval(run, every);
    window.addEventListener('focus', run);
    document.addEventListener('visibilitychange', run);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', run);
      document.removeEventListener('visibilitychange', run);
    };
  }, [callback, every]);
}

const errorCode = (reason: unknown) =>
  reason instanceof ChatError ? reason.code : 'NETWORK';

const dateLocale = (lang: Locale) => (lang === 'sk' ? 'sk-SK' : 'en-IE');

function clock(lang: Locale, value: string) {
  return new Date(value).toLocaleTimeString(dateLocale(lang), {
    hour: '2-digit',
    minute: '2-digit',
  });
}

function dayKey(value: string) {
  const date = new Date(value);
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}

function dayLabel(lang: Locale, value: string, t: ChatText) {
  const date = new Date(value);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (dayKey(value) === dayKey(today.toISOString())) return t.today;
  if (dayKey(value) === dayKey(yesterday.toISOString())) return t.yesterday;
  return date.toLocaleDateString(dateLocale(lang), {
    day: 'numeric',
    month: 'long',
    ...(date.getFullYear() === today.getFullYear() ? {} : { year: 'numeric' }),
  });
}

/* A list timestamp: time today, weekday this week, a short date otherwise. */
function listTime(lang: Locale, value: string | null) {
  if (!value) return '';
  const date = new Date(value);
  const now = new Date();
  if (dayKey(value) === dayKey(now.toISOString())) return clock(lang, value);
  const days = (now.getTime() - date.getTime()) / 86400000;
  if (days < 6)
    return date.toLocaleDateString(dateLocale(lang), { weekday: 'short' });
  return date.toLocaleDateString(dateLocale(lang), {
    day: 'numeric',
    month: 'numeric',
  });
}

function initials(name: string) {
  const parts = name
    .trim()
    .split(/[\s._-]+/)
    .filter(Boolean);
  return (
    (parts[0]?.[0] ?? '?') + (parts.length > 1 ? (parts[1]?.[0] ?? '') : '')
  ).toUpperCase();
}

function outcomeText(lang: Locale, message: ChatMessage) {
  const sk = lang === 'sk';
  const card = message.card;
  if (card.status === 'accepted')
    return sk
      ? `Predajca prijal tvoju žiadosť ${card.number}. Pripravuje zásielku cez ${serviceLabel(lang, card.carrier, card.service)}.`
      : `The seller accepted your request ${card.number} and is preparing the shipment via ${serviceLabel(lang, card.carrier, card.service)}.`;
  if (card.status === 'cancelled')
    return sk
      ? `Predajca zrušil objednávku ${card.number}. Zásielka nebude odoslaná a nič sa neúčtuje.`
      : `The seller cancelled order ${card.number}. Nothing will be shipped or charged.`;
  if (card.status === 'declined')
    return sk
      ? `Predajca odmietol tvoju žiadosť ${card.number}. Nič sa neúčtuje.`
      : `The seller declined your request ${card.number}. Nothing is charged.`;
  return `${statusLabel(lang, card.status)} (${card.number}). ${reasonLabel(lang, card.status_reason)}`.trim();
}

function preview(lang: Locale, message: ChatMessage, t: ChatText): string {
  switch (message.kind) {
    case 'order_request':
      return message.card.status === 'awaiting_seller'
        ? t.newRequest(message.card.number)
        : statusLabel(lang, message.card.status);
    case 'order_sent':
      return `${message.card.number}: ${statusLabel(lang, message.card.status)}`;
    case 'order_outcome':
      return outcomeText(lang, message);
    case 'saved_match':
      return t.matchTitle;
    case 'sticker':
      return `${stickerGlyph(message.sticker)} ${t.sticker}`;
    default:
      break;
  }
  if (message.text) return message.text;
  const first = message.attachments[0];
  if (!first) return '';
  const label = first.kind === 'image' ? `📷 ${t.photo}` : `📎 ${first.name}`;
  return message.attachments.length > 1
    ? `${label} +${message.attachments.length - 1}`
    : label;
}

/* Delivery ticks: one for sent, two for delivered, two in accent for read; a mark for a
   message that was not sent or that moderation blocked. */
function Ticks({
  state,
  t,
}: {
  state: DeliveryState | 'sending' | 'failed';
  t: ChatText;
}) {
  const label =
    state === 'sending' ? t.sending : state === 'failed' ? t.failed : t[state];
  return (
    <span className="chat-ticks" data-state={state} title={label}>
      <span className="sr-only">{label}</span>
      {state === 'sending' ? (
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <circle cx="8" cy="8" r="5.5" />
          <path d="M8 5v3.2l2 1.3" />
        </svg>
      ) : state === 'failed' || state === 'rejected' ? (
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <circle cx="8" cy="8" r="6" />
          <path d="M8 4.5v4.2M8 11v.2" />
        </svg>
      ) : (
        <svg viewBox="0 0 20 16" aria-hidden="true">
          <path d="m1.5 8.5 3.5 3.5 7-8" />
          {state !== 'sent' && <path d="m8 12 1 0 7-8" />}
        </svg>
      )}
    </span>
  );
}

function Pin() {
  return (
    <svg className="chat-pin" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M6 2.5h4l-.5 4 2 2v1h-7v-1l2-2zM8 9.5V14" />
    </svg>
  );
}

function Verified() {
  return (
    <svg className="chat-verified" viewBox="0 0 16 16" aria-hidden="true">
      <circle cx="8" cy="8" r="6.5" />
      <path d="m5.2 8.2 1.9 1.9 3.7-4" />
    </svg>
  );
}

function ChatAvatar({ chat }: { chat: ChatSummary }) {
  const [failed, setFailed] = useState(false);
  if (chat.kind === 'system')
    return (
      <span className="chat-avatar chat-avatar-brand" aria-hidden="true">
        k.
      </span>
    );
  return chat.listing_image_url && !failed ? (
    <img
      className="chat-avatar"
      src={chat.listing_image_url}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
    />
  ) : (
    <span className="chat-avatar" aria-hidden="true">
      {initials(chat.counterpart_name || chat.listing_title)}
    </span>
  );
}

export function MessagesPage({
  lang,
  signedIn,
}: {
  lang: Locale;
  signedIn: boolean;
}) {
  const { id } = useParams();
  const t = chatText(lang);
  const [list, setList] = useState<ChatList>();
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('');
  const refresh = useCallback(() => {
    listChats()
      .then((value) => {
        setList(value);
        setError('');
        window.dispatchEvent(
          new CustomEvent(UNREAD_EVENT, { detail: value.unread_total }),
        );
      })
      .catch((reason: unknown) => setError(errorCode(reason)));
  }, []);
  useEffect(() => {
    if (signedIn) refresh();
  }, [signedIn, refresh]);
  useVisiblePolling(signedIn ? refresh : noop, LIST_POLL_MS);
  useEffect(() => {
    const total = list?.unread_total ?? 0;
    const title = `${t.title} · KAPO`;
    document.title = total ? `(${total}) ${title}` : title;
  }, [list?.unread_total, t.title]);
  if (!signedIn) {
    return (
      <section className="checkout checkout-state">
        <h1>{t.signInTitle}</h1>
        <Link
          className="button button-primary"
          to={`${authPaths.login}?next=messages`}
        >
          {t.signIn}
        </Link>
      </section>
    );
  }
  const needle = filter.trim().toLocaleLowerCase();
  const rows = (list?.items ?? []).filter(
    (row) =>
      !needle ||
      [row.counterpart_name, row.listing_title, row.last_message?.text ?? '']
        .join(' ')
        .toLocaleLowerCase()
        .includes(needle),
  );
  const showSystem =
    list &&
    (!needle ||
      'kapo'.includes(needle) ||
      t.official.toLocaleLowerCase().includes(needle));
  return (
    <section className="chat" data-thread-open={id ? true : undefined}>
      <aside className="chat-list" aria-label={t.title}>
        <header className="chat-list-header">
          <h1>{t.title}</h1>
          <label className="chat-search">
            <span className="sr-only">{t.search}</span>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6" />
              <path d="m15.5 15.5 4 4" />
            </svg>
            <input
              type="search"
              value={filter}
              placeholder={t.search}
              onChange={(event) => setFilter(event.target.value)}
            />
          </label>
        </header>
        {error && !list ? (
          <p role="alert" className="chat-list-state">
            {chatError(lang, error)}{' '}
            <button
              type="button"
              className="button button-sm"
              onClick={refresh}
            >
              {t.retry}
            </button>
          </p>
        ) : !list ? (
          <p role="status" className="chat-list-state">
            {t.loading}
          </p>
        ) : (
          <ul className="chat-rows">
            {showSystem && (
              <ChatRow
                chat={list.system}
                lang={lang}
                t={t}
                active={id === SYSTEM_CHAT}
              />
            )}
            {rows.map((row) => (
              <ChatRow
                key={row.id}
                chat={row}
                lang={lang}
                t={t}
                active={row.id === id}
              />
            ))}
            {list.items.length === 0 && (
              <li className="chat-list-state">{t.empty}</li>
            )}
            {list.items.length > 0 && rows.length === 0 && !showSystem && (
              <li className="chat-list-state">{t.noMatches}</li>
            )}
          </ul>
        )}
      </aside>
      <div className="chat-pane">
        {id ? (
          <Thread
            key={id}
            chatId={id}
            lang={lang}
            t={t}
            summary={
              id === SYSTEM_CHAT
                ? list?.system
                : list?.items.find((row) => row.id === id)
            }
            onActivity={refresh}
          />
        ) : (
          <div className="chat-placeholder">
            <span className="chat-placeholder-mark" aria-hidden="true">
              k.
            </span>
            <p>{t.choose}</p>
          </div>
        )}
      </div>
    </section>
  );
}

function ChatRow({
  chat,
  lang,
  t,
  active,
}: {
  chat: ChatSummary;
  lang: Locale;
  t: ChatText;
  active: boolean;
}) {
  const last = chat.last_message;
  const system = chat.kind === 'system';
  return (
    <li>
      <Link
        to={`/messages/${chat.id}`}
        className="chat-row"
        data-pinned={system || undefined}
        aria-current={active ? 'page' : undefined}
      >
        <ChatAvatar chat={chat} />
        <span className="chat-row-body">
          <span className="chat-row-line">
            <strong className="chat-row-name">
              {system ? 'KAPO' : chat.counterpart_name || '—'}
              {system && <Verified />}
            </strong>
            {last?.mine && last.status && <Ticks state={last.status} t={t} />}
            <time className="chat-row-time">
              {listTime(lang, last?.created_at ?? chat.updated_at)}
            </time>
          </span>
          <span className="chat-row-subject">
            {system
              ? t.official
              : `${chat.role === 'seller' ? t.buyer : t.seller} · ${chat.listing_title}`}
          </span>
          <span className="chat-row-line">
            <span className="chat-row-preview">
              {last ? (
                <>
                  {last.mine && <em>{t.you}: </em>}
                  {preview(lang, last, t)}
                </>
              ) : system ? (
                t.systemOnly
              ) : (
                t.newChat
              )}
            </span>
            {chat.unread_count > 0 ? (
              <span
                className="chat-badge"
                data-muted={chat.muted || undefined}
                aria-label={t.unread(chat.unread_count)}
              >
                {chat.unread_count > 99 ? '99+' : chat.unread_count}
              </span>
            ) : (
              (system || chat.pinned) && (
                <span className="chat-row-pin" title={t.pinned}>
                  <Pin />
                  <span className="sr-only">{t.pinned}</span>
                </span>
              )
            )}
            {chat.muted && (
              <span className="chat-row-pin" title={t.muted}>
                <Glyph name="bell-off" />
                <span className="sr-only">{t.muted}</span>
              </span>
            )}
          </span>
        </span>
      </Link>
    </li>
  );
}

type Upload = {
  key: string;
  file: File;
  progress: number;
  localUrl?: string;
  attachment?: Attachment;
};

type Outgoing = {
  clientId: string;
  text: string;
  sticker?: string;
  uploads: Upload[];
  state: 'uploading' | 'sending' | 'failed';
  error?: string | undefined;
  createdAt: string;
};

type Loaded = {
  conversation: ChatSummary;
  items: ChatMessage[];
  hasMore: boolean;
  read: number;
};

function merge(previous: Loaded | undefined, page: ChatPage): Loaded {
  const byId = new Map<string, ChatMessage>();
  for (const row of previous?.items ?? []) byId.set(row.id, row);
  for (const row of page.items) byId.set(row.id, row);
  return {
    conversation: page.conversation,
    items: [...byId.values()].sort((a, b) => a.sequence - b.sequence),
    hasMore: previous ? previous.hasMore : !!page.has_more,
    read: Math.max(previous?.read ?? 0, page.read_sequence),
  };
}

function Thread({
  chatId,
  lang,
  t,
  summary,
  onActivity,
}: {
  chatId: string;
  lang: Locale;
  t: ChatText;
  summary: ChatSummary | undefined;
  onActivity: () => void;
}) {
  const system = chatId === SYSTEM_CHAT;
  const [loaded, setLoaded] = useState<Loaded>();
  const [error, setError] = useState('');
  const [outbox, setOutbox] = useState<Outgoing[]>([]);
  const [olderState, setOlderState] = useState<'idle' | 'loading' | 'failed'>(
    'idle',
  );
  const [dragging, setDragging] = useState(false);
  const [viewer, setViewer] = useState<Attachment>();
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const restore = useRef<number | null>(null);
  const composer = useRef<ComposerHandle>(null);

  const refresh = useCallback(() => {
    loadMessages(chatId, { limit: 40 })
      .then((page) => {
        setLoaded((previous) => merge(previous, page));
        setError('');
      })
      .catch((reason: unknown) => setError(errorCode(reason)));
  }, [chatId]);
  useEffect(refresh, [refresh]);
  useVisiblePolling(refresh, THREAD_POLL_MS);

  // Reading the latest incoming message moves the read cursor.
  const lastIncoming = loaded?.items.reduce<number | undefined>(
    (found, row) => (row.mine ? found : row.sequence),
    undefined,
  );
  useEffect(() => {
    if (
      !lastIncoming ||
      !loaded ||
      lastIncoming <= loaded.read ||
      document.visibilityState !== 'visible'
    )
      return;
    markChatRead(chatId, lastIncoming).then(() => {
      setLoaded((previous) =>
        previous ? { ...previous, read: lastIncoming } : previous,
      );
      onActivity();
    }, noop);
  }, [chatId, lastIncoming, loaded, onActivity]);

  const loadOlder = useCallback(() => {
    const first = loaded?.items[0]?.sequence;
    if (!first || olderState === 'loading') return;
    setOlderState('loading');
    restore.current = scroller.current
      ? scroller.current.scrollHeight - scroller.current.scrollTop
      : null;
    loadMessages(chatId, { before: first, limit: 40 })
      .then((page) => {
        setLoaded((previous) => {
          const next = merge(previous, page);
          return { ...next, hasMore: !!page.has_more };
        });
        setOlderState('idle');
      })
      .catch(() => {
        restore.current = null;
        setOlderState('failed');
      });
  }, [chatId, loaded?.items, olderState]);

  const count = (loaded?.items.length ?? 0) + outbox.length;
  useLayoutEffect(() => {
    const node = scroller.current;
    if (!node) return;
    if (restore.current !== null) {
      node.scrollTop = node.scrollHeight - restore.current;
      restore.current = null;
    } else if (stick.current) {
      node.scrollTop = node.scrollHeight;
    }
  }, [count]);
  // Photos, previews and cards settle after the first scroll. While the reader
  // is at the newest message, keep it in view as the history grows.
  const height = useRef(0);
  useEffect(() => {
    const node = scroller.current;
    if (!node || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      if (stick.current) node.scrollTop = node.scrollHeight;
      height.current = node.scrollHeight;
    });
    [...node.children].forEach((child) => observer.observe(child));
    return () => observer.disconnect();
  }, [count, loaded !== undefined]);

  const update = useCallback(
    (clientId: string, change: (row: Outgoing) => Outgoing) =>
      setOutbox((rows) =>
        rows.map((row) => (row.clientId === clientId ? change(row) : row)),
      ),
    [],
  );

  const deliver = useCallback(
    async (outgoing: Outgoing) => {
      const { clientId } = outgoing;
      update(clientId, (row) => ({
        ...row,
        state: 'uploading',
        error: undefined,
      }));
      const ids: string[] = [];
      for (const upload of outgoing.uploads) {
        if (upload.attachment) {
          ids.push(upload.attachment.id);
          continue;
        }
        try {
          const attachment = await uploadAttachment(
            chatId,
            upload.file,
            (fraction) =>
              update(clientId, (row) => ({
                ...row,
                uploads: row.uploads.map((item) =>
                  item.key === upload.key
                    ? { ...item, progress: fraction }
                    : item,
                ),
              })),
          );
          upload.attachment = attachment;
          ids.push(attachment.id);
          update(clientId, (row) => ({
            ...row,
            uploads: row.uploads.map((item) =>
              item.key === upload.key
                ? { ...item, attachment, progress: 1 }
                : item,
            ),
          }));
        } catch (reason) {
          update(clientId, (row) => ({
            ...row,
            state: 'failed',
            error: errorCode(reason),
          }));
          return;
        }
      }
      update(clientId, (row) => ({ ...row, state: 'sending' }));
      try {
        const message = await sendMessage(chatId, {
          client_id: clientId,
          ...(outgoing.sticker
            ? { sticker: outgoing.sticker }
            : { text: outgoing.text, attachment_ids: ids }),
        });
        stick.current = true;
        setLoaded((previous) =>
          previous
            ? {
                ...previous,
                items: [
                  ...previous.items.filter((row) => row.id !== message.id),
                  message,
                ].sort((a, b) => a.sequence - b.sequence),
              }
            : previous,
        );
        setOutbox((rows) => {
          const gone = rows.find((row) => row.clientId === clientId);
          gone?.uploads.forEach(
            (item) => item.localUrl && URL.revokeObjectURL(item.localUrl),
          );
          return rows.filter((row) => row.clientId !== clientId);
        });
        onActivity();
      } catch (reason) {
        update(clientId, (row) => ({
          ...row,
          state: 'failed',
          error: errorCode(reason),
        }));
      }
    },
    [chatId, onActivity, update],
  );

  const submit = useCallback(
    (text: string, files: File[], sticker?: string) => {
      const outgoing: Outgoing = {
        clientId: crypto.randomUUID(),
        text,
        uploads: files.map((file) => ({
          key: crypto.randomUUID(),
          file,
          progress: 0,
          ...(file.type.startsWith('image/')
            ? { localUrl: URL.createObjectURL(file) }
            : {}),
        })),
        state: 'uploading',
        createdAt: new Date().toISOString(),
        ...(sticker ? { sticker } : {}),
      };
      stick.current = true;
      setOutbox((rows) => [...rows, outgoing]);
      void deliver(outgoing);
    },
    [deliver],
  );

  const discard = (outgoing: Outgoing) => {
    outgoing.uploads.forEach((item) => {
      if (item.localUrl) URL.revokeObjectURL(item.localUrl);
      if (item.attachment)
        void discardUpload(chatId, item.attachment.id).catch(noop);
    });
    setOutbox((rows) =>
      rows.filter((row) => row.clientId !== outgoing.clientId),
    );
  };

  const conversation = loaded?.conversation ?? summary;
  if (error && !loaded) {
    return (
      <div className="chat-thread chat-thread-state">
        <p role="alert">
          {chatError(lang, error)}{' '}
          {error === 'CONVERSATION_NOT_FOUND' ? (
            <Link to="/messages">{t.back}</Link>
          ) : (
            <button
              type="button"
              className="button button-sm"
              onClick={refresh}
            >
              {t.retry}
            </button>
          )}
        </p>
      </div>
    );
  }
  return (
    <article
      className="chat-thread"
      aria-label={conversation?.counterpart_name ?? t.title}
      onDragOver={(event) => {
        if (system || !event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (event.currentTarget === event.target) setDragging(false);
      }}
      onDrop={(event) => {
        if (system) return;
        event.preventDefault();
        setDragging(false);
        composer.current?.addFiles([...event.dataTransfer.files]);
      }}
    >
      <ThreadHeader
        conversation={conversation}
        lang={lang}
        t={t}
        onChange={(next) => {
          setLoaded((previous) =>
            previous ? { ...previous, conversation: next } : previous,
          );
          onActivity();
        }}
      />
      <div
        className="chat-scroll"
        ref={scroller}
        onScroll={(event) => {
          const node = event.currentTarget;
          // A scroll caused by content growing is not the reader moving away.
          if (node.scrollHeight === height.current)
            stick.current =
              node.scrollHeight - node.scrollTop - node.clientHeight < 80;
          if (node.scrollTop < 60 && loaded?.hasMore && olderState === 'idle')
            loadOlder();
        }}
      >
        {!loaded ? (
          <p role="status" className="chat-thread-note">
            {t.loading}
          </p>
        ) : (
          <>
            {loaded.hasMore && (
              <button
                type="button"
                className="button button-sm button-quiet chat-older"
                onClick={loadOlder}
                aria-busy={olderState === 'loading'}
              >
                {olderState === 'loading'
                  ? t.loading
                  : olderState === 'failed'
                    ? `${t.retry}: ${t.older}`
                    : t.older}
              </button>
            )}
            {!loaded.hasMore && (
              <p className="chat-thread-note chat-intro">
                {system ? t.systemIntro : t.newChat}
              </p>
            )}
            <MessageList
              items={loaded.items}
              lang={lang}
              t={t}
              onOpen={setViewer}
              onChange={() => {
                refresh();
                onActivity();
              }}
            />
            {outbox.map((outgoing) => (
              <PendingBubble
                key={outgoing.clientId}
                outgoing={outgoing}
                lang={lang}
                t={t}
                onRetry={() => void deliver(outgoing)}
                onDiscard={() => discard(outgoing)}
              />
            ))}
          </>
        )}
      </div>
      {system ? (
        <p className="chat-readonly">
          <Verified /> {t.systemOnly}{' '}
          <Link to="/saved-searches/alerts">{t.mySearches}</Link>
        </p>
      ) : conversation?.blocked ? (
        <p className="chat-readonly">{t.blockedNote}</p>
      ) : (
        <Composer
          ref={composer}
          lang={lang}
          t={t}
          disabled={!loaded}
          onSend={submit}
        />
      )}
      {dragging && (
        <div className="chat-drop" aria-hidden="true">
          {t.dropHere}
        </div>
      )}
      {viewer && (
        <PhotoViewer
          attachment={viewer}
          t={t}
          onClose={() => setViewer(undefined)}
        />
      )}
    </article>
  );
}

function ThreadHeader({
  conversation,
  lang,
  t,
  onChange,
}: {
  conversation: ChatSummary | undefined;
  lang: Locale;
  t: ChatText;
  onChange: (chat: ChatSummary) => void;
}) {
  const system = conversation?.kind === 'system';
  return (
    <header className="chat-thread-header">
      <Link className="chat-back" to="/messages" aria-label={t.back}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M15 5l-7 7 7 7" />
        </svg>
      </Link>
      {conversation &&
        (system ? (
          <ChatAvatar chat={conversation} />
        ) : (
          <ProfilePopover
            chat={conversation}
            lang={lang}
            t={t}
            avatar={<ChatAvatar chat={conversation} />}
            onChange={onChange}
          />
        ))}
      <div className="chat-thread-title">
        <h2>
          {system ? 'KAPO' : (conversation?.counterpart_name ?? '…')}
          {system && <Verified />}
        </h2>
        <small>
          {system
            ? t.official
            : conversation?.role === 'seller'
              ? t.buyer
              : t.seller}
        </small>
      </div>
      {!system && conversation?.listing_id && (
        <Link
          className="chat-listing"
          to={`/listings/${conversation.listing_id}`}
        >
          <span>{conversation.listing_title}</span>
          {conversation.listing_price_cents !== null && (
            <strong>{price(conversation.listing_price_cents, lang)}</strong>
          )}
        </Link>
      )}
    </header>
  );
}

function MessageList({
  items,
  lang,
  t,
  onOpen,
  onChange,
}: {
  items: ChatMessage[];
  lang: Locale;
  t: ChatText;
  onOpen: (attachment: Attachment) => void;
  onChange: () => void;
}) {
  const nodes: ReactNode[] = [];
  let day = '';
  items.forEach((message, index) => {
    const key = dayKey(message.created_at);
    if (key !== day) {
      day = key;
      nodes.push(
        <li key={'day:' + key} className="chat-day">
          <span>{dayLabel(lang, message.created_at, t)}</span>
        </li>,
      );
    }
    const next = items[index + 1];
    const tail =
      !next ||
      next.mine !== message.mine ||
      next.system !== message.system ||
      dayKey(next.created_at) !== key;
    nodes.push(
      <li
        key={message.id}
        className="chat-item"
        data-side={message.mine ? 'out' : 'in'}
        data-tail={tail || undefined}
      >
        <MessageBody
          message={message}
          lang={lang}
          t={t}
          onOpen={onOpen}
          onChange={onChange}
        />
      </li>,
    );
  });
  return <ol className="chat-messages">{nodes}</ol>;
}

function Meta({
  time,
  state,
  lang,
  t,
}: {
  time: string;
  state?: DeliveryState | 'sending' | 'failed' | null | undefined;
  lang: Locale;
  t: ChatText;
}) {
  return (
    <span className="chat-meta">
      <time dateTime={time}>{clock(lang, time)}</time>
      {state && <Ticks state={state} t={t} />}
    </span>
  );
}

function MessageBody({
  message,
  lang,
  t,
  onOpen,
  onChange,
}: {
  message: ChatMessage;
  lang: Locale;
  t: ChatText;
  onOpen: (attachment: Attachment) => void;
  onChange: () => void;
}) {
  const meta = (
    <Meta time={message.created_at} state={message.status} lang={lang} t={t} />
  );
  if (message.kind === 'order_request' || message.kind === 'order_sent')
    return (
      <div className="chat-card">
        <p className="chat-card-lead">
          {message.kind === 'order_request'
            ? t.requestFrom(message.card.buyer_name)
            : t.requestSent}
        </p>
        <OrderPanel
          key={message.card.order_id + ':' + message.card_revision}
          orderId={message.card.order_id}
          fallback={message.card}
          lang={lang}
          compact
          onChange={onChange}
        />
        {meta}
      </div>
    );
  if (message.kind === 'order_outcome')
    return (
      <div className="chat-card chat-outcome" data-status={message.card.status}>
        <p>
          {outcomeText(lang, message)}{' '}
          <Link to={`/orders/${message.card.order_id}`}>{t.orderDetail}</Link>
        </p>
        {meta}
      </div>
    );
  if (message.kind === 'saved_match')
    return (
      <div className="chat-card">
        <p className="chat-card-lead">{t.matchTitle}</p>
        {message.card.listing_id && (
          <MatchPreview listingId={message.card.listing_id} lang={lang} t={t} />
        )}
        <MatchedSearches ids={message.card.saved_search_ids ?? []} t={t} />
        {meta}
      </div>
    );
  if (message.kind === 'sticker')
    return (
      <div
        className="chat-sticker"
        role="img"
        aria-label={`${t.sticker}: ${stickerLabel(lang, message.sticker)}`}
      >
        <span aria-hidden="true">{stickerGlyph(message.sticker)}</span>
        {meta}
      </div>
    );
  const photos = message.attachments.filter((item) => item.kind === 'image');
  const files = message.attachments.filter((item) => item.kind === 'file');
  const rejected = message.status === 'rejected';
  const bubble = (
    <div
      className="chat-bubble"
      data-media={photos.length > 0 || undefined}
      data-rejected={rejected || undefined}
    >
      {photos.length > 0 && (
        <div className="chat-photos" data-count={Math.min(photos.length, 4)}>
          {photos.map((photo) => (
            <button
              type="button"
              key={photo.id}
              onClick={() => onOpen(photo)}
              aria-label={`${t.photo}: ${photo.name}`}
            >
              <img
                src={photo.preview_url ?? photo.url}
                alt=""
                loading="lazy"
                width={photo.width ?? undefined}
                height={photo.height ?? undefined}
              />
            </button>
          ))}
        </div>
      )}
      {files.map((file) => (
        <FileRow key={file.id} file={file} lang={lang} t={t} />
      ))}
      {message.text && <p className="chat-text">{message.text}</p>}
      {meta}
    </div>
  );
  return rejected ? (
    <>
      {bubble}
      <p className="chat-failed" role="status">
        {t.rejectedNote(violationLabels(lang, message.violations ?? []))}
      </p>
    </>
  ) : (
    bubble
  );
}

function FileRow({
  file,
  lang,
  t,
  progress,
}: {
  file: Pick<Attachment, 'name' | 'size'> & { url?: string };
  lang: Locale;
  t: ChatText;
  progress?: number | undefined;
}) {
  const extension = file.name.split('.').pop()?.slice(0, 4).toUpperCase();
  const body = (
    <>
      <span className="chat-file-icon" aria-hidden="true">
        {extension}
      </span>
      <span className="chat-file-name">
        <strong>{file.name}</strong>
        <small>
          {progress !== undefined && progress < 1
            ? `${t.uploading} ${Math.round(progress * 100)} %`
            : fileSize(lang, file.size)}
        </small>
      </span>
    </>
  );
  return file.url ? (
    <a
      className="chat-file"
      href={file.url}
      download={file.name}
      title={t.download}
    >
      {body}
    </a>
  ) : (
    <span className="chat-file">{body}</span>
  );
}

function MatchedSearches({ ids, t }: { ids: string[]; t: ChatText }) {
  const searches = useQuery({
    queryKey: ['saved-searches', 'chat'],
    queryFn: () => request<SavedSearchPage>('saved-searches?limit=100'),
    enabled: ids.length > 0,
    staleTime: 60_000,
  });
  if (ids.length === 0) return null;
  const names = ids.map(
    (id) =>
      searches.data?.items.find((item) => item.id === id)?.criteria.query ||
      t.savedSearch,
  );
  return (
    <p className="chat-match-source">
      {t.matchedBy}:{' '}
      <Link to="/saved-searches">{[...new Set(names)].join(', ')}</Link>
    </p>
  );
}

function MatchPreview({
  listingId,
  lang,
  t,
}: {
  listingId: string;
  lang: Locale;
  t: ChatText;
}) {
  const listing = useListing(listingId);
  if (listing.isPending) return <p className="chat-thread-note">{t.loading}</p>;
  if (!listing.data) return <p className="chat-match-gone">{t.matchGone}</p>;
  const item = listing.data;
  return (
    <Link className="chat-match" to={`/listings/${item.id}`}>
      {item.image_url ? (
        <img src={item.image_url} alt="" loading="lazy" />
      ) : (
        <span className="chat-match-photo" aria-hidden="true" />
      )}
      <span>
        <strong>{item.title}</strong>
        <span>{price(item.price.amount_cents, lang)}</span>
        {item.location && <small>{item.location}</small>}
        <em>{t.openListing} →</em>
      </span>
    </Link>
  );
}

function PendingBubble({
  outgoing,
  lang,
  t,
  onRetry,
  onDiscard,
}: {
  outgoing: Outgoing;
  lang: Locale;
  t: ChatText;
  onRetry: () => void;
  onDiscard: () => void;
}) {
  const failed = outgoing.state === 'failed';
  const meta = (
    <Meta
      time={outgoing.createdAt}
      state={failed ? 'failed' : 'sending'}
      lang={lang}
      t={t}
    />
  );
  const photos = outgoing.uploads.filter((item) => item.localUrl);
  const files = outgoing.uploads.filter((item) => !item.localUrl);
  return (
    <li className="chat-item" data-side="out" data-tail data-pending>
      {outgoing.sticker ? (
        <div className="chat-sticker">
          <span aria-hidden="true">{stickerGlyph(outgoing.sticker)}</span>
          {meta}
        </div>
      ) : (
        <div
          className="chat-bubble"
          data-media={photos.length > 0 || undefined}
        >
          {photos.length > 0 && (
            <div
              className="chat-photos"
              data-count={Math.min(photos.length, 4)}
            >
              {photos.map((item) => (
                <span key={item.key} className="chat-photo-pending">
                  <img src={item.localUrl} alt="" />
                  {item.progress < 1 && !failed && (
                    <Progress value={item.progress} t={t} />
                  )}
                </span>
              ))}
            </div>
          )}
          {files.map((item) => (
            <FileRow
              key={item.key}
              file={{ name: item.file.name, size: item.file.size }}
              lang={lang}
              t={t}
              progress={failed ? undefined : item.progress}
            />
          ))}
          {outgoing.text && <p className="chat-text">{outgoing.text}</p>}
          {meta}
        </div>
      )}
      {failed && (
        <p className="chat-failed" role="alert">
          {chatError(lang, outgoing.error ?? '')}{' '}
          <button type="button" className="text-button" onClick={onRetry}>
            {t.retrySend}
          </button>
          {' · '}
          <button type="button" className="text-button" onClick={onDiscard}>
            {t.discard}
          </button>
        </p>
      )}
    </li>
  );
}

function Progress({ value, t }: { value: number; t: ChatText }) {
  const percent = Math.round(value * 100);
  return (
    <span
      className="chat-progress"
      role="progressbar"
      aria-label={t.uploading}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
    >
      <svg viewBox="0 0 36 36" aria-hidden="true">
        <circle cx="18" cy="18" r="15" />
        <circle
          cx="18"
          cy="18"
          r="15"
          strokeDasharray={`${(percent / 100) * 94.2} 94.2`}
        />
      </svg>
    </span>
  );
}

function PhotoViewer({
  attachment,
  t,
  onClose,
}: {
  attachment: Attachment;
  t: ChatText;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    return () => node?.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="chat-viewer"
      aria-label={attachment.name}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <img src={attachment.url} alt={attachment.name} />
      <div className="chat-viewer-actions">
        <a
          className="button button-sm"
          href={attachment.url}
          download={attachment.name}
        >
          {t.download}
        </a>
        <button type="button" className="button button-sm" onClick={onClose}>
          {t.close}
        </button>
      </div>
    </dialog>
  );
}

type ComposerHandle = { addFiles: (files: File[]) => void };

function Composer({
  ref,
  lang,
  t,
  disabled,
  onSend,
}: {
  ref: Ref<ComposerHandle>;
  lang: Locale;
  t: ChatText;
  disabled: boolean;
  onSend: (text: string, files: File[], sticker?: string) => void;
}) {
  const [text, setText] = useState('');
  const [files, setFiles] = useState<
    { key: string; file: File; url?: string }[]
  >([]);
  const [notice, setNotice] = useState('');
  const [stickers, setStickers] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const filesRef = useRef(files);
  filesRef.current = files;

  const addFiles = useCallback(
    (incoming: File[]) => {
      if (!incoming.length) return;
      setFiles((current) => {
        const room = MAX_FILES - current.length;
        setNotice(incoming.length > room ? t.tooMany : '');
        return [
          ...current,
          ...incoming.slice(0, Math.max(room, 0)).map((file) => ({
            key: crypto.randomUUID(),
            file,
            ...(file.type.startsWith('image/')
              ? { url: URL.createObjectURL(file) }
              : {}),
          })),
        ];
      });
      field.current?.focus();
    },
    [t.tooMany],
  );
  useImperativeHandle(ref, () => ({ addFiles }), [addFiles]);
  useEffect(
    () => () =>
      filesRef.current.forEach(
        (item) => item.url && URL.revokeObjectURL(item.url),
      ),
    [],
  );
  // Grow with the text up to the CSS max-height, then scroll inside. The
  // field has a border, so it is added back to scrollHeight; the scrollbar is
  // only allowed once the text really overflows, compared in whole pixels so
  // fractional line heights (Windows scaling, zoom) never show one early.
  const fit = useCallback(() => {
    const node = field.current;
    if (!node) return;
    const { scrollTop } = node;
    const style = getComputedStyle(node);
    const borders =
      parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    const max = parseFloat(style.maxHeight) || Infinity;
    node.style.overflowY = 'hidden';
    node.style.height = 'auto';
    const content = node.scrollHeight + borders;
    const overflowing = content - max > 1;
    node.style.height = Math.ceil(overflowing ? max : content) + 'px';
    node.style.overflowY = overflowing ? 'auto' : 'hidden';
    if (!overflowing) node.scrollTop = 0;
    else if (
      document.activeElement === node &&
      node.selectionEnd === node.value.length
    )
      node.scrollTop = node.scrollHeight;
    else node.scrollTop = scrollTop;
  }, []);
  useLayoutEffect(fit, [fit, text]);
  useEffect(() => {
    const node = field.current;
    if (!node) return;
    let width = node.clientWidth;
    const observer = new ResizeObserver(() => {
      if (node.clientWidth === width) return;
      width = node.clientWidth;
      fit();
    });
    observer.observe(node);
    window.addEventListener('resize', fit);
    void document.fonts?.ready.then(fit);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', fit);
    };
  }, [fit]);

  const canSend = !disabled && (text.trim().length > 0 || files.length > 0);
  function send() {
    if (!canSend) return;
    onSend(
      text.trim(),
      files.map((item) => item.file),
    );
    files.forEach((item) => item.url && URL.revokeObjectURL(item.url));
    setText('');
    setFiles([]);
    setNotice('');
    field.current?.focus();
  }
  const sizes = useMemo(
    () => files.map((item) => fileSize(lang, item.file.size)),
    [files, lang],
  );
  return (
    <div className="chat-composer">
      {(files.length > 0 || notice) && (
        <div className="chat-drafts">
          {files.map((item, index) => (
            <span className="chat-draft" key={item.key}>
              {item.url ? (
                <img src={item.url} alt="" />
              ) : (
                <span className="chat-file-icon" aria-hidden="true">
                  {item.file.name.split('.').pop()?.slice(0, 4).toUpperCase()}
                </span>
              )}
              <span className="chat-draft-name">
                {item.file.name}
                <small>{sizes[index]}</small>
              </span>
              <button
                type="button"
                aria-label={`${t.removeFile}: ${item.file.name}`}
                onClick={() => {
                  if (item.url) URL.revokeObjectURL(item.url);
                  setFiles((current) =>
                    current.filter((row) => row.key !== item.key),
                  );
                }}
              >
                ×
              </button>
            </span>
          ))}
          {notice && (
            <p className="chat-draft-notice" role="status">
              {notice}
            </p>
          )}
        </div>
      )}
      {stickers && (
        <div className="chat-stickers" role="group" aria-label={t.stickers}>
          {STICKERS.map(([code, glyph, label]) => (
            <button
              type="button"
              key={code}
              title={label[lang === 'sk' ? 0 : 1]}
              aria-label={label[lang === 'sk' ? 0 : 1]}
              onClick={() => {
                setStickers(false);
                onSend('', [], code);
              }}
            >
              {glyph}
            </button>
          ))}
        </div>
      )}
      <div className="chat-composer-row">
        <button
          type="button"
          className="chat-tool"
          aria-label={t.attach}
          title={t.attach}
          disabled={disabled}
          onClick={() => picker.current?.click()}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M20 11.5 12.2 19.3a5 5 0 0 1-7.1-7.1l8.2-8.2a3.4 3.4 0 0 1 4.8 4.8l-8.2 8.2a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6" />
          </svg>
        </button>
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          accept={ACCEPT}
          onChange={(event) => {
            addFiles([...(event.target.files ?? [])]);
            event.target.value = '';
          }}
        />
        <label className="chat-field">
          <span className="sr-only">{t.placeholder}</span>
          <textarea
            ref={field}
            rows={1}
            value={text}
            maxLength={4000}
            placeholder={t.placeholder}
            disabled={disabled}
            enterKeyHint="send"
            aria-describedby="chat-hint"
            onChange={(event) => setText(event.target.value)}
            onPaste={(event) => {
              const pasted = [...event.clipboardData.files];
              if (pasted.length) {
                event.preventDefault();
                addFiles(pasted);
              }
            }}
            onKeyDown={(event) => {
              if (
                event.key === 'Enter' &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing &&
                !window.matchMedia('(pointer: coarse)').matches
              ) {
                event.preventDefault();
                send();
              }
            }}
          />
        </label>
        <span id="chat-hint" className="sr-only">
          {t.hint}
        </span>
        <button
          type="button"
          className="chat-tool"
          aria-label={t.stickers}
          title={t.stickers}
          aria-expanded={stickers}
          disabled={disabled}
          onClick={() => setStickers((open) => !open)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="8.5" />
            <path d="M8.5 14.2a4.4 4.4 0 0 0 7 0M9 10h.01M15 10h.01" />
          </svg>
        </button>
        <button
          type="button"
          className="chat-send"
          aria-label={t.send}
          title={t.send}
          disabled={!canSend}
          onClick={send}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4.5 12 19.5 4.5 15 19.5l-3.2-6.3zM11.8 13.2 19.5 4.5" />
          </svg>
        </button>
      </div>
    </div>
  );
}
