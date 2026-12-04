import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Account } from './ProfilePage';
import type { useFavorites } from './api/favorites';
import { Card } from './CatalogPage';
import { Failure, type PageProps } from './listingUi';

function countLabel(count: number, sk: boolean) {
  if (!sk) return count + ' saved ' + (count === 1 ? 'listing' : 'listings');
  const noun =
    count === 1
      ? 'uložená ponuka'
      : count >= 2 && count <= 4
        ? 'uložené ponuky'
        : 'uložených ponúk';
  return new Intl.NumberFormat('sk').format(count) + ' ' + noun;
}

export function Wishlist({
  account,
  query,
  ...props
}: PageProps & {
  account: Account | null;
  query: Pick<
    ReturnType<typeof useFavorites>['query'],
    'data' | 'isPending' | 'isError' | 'refetch'
  >;
}) {
  const sk = props.lang === 'sk';
  const [category, setCategory] = useState('');
  const [recent, setRecent] = useState(true);
  const items = query.data?.items ?? [];
  const categories = [
    ...new Set(
      items
        .map((row) => row.category?.[props.lang])
        .filter((x): x is string => !!x),
    ),
  ];
  const active = categories.includes(category) ? category : '';
  const visible = items.filter(
    (row) => !active || row.category?.[props.lang] === active,
  );
  if (!recent) visible.reverse();
  const loading = props.favoritesLoading || (!!account && query.isPending);
  const failed = !!account && query.isError;
  const ready = !loading && !failed && items.length > 0;
  const sorts = [
    [true, sk ? 'Naposledy uložené' : 'Recently saved'],
    [false, sk ? 'Najstaršie' : 'Oldest first'],
  ] as const;
  return (
    <section className="wishlist">
      <header className="wishlist-head">
        <div>
          <h1>{sk ? 'Obľúbené' : 'Favorites'}</h1>
          {ready && <p aria-live="polite">{countLabel(items.length, sk)}</p>}
        </div>
        {ready && (
          <Link to="/" className="wishlist-browse">
            {sk ? 'Objaviť ďalšie ponuky' : 'Browse more listings'}
          </Link>
        )}
      </header>
      {loading ? (
        <p role="status" className="wishlist-status">
          {props.t.loading}
        </p>
      ) : failed ? (
        <Failure
          t={props.t}
          message={
            sk
              ? 'Obľúbené sa nepodarilo načítať.'
              : 'Could not load your favorites.'
          }
          retry={() => void query.refetch()}
        />
      ) : ready ? (
        <>
          <div className="wishlist-toolbar">
            {categories.length > 1 && (
              <div
                className="wishlist-filters"
                role="group"
                aria-label={sk ? 'Kategória' : 'Category'}
              >
                {['', ...categories].map((name) => (
                  <button
                    type="button"
                    key={name}
                    aria-pressed={active === name}
                    onClick={() => setCategory(name)}
                  >
                    {name || (sk ? 'Všetko' : 'All')}
                  </button>
                ))}
              </div>
            )}
            {items.length > 1 && (
              <div
                className="sort-tabs wishlist-sort"
                role="group"
                aria-label={props.t.sort}
              >
                {sorts.map(([value, label]) => (
                  <button
                    type="button"
                    key={label}
                    aria-pressed={recent === value}
                    onClick={() => setRecent(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="grid">
            {visible.map((row) =>
              row.listing ? (
                <Card key={row.listing_id} item={row.listing} {...props} />
              ) : (
                <article className="card card-unavailable" key={row.listing_id}>
                  <div className="listing-photo-placeholder" aria-hidden="true">
                    {sk ? 'Bez fotografie' : 'No photo available'}
                  </div>
                  <div className="listing-card-copy">
                    <strong>
                      {sk ? 'Ponuka už nie je dostupná' : 'Listing unavailable'}
                    </strong>
                    <small>
                      {sk
                        ? 'Predajca ju stiahol alebo bola predaná.'
                        : 'The seller removed it or it has been sold.'}
                    </small>
                    <button
                      type="button"
                      onClick={() => props.toggle(row.listing_id)}
                    >
                      {sk ? 'Odobrať z obľúbených' : 'Remove from favorites'}
                    </button>
                  </div>
                </article>
              ),
            )}
          </div>
        </>
      ) : (
        <div className="wishlist-empty">
          <span className="wishlist-empty-icon" aria-hidden="true" />
          <h2>
            {account
              ? sk
                ? 'Čo si odložíš ako prvé?'
                : 'What will you save first?'
              : sk
                ? 'Prihlás sa a uvidíš svoje obľúbené'
                : 'Sign in to see your favorites'}
          </h2>
          <p>
            {account
              ? sk
                ? 'Ťukni na srdce na karte ponuky a nájdeš ju tu.'
                : 'Tap the heart on any listing and it will appear here.'
              : sk
                ? 'Uložené ponuky máš k dispozícii na každom zariadení.'
                : 'Your saved listings are available on every device.'}
          </p>
          <Link to={account ? '/' : '/sign-in'}>
            {account
              ? sk
                ? 'Objaviť ponuky'
                : 'Browse listings'
              : sk
                ? 'Prihlásiť sa'
                : 'Sign in'}
          </Link>
        </div>
      )}
    </section>
  );
}
