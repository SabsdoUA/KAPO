import type { Lang } from './HomeChrome';
import { Icon } from './HomeChrome';
import type { Strings } from './messages';
export const price = (cents: number, lang: Lang) =>
  new Intl.NumberFormat(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: cents % 100 === 0 ? 0 : 2,
  }).format(cents / 100);
export function Failure({ t, retry }: { t: Strings; retry: () => void }) {
  return (
    <p role="alert">
      {t.fail} <button onClick={retry}>{t.retry}</button>
    </p>
  );
}
export type PageProps = {
  t: Strings;
  lang: Lang;
  favoritesLoading?: boolean;
  saved: ReadonlySet<string>;
  toggle: (id: string) => void;
};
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
  return (
    <button
      disabled={favoritesLoading}
      className="heart"
      aria-label={on ? t.remove : t.save}
      title={on ? t.remove : t.save}
      aria-pressed={on}
      onClick={() => toggle(id)}
    >
      <Icon name={on ? '0a994' : '4c0fe'} />
    </button>
  );
}
