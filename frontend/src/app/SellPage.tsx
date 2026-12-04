import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { listDrafts, SupplyError } from './api/supply';
import type { Lang } from './HomeChrome';
import { MarketplaceSellPage } from './MarketplaceSellPage';
import { newListingOperation } from './newListingShortcut';
import './sell.css';

export function SellPage({
  lang,
  sessionKey,
}: {
  lang: Lang;
  sessionKey: string;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const creating = location.pathname === '/sell';
  const operation = creating ? newListingOperation(location.search) : null;
  const supply = useQuery({
    queryKey: ['supply-drafts', sessionKey],
    enabled: !creating,
    queryFn: ({ signal }) => listDrafts(signal),
    retry: false,
    gcTime: 0,
  });
  if (creating && !operation) return <Navigate to="/my-listings" replace />;
  if (operation && sessionKey === 'guest') {
    return <SignInToSell lang={lang} next="new-listing" />;
  }
  if (operation || supply.data) {
    return (
      <MarketplaceSellPage
        key={operation ?? 'drafts'}
        lang={lang}
        drafts={operation ? [] : (supply.data ?? [])}
        newDraftOperation={operation}
        onChange={() => {
          if (operation) navigate('/my-listings', { replace: true });
          else void supply.refetch();
        }}
      />
    );
  }
  if (supply.error instanceof SupplyError) {
    if (supply.error.status === 401) {
      return <SignInToSell lang={lang} next="my-listings" />;
    }
  }
  return (
    <article className="sell-page">
      {supply.isPending ? (
        <p role="status">
          {lang === 'sk' ? 'Načítavajú sa koncepty…' : 'Loading drafts…'}
        </p>
      ) : (
        <>
          <p role="alert">
            {lang === 'sk'
              ? 'Koncepty sa nepodarilo načítať.'
              : 'Could not load your drafts.'}
          </p>
          <button type="button" onClick={() => void supply.refetch()}>
            {lang === 'sk' ? 'Skúsiť znova' : 'Try again'}
          </button>
        </>
      )}
    </article>
  );
}

function SignInToSell({
  lang,
  next,
}: {
  lang: Lang;
  next: 'new-listing' | 'my-listings';
}) {
  return (
    <article className="sell-page">
      <Link to={'/sign-in?next=' + next}>
        {lang === 'sk' ? 'Prihlás sa a predávaj' : 'Sign in to sell'}
      </Link>
    </article>
  );
}
