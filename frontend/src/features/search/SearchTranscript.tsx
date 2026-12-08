import { Fragment, useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { SearchHistoryTurn } from '../../app/api/generated';
import type { Locale } from '../../locales';
import { CriteriaSummary } from '../searches/SaveSearchButton';

function resultSummary(reply: SearchHistoryTurn['reply'], sk: boolean) {
  const parts: string[] = [];
  if (reply.match_count > 0) {
    parts.push(
      `${sk ? 'Zodpovedajúce ponuky' : 'Matching listings'} · ${reply.match_count}`,
    );
  }
  if (reply.alternative_count > 0) {
    parts.push(
      `${sk ? 'Alternatívy' : 'Alternatives'} · ${reply.alternative_count}`,
    );
  }
  if (reply.preview_count > 0) {
    const label =
      reply.preview_count === 1
        ? sk
          ? 'Ukážka z katalógu'
          : 'Catalog example'
        : sk
          ? 'Ukážky z katalógu'
          : 'Catalog examples';
    const availability = sk
      ? reply.preview_count === 1
        ? 'Nie je na predaj'
        : 'Nie sú na predaj'
      : 'Not for sale';
    parts.push(`${label} · ${reply.preview_count} · ${availability}`);
  }
  return (
    parts.join(' · ') ||
    (sk ? 'Momentálne bez presnej zhody.' : 'No exact matches right now.')
  );
}

export function SearchTranscript({
  turns,
  locale,
  pending,
  error,
  unavailable,
  onRetry,
  showHistoryLink,
  tail,
}: {
  turns: SearchHistoryTurn[];
  locale: Locale;
  pending: boolean;
  error: string | undefined;
  unavailable: boolean;
  onRetry: () => void;
  showHistoryLink: boolean;
  /* The turn that has not been answered yet: the message just sent, with a
     progress reply while it runs, or marked as not answered after a failure. */
  tail?: { message: string; progress?: ReactNode } | undefined;
}) {
  const sk = locale === 'sk';
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [turns.length, tail?.message, !!tail?.progress]);
  return (
    <div
      ref={scroll}
      className="history-thread"
      aria-label={sk ? 'Konverzácia' : 'Conversation'}
    >
      {showHistoryLink && (
        <Link to="/saved-searches">
          {sk ? 'Späť do histórie' : 'Back to history'}
        </Link>
      )}
      {pending && !turns.length && (
        <p role="status">
          {sk ? 'Načítava sa konverzácia…' : 'Loading conversation…'}
        </p>
      )}
      {error && !turns.length && (
        <p role="alert">
          {error === 'SEARCH_NOT_FOUND' || error === 'AUTHENTICATION_REQUIRED'
            ? sk
              ? 'Konverzácia nie je dostupná.'
              : 'This conversation is unavailable.'
            : sk
              ? 'Konverzáciu sa nepodarilo načítať.'
              : 'Could not load this conversation.'}
          {error === 'SEARCH_UNAVAILABLE' && (
            <button className="text-link" type="button" onClick={onRetry}>
              {sk ? 'Skúsiť znova' : 'Try again'}
            </button>
          )}
        </p>
      )}
      <ol>
        {turns.map(({ id, message, reply }) => (
          <Fragment key={id}>
            <li className="history-user">
              <strong>{sk ? 'Ty' : 'You'}</strong>
              <p>{message}</p>
            </li>
            <li>
              <strong>KAPO AI</strong>
              {reply.answer || reply.clarification ? (
                <p>{reply.answer || reply.clarification}</p>
              ) : (
                <>
                  {reply.suggestion && <p>{reply.suggestion}</p>}
                  <p>{resultSummary(reply, sk)}</p>
                  <details>
                    <summary>
                      {sk ? 'Podmienky vyhľadávania' : 'Search criteria'}
                    </summary>
                    <CriteriaSummary
                      criteria={reply.criteria}
                      locale={locale}
                    />
                  </details>
                </>
              )}
            </li>
          </Fragment>
        ))}
        {tail && (
          <>
            <li
              className="history-user"
              data-unanswered={!tail.progress || undefined}
            >
              <strong>{sk ? 'Ty' : 'You'}</strong>
              <p>{tail.message}</p>
            </li>
            {tail.progress && (
              <li className="history-pending">
                <strong>KAPO AI</strong>
                {tail.progress}
              </li>
            )}
          </>
        )}
      </ol>
      {unavailable && (
        <p role="status">
          {sk
            ? 'Aktuálne ponuky sa nepodarilo načítať.'
            : 'Could not load current listings.'}
        </p>
      )}
    </div>
  );
}
