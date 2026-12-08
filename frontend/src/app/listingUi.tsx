import { useState } from 'react';
import type { Lang } from './HomeChrome';
import { Icon } from './HomeChrome';
import type { Strings } from './messages';
export const price = (cents: number, lang: Lang) =>
  new Intl.NumberFormat(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: cents % 100 === 0 ? 0 : 2,
  }).format(cents / 100);
export function Failure({
  t,
  retry,
  message = t.fail,
}: {
  t: Strings;
  retry: () => void;
  message?: string;
}) {
  return (
    <p role="alert" className="failure">
      {message}{' '}
      <button type="button" className="button button-sm" onClick={retry}>
        {t.retry}
      </button>
    </p>
  );
}
export type PageProps = {
  t: Strings;
  lang: Lang;
  accountId?: string | undefined;
  favoritesLoading?: boolean;
  saved: ReadonlySet<string>;
  toggle: (id: string) => void;
};
export function ListingPhoto({
  src,
  alt,
  lang,
  cover,
  lazy,
}: {
  src: string | undefined;
  alt: string;
  lang: Lang;
  cover?: boolean;
  lazy?: boolean;
}) {
  const [failedSrc, setFailedSrc] = useState<string>();
  return src && failedSrc !== src ? (
    <img
      src={src}
      alt={alt}
      loading={lazy ? 'lazy' : undefined}
      data-cover={cover}
      onError={() => setFailedSrc(src)}
    />
  ) : (
    <div className="listing-photo-placeholder">
      {lang === 'sk'
        ? src
          ? 'Fotku sa nepodarilo načítať'
          : 'Bez fotografie'
        : src
          ? 'Photo could not be loaded'
          : 'No photo available'}
    </div>
  );
}
export function Bookmark({
  id,
  t,
  saved,
  toggle,
  favoritesLoading,
}: { id: string } & Pick<
  PageProps,
  't' | 'saved' | 'toggle' | 'favoritesLoading'
>) {
  const on = saved.has(id);
  // A short pop confirms a press; the saved state itself flips at once.
  const [pressed, setPressed] = useState(0);
  return (
    <button
      disabled={favoritesLoading}
      className="heart"
      aria-label={on ? t.remove : t.save}
      title={on ? t.remove : t.save}
      aria-pressed={on}
      data-pop={pressed % 2 ? 'a' : pressed ? 'b' : undefined}
      onClick={() => {
        setPressed((count) => count + 1);
        toggle(id);
      }}
    >
      <Icon name={on ? '0a994' : '4c0fe'} />
    </button>
  );
}

/* Loading placeholders in the shape of the content they stand in for, so
   the page keeps its layout when the data arrives. */
export function CardSkeletons({
  label,
  count = 6,
}: {
  label: string;
  count?: number;
}) {
  return (
    <div className="grid" role="status">
      <span className="sr-only">{label}</span>
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="card card-skeleton" aria-hidden="true">
          <div className="skeleton card-skeleton-photo" />
          <div className="listing-card-copy">
            <span className="skeleton" />
            <span className="skeleton" />
            <span className="skeleton" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function DetailSkeleton({ label }: { label: string }) {
  return (
    <div className="detail-skeleton" role="status">
      <span className="sr-only">{label}</span>
      <div className="skeleton detail-skeleton-photo" aria-hidden="true" />
      <div className="detail-skeleton-copy" aria-hidden="true">
        <span className="skeleton" />
        <span className="skeleton" />
        <span className="skeleton" />
        <span className="skeleton" />
      </div>
    </div>
  );
}
