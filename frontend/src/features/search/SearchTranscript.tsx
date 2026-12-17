import { Fragment, useLayoutEffect, useRef } from 'react';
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
  submitted,
  locale,
  pending,
  error,
  unavailable,
  onRetry,
  showHistoryLink,
  raiseLimit,
}: {
  turns: SearchHistoryTurn[];
  submitted?: { id: string; message: string; reply?: undefined } | undefined;
  locale: Locale;
  pending: boolean;
  error: string | undefined;
  unavailable: boolean;
  onRetry: () => void;
  showHistoryLink: boolean;
  // Accepts the offer to raise the price limit made in the latest reply.
  raiseLimit?: { label: string; accept: () => void } | undefined;
}) {
  const sk = locale === 'sk';
  const submittedId = submitted?.id;
  const scroll = useRef<HTMLDivElement>(null);
  const followLatest = useRef(true);
  useLayoutEffect(() => {
    if (submittedId) followLatest.current = true;
    if (scroll.current && followLatest.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [turns, submittedId]);
  return (
    <div
      ref={scroll}
      tabIndex={0}
      role="region"
      onScroll={({ currentTarget: node }) => {
        followLatest.current =
          node.scrollHeight - node.clientHeight - node.scrollTop < 24;
      }}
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
        {[...turns, ...(submitted ? [submitted] : [])].map((turn) => {
          const { id, message, reply } = turn;
          return (
            <Fragment key={id}>
              <li className="history-user">
                <strong>{sk ? 'Ty' : 'You'}</strong>
                <p>{message}</p>
              </li>
              {reply && (
                <li>
                  <strong>KAPO AI</strong>
                  {reply.answer || reply.clarification ? (
                    <p>{reply.answer || reply.clarification}</p>
                  ) : (
                    <>
                      {reply.suggestion && <p>{reply.suggestion}</p>}
                      {raiseLimit && turn === turns[turns.length - 1] && (
                        <button
                          className="button"
                          type="button"
                          onClick={raiseLimit.accept}
                        >
                          {raiseLimit.label}
                        </button>
                      )}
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
              )}
            </Fragment>
          );
        })}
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
