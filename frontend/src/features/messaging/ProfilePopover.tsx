import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
import { Dialog } from '../../components/Dialog';
import { Glyph } from '../../components/Glyph';
import type { Locale } from '../../locales';
import { SellerRating, SellerReviewAction } from '../orders/Reviews';
import { ChatError, updateChatPreferences, type ChatSummary } from './api';
import { chatError, type ChatText } from './text';

const GAP = 8;

function initials(name: string) {
  const parts = name
    .trim()
    .split(/[\s._-]+/)
    .filter(Boolean);
  return (
    (parts[0]?.[0] ?? '?') + (parts.length > 1 ? (parts[1]?.[0] ?? '') : '')
  ).toUpperCase();
}

/* A modal dialog opened from the card (review form, block confirmation) owns
   Escape and outside presses until it closes. */
const dialogOpen = () => document.querySelector('dialog[open]') !== null;

/**
 * The chat header's avatar opens a compact profile card next to it: who the
 * other person is and their seller rating, then this account's own settings
 * for the chat. Closes on its close button, Escape or a press outside, and
 * hands focus back to the avatar.
 */
export function ProfilePopover({
  chat,
  lang,
  t,
  avatar,
  onChange,
}: {
  chat: ChatSummary;
  lang: Locale;
  t: ChatText;
  avatar: ReactNode;
  onChange: (chat: ChatSummary) => void;
}) {
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<CSSProperties>();
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [confirmBlock, setConfirmBlock] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const name = chat.counterpart_name || '—';
  const sellerId = chat.counterpart_id ?? '';

  function close(focus = true) {
    setOpen(false);
    setError('');
    if (focus) trigger.current?.focus();
  }

  // Fixed beside the avatar, clamped so every action stays inside the viewport.
  useLayoutEffect(() => {
    if (!open) return;
    const measure = () => {
      const anchor = trigger.current?.getBoundingClientRect();
      if (!anchor) return;
      const width = Math.min(304, window.innerWidth - GAP * 2);
      const top = anchor.bottom + GAP;
      setPlace({
        top,
        left: Math.max(
          GAP,
          Math.min(anchor.left, window.innerWidth - width - GAP),
        ),
        width,
        maxHeight: window.innerHeight - top - GAP,
      });
    };
    measure();
    card.current?.focus();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const shut = (focus: boolean) => {
      setOpen(false);
      setError('');
      if (focus) trigger.current?.focus();
    };
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape' && !dialogOpen()) {
        event.preventDefault();
        shut(true);
      }
    }
    function outside(event: PointerEvent) {
      const target = event.target as Element;
      if (
        dialogOpen() ||
        card.current?.contains(target) ||
        trigger.current?.contains(target)
      )
        return;
      // Leave focus where a press on another control puts it.
      shut(!target.closest?.('a, button, input, textarea, select, [tabindex]'));
    }
    document.addEventListener('keydown', key);
    document.addEventListener('pointerdown', outside);
    return () => {
      document.removeEventListener('keydown', key);
      document.removeEventListener('pointerdown', outside);
    };
  }, [open]);

  async function change(field: 'pinned' | 'muted' | 'blocked', value: boolean) {
    setBusy(field);
    setError('');
    try {
      onChange(await updateChatPreferences(chat.id, { [field]: value }));
    } catch (reason) {
      setError(reason instanceof ChatError ? reason.code : 'NETWORK');
    } finally {
      setBusy('');
    }
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="chat-avatar-button"
        aria-label={t.openProfile(name)}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        {avatar}
      </button>
      {open && (
        <div
          ref={card}
          role="dialog"
          aria-labelledby={titleId}
          tabIndex={-1}
          className="chat-profile"
          style={place}
        >
          <button
            type="button"
            className="icon-button chat-profile-close"
            aria-label={t.close}
            title={t.close}
            onClick={() => close()}
          >
            <Glyph name="close" />
          </button>
          <section className="chat-profile-head" aria-label={t.profile}>
            <span
              className="chat-avatar chat-profile-avatar"
              aria-hidden="true"
            >
              {initials(name)}
            </span>
            <h3 id={titleId}>{name}</h3>
            {sellerId && <SellerRating userId={sellerId} lang={lang} />}
            {sellerId && (
              <SellerReviewAction
                sellerId={sellerId}
                chatId={chat.id}
                lang={lang}
                className="button button-sm"
              />
            )}
          </section>
          <ul className="chat-profile-actions">
            <li>
              <button
                type="button"
                disabled={!!busy}
                onClick={() => void change('pinned', !chat.pinned)}
              >
                <Glyph name="pin" />
                {chat.pinned ? t.unpin : t.pin}
              </button>
            </li>
            <li>
              <button
                type="button"
                disabled={!!busy}
                onClick={() => void change('muted', !chat.muted)}
              >
                <Glyph name={chat.muted ? 'bell' : 'bell-off'} />
                {chat.muted ? t.unmute : t.mute}
              </button>
            </li>
            <li>
              <button
                type="button"
                data-danger={!chat.blocked || undefined}
                disabled={!!busy}
                onClick={() =>
                  chat.blocked
                    ? void change('blocked', false)
                    : setConfirmBlock(true)
                }
              >
                <Glyph name="block" />
                {chat.blocked ? t.unblock : t.block}
              </button>
            </li>
          </ul>
          {error && (
            <p role="alert" className="field-error chat-profile-error">
              {chatError(lang, error)}
            </p>
          )}
        </div>
      )}
      {confirmBlock && (
        <Dialog
          onClose={() => setConfirmBlock(false)}
          dismissible={busy !== 'blocked'}
          labelledBy={`${titleId}-block`}
        >
          <h2 id={`${titleId}-block`}>{t.blockTitle(name)}</h2>
          <p>{t.blockBody}</p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button"
              disabled={busy === 'blocked'}
              onClick={() => setConfirmBlock(false)}
              autoFocus
            >
              {t.cancel}
            </button>
            <button
              type="button"
              className="button button-danger"
              disabled={busy === 'blocked'}
              aria-busy={busy === 'blocked'}
              onClick={() =>
                void change('blocked', true).then(() => setConfirmBlock(false))
              }
            >
              {t.blockConfirm}
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}
