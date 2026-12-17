import { PagePending } from '../components/primitives';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Account } from './account';
import type { useFavorites } from './api/favorites';
import { Card } from './CatalogPage';
import { Failure, type PageProps } from './listingUi';
import { Glyph } from '../components/Glyph';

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
      <header className="page-bar wishlist-bar">
        <div className="page-title">
          <h1>{sk ? 'Obľúbené' : 'Favorites'}</h1>
          {ready && <p aria-live="polite">{countLabel(items.length, sk)}</p>}
        </div>
        {ready && items.length > 1 && (
          <div
            className="segmented wishlist-sort"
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
        {ready && categories.length > 1 && (
          <div
            className="chip-row wishlist-filters"
            role="group"
            aria-label={sk ? 'Kategória' : 'Category'}
          >
            {['', ...categories].map((name) => (
              <button
                type="button"
                className="chip"
                key={name}
                aria-pressed={active === name}
                onClick={() => setCategory(name)}
              >
                {name || (sk ? 'Všetko' : 'All')}
              </button>
            ))}
          </div>
        )}
      </header>
      {loading ? (
        <PagePending>{props.t.loading}</PagePending>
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
          <div
            className={'grid' + (items.length > 5 ? ' wishlist-compact' : '')}
          >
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
                      className="button button-sm"
                      aria-busy={props.favoritePending?.(row.listing_id)}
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
        <div className="empty-state">
          <span className="empty-state-icon" aria-hidden="true">
            <Glyph name="heart" />
          </span>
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
          <Link
            className="button button-primary"
            to={account ? '/' : '/sign-in'}
          >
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
