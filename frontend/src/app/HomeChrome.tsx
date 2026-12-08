import { useRef, useState, type ReactNode, type RefObject } from 'react';
import { Link, NavLink, useMatch } from 'react-router-dom';
import { Avatar, type Account } from './account';
import { authPaths } from './authPaths';
import { accountCsrf } from './api/accounts';
import { SearchComposer } from '../features/search/SearchComposer';
import { useUnreadMessages } from '../features/messaging/unread';

export type { Locale as Lang } from '../locales';
import { useSegmentMarker } from './motion';

/* Each language is named in that language, so a reader can find their own. */
export const languages = [
  ['sk', 'Slovenčina', '24cc8'],
  ['en', 'English', 'd1dcd'],
] as const;
import type { Locale as Lang } from '../locales';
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
    '',
    '',
    [
      ['Nastavenia', 'Settings', '2c37c', '/account/settings'],
      ['Pomoc a podpora', 'Help and support', '25d9d'],
    ],
  ],
] as const;

export function Sidebar({
  account,
  lang,
  light,
  setLang,
  setLight,
  createListing,
}: {
  account: Account | null;
  lang: Lang;
  light: boolean;
  setLang: (value: Lang) => void;
  setLight: (value: boolean, origin?: Element | null) => void;
  createListing: () => void;
}) {
  const languageGroup = useRef<HTMLDivElement>(null);
  const themeGroup = useRef<HTMLDivElement>(null);
  useSegmentMarker(languageGroup, lang);
  useSegmentMarker(themeGroup, light);
  const mobileMenuButton = useRef<HTMLButtonElement>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const unread = useUnreadMessages(!!account);
  const sk = lang === 'sk';
  const sell = sk ? 'Predať predmet' : 'Sell an item';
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
        onClick={() => {
          setMobileMenuOpen(false);
          createListing();
        }}
      >
        <NavIcon name="85e69" />
        {sell}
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
        {navGroups.map(([slovak, english, entries], index) => (
          <div className="nav-group" key={english || index}>
            {english && <p>{sk ? slovak : english}</p>}
            {entries.map(([skLabel, enLabel, icon, route]) => {
              const label = sk ? skLabel : enLabel;
              const destination =
                route ??
                (account && enLabel === 'Account overview'
                  ? '/profile'
                  : undefined);
              const content = (
                <>
                  <NavIcon name={icon} />
                  <span>{label}</span>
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
                  <span>{label}</span>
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
        <div
          ref={languageGroup}
          className="preference"
          role="group"
          aria-label={sk ? 'Jazyk' : 'Language'}
        >
          {languages.map(([code, name, flag]) => (
            <button
              key={code}
              type="button"
              lang={code}
              aria-pressed={lang === code}
              onClick={() => setLang(code)}
            >
              <Icon name={flag} />
              <span className="language-name">{name}</span>
            </button>
          ))}
        </div>
        <div
          ref={themeGroup}
          data-theme-toggle
          className="preference"
          role="group"
          aria-label={sk ? 'Téma' : 'Theme'}
        >
          <button
            type="button"
            aria-pressed={!light}
            onClick={(event) => setLight(false, event.currentTarget)}
          >
            <NavIcon name="185fa" />
            <span>{sk ? 'Tmavá' : 'Dark'}</span>
          </button>
          <button
            type="button"
            aria-pressed={light}
            onClick={(event) => setLight(true, event.currentTarget)}
          >
            <NavIcon name="6626b" />
            <span>{sk ? 'Svetlá' : 'Light'}</span>
          </button>
        </div>
        {!account && (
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

const actions = [
  [
    'd583c',
    'Prehliadať produkty',
    'Pozri si dostupné ponuky.',
    'Browse products',
    'Explore available listings.',
  ],
  [
    'cc87f',
    'Vytvoriť sledovanie',
    'Dám ti vedieť, keď sa objaví.',
    'Create an alert',
    'Get a notification when it appears.',
  ],
  [
    '4ad5f',
    'Pomôcť predať',
    'Spoločne pripravíme tvoj inzerát.',
    'Help me sell',
    'Let’s put together your listing.',
  ],
  [
    'b87d6',
    'Pozrieť nové ponuky',
    'Objav najnovšie inzeráty.',
    'See new listings',
    'Discover the latest listings.',
  ],
] as const;

const historyActionIcons = [
  'history-find',
  'history-watch',
  'history-sell',
  'history-offer',
];

export function Assistant({
  lang,
  query,
  search,
  createListing,
  reset,
  pending,
  feedback,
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
  composer: RefObject<HTMLTextAreaElement | null>;
  historyScreen: boolean;
  transcript?: ReactNode;
  activeConversation: boolean;
}) {
  const sk = lang === 'sk';
  const [term, setTerm] = useState(query);
  const [photos, setPhotos] = useState<File[]>([]);
  const [composerVersion, setComposerVersion] = useState(0);
  const [mobileExpanded, setMobileExpanded] = useState<boolean>();
  const hideSuggestions =
    !!term || photos.length > 0 || activeConversation || pending;
  const input = composer;
  const isCategories = useMatch('/categories') !== null;
  const isHome = useMatch('/') !== null;
  const expanded = mobileExpanded ?? activeConversation;
  const isListing = useMatch('/listings/:id') !== null;
  const showDiscoveryGreeting = isHome || isCategories || isListing;
  const mascot = historyScreen
    ? 'history-mascot.webp'
    : isListing
      ? 'b912b.png'
      : isCategories
        ? 'b009e.png'
        : '43f1b.webp';
  const greeting = historyScreen
    ? sk
      ? ['Pokračujeme', 'v hľadaní?']
      : ['Continue', 'searching?']
    : showDiscoveryGreeting
      ? sk
        ? ['Čo dnes', 'objavíme?']
        : ['What shall we', 'discover today?']
      : sk
        ? ['Ahoj! Môžem ti', 'pomôcť?']
        : ['Hi! Can I', 'help?'];
  function submit(value = term, images = photos) {
    if (isHome) setMobileExpanded(true);
    search(value, images);
    setTerm('');
    setPhotos([]);
  }
  return (
    <aside
      className="assistant"
      aria-label="KAPO AI"
      data-expanded={expanded || undefined}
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
        {isHome && (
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
          className="assistant-reset"
          aria-label={sk ? 'Nové vyhľadávanie' : 'New search'}
          onClick={() => {
            setTerm('');
            setPhotos([]);
            setComposerVersion((version) => version + 1);
            reset();
            requestAnimationFrame(() => input.current?.focus());
          }}
        >
          <Icon name="f7e17" />
        </button>
      </header>
      <div className="mascot-scene">
        <img className="mascot" src={`/alpha/${mascot}`} alt="" />
        <img className="mascot-fade" src="/alpha/edc1c.svg" alt="" />
        <p className={showDiscoveryGreeting ? 'discovery-greeting' : undefined}>
          <span>{greeting[0]}</span>
          <span>{greeting[1]}</span>
        </p>
      </div>
      <div
        id="assistant-suggestions"
        className="assistant-welcome"
        data-hidden={hideSuggestions || undefined}
        inert={hideSuggestions}
      >
        <div className="assistant-welcome-body">
          <div className="assistant-content">
            <h2>{sk ? 'S čím ti pomôžem?' : 'How can I help?'}</h2>
            <div className="quick-actions">
              {actions.map(([icon, title, desc, titleEn, descEn], index) =>
                index === 1 ? (
                  <Link key={icon} to="/saved-searches/alerts">
                    <Icon name={historyActionIcons[index] ?? icon} />
                    <strong>{sk ? title : titleEn}</strong>
                    <small>{sk ? desc : descEn}</small>
                  </Link>
                ) : index === 2 ? (
                  <button key={icon} type="button" onClick={createListing}>
                    <Icon
                      name={
                        historyScreen
                          ? (historyActionIcons[index] ?? icon)
                          : icon
                      }
                    />
                    <strong>{sk ? title : titleEn}</strong>
                    <small>{sk ? desc : descEn}</small>
                  </button>
                ) : (
                  <button
                    type="button"
                    key={icon}
                    disabled={pending}
                    onClick={() =>
                      submit(
                        index === 0
                          ? sk
                            ? 'Všetky ponuky'
                            : 'All listings'
                          : sk
                            ? 'Najnovšie'
                            : 'Newest',
                      )
                    }
                  >
                    <Icon
                      name={
                        historyScreen
                          ? (historyActionIcons[index] ?? icon)
                          : icon
                      }
                    />
                    <strong>{sk ? title : titleEn}</strong>
                    <small>{sk ? desc : descEn}</small>
                  </button>
                ),
              )}
            </div>
            {historyScreen && (
              <button
                className="history-example"
                type="button"
                disabled={pending}
                onClick={() => {
                  const example = sk
                    ? 'Hľadám PS5 do 350 €'
                    : 'Looking for a PS5 up to €350';
                  submit(example);
                }}
              >
                {sk ? 'Hľadám PS5 do 350 €' : 'Looking for a PS5 up to €350'}
                <img src="/alpha/history-example.svg" alt="" />
              </button>
            )}
          </div>
        </div>
      </div>
      <div id="assistant-conversation" className="assistant-conversation">
        {transcript}
      </div>
      <footer className="assistant-footer">
        {feedback}
        <SearchComposer
          key={composerVersion}
          locale={lang}
          input={input}
          term={term}
          setTerm={setTerm}
          photos={photos}
          setPhotos={setPhotos}
          pending={pending}
          send={() => submit()}
        />
        <small>
          {historyScreen
            ? sk
              ? 'AI môže robiť chyby. Over si dôležité údaje.'
              : 'AI can make mistakes. Check important details.'
            : sk
              ? 'Môžeš doplniť požiadavky v ďalšej správe.'
              : 'Refine your search in a follow-up message.'}
        </small>
      </footer>
    </aside>
  );
}
