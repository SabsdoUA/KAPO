import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import type { SearchResult } from '../../app/api/generated';
import type { Locale } from '../../locales';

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

export function SearchFeedback({
  locale,
  error,
  resetAt,
  pending,
  reviewing,
  reviewError,
  result,
  photoTurn,
  uploadProgress,
  retry,
  browse,
}: {
  locale: Locale;
  error?: string | undefined;
  resetAt?: string | undefined;
  pending?: boolean | undefined;
  reviewing?: boolean | undefined;
  reviewError?: string | undefined;
  result?: SearchResult | undefined;
  photoTurn?: boolean | undefined;
  uploadProgress?: number | null | undefined;
  retry: () => void;
  browse: () => void;
}) {
  const sk = locale === 'sk';
  const working = !!(pending || reviewing);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    if (!pending) return;
    const timer = window.setTimeout(() => setSlow(true), 4_000);
    return () => window.clearTimeout(timer);
  }, [pending]);

  const uploading = pending && photoTurn && uploadProgress != null;
  const fault = error || reviewError;
  const photoError = error ? photoErrors[error] : undefined;
  const guest = error === 'GUEST_AI_LIMIT_REACHED';
  const hourly = error === 'AI_RATE_LIMITED';
  const limit = guest || hourly || error === 'AI_LIMIT_REACHED';
  const reset = new Date(resetAt ?? '');
  const resetText =
    limit && Number.isFinite(reset.getTime())
      ? new Intl.DateTimeFormat(sk ? 'sk-SK' : 'en', {
          dateStyle: 'medium',
          timeStyle: 'short',
        }).format(reset)
      : null;
  const hasListings =
    result &&
    (result.exact_matches.length > 0 ||
      result.alternatives.length > 0 ||
      (result.similar_matches?.length ?? 0) > 0);

  let status = '';
  if (uploading) status = sk ? 'Nahrávame obrázky…' : 'Uploading images…';
  else if (pending)
    status = slow
      ? sk
        ? 'Stále hľadáme inzeráty…'
        : 'Still searching for listings…'
      : sk
        ? 'Hľadáme inzeráty…'
        : 'Searching listings…';
  else if (reviewing)
    status = sk
      ? 'AI ešte overuje, ktoré ponuky sa hodia.'
      : 'AI is still checking which listings fit.';
  else if (limit)
    status = hourly
      ? sk
        ? 'Hodinový limit AI vyhľadávania bol dosiahnutý.'
        : 'The hourly AI search limit has been reached.'
      : sk
        ? 'Denný limit AI vyhľadávania bol dosiahnutý.'
        : 'The daily AI search limit has been reached.';
  else if (reviewError)
    status =
      reviewError === 'SEARCH_TIMEOUT'
        ? sk
          ? 'Overenie ponúk trvalo príliš dlho.'
          : 'Checking the listings took too long.'
        : sk
          ? 'Overenie ponúk zlyhalo.'
          : 'Could not finish checking the listings.';
  else if (fault)
    status =
      fault === 'SEARCH_TIMEOUT'
        ? sk
          ? 'Vyhľadávanie trvalo príliš dlho.'
          : 'The search timed out.'
        : (photoError?.[sk ? 0 : 1] ??
          (sk
            ? 'AI vyhľadávanie je dočasne nedostupné.'
            : 'AI search is temporarily unavailable.'));
  else if (result)
    status =
      result.answer ||
      result.clarification ||
      (hasListings
        ? sk
          ? 'Výsledky sú pripravené.'
          : 'Search results are ready.'
        : sk
          ? 'Nenašli sa zodpovedajúce inzeráty.'
          : 'No matching listings found.');

  return (
    <div className="search-feedback">
      <div className="search-feedback-line">
        {working && (
          <span className="search-activity" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
        )}
        <div
          role="status"
          aria-atomic="true"
          className={result && !working && !fault ? 'sr-only' : undefined}
        >
          {status}
          {resetText && (
            <>
              {' '}
              {sk ? 'Limit sa obnoví' : 'The limit resets on'}{' '}
              <time dateTime={resetAt}>{resetText}</time>.
            </>
          )}
        </div>
      </div>
      {uploading && (
        <progress max={100} value={uploadProgress} aria-label={status} />
      )}
      {!working && fault && (
        <div className="search-feedback-actions">
          {guest && (
            <>
              <Link to="/sign-in">{sk ? 'Prihlásiť sa' : 'Sign in'}</Link>
              <Link to="/sign-up">{sk ? 'Registrovať sa' : 'Register'}</Link>
            </>
          )}
          {!limit &&
            (!photoError ||
              error === 'SEARCH_UPLOAD_FAILED' ||
              error === 'VISUAL_SEARCH_UNAVAILABLE') && (
              <button className="text-link" type="button" onClick={retry}>
                {sk ? 'Skúsiť znova' : 'Try again'}
              </button>
            )}
          {!reviewError && (
            <button className="text-link" type="button" onClick={browse}>
              {sk ? 'Hľadať podľa názvu' : 'Search by title'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
