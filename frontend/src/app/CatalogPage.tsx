import { listingCondition } from './listingCondition';
import { Link, useSearchParams } from 'react-router-dom';
import type { ListingSummary } from './api/generated';
import { useCatalog, useCategories } from './api/catalog';
import { price, Bookmark, Failure, type PageProps } from './listingUi';
function Card({ item, ...props }: { item: ListingSummary } & PageProps) {
  return (
    <article className="card">
      <Link to={'/listings/' + item.id}>
        <img loading="lazy" src={item.image_url} alt="" />
        <div>
          <strong>{item.title}</strong>
          <b>{price(item.price.amount_cents, props.lang)}</b>
          <small>
            {listingCondition(item, props)} · {item.location}
          </small>
        </div>
      </Link>
      <Bookmark id={item.id} {...props} />
    </article>
  );
}
export function Catalog(props: PageProps & { favorites?: boolean }) {
  const { t, lang } = props;
  const [params, set] = useSearchParams();
  const category = params.get('category') || '';
  const sort = params.get('sort') || 'relevance';
  const q = (params.get('q') || '').trim().toLocaleLowerCase();
  const list = useCatalog(category, sort);
  const cats = useCategories();
  const items = list.data?.filter(
    (i) =>
      (!props.favorites || props.saved.includes(i.id)) &&
      (i.title + ' ' + i.location).toLocaleLowerCase().includes(q),
  );
  function change(k: string, v: string) {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    set(next);
  }
  const isSk = lang === 'sk';
  const sorts = [
    ['relevance', isSk ? 'Pre teba' : 'For you'],
    ['newest', isSk ? 'Najnovšie' : 'Newest'],
    ['views', isSk ? 'Populárne' : 'Popular'],
  ] as const;
  const isFiltered = Boolean(category || q);
  return (
    <section className="catalog">
      {props.favorites ? (
        <div>
          <h1>{isSk ? 'Obľúbené' : 'Favorites'}</h1>
          <small>{t.saved}</small>
        </div>
      ) : (
        <header className="hero">
          <h1>
            {isSk ? 'Tvoje prianie.' : 'Your wish.'}
            <br />
            {isSk ? 'AI nájde to pravé.' : 'AI finds the right match.'}
          </h1>
          <div className="hero-controls">
            <div className="sort-tabs" role="group" aria-label={t.sort}>
              {sorts.map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={sort === value}
                  onClick={() => change('sort', value)}
                >
                  {label}
                </button>
              ))}
            </div>
            {items && (
              <span className="count" aria-live="polite">
                {items.length}{' '}
                {isSk
                  ? items.length === 1
                    ? 'ponuka'
                    : items.length >= 2 && items.length <= 4
                      ? 'ponuky'
                      : 'ponúk'
                  : items.length === 1
                    ? 'listing'
                    : 'listings'}
              </span>
            )}
          </div>
        </header>
      )}
      {isFiltered && (
        <div className="active-filters">
          {category && (
            <button type="button" onClick={() => change('category', '')}>
              {cats.data?.find((item) => item.id === category)?.labels[lang] ??
                t.categories}{' '}
              ×
            </button>
          )}
          {q && (
            <button type="button" onClick={() => change('q', '')}>
              {params.get('q')} ×
            </button>
          )}
        </div>
      )}
      <div>
        {list.isPending ? (
          <p role="status">{t.loading}</p>
        ) : list.isError ? (
          <Failure t={t} retry={() => void list.refetch()} />
        ) : items?.length ? (
          <div className="grid">
            {items.map((i) => (
              <Card key={i.id} item={i} {...props} />
            ))}
          </div>
        ) : (
          <p>
            {t.empty} · <Link to="/">{t.clear}</Link>
          </p>
        )}
      </div>
    </section>
  );
}
