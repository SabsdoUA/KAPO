import { useFavorites } from './api/favorites';
import { Wishlist } from './Wishlist';
import {
  lazy,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  Link,
  matchPath,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { Assistant, Sidebar, type Lang } from './HomeChrome';
import { AuthPage } from './AuthPage';
import { authPaths } from './authPaths';
import { sessionAccount, type Account } from './account';
import { DeferredRoute } from './DeferredRoute';
import { startNewListing } from './newListingShortcut';
import { Catalog } from './CatalogPage';
import { Categories } from './CategoriesPage';
import { Detail } from './ListingDetailPage';
import {
  applyPresentation,
  messagesFor,
  readLocale,
  readTheme,
} from '../locales';
import { StatusNotice } from '../components/primitives';
import { markLanguageSwap, switchTheme } from './motion';
import { AppShell } from './AppShell';
import { useConversationalSearch } from '../features/search/SearchSessionProvider';
import {
  SearchFeedback,
  SearchProgress,
  useSlowFlag,
} from '../features/search/SearchPanel';
import { SearchTranscript } from '../features/search/SearchTranscript';
import { SaveSearchButton } from '../features/searches/SaveSearchButton';
import '../styles/tokens.css';
import '../styles/components.css';
import './alpha.css';
import '../styles/motion.css';

const SellPage = lazy(() =>
  import('./SellPage').then(({ SellPage }) => ({ default: SellPage })),
);
// Profile, settings, history and alert screens load on first visit. The
// sign-in page stays in the main bundle: loading it lazily delayed its
// illustration and worsened LCP (640 -> 808 ms in measurement).
const ProfilePage = lazy(() =>
  import('./ProfilePage').then(({ ProfilePage }) => ({ default: ProfilePage })),
);
const PrivacySettings = lazy(() =>
  import('../features/privacy/PrivacySettings').then(({ PrivacySettings }) => ({
    default: PrivacySettings,
  })),
);
const SearchHistoryPage = lazy(() =>
  import('../features/search/SearchHistoryPage').then(
    ({ SearchHistoryPage }) => ({ default: SearchHistoryPage }),
  ),
);
const MySearchesPage = lazy(() =>
  import('../features/searches/MySearchesPage').then(({ MySearchesPage }) => ({
    default: MySearchesPage,
  })),
);
const CheckoutPage = lazy(() =>
  import('../features/orders/CheckoutPage').then(({ CheckoutPage }) => ({
    default: CheckoutPage,
  })),
);
const MessagesPage = lazy(() =>
  import('../features/messaging/MessagesPage').then(({ MessagesPage }) => ({
    default: MessagesPage,
  })),
);
const OrderPage = lazy(() =>
  import('../features/orders/OrdersPages').then(({ OrderPage }) => ({
    default: OrderPage,
  })),
);
const PurchasesPage = lazy(() =>
  import('../features/orders/OrdersPages').then(({ PurchasesPage }) => ({
    default: PurchasesPage,
  })),
);
const ReviewQueue = lazy(() =>
  import('../features/moderation/ReviewQueue').then(({ ReviewQueue }) => ({
    default: ReviewQueue,
  })),
);

export function Alpha() {
  const [account, setAccount] = useState<Account | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  useEffect(() => {
    let controller: AbortController | undefined;
    function refresh() {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      fetch('/api/v1/me', { cache: 'no-store', signal: current.signal })
        .then((response) => (response.ok ? response.json() : null))
        .then((session) => {
          if (!current.signal.aborted) setAccount(sessionAccount(session));
        })
        .catch(() => {
          if (!current.signal.aborted) setAccount(null);
        })
        .finally(() => {
          if (!current.signal.aborted) setSessionReady(true);
        });
    }
    refresh();
    window.addEventListener('pageshow', refresh);
    window.addEventListener('focus', refresh);
    return () => {
      controller?.abort();
      window.removeEventListener('pageshow', refresh);
      window.removeEventListener('focus', refresh);
    };
  }, []);
  const [lang, setLang] = useState<Lang>(readLocale);
  const [light, setLightState] = useState(() => readTheme() === 'light');
  // Layout effect: the document language and palette change in the same
  // frame as the text, never one paint later.
  useLayoutEffect(() => {
    applyPresentation(lang, light ? 'light' : 'dark');
  }, [lang, light]);
  const shownLang = useRef(lang);
  useLayoutEffect(() => {
    if (shownLang.current === lang) return;
    shownLang.current = lang;
    markLanguageSwap();
  }, [lang]);
  function setLight(value: boolean, origin?: Element | null) {
    switchTheme(value ? 'light' : 'dark', origin ?? null, () =>
      setLightState(value),
    );
  }
  const t = messagesFor(lang);
  const nav = useNavigate();
  const loc = useLocation();
  const showHomeCatalog = loc.state?.showHomeCatalog === true;
  const params = new URLSearchParams(loc.search);
  const query = params.get('q') || '';
  const restoredId = loc.pathname === '/' ? params.get('conversation') : null;
  const historyScreen = loc.pathname === '/saved-searches';
  const owner = account?.email;
  const sessionKey = owner ?? 'guest';
  // The language is not part of the scope: switching it keeps the
  // conversation, its results and a running request.
  const discovery = useConversationalSearch(sessionKey, lang);
  const restore = discovery.restore;
  const composer = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    if (owner && restoredId) void restore(restoredId);
  }, [owner, restoredId, restore]);
  const searchResult = discovery.state.result;
  const canAsk =
    restoredId === null || (!!owner && searchResult?.session_id === restoredId);
  const waitingForSession =
    !sessionReady &&
    (/^\/(my-listings\/[^/]+\/edit|checkout\/[^/]+|orders\/[^/]+|messages(\/[^/]+)?)$/.test(
      loc.pathname,
    ) ||
      [
        '/profile',
        '/account/settings',
        '/sell',
        '/my-listings',
        '/review-queue',
        '/favorites',
        '/saved-searches',
        '/saved-searches/alerts',
        '/purchases',
      ].includes(loc.pathname));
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
    accountId: account?.id,
    saved,
    toggle: favorites.toggle,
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
  async function ask(value: string, listingId?: string, photos?: File[]) {
    if (!canAsk) return;
    if (
      !photos?.length &&
      /^search\s+for\s+an\s+item[.!?]?$/i.test(value.trim())
    ) {
      createListing();
      return;
    }
    const id = listingId ?? matchPath('/listings/:id', loc.pathname)?.params.id;
    const result = await discovery.submit(value, id, photos);
    if (result)
      nav(
        restoredId ? '/?conversation=' + encodeURIComponent(restoredId) : '/',
      );
  }
  const canWatchSearch =
    searchResult &&
    !searchResult.answer &&
    !searchResult.clarification &&
    !discovery.state.pending &&
    !discovery.state.reviewing &&
    !discovery.state.error &&
    !discovery.state.catalogUnavailable;
  const searchState = discovery.state;
  const slowSearch = useSlowFlag(!!searchState.pending);
  const sentMessage =
    searchState.message ||
    (searchState.photoTurn
      ? lang === 'sk'
        ? 'Vyhľadávanie podľa fotky'
        : 'Photo search'
      : '');
  // The message just sent stays in the chat while it runs and after it fails.
  const searchTail =
    searchState.pending || (searchState.error && sentMessage)
      ? {
          message: sentMessage,
          progress: searchState.pending ? (
            <SearchProgress
              locale={lang}
              photoTurn={searchState.photoTurn}
              uploadProgress={searchState.uploadProgress}
              slow={slowSearch}
            />
          ) : undefined,
        }
      : undefined;
  const latestReply = searchState.message
    ? searchState.turns?.[searchState.turns.length - 1]?.reply
    : undefined;
  const searchSummary = !latestReply
    ? undefined
    : latestReply.answer || latestReply.clarification
      ? lang === 'sk'
        ? 'KAPO AI odpovedal v konverzácii.'
        : 'KAPO AI replied in the conversation.'
      : latestReply.match_count > 0
        ? lang === 'sk'
          ? `Vyhľadávanie dokončené. Zodpovedajúce ponuky: ${latestReply.match_count}.`
          : `Search finished. Matching listings: ${latestReply.match_count}.`
        : lang === 'sk'
          ? 'Vyhľadávanie dokončené, presnú zhodu sme nenašli.'
          : 'Search finished with no exact matches.';
  const discoveryFeedback = (
    <>
      <div className="search-status" role="status">
        <SearchFeedback
          locale={lang}
          slow={slowSearch}
          summary={searchSummary}
          pending={discovery.state.pending}
          reviewing={discovery.state.reviewing}
          photoTurn={discovery.state.photoTurn}
          uploadProgress={discovery.state.uploadProgress}
          error={discovery.state.error}
          resetAt={discovery.state.resetAt}
          retry={() =>
            void discovery.retry().then((ok) => {
              if (ok)
                nav(
                  restoredId
                    ? '/?conversation=' + encodeURIComponent(restoredId)
                    : '/',
                );
            })
          }
          browse={() => search(discovery.state.message ?? '')}
        />
      </div>
      {canWatchSearch &&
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
        ) : null)}
    </>
  );
  const authMode = matchPath(authPaths.login, loc.pathname)
    ? 'login'
    : matchPath(authPaths.register, loc.pathname)
      ? 'register'
      : ((Object.keys(authPaths) as (keyof typeof authPaths)[]).find(
          (mode) => authPaths[mode] === loc.pathname,
        ) ?? null);
  if (authMode) {
    return (
      <AuthPage
        key={authMode}
        mode={authMode}
        lang={lang}
        light={light}
        setLang={setLang}
        setLight={setLight}
      />
    );
  }
  const sellRoute = (
    <DeferredRoute t={t}>
      <SellPage key={sessionKey} lang={lang} sessionKey={sessionKey} />
    </DeferredRoute>
  );
  return (
    <AppShell
      routeKey={loc.pathname}
      locale={lang}
      sidebar={
        <Sidebar
          account={account}
          lang={lang}
          light={light}
          setLang={setLang}
          setLight={setLight}
          createListing={createListing}
        />
      }
      assistant={
        <Assistant
          key={sessionKey + ':' + query + (historyScreen ? ':history' : '')}
          lang={lang}
          query={query}
          composer={composer}
          historyScreen={historyScreen}
          activeConversation={
            !!restoredId || !!discovery.state.result || !!searchTail
          }
          transcript={
            restoredId || discovery.state.turns?.length || searchTail ? (
              <SearchTranscript
                locale={lang}
                turns={discovery.state.turns ?? []}
                pending={!sessionReady || (discovery.state.restoring ?? false)}
                error={
                  restoredId && sessionReady && !account
                    ? 'AUTHENTICATION_REQUIRED'
                    : discovery.state.restoreError
                }
                unavailable={discovery.state.catalogUnavailable ?? false}
                showHistoryLink={!!restoredId}
                tail={searchTail}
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
      {waitingForSession ? (
        <p role="status">{t.loading}</p>
      ) : (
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
              <DeferredRoute t={t}>
                <ProfilePage
                  key={sessionKey}
                  lang={lang}
                  onSave={(updated) =>
                    setAccount((previous) =>
                      previous?.email === updated.email
                        ? { ...previous, ...updated }
                        : updated,
                    )
                  }
                />
              </DeferredRoute>
            }
          />
          <Route
            path="/account/settings"
            element={
              <DeferredRoute t={t}>
                <PrivacySettings key={sessionKey} locale={lang} />
              </DeferredRoute>
            }
          />
          <Route path="/categories" element={<Categories {...props} />} />
          <Route path="/sell" element={sellRoute} />
          <Route path="/my-listings" element={sellRoute} />
          <Route path="/my-listings/:id/edit" element={sellRoute} />
          <Route
            path="/review-queue"
            element={
              <DeferredRoute t={t}>
                <ReviewQueue
                  key={sessionKey}
                  lang={lang}
                  sessionKey={sessionKey}
                />
              </DeferredRoute>
            }
          />
          <Route
            path="/favorites"
            element={
              <Wishlist {...props} account={account} query={favorites.query} />
            }
          />
          <Route
            path="/saved-searches"
            element={
              <DeferredRoute t={t}>
                <SearchHistoryPage
                  key={sessionKey}
                  owner={account?.email}
                  locale={lang}
                  onStart={() => {
                    discovery.reset();
                    composer.current?.focus();
                  }}
                />
              </DeferredRoute>
            }
          />
          <Route
            path="/saved-searches/alerts"
            element={
              account ? (
                <DeferredRoute t={t}>
                  <MySearchesPage
                    key={sessionKey}
                    owner={sessionKey}
                    locale={lang}
                  />
                </DeferredRoute>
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
            path="/checkout/:id"
            element={
              <DeferredRoute t={t}>
                <CheckoutPage
                  key={sessionKey}
                  lang={lang}
                  signedIn={!!account}
                  email={account?.email}
                />
              </DeferredRoute>
            }
          />
          <Route
            path="/orders/:id"
            element={
              <DeferredRoute t={t}>
                <OrderPage key={sessionKey} lang={lang} signedIn={!!account} />
              </DeferredRoute>
            }
          />
          <Route
            path="/purchases"
            element={
              <DeferredRoute t={t}>
                <PurchasesPage
                  key={sessionKey}
                  lang={lang}
                  signedIn={!!account}
                />
              </DeferredRoute>
            }
          />
          {['/messages', '/messages/:id'].map((path) => (
            <Route
              key={path}
              path={path}
              element={
                <DeferredRoute t={t}>
                  <MessagesPage
                    key={sessionKey}
                    lang={lang}
                    signedIn={!!account}
                  />
                </DeferredRoute>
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
      )}
    </AppShell>
  );
}
