import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import type { Locale } from '../../locales';

/* After this long a running search says it is still working. */
const SLOW_AFTER_MS = 6000;

export function useSlowFlag(pending: boolean) {
  const [slow, setSlow] = useState(false);
  if (!pending && slow) setSlow(false);
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, [pending]);
  return pending && slow;
}

function searchProgressText(
  locale: Locale,
  {
    photoTurn,
    uploadProgress,
    slow,
  }: {
    photoTurn?: boolean | undefined;
    uploadProgress?: number | null | undefined;
    slow?: boolean | undefined;
  },
) {
  const sk = locale === 'sk';
  // Stages come only from the request itself: the upload and its end.
  const label =
    photoTurn && uploadProgress != null
      ? sk
        ? 'Nahrávame obrázky…'
        : 'Uploading images…'
      : photoTurn
        ? sk
          ? 'Analyzujeme obrázky a hľadáme inzeráty…'
          : 'Analyzing images and searching listings…'
        : sk
          ? 'Hľadáme inzeráty…'
          : 'Searching listings…';
  return slow
    ? label +
        ' ' +
        (sk
          ? 'Vyhľadávanie ešte prebieha, chvíľu strpenia.'
          : 'The search is still running, hang on a moment.')
    : label;
}

/**
 * The reply bubble of a running search: three dots and the current stage.
 * Its words are spoken by the status line under the conversation, so the
 * bubble itself is not announced a second time.
 */
export function SearchProgress({
  locale,
  photoTurn,
  uploadProgress,
  slow,
}: {
  locale: Locale;
  photoTurn?: boolean | undefined;
  uploadProgress?: number | null | undefined;
  slow?: boolean | undefined;
}) {
  const sk = locale === 'sk';
  const uploading = photoTurn && uploadProgress != null;
  const label = searchProgressText(locale, { photoTurn, uploadProgress });
  return (
    <div className="search-progress" aria-hidden="true">
      <p>
        <span className="typing-dots">
          <span />
          <span />
          <span />
        </span>
        <span>
          {label}
          {uploading && ` ${uploadProgress}%`}
        </span>
      </p>
      {uploading && <progress value={uploadProgress} max={100} />}
      {slow && (
        <p className="search-progress-slow">
          {sk
            ? 'Vyhľadávanie ešte prebieha, chvíľu strpenia.'
            : 'The search is still running, hang on a moment.'}
        </p>
      )}
    </div>
  );
}

export function SearchFeedback({
  locale,
  error,
  resetAt,
  pending,
  reviewing,
  photoTurn,
  uploadProgress,
  slow,
  summary,
  retry,
  browse,
}: {
  locale: Locale;
  error?: string | undefined;
  resetAt?: string | undefined;
  pending?: boolean | undefined;
  reviewing?: boolean | undefined;
  photoTurn?: boolean | undefined;
  uploadProgress?: number | null | undefined;
  slow?: boolean | undefined;
  /* Spoken once a search ends: what it found. */
  summary?: string | undefined;
  retry: () => void;
  browse: () => void;
}) {
  const sk = locale === 'sk';
  // A running request is shown in the chat (SearchProgress); this line only
  // carries its spoken status, so the composer below does not move.
  if (pending) {
    return (
      <span className="sr-only">
        {searchProgressText(locale, { photoTurn, uploadProgress, slow })}
      </span>
    );
  }
  if (reviewing && !error) {
    return (
      <p className="search-review">
        {sk
          ? 'AI ešte overuje, ktoré ponuky sa hodia…'
          : 'AI is still checking which listings fit…'}
      </p>
    );
  }
  if (!error && summary) return <span className="sr-only">{summary}</span>;
  if (
    error === 'AI_RATE_LIMITED' ||
    error === 'AI_LIMIT_REACHED' ||
    error === 'GUEST_AI_LIMIT_REACHED'
  ) {
    const guest = error === 'GUEST_AI_LIMIT_REACHED';
    const hourly = error === 'AI_RATE_LIMITED';
    const reset = new Date(resetAt ?? '');
    const resetText = Number.isFinite(reset.getTime())
      ? new Intl.DateTimeFormat(sk ? 'sk-SK' : 'en', {
          dateStyle: 'medium',
          timeStyle: 'short',
        }).format(reset)
      : null;
    return (
      <p>
        {hourly
          ? sk
            ? 'Hodinový limit AI vyhľadávania bol dosiahnutý.'
            : 'The hourly AI search limit has been reached.'
          : sk
            ? 'Denný limit AI vyhľadávania bol dosiahnutý.'
            : 'The daily AI search limit has been reached.'}
        {resetText && (
          <>
            {' '}
            {sk ? 'Limit sa obnoví' : 'The limit resets on'}{' '}
            <time dateTime={resetAt}>{resetText}</time>.
          </>
        )}
        {guest && (
          <>
            {' '}
            <Link to="/sign-in">{sk ? 'Prihlásiť sa' : 'Sign in'}</Link>
            {' · '}
            <Link to="/sign-up">{sk ? 'Registrovať sa' : 'Register'}</Link>
          </>
        )}
        {' · '}
        <button className="text-link" type="button" onClick={browse}>
          {sk ? 'Hľadať podľa názvu' : 'Search by title'}
        </button>
      </p>
    );
  }
  if (error) {
    const photoErrors: Record<string, [string, string]> = {
      INVALID_SEARCH_IMAGE: [
        'Použi platný obrázok JPEG, PNG alebo WebP.',
        'Use a valid JPEG, PNG or WebP image.',
      ],
      SEARCH_IMAGE_SIZE: [
        'Každý obrázok môže mať najviac 4 MB.',
        'Each image can be up to 4 MB.',
      ],
      PAYLOAD_TOO_LARGE: [
        'Prílohy sú príliš veľké.',
        'The attachments are too large.',
      ],
      SEARCH_UPLOAD_FAILED: [
        'Nahrávanie zlyhalo. Skontroluj pripojenie.',
        'Upload failed. Check your connection.',
      ],
      VISUAL_PRODUCT_UNCLEAR: [
        'Skús ostrejšiu fotku jedného produktu.',
        'Try a clearer photo of one product.',
      ],
      VISUAL_SEARCH_UNAVAILABLE: [
        'Analýza obrázka je dočasne nedostupná.',
        'Image analysis is temporarily unavailable.',
      ],
    };
    const photoError = photoErrors[error];
    const timedOut = error === 'SEARCH_TIMEOUT';
    return (
      <p>
        {photoError
          ? photoError[sk ? 0 : 1]
          : timedOut
            ? sk
              ? 'Vyhľadávanie trvalo príliš dlho a zastavili sme ho.'
              : 'The search took too long and was stopped.'
            : sk
              ? 'AI vyhľadávanie je dočasne nedostupné.'
              : 'AI search is temporarily unavailable.'}{' '}
        {(!photoError ||
          ['SEARCH_UPLOAD_FAILED', 'VISUAL_SEARCH_UNAVAILABLE'].includes(
            error,
          )) && (
          <button className="text-link" type="button" onClick={retry}>
            {sk ? 'Skúsiť znova' : 'Try again'}
          </button>
        )}
        {' · '}
        <button className="text-link" type="button" onClick={browse}>
          {sk ? 'Hľadať podľa názvu' : 'Search by title'}
        </button>
      </p>
    );
  }
  return null;
}
