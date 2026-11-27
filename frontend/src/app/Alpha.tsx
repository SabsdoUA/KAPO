import { useFavorites } from './api/favorites';
import { Wishlist } from './Wishlist';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Link,
  matchPath,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { Assistant, Sidebar, type Lang } from './HomeChrome';
import { AuthPage, authPaths } from './AuthPage';
import { ProfilePage, sessionAccount, type Account } from './ProfilePage';
import { SellPage } from './SellPage';
import { startNewListing } from './newListingShortcut';
import { ReviewQueue } from '../features/moderation/ReviewQueue';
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
import { PrivacySettings } from '../features/privacy/PrivacySettings';
import { AppShell } from './AppShell';
import { useConversationalSearch } from '../features/search/SearchSessionProvider';
import { SearchFeedback } from '../features/search/SearchPanel';
import { SearchHistoryPage } from '../features/search/SearchHistoryPage';
import { SearchTranscript } from '../features/search/SearchTranscript';
import {
  MySearchesPage,
  SaveSearchButton,
} from '../features/searches/MySearchesPage';
import '../styles/tokens.css';
import './alpha.css';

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
  const [light, setLight] = useState(() => readTheme() === 'light');
  useEffect(() => {
    applyPresentation(lang, light ? 'light' : 'dark');
  }, [lang, light]);
  const t = messagesFor(lang);
  const nav = useNavigate();
  const loc = useLocation();
  const params = new URLSearchParams(loc.search);
  const query = params.get('q') || '';
  const restoredId = loc.pathname === '/' ? params.get('conversation') : null;
  const historyScreen = loc.pathname === '/saved-searches';
  const owner = account?.email;
  const sessionKey = owner ?? 'guest';
  const discovery = useConversationalSearch(sessionKey + ':' + lang, lang);
  const restore = discovery.restore;
  const composer = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (owner && restoredId) void restore(restoredId);
  }, [owner, restoredId, restore]);
  const waitingForSession =
    !sessionReady &&
    [
      '/profile',
      '/account/settings',
      '/sell',
      '/my-listings',
      '/review-queue',
      '/favorites',
      '/saved-searches',
      '/saved-searches/alerts',
    ].includes(loc.pathname);
  const [notice, setNotice] = useState('');
  const favorites = useFavorites(
    account?.email,
    () => nav(authPaths.login),
    () =>
      setNotice(
        lang === 'sk'
          ? 'Obľúbené sa nepodarilo aktualizovať.'
          : 'Could not update favorites.',
      ),
  );
  const saved = useMemo(
    () => new Set(favorites.query.data?.items.map((row) => row.listing_id)),
    [favorites.query.data],
  );
  const props = {
    t,
    lang,
    saved,
    toggle: favorites.toggle,
    favoritesLoading: !sessionReady || (!!account && favorites.query.isPending),
  };
  function unavailable(label: string) {
    setNotice(
      lang === 'sk'
        ? `${label} bude dostupné v ďalšej verzii.`
        : `${label} will be available in a future version.`,
    );
  }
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
  const discoveryFeedback = (
    <>
      <SearchFeedback
        locale={lang}
        pending={discovery.state.pending}
        photoTurn={discovery.state.photoTurn}
        uploadProgress={discovery.state.uploadProgress}
        clarification={discovery.state.result?.clarification}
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
      {account &&
        discovery.state.result &&
        !discovery.state.result.clarification && (
          <SaveSearchButton
            key={
              discovery.state.result.session_id +
              ':' +
              discovery.state.result.version
            }
            criteria={discovery.state.result.criteria}
            locale={lang}
          />
        )}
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
          unavailable={unavailable}
        />
      }
      assistant={
        <Assistant
          key={
            sessionKey +
            ':' +
            lang +
            ':' +
            query +
            (historyScreen ? ':history' : '')
          }
          lang={lang}
          query={query}
          composer={composer}
          historyScreen={historyScreen}
          activeConversation={!!restoredId || !!discovery.state.result}
          transcript={
            restoredId || discovery.state.turns?.length ? (
              <SearchTranscript
                locale={lang}
                turns={discovery.state.turns ?? []}
                pending={!sessionReady || (discovery.state.pending ?? false)}
                error={
                  sessionReady && !account
                    ? 'AUTHENTICATION_REQUIRED'
                    : discovery.state.error
                }
                unavailable={discovery.state.catalogUnavailable ?? false}
                showHistoryLink={!!restoredId}
                onRetry={() =>
                  account && restoredId && void restore(restoredId)
                }
              />
            ) : undefined
          }
          search={(value, photos) => void ask(value, undefined, photos)}
          createListing={createListing}
          reset={() => search('')}
          pending={discovery.state.pending ?? false}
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
                discovery={discovery.state.result}
                resetDiscovery={discovery.reset}
              />
            }
          />
          <Route
            path="/profile"
            element={
              <ProfilePage key={sessionKey} lang={lang} onSave={setAccount} />
            }
          />
          <Route
            path="/account/settings"
            element={
              <PrivacySettings
                key={sessionKey}
                locale={lang}
                onPresentation={(prefs) => {
                  setLang(prefs.locale);
                  setLight(prefs.theme === 'light');
                }}
              />
            }
          />
          <Route path="/categories" element={<Categories {...props} />} />
          <Route
            path="/sell"
            element={
              <SellPage key={sessionKey} lang={lang} sessionKey={sessionKey} />
            }
          />
          <Route
            path="/my-listings"
            element={
              <SellPage key={sessionKey} lang={lang} sessionKey={sessionKey} />
            }
          />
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
              <Wishlist {...props} account={account} query={favorites.query} />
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
