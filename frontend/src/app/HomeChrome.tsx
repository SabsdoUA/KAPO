import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from 'react';
import { Link, NavLink, useLocation, useMatch } from 'react-router-dom';
import { Avatar, type Account } from './account';
import { authPaths } from './authPaths';
import { Glyph } from '../components/Glyph';
import { useListing } from './api/catalog';
import { accountCsrf } from './api/accounts';
import { sellerIntent } from '../features/messaging/sellerDraft';
import type { Review, SellerTurn } from '../features/messaging/sellerTurn';
import {
  SellerContact,
  SellerHistory,
  type HistoryEntry,
} from '../features/messaging/SellerContact';
import { SearchComposer } from '../features/search/SearchComposer';
import { useUnreadMessages } from '../features/messaging/unread';

export type { Locale as Lang } from '../locales';
import { messagesFor, type Locale as Lang } from '../locales';
import { LanguageLabel, LanguageSwitch } from './presentation';
import './sidebar.css';
export function Icon({ name }: { name: string }) {
  return <img className="chrome-icon" src={'/alpha/' + name + '.svg'} alt="" />;
}

/* Masked so the glyph takes the text colour of its row in both themes. */
function NavIcon({ name }: { name: string }) {
  return (
    <span
      className="nav-icon"
      aria-hidden="true"
      style={{ '--icon': `url(/alpha/${name}.svg)` } as React.CSSProperties}
    />
  );
}

const navGroups = [
  [
    'Objavuj',
    'Discover',
    [
      ['Kategórie', 'Categories', '22487', '/categories'],
      ['Aukcie', 'Auctions', '86ca8'],
    ],
  ],
  [
    'Uložené',
    'Saved',
    [
      ['Obľúbené', 'Favorites', 'f3a20', '/favorites'],
      ['Moje vyhľadávania', 'My searches', 'bd96b', '/saved-searches'],
    ],
  ],
  [
    'Pracovný priestor',
    'Workspace',
    [
      ['Prehľad účtu', 'Account overview', '61845'],
      ['Správy', 'Messages', '6549d', '/messages'],
      ['Moje inzeráty', 'My listings', '4ad5f', '/my-listings'],
      ['Moje nákupy', 'My purchases', 'e2e76', '/purchases'],
    ],
  ],
  [
    'Účet a podpora',
    'Account and support',
    [
      ['Nastavenia', 'Settings', '2c37c', '/account/settings'],
      ['Pomoc a podpora', 'Help and support', '25d9d'],
    ],
  ],
] as const;

export function Sidebar({
  preload,
  account,
  lang,
  light,
  setLang,
  setLight,
  createListing,
}: {
  account: Account | null | undefined;
  preload?: (path: string) => void;
  lang: Lang;
  light: boolean;
  setLang: (value: Lang) => void;
  setLight: (value: boolean, origin: HTMLElement) => void;
  createListing: () => void;
}) {
  const mobileMenuButton = useRef<HTMLButtonElement>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const unread = useUnreadMessages(!!account);
  function navigationIntent(path: string) {
    const prepare = () => preload?.(path);
    return { onMouseEnter: prepare, onFocus: prepare, onTouchStart: prepare };
  }
  const sk = lang === 'sk';

  const signIn = sk ? 'Prihlásiť sa' : 'Sign in';
  const signOutLabel = sk ? 'Odhlásiť sa' : 'Sign out';
  async function signOut() {
    setSigningOut(true);
    try {
      const response = await fetch('/api/v1/auth/logout', {
        method: 'POST',
        headers: { 'X-CSRF-Token': accountCsrf() },
      });
      if (!response.ok) throw new Error();
      window.location.assign('/');
    } catch {
      setSigningOut(false);
      window.alert(
        sk
          ? 'Odhlásenie zlyhalo. Skús znova.'
          : 'Sign-out failed. Please retry.',
      );
    }
  }

  return (
    <aside
      className="sidebar"
      data-menu-open={mobileMenuOpen || undefined}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && mobileMenuOpen) {
          setMobileMenuOpen(false);
          mobileMenuButton.current?.focus();
        }
      }}
    >
      <Link
        className="brand"
        aria-label="KAPO"
        to="/"
        state={{ showHomeCatalog: true }}
        onClick={() => setMobileMenuOpen(false)}
      >
        kapo.
      </Link>
      <button
        type="button"
        className="sell"
        {...navigationIntent('/sell')}
        onClick={() => {
          setMobileMenuOpen(false);
          createListing();
        }}
      >
        <NavIcon name="85e69" />
        <LanguageLabel lang={lang} sk="Predať predmet" en="Sell an item" />
      </button>
      <button
        ref={mobileMenuButton}
        type="button"
        className="mobile-menu-toggle"
        aria-label={sk ? 'Hlavné menu' : 'Main menu'}
        aria-expanded={mobileMenuOpen}
        aria-controls="primary-navigation sidebar-preferences"
        onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
        data-unread={unread > 0 || undefined}
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          aria-hidden="true"
        >
          <path d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      </button>
      <nav
        id="primary-navigation"
        aria-label={sk ? 'Hlavné menu' : 'Main menu'}
      >
        {navGroups.map(([slovak, english, entries]) => (
          <div className="nav-group" key={english}>
            <p>
              <LanguageLabel lang={lang} sk={slovak} en={english} />
            </p>
            {entries.map(([skLabel, enLabel, icon, route]) => {
              const destination =
                route ??
                (account && enLabel === 'Account overview'
                  ? '/profile'
                  : undefined);
              const content = (
                <>
                  <NavIcon name={icon} />
                  <LanguageLabel lang={lang} sk={skLabel} en={enLabel} />
                  {enLabel === 'Messages' && unread > 0 && (
                    <span
                      className="nav-badge"
                      aria-label={
                        sk ? `${unread} neprečítané` : `${unread} unread`
                      }
                    >
                      {unread > 99 ? '99+' : unread}
                    </span>
                  )}
                </>
              );
              return destination ? (
                <NavLink
                  key={enLabel}
                  to={destination}
                  {...navigationIntent(destination)}
                  onClick={() => setMobileMenuOpen(false)}
                >
                  {content}
                </NavLink>
              ) : enLabel === 'Account overview' ? (
                <button
                  type="button"
                  key={enLabel}
                  onClick={() => window.location.assign(authPaths.login)}
                >
                  {content}
                </button>
              ) : (
                <button type="button" key={enLabel} disabled>
                  <NavIcon name={icon} />
                  <LanguageLabel lang={lang} sk={skLabel} en={enLabel} />
                  <span className="sr-only">
                    {sk ? ' (zatiaľ nedostupné)' : ' (not available yet)'}
                  </span>
                </button>
              );
            })}
          </div>
        ))}
      </nav>
      <footer id="sidebar-preferences">
        <LanguageSwitch
          className="preference"
          flags={{ sk: '/alpha/24cc8.svg', en: '/alpha/d1dcd.svg' }}
          lang={lang}
          label={sk ? 'Jazyk' : 'Language'}
          onChange={setLang}
        />
        <div
          className="preference theme-preference"
          role="group"
          aria-label={sk ? 'Téma' : 'Theme'}
        >
          <button
            type="button"
            aria-pressed={!light}
            disabled={account === undefined}
            onClick={(event) => setLight(false, event.currentTarget)}
          >
            <NavIcon name="185fa" />
            <LanguageLabel lang={lang} sk="Tmavá" en="Dark" />
          </button>
          <button
            type="button"
            aria-pressed={light}
            disabled={account === undefined}
            onClick={(event) => setLight(true, event.currentTarget)}
          >
            <NavIcon name="6626b" />
            <LanguageLabel lang={lang} sk="Svetlá" en="Light" />
          </button>
        </div>
        {account === null && (
          <Link to={authPaths.login} className="sign-in">
            <NavIcon name="bd66d" />
            <span>{signIn}</span>
          </Link>
        )}
      </footer>
      {account && (
        <div className="sidebar-account">
          <Avatar account={account} />
          <strong>{account.username}</strong>
          <button
            type="button"
            className="sign-out"
            aria-label={signOutLabel}
            title={signOutLabel}
            disabled={signingOut}
            onClick={() => void signOut()}
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M10 4H5v16h5m5-12 4 4-4 4m4-4H9" />
            </svg>
          </button>
        </div>
      )}
    </aside>
  );
}

// Keep only the last transcript during its exit. A new search immediately
// replaces it, and changing accounts unmounts the entire assistant.
function ConversationLayer({ transcript }: { transcript: ReactNode }) {
  const [last, setLast] = useState<ReactNode>(null);
  useEffect(() => {
    if (transcript) {
      setLast(transcript);
      return;
    }
    const timer = window.setTimeout(() => setLast(null), 160);
    return () => window.clearTimeout(timer);
  }, [transcript]);
  return (
    <div
      id="assistant-conversation"
      className="assistant-layer assistant-conversation"
      inert={!transcript}
    >
      <div className="assistant-layer-body">{transcript ?? last}</div>
    </div>
  );
}

type Headline = Extract<
  keyof ReturnType<typeof messagesFor>,
  `${string}Headline`
>;
const scenes = new Map<
  string,
  [image: string, headline: Headline, style: string]
>([
  ['/', ['home-mascot.webp', 'homeHeadline', '']],
  ['/categories', ['categories-mascot.jpeg', 'categoriesHeadline', '']],
  ['/favorites', ['favorites-mascot.jpeg', 'favoritesHeadline', 'favorites']],
  ['/profile', ['profile-mascot.jpeg', 'profileHeadline', 'profile']],
  [
    '/my-listings',
    ['my-listings-mascot.jpeg', 'myListingsHeadline', 'my-listings'],
  ],
  ['/purchases', ['purchases-mascot.jpeg', 'purchasesHeadline', '']],
  [
    '/account/settings',
    ['settings-mascot.jpeg', 'settingsHeadline', 'settings'],
  ],
  [
    '/saved-searches',
    ['saved-searches-mascot.jpeg', 'savedSearchesHeadline', 'history'],
  ],
  [
    '/saved-searches/alerts',
    ['alerts-mascot.jpeg', 'alertsHeadline', 'alerts'],
  ],
  ['/sell', ['sell-mascot.jpeg', 'sellHeadline', 'sell']],
  ['/listings/:id', ['listing-mascot.jpeg', 'listingHeadline', 'listing']],
]);

function ListingChat({
  id,
  lang,
  accountId,
  request,
  entries,
  onReview,
  onPending,
  onSent,
  command,
  open,
  close,
}: {
  id: string;
  lang: Lang;
  accountId: string | undefined;
  request: SellerTurn | undefined;
  entries: HistoryEntry[];
  onReview: (review: Review | undefined) => void;
  onPending: (pending: boolean) => void;
  onSent: (text: string) => void;
  command: boolean;
  open: () => void;
  close: () => void;
}) {
  const item = useListing(id);
  const sk = lang === 'sk';
  if (!item.data || item.isError)
    return (
      <p role="status">
        {item.isError
          ? messagesFor(lang).listingMissing
          : messagesFor(lang).loading}
      </p>
    );
  if (request)
    return (
      <SellerContact
        item={item.data}
        lang={lang}
        accountId={accountId}
        key={request.id}
        turn={request}
        entries={entries}
        onReview={onReview}
        onPending={onPending}
        onSent={onSent}
        close={close}
      />
    );
  return (
    <div className="assistant-layer seller-suggestions" inert={command}>
      <div className="assistant-layer-body seller-welcome">
        <h2>{sk ? 'S čím ti pomôžem?' : 'How can I help?'}</h2>
        <button className="seller-prompt" type="button" onClick={open}>
          <span className="seller-icon">
            <Glyph name="chat" />
          </span>
          <code>/seller</code>
          <span className="seller-label">
            <strong>{sk ? 'Správa predajcovi' : 'Message seller'}</strong>
            <span>{item.data.title}</span>
          </span>
          <span className="seller-hint">
            {sk
              ? 'Opýtaj sa na detaily, doručenie alebo zľavu.'
              : 'Ask about details, delivery or a discount.'}
          </span>
        </button>
      </div>
    </div>
  );
}

export function Assistant({
  accountId,
  lang,
  query,
  search,
  createListing,
  reset,
  pending,
  feedback,
  searchActions,
  composer,
  historyScreen,
  transcript,
  activeConversation,
}: {
  lang: Lang;
  query: string;
  search: (value: string, photos?: File[]) => void;
  createListing: () => void;
  reset: () => void;
  pending: boolean;
  feedback: React.ReactNode;
  searchActions?: ReactNode;
  accountId: string | undefined;
  composer: RefObject<HTMLTextAreaElement | null>;
  historyScreen: boolean;
  transcript?: ReactNode;
  activeConversation: boolean;
}) {
  const sk = lang === 'sk';
  const example = sk ? 'Hľadám PS5 do 350 €' : 'Looking for a PS5 up to €350';
  const [term, setTerm] = useState(query);
  const [photos, setPhotos] = useState<File[]>([]);
  const [composerVersion, setComposerVersion] = useState(0);
  const [mobileExpanded, setMobileExpanded] = useState<boolean>();
  const hideSuggestions =
    !!term || photos.length > 0 || activeConversation || pending;
  const input = composer;
  const path = useLocation().pathname.toLowerCase().replace(/\/+$/, '') || '/';
  const listing = useMatch('/listings/:id');
  const [sellerRequest, setSellerRequest] = useState<SellerTurn>();
  const [review, setReview] = useState<Review>();
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [sentText, setSentText] = useState('');
  function archiveTurn() {
    if (!sellerRequest) return;
    const entry = {
      question: sellerRequest.request,
      text: sentText || review?.text || '',
      sent: !!sentText,
    };
    setEntries((history) => [...history, entry]);
    setSentText('');
  }
  const [sellerClosed, setSellerClosed] = useState(false);
  const [sellerPending, setSellerPending] = useState(false);
  const command = !!listing && /^\/seller(?:\s|$)/i.test(term.trimStart());
  function focusComposer(value: string) {
    setTerm(value);
    requestAnimationFrame(() => {
      input.current?.focus();
      input.current?.setSelectionRange(value.length, value.length);
    });
  }
  function readyForSeller() {
    setReview(undefined);
    setSellerPending(false);
    setTerm((current) => (current.trim() ? current : '/seller '));
    input.current?.focus({ preventScroll: true });
  }
  function closeSeller() {
    archiveTurn();
    setSellerClosed(true);
    setSellerRequest(undefined);
    readyForSeller();
  }
  const scene = scenes.get(listing ? '/listings/:id' : path);
  const isHome = path === '/';
  const isMyListings = path === '/my-listings';
  const expanded = mobileExpanded ?? activeConversation;
  const mascotHeadline = scene && messagesFor(lang)[scene[1]];
  const mascot = scene?.[0] ?? '43f1b.webp';
  const greeting = sk ? ['Ahoj! Môžem ti', 'pomôcť?'] : ['Hi! Can I', 'help?'];
  function submit(value = term, images = photos) {
    if (pending) return;
    if (isHome) setMobileExpanded(true);
    input.current?.focus({ preventScroll: true });
    if (
      listing &&
      (command || sellerRequest || (!images.length && sellerIntent(value)))
    ) {
      const question = value
        .trim()
        .replace(/^\/seller(?:\s+|$)/i, '')
        .trim();
      if (!question || images.length) return;
      if (sellerPending) return;
      archiveTurn();
      setSellerClosed(false);
      setSellerRequest({
        id: (sellerRequest?.id ?? 0) + 1,
        request: question,
        previous: review,
      });
      setTerm('/seller ');
      return;
    } else search(value, images);
    setTerm('');
    setPhotos([]);
  }
  return (
    <aside
      className="assistant"
      aria-label="KAPO AI"
      onKeyDown={(e) => {
        if (
          e.key === 'Escape' &&
          sellerRequest &&
          !e.defaultPrevented &&
          !sellerPending
        )
          closeSeller();
      }}
      data-expanded={expanded || undefined}
      data-conversation={(!listing && activeConversation) || undefined}
      data-seller-chat={
        listing
          ? sellerRequest || (command && entries.length)
            ? 'review'
            : 'ready'
          : undefined
      }
    >
      <header className="assistant-title">
        <strong>KAPO AI</strong>
        <Icon name="6ae3e" />
        <small
          title={
            sk
              ? 'V Alpha funguje vyhľadávanie v katalógu'
              : 'Alpha supports catalog search'
          }
        >
          {sk ? 'Pripravený' : 'Ready'}
        </small>
        {(isHome || isMyListings) && (
          <button
            type="button"
            className="assistant-toggle"
            aria-expanded={expanded}
            aria-controls="assistant-suggestions assistant-conversation"
            onClick={() => setMobileExpanded(!expanded)}
          >
            {expanded
              ? sk
                ? 'Zbaliť asistenta'
                : 'Collapse assistant'
              : sk
                ? 'Rozbaliť asistenta'
                : 'Expand assistant'}
          </button>
        )}
        <button
          type="button"
          hidden={!!sellerRequest}
          className="assistant-reset"
          aria-label={sk ? 'Nové vyhľadávanie' : 'New search'}
          onClick={() => {
            setSellerClosed(false);
            setTerm('');
            setPhotos([]);
            setComposerVersion((version) => version + 1);
            if (!listing) reset();
            requestAnimationFrame(() => input.current?.focus());
          }}
        >
          <Icon name="f7e17" />
        </button>
      </header>
      <div className="mascot-scene" data-mascot-headline={scene?.[2]}>
        <img
          key={mascot}
          className="mascot"
          loading="lazy"
          decoding="async"
          src={`/alpha/${mascot}`}
          alt=""
        />
        <img className="mascot-fade" src="/alpha/edc1c.svg" alt="" />
        {mascotHeadline ? (
          <h2 className="mascot-headline">
            <span>{mascotHeadline}</span>
          </h2>
        ) : (
          <p>
            <span>{greeting[0]}</span>
            <span>{greeting[1]}</span>
          </p>
        )}
      </div>
      {listing?.params.id ? (
        <div
          className="assistant-stage seller-stage"
          role="region"
          aria-label={sk ? 'Chat s KAPO AI' : 'Chat with KAPO AI'}
          tabIndex={entries.length ? 0 : undefined}
        >
          {!sellerRequest && command && (
            <SellerHistory entries={entries} lang={lang} />
          )}
          {sellerClosed && command && (
            <p className="seller-ready" role="status">
              {sk
                ? 'Môžeš napísať ďalšiu otázku pre predajcu.'
                : 'Ready for your next question to the seller.'}
            </p>
          )}
          <ListingChat
            id={listing.params.id}
            lang={lang}
            accountId={accountId}
            command={command}
            request={sellerRequest}
            entries={entries}
            onReview={setReview}
            onPending={setSellerPending}
            onSent={(text) => {
              setSentText(text);
              readyForSeller();
            }}
            open={() =>
              focusComposer(command ? term : '/seller ' + term.trimStart())
            }
            close={closeSeller}
          />
        </div>
      ) : (
        <div className="assistant-stage">
          <div
            id="assistant-suggestions"
            className="assistant-layer assistant-welcome"
            inert={hideSuggestions}
          >
            <div className="assistant-layer-body assistant-welcome-body">
              <div className="assistant-content">
                <h2>{sk ? 'S čím ti pomôžem?' : 'How can I help?'}</h2>
                <div className="quick-actions">
                  <button
                    type="button"
                    disabled={pending}
                    onClick={() =>
                      submit(sk ? 'Všetky ponuky' : 'All listings')
                    }
                  >
                    <Icon name={historyScreen ? 'history-find' : 'd583c'} />
                    <strong>
                      {sk ? 'Prehliadať produkty' : 'Browse products'}
                    </strong>
                    <small>
                      {sk
                        ? 'Pozri si dostupné ponuky.'
                        : 'Explore available listings.'}
                    </small>
                  </button>
                  <Link to="/saved-searches/alerts">
                    <Icon name="history-watch" />
                    <strong>
                      {sk ? 'Vytvoriť sledovanie' : 'Create an alert'}
                    </strong>
                    <small>
                      {sk
                        ? 'Dám ti vedieť, keď sa objaví.'
                        : 'Get a notification when it appears.'}
                    </small>
                  </Link>
                  <button type="button" onClick={createListing}>
                    <Icon name={historyScreen ? 'history-sell' : '4ad5f'} />
                    <strong>{sk ? 'Pomôcť predať' : 'Help me sell'}</strong>
                    <small>
                      {sk
                        ? 'Spoločne pripravíme tvoj inzerát.'
                        : 'Let’s put together your listing.'}
                    </small>
                  </button>
                  <button
                    type="button"
                    disabled={pending}
                    onClick={() => submit(sk ? 'Najnovšie' : 'Newest')}
                  >
                    <Icon name={historyScreen ? 'history-offer' : 'b87d6'} />
                    <strong>
                      {sk ? 'Pozrieť nové ponuky' : 'See new listings'}
                    </strong>
                    <small>
                      {sk
                        ? 'Objav najnovšie inzeráty.'
                        : 'Discover the latest listings.'}
                    </small>
                  </button>
                </div>
                {historyScreen && (
                  <button
                    className="history-example"
                    type="button"
                    disabled={pending}
                    onClick={() => submit(example)}
                  >
                    {example}
                    <img src="/alpha/history-example.svg" alt="" />
                  </button>
                )}
              </div>
            </div>
          </div>
          <ConversationLayer transcript={transcript} />
        </div>
      )}
      <footer className="assistant-footer">
        {!listing && feedback}
        <SearchComposer
          key={composerVersion}
          locale={lang}
          input={input}
          term={term}
          setTerm={(value) => {
            if (sellerClosed && !value.trim()) setSellerClosed(false);
            setTerm(value);
          }}
          photos={photos}
          setPhotos={setPhotos}
          pending={
            pending ||
            sellerPending ||
            (command && (!term.trim().slice(7).trim() || photos.length > 0))
          }
          sellerMode={command || !!sellerRequest}
          send={() => submit()}
        />
        {!listing && searchActions}
        {listing ? (
          <small>
            {command
              ? sk
                ? 'Predajcovi sa správa odošle až po potvrdení.'
                : 'Only confirmation sends the message to the seller.'
              : sk
                ? 'Vyhľadávaj alebo použi /seller.'
                : 'Search or use /seller.'}
          </small>
        ) : (
          <small>
            {historyScreen
              ? sk
                ? 'AI môže robiť chyby. Over si dôležité údaje.'
                : 'AI can make mistakes. Check important details.'
              : sk
                ? 'Môžeš doplniť požiadavky v ďalšej správe.'
                : 'Refine your search in a follow-up message.'}
          </small>
        )}
      </footer>
    </aside>
  );
}
