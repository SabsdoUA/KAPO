import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import type { Lang } from './HomeChrome';
import { EditListingPage, MarketplaceSellPage } from './MarketplaceSellPage';
import { MyListingsPage } from './MyListingsPage';
import { newListingOperation } from './newListingShortcut';
import './sell.css';

const editPath = /^\/my-listings\/([0-9a-fA-F-]{36})\/edit$/;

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
  const editing = editPath.exec(location.pathname)?.[1];
  const back = () => navigate('/my-listings', { replace: true });
  if (creating && !operation) return <Navigate to="/my-listings" replace />;
  if (sessionKey === 'guest') {
    return (
      <SignInToSell
        lang={lang}
        next={operation ? 'new-listing' : 'my-listings'}
      />
    );
  }
  if (operation) {
    return (
      <MarketplaceSellPage
        key={operation}
        lang={lang}
        newDraftOperation={operation}
        onBack={back}
      />
    );
  }
  if (editing) {
    return (
      <EditListingPage key={editing} lang={lang} id={editing} onBack={back} />
    );
  }
  return <MyListingsPage lang={lang} sessionKey={sessionKey} />;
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
