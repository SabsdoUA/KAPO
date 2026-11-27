import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Account } from './ProfilePage';
import type { useFavorites } from './api/favorites';
import { Card } from './CatalogPage';
import { Failure, type PageProps } from './listingUi';
import { Icon } from './HomeChrome';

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
  return (
    <section className="wishlist">
      <header className="collection-heading">
        <small>{sk ? 'Moja kolekcia' : 'My collection'}</small>
        <h1>{sk ? 'Obľúbené' : 'Favorites'}</h1>
        <p>
          {items.length
            ? sk
              ? new Intl.NumberFormat('sk').format(items.length) +
                ' ' +
                (items.length === 1
                  ? 'uložená ponuka'
                  : items.length < 5
                    ? 'uložené ponuky'
                    : 'uložených ponúk')
              : items.length +
                ' saved ' +
                (items.length === 1 ? 'listing' : 'listings')
            : sk
              ? 'Zatiaľ bez uložených ponúk'
              : 'No saved listings yet'}
        </p>
        <Link to="/">{sk ? 'Objaviť ponuky' : 'Browse listings'}</Link>
      </header>
      {props.favoritesLoading || (account && query.isPending) ? (
        <p role="status">{props.t.loading}</p>
      ) : account && query.isError ? (
        <Failure t={props.t} retry={() => void query.refetch()} />
      ) : items.length ? (
        <>
          <div className="wishlist-toolbar">
            {['', ...categories].map((name) => (
              <button
                key={name}
                aria-pressed={active === name}
                onClick={() => setCategory(name)}
              >
                {name || (sk ? 'Všetko' : 'All')}
              </button>
            ))}
            <button onClick={() => setRecent(!recent)}>
              ↕{' '}
              {recent
                ? sk
                  ? 'Naposledy uložené'
                  : 'Recently saved'
                : sk
                  ? 'Najskôr uložené'
                  : 'Oldest saved'}
            </button>
          </div>
          <div className="grid">
            {visible.map((row) =>
              row.listing ? (
                <Card key={row.listing_id} item={row.listing} {...props} />
              ) : (
                <article className="card" key={row.listing_id}>
                  <p>
                    {sk ? 'Ponuka už nie je dostupná' : 'Listing unavailable'}
                  </p>
                  <button onClick={() => props.toggle(row.listing_id)}>
                    {props.t.remove}
                  </button>
                </article>
              ),
            )}
          </div>
        </>
      ) : (
        <div className="wishlist-empty">
          <Icon name="0a994" />
          <h2>
            {sk ? 'Čo si odložíš ako prvé?' : 'What will you save first?'}
          </h2>
          <p>
            {sk
              ? 'Ponuku uložíš srdcom na jej karte.'
              : 'Save a listing with the heart on its card.'}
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
