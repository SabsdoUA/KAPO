import { useFavorites } from './api/favorites';
import { useQueryClient } from '@tanstack/react-query';
import { Wishlist } from './Wishlist';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Link,
  matchPath,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { Assistant, Sidebar } from './HomeChrome';
import { AuthPage } from './AuthPage';
import { authPaths } from './authPaths';
import { sessionAccount, type Account } from './account';
import { RouteStrings, deferredPage } from './DeferredRoute';
import { startNewListing } from './newListingShortcut';
import { Catalog } from './CatalogPage';
import { Categories } from './CategoriesPage';
import { Detail } from './ListingRoute';

import { messagesFor } from '../locales';
import { usePresentation } from './presentation';
import { PagePending, StatusNotice } from '../components/primitives';
import { AppShell } from './AppShell';
import { useConversationalSearch } from '../features/search/SearchSessionProvider';
import { SearchFeedback } from '../features/search/SearchPanel';
import { SearchTranscript } from '../features/search/SearchTranscript';
import { price } from './listingUi';
import { SaveSearchButton } from '../features/searches/SaveSearchButton';
import '../styles/tokens.css';
import '../styles/components.css';
import './alpha.css';
import '../styles/motion.css';

const SellerReviewsPage = deferredPage('SellerReviewsPage', () =>
  import('../features/orders/Reviews').then((m) => m.SellerReviewsPage),
);
const SellPage = deferredPage('SellPage', () =>
  import('./SellPage').then((m) => m.SellPage),
);
// Profile, settings, history and alert screens load on first visit. The
// sign-in page stays in the main bundle: loading it lazily delayed its
// illustration and worsened LCP (640 -> 808 ms in measurement).
const loadProfile = () => import('./ProfilePage').then((m) => m.ProfilePage);
const ProfilePage = deferredPage('ProfilePage', loadProfile);
// Download the editor alongside session restoration. Its private data still
// loads only when the route mounts after the session check.
if (matchPath('/profile', window.location.pathname)) {
  void loadProfile().catch(() => undefined);
}
const PrivacySettings = deferredPage('PrivacySettings', () =>
  import('../features/privacy/PrivacySettings').then((m) => m.PrivacySettings),
);
const SearchHistoryPage = deferredPage('SearchHistoryPage', () =>
  import('../features/search/SearchHistoryPage').then(
    (m) => m.SearchHistoryPage,
  ),
);
const MySearchesPage = deferredPage('MySearchesPage', () =>
  import('../features/searches/MySearchesPage').then((m) => m.MySearchesPage),
);
const CheckoutPage = deferredPage('CheckoutPage', () =>
  import('../features/orders/CheckoutPage').then((m) => m.CheckoutPage),
);
const DisputeConsole = deferredPage('DisputeConsole', () =>
  import('../features/operations/DisputeConsole').then((m) => m.DisputeConsole),
);
const MessagesPage = deferredPage('MessagesPage', () =>
  import('../features/messaging/MessagesPage').then((m) => m.MessagesPage),
);
const OrderPage = deferredPage('OrderPage', () =>
  import('../features/orders/OrdersPages').then((m) => m.OrderPage),
);
const PurchasesPage = deferredPage('PurchasesPage', () =>
  import('../features/orders/OrdersPages').then((m) => m.PurchasesPage),
);
const ReviewQueue = deferredPage('ReviewQueue', () =>
  import('../features/moderation/ReviewQueue').then((m) => m.ReviewQueue),
);

// Warm only the selected module. Private reads still start on page mount.
const sidebarPages = new Map([
  ['/profile', ProfilePage.preload],
  ['/account/settings', PrivacySettings.preload],
  ['/saved-searches', SearchHistoryPage.preload],
  ['/messages', MessagesPage.preload],
  ['/purchases', PurchasesPage.preload],
  ['/my-listings', SellPage.preload],
  ['/sell', SellPage.preload],
]);

export function Alpha() {
  const client = useQueryClient();
  const [account, setAccount] = useState<Account | null>(null);
  const {
    lang,
    light,
    changeLanguage,
    changeTheme,
    restoreTheme,
    themeNotice,
  } = usePresentation();
  const [sessionError, setSessionError] = useState(false);
  const [attempt, retry] = useState(0);
  const [sessionReady, setSessionReady] = useState(false);
  useEffect(() => {
    let controller: AbortController | undefined;
    function refresh() {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      fetch('/api/v1/me', { cache: 'no-store', signal: current.signal })
        .then(async (response) => {
          if (response.status === 401) return null;
          if (!response.ok) throw new Error();
          const session = await response.json();
          if (!sessionAccount(session)) throw new Error();
          return session;
        })
        .then((session) => {
          if (current.signal.aborted) return;
          const user = sessionAccount(session);
          restoreTheme(
            user?.id ?? user?.email ?? null,
            session?.preferences?.theme,
            session?.preferences?.version,
          );
          setAccount(user);
          setSessionError(false);
          setSessionReady(true);
        })
        .catch(() => {
          if (!current.signal.aborted) setSessionError(true);
        });
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) refresh();
    }
    // Consume the document preload once, even when StrictMode replays effects.
    let active = true;
    queueMicrotask(() => {
      if (active && !controller) refresh();
    });
    window.addEventListener('pageshow', restore);
    window.addEventListener('focus', refresh);
    return () => {
      active = false;
      controller?.abort();
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('focus', refresh);
    };
  }, [attempt, restoreTheme]);
  const t = messagesFor(lang);
  const nav = useNavigate();
  const loc = useLocation();
  const showHomeCatalog = loc.state?.showHomeCatalog === true;
  const params = new URLSearchParams(loc.search);
  const query = params.get('q') || '';
  const restoredId = loc.pathname === '/' ? params.get('conversation') : null;
  const historyScreen = loc.pathname === '/saved-searches';
  const listingRoute = matchPath('/listings/:id', loc.pathname)?.params.id;
  const publicPage =
    (loc.pathname === '/' && !restoredId) ||
    listingRoute ||
    matchPath('/categories', loc.pathname) ||
    matchPath('/sellers/:id', loc.pathname);
  const owner = account?.email;
  const sessionKey = owner ?? 'guest';
  const discovery = useConversationalSearch(sessionKey, lang);
  const restore = discovery.restore;
  const composer = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    if (owner && restoredId) void restore(restoredId);
  }, [owner, restoredId, restore]);
  const searchResult = discovery.state.result;
  const canAsk =
    restoredId === null || (!!owner && searchResult?.session_id === restoredId);
  const [notice, setNotice] = useState('');
  const favorites = useFavorites(
    account?.email,
    () => nav(authPaths.login),
    () =>
      setNotice(
        lang === 'sk'
          ? 'Obľúbené sa nepodarilo aktualizovať. Skús položku uložiť alebo odobrať znova.'
          : 'Could not update favorites. Try saving or removing the item again.',
      ),
  );
  const saved = useMemo(
    () => new Set(favorites.query.data?.items.map((row) => row.listing_id)),
    [favorites.query.data],
  );
  const props = {
    t,
    lang,
    sessionPending: !sessionReady,
    accountId: account?.id,
    saved,
    toggle: favorites.toggle,
    favoritePending: favorites.pendingFor,
    favoritesLoading: !sessionReady || (!!account && favorites.query.isPending),
  };
  function search(value: string) {
    const term = value.trim();
    discovery.reset();
    nav('/' + (term ? '?q=' + encodeURIComponent(term) : ''));
  }
  function createListing() {
    discovery.reset();
    nav(startNewListing());
  }
  const resultsPath = restoredId
    ? '/?conversation=' + encodeURIComponent(restoredId)
    : '/';
  async function ask(value: string, listingId?: string, photos?: File[]) {
    if (!canAsk) return;
    if (
      !photos?.length &&
      /^search\s+for\s+an\s+item[.!?]?$/i.test(value.trim())
    ) {
      createListing();
      return;
    }
    const result = await discovery.submit(
      raisedLimit && /^(áno|ano|yes|ok)[.!]?$/i.test(value.trim())
        ? raisedLimit
        : value,
      listingId ?? listingRoute,
      photos,
    );
    if (result) nav(resultsPath);
  }
  const canWatchSearch =
    searchResult &&
    !searchResult.answer &&
    !searchResult.clarification &&
    !discovery.state.pending &&
    !discovery.state.reviewing &&
    !discovery.state.error &&
    !discovery.state.reviewError &&
    !discovery.state.catalogUnavailable;
  // Alternatives that miss only the price limit. Sending the cheapest price as the
  // next message keeps the conversation's other criteria.
  const overLimit =
    canWatchSearch && !searchResult.exact_matches.length
      ? searchResult.alternatives
          .filter((row) => row.unmet_constraints.join() === 'max_cents')
          .map((row) => row.listing.price.amount_cents)
      : [];
  const raisedPrice = overLimit.length
    ? price(Math.min(...overLimit), lang)
    : undefined;
  const raisedLimit =
    raisedPrice && (lang === 'sk' ? 'do ' : 'up to ') + raisedPrice;
  const discoveryFeedback = (
    <SearchFeedback
      locale={lang}
      pending={discovery.state.pending}
      reviewing={discovery.state.reviewing}
      reviewError={discovery.state.reviewError}
      result={discovery.state.restoring ? undefined : searchResult}
      photoTurn={discovery.state.photoTurn}
      uploadProgress={discovery.state.uploadProgress}
      error={discovery.state.error}
      resetAt={discovery.state.resetAt}
      retry={() => {
        composer.current?.focus({ preventScroll: true });
        void discovery.retry().then((ok) => {
          if (ok) nav(resultsPath);
        });
      }}
      browse={() => search(discovery.state.message ?? '')}
    />
  );
  const searchActions =
    canWatchSearch &&
    (account ? (
      <SaveSearchButton
        key={searchResult.session_id + ':' + searchResult.version}
        criteria={searchResult.criteria}
        locale={lang}
        offerAlert={searchResult.exact_matches.length === 0}
      />
    ) : searchResult.exact_matches.length === 0 ? (
      <Link to={authPaths.login}>
        {lang === 'sk'
          ? 'Prihlásiť sa na odber upozornení'
          : 'Sign in to get alerts'}
      </Link>
    ) : null);
  const authMode = matchPath(authPaths.login, loc.pathname)
    ? 'login'
    : matchPath(authPaths.register, loc.pathname)
      ? 'register'
      : ((Object.keys(authPaths) as (keyof typeof authPaths)[]).find(
          (mode) => authPaths[mode] === loc.pathname,
        ) ?? null);
  function retryAuth() {
    setSessionError(false);
    retry((n) => n + 1);
  }
  if (!sessionReady && !authMode && sessionError)
    return (
      <p role="alert">
        {lang === 'sk'
          ? 'Prihlásenie sa nepodarilo overiť.'
          : 'Could not check sign-in.'}{' '}
        <button onClick={retryAuth}>
          {lang === 'sk' ? 'Skúsiť znova' : 'Retry'}
        </button>
      </p>
    );
  if (authMode) {
    return (
      <>
        {themeNotice}
        <AuthPage
          key={authMode}
          mode={authMode}
          authMode={sessionError ? 'error' : sessionReady ? 'ready' : 'loading'}
          retryAuth={retryAuth}
          lang={lang}
          light={light}
          setLang={changeLanguage}
          setLight={changeTheme}
        />
      </>
    );
  }
  const sellRoute = (
    <SellPage key={sessionKey} lang={lang} sessionKey={sessionKey} />
  );
  return (
    <AppShell
      pathname={loc.pathname}
      locale={lang}
      sidebar={
        <Sidebar
          account={sessionReady ? account : undefined}
          preload={(path) => void sidebarPages.get(path)?.(client)}
          lang={lang}
          light={light}
          setLang={changeLanguage}
          setLight={changeTheme}
          createListing={createListing}
        />
      }
      assistant={
        !sessionReady ? (
          <aside className="assistant" role="status">
            <div className="assistant-title">
              <strong>KAPO AI</strong>
              <small>{t.loading}</small>
            </div>
          </aside>
        ) : (
          <Assistant
            key={
              listingRoute
                ? JSON.stringify([sessionKey, account?.id, listingRoute])
                : sessionKey + (historyScreen ? ':history' : '')
            }
            accountId={account?.id}
            lang={lang}
            query={query}
            composer={composer}
            historyScreen={historyScreen}
            activeConversation={
              !!(
                restoredId ||
                searchResult ||
                discovery.state.error ||
                discovery.state.pending
              )
            }
            searchActions={searchActions}
            transcript={
              restoredId ||
              discovery.state.turns?.length ||
              discovery.state.pending ||
              discovery.state.error ? (
                <SearchTranscript
                  locale={lang}
                  turns={discovery.state.turns ?? []}
                  submitted={
                    (discovery.state.pending || discovery.state.error) &&
                    discovery.state.messageId
                      ? {
                          id: discovery.state.messageId,
                          message:
                            discovery.state.message ||
                            (lang === 'sk'
                              ? 'Vyhľadávanie podľa fotky'
                              : 'Photo search'),
                        }
                      : undefined
                  }
                  pending={
                    !sessionReady || (discovery.state.restoring ?? false)
                  }
                  error={
                    restoredId && sessionReady && !account
                      ? 'AUTHENTICATION_REQUIRED'
                      : discovery.state.restoreError
                  }
                  unavailable={discovery.state.catalogUnavailable ?? false}
                  showHistoryLink={!!restoredId}
                  raiseLimit={
                    raisedLimit
                      ? {
                          label:
                            (lang === 'sk'
                              ? 'Zvýšiť limit na '
                              : 'Raise limit to ') + raisedPrice,
                          accept: () => {
                            composer.current?.focus({ preventScroll: true });
                            void ask(raisedLimit);
                          },
                        }
                      : undefined
                  }
                  onRetry={() =>
                    account && restoredId && void restore(restoredId)
                  }
                />
              ) : undefined
            }
            search={(value, photos) => void ask(value, undefined, photos)}
            createListing={createListing}
            reset={() => search('')}
            pending={!canAsk || (discovery.state.pending ?? false)}
            feedback={discoveryFeedback}
          />
        )
      }
      notice={
        notice && (
          <StatusNotice
            dismissLabel={lang === 'sk' ? 'Zavrieť' : 'Close'}
            onDismiss={() => setNotice('')}
          >
            {notice}
          </StatusNotice>
        )
      }
    >
      {themeNotice}
      {!sessionReady && !publicPage ? (
        <section aria-busy="true">
          <PagePending>{t.loading}</PagePending>
        </section>
      ) : (
        <RouteStrings value={t}>
          <Routes>
            <Route
              path="/"
              element={
                <Catalog
                  {...props}
                  discovery={showHomeCatalog ? undefined : searchResult}
                  resetDiscovery={discovery.reset}
                />
              }
            />
            <Route
              path="/profile"
              element={
                <ProfilePage
                  key={sessionKey}
                  lang={lang}
                  accountId={account?.id}
                  onSave={(updated) =>
                    setAccount((previous) =>
                      previous?.email === updated.email
                        ? { ...previous, ...updated }
                        : updated,
                    )
                  }
                />
              }
            />
            <Route
              path="/account/settings"
              element={<PrivacySettings key={sessionKey} locale={lang} />}
            />
            <Route path="/categories" element={<Categories {...props} />} />
            <Route path="/sell" element={sellRoute} />
            <Route path="/my-listings" element={sellRoute} />
            <Route path="/my-listings/:id/edit" element={sellRoute} />
            <Route
              path="/review-queue"
              element={
                <ReviewQueue
                  key={sessionKey}
                  lang={lang}
                  sessionKey={sessionKey}
                />
              }
            />
            <Route
              path="/favorites"
              element={
                <Wishlist
                  {...props}
                  account={account}
                  query={favorites.query}
                />
              }
            />
            <Route
              path="/saved-searches"
              element={
                <SearchHistoryPage
                  key={sessionKey}
                  owner={account?.email}
                  locale={lang}
                  onStart={() => {
                    discovery.reset();
                    composer.current?.focus();
                  }}
                />
              }
            />
            <Route
              path="/saved-searches/alerts"
              element={
                account ? (
                  <MySearchesPage
                    key={sessionKey}
                    owner={sessionKey}
                    locale={lang}
                  />
                ) : (
                  <p>
                    <Link to={authPaths.login}>
                      {lang === 'sk' ? 'Prihlásiť sa' : 'Sign in'}
                    </Link>
                  </p>
                )
              }
            />
            <Route path="/listings/:id" element={<Detail {...props} />} />
            <Route
              path="/sellers/:id"
              element={<SellerReviewsPage lang={lang} />}
            />
            <Route
              path="/checkout/:id"
              element={
                <CheckoutPage
                  key={JSON.stringify([sessionKey, loc.pathname])}
                  lang={lang}
                  signedIn={!!account}
                  email={account?.email}
                />
              }
            />
            <Route
              path="/orders/:id"
              element={
                <OrderPage
                  key={JSON.stringify([sessionKey, loc.pathname])}
                  lang={lang}
                  signedIn={!!account}
                />
              }
            />
            <Route
              path="/operations/disputes"
              element={<DisputeConsole key={sessionKey} lang={lang} />}
            />
            {/* The cart was removed; old links land on favorites. */}
            <Route
              path="/cart"
              element={<Navigate to="/favorites" replace />}
            />
            <Route
              path="/purchases"
              element={
                <PurchasesPage
                  key={sessionKey}
                  lang={lang}
                  signedIn={!!account}
                />
              }
            />
            {['/messages', '/messages/:id'].map((path) => (
              <Route
                key={path}
                path={path}
                element={
                  <MessagesPage
                    key={sessionKey}
                    lang={lang}
                    signedIn={!!account}
                  />
                }
              />
            ))}
            <Route
              path="*"
              element={
                <p>
                  {t.missing} <Link to="/">{t.back}</Link>
                </p>
              }
            />
          </Routes>
        </RouteStrings>
      )}
    </AppShell>
  );
}
