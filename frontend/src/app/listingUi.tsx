import { useState } from 'react';
import type { Lang } from './HomeChrome';
import { Icon } from './HomeChrome';
import type { Strings } from './messages';
const euroFormats = new Map<string, Intl.NumberFormat>();
export const price = (cents: number, lang: Lang) => {
  const digits = cents % 100 === 0 ? 0 : 2;
  const key = lang + digits;
  let format = euroFormats.get(key);
  if (!format) {
    format = new Intl.NumberFormat(lang === 'sk' ? 'sk-SK' : 'en-IE', {
      style: 'currency',
      currency: 'EUR',
      minimumFractionDigits: digits,
    });
    euroFormats.set(key, format);
  }
  return format.format(cents / 100);
};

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
  sessionPending?: boolean;
  favoritesLoading?: boolean;
  favoritePending?: (id: string) => boolean;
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
      decoding="async"
      fetchPriority={lazy ? 'low' : 'auto'}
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
  favoritePending,
}: { id: string } & Pick<
  PageProps,
  't' | 'saved' | 'toggle' | 'favoritesLoading' | 'favoritePending'
>) {
  const on = saved.has(id);
  return (
    <button
      disabled={favoritesLoading}
      className="heart"
      aria-busy={favoritePending?.(id)}
      aria-label={on ? t.remove : t.save}
      title={on ? t.remove : t.save}
      aria-pressed={on}
      onClick={() => toggle(id)}
    >
      <Icon name={on ? '0a994' : '4c0fe'} />
    </button>
  );
}
