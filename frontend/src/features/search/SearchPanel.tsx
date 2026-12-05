import { Link } from 'react-router-dom';
import type { Locale } from '../../locales';

export function SearchFeedback({
  locale,
  error,
  resetAt,
  pending,
  reviewing,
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
  photoTurn?: boolean | undefined;
  uploadProgress?: number | null | undefined;
  retry: () => void;
  browse: () => void;
}) {
  const sk = locale === 'sk';
  if (pending) {
    if (photoTurn && uploadProgress != null) {
      const label = sk ? 'Nahrávam obrázky…' : 'Uploading images…';
      return (
        <div role="status" className="search-upload">
          <p>
            {label} {uploadProgress}%
          </p>
          <progress value={uploadProgress} max={100} aria-label={label} />
        </div>
      );
    }
    return (
      <p role="status">
        {photoTurn
          ? sk
            ? 'Analyzujem obrázky a hľadám ponuky…'
            : 'Analyzing images and searching listings…'
          : sk
            ? 'Hľadám ponuky…'
            : 'Searching listings…'}
      </p>
    );
  }
  if (reviewing && !error) {
    return (
      <p role="status" className="search-review">
        {sk
          ? 'AI ešte overuje, ktoré ponuky sa hodia…'
          : 'AI is still checking which listings fit…'}
      </p>
    );
  }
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
      <p role="status">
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
    return (
      <p role="status">
        {photoError
          ? photoError[sk ? 0 : 1]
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
