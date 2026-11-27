import { useRef, useState, type ReactNode, type RefObject } from 'react';
import { Link, NavLink, useMatch } from 'react-router-dom';
import { Avatar, type Account } from './ProfilePage';
import { authPaths } from './AuthPage';
import { accountCsrf } from './api/accounts';
import { SearchComposer } from '../features/search/SearchComposer';

export type { Locale as Lang } from '../locales';
import type { Locale as Lang } from '../locales';
export function Icon({ name }: { name: string }) {
  return <img className="chrome-icon" src={'/alpha/' + name + '.svg'} alt="" />;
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
      ['Správy', 'Messages', '6549d'],
      ['Moje inzeráty', 'My listings', '22487', '/my-listings'],
      ['Moje nákupy', 'My purchases', 'e2e76'],
    ],
  ],
  [
    '',
    '',
    [
      ['Nastavenia', 'Settings', '2c37c'],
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
  unavailable,
}: {
  account: Account | null;
  lang: Lang;
  light: boolean;
  setLang: (value: Lang) => void;
  setLight: (value: boolean) => void;
  createListing: () => void;
  unavailable: (label: string) => void;
}) {
  const menu = useRef<HTMLDetailsElement>(null);
  const sk = lang === 'sk';
  const sell = sk ? 'Predať predmet' : 'Sell an item';
  const signIn = sk ? 'Prihlásiť sa' : 'Sign in';
  return (
    <aside className="sidebar">
      <Link className="brand" aria-label="KAPO" to="/">
        kapo.
      </Link>
      <button type="button" className="sell" onClick={createListing}>
        <Icon name="85e69" />
        {sell}
      </button>
      <nav aria-label={sk ? 'Hlavné menu' : 'Main menu'}>
        {navGroups.map(([slovak, english, entries]) => (
          <div className="nav-group" key={english}>
            {english && <p>{sk ? slovak : english}</p>}
            {entries.map(([skLabel, enLabel, icon, route]) => {
              const label = sk ? skLabel : enLabel;
              const destination =
                route ??
                (account && enLabel === 'Account overview'
                  ? '/profile'
                  : account && enLabel === 'Settings'
                    ? '/account/settings'
                    : undefined);
              const content = (
                <>
                  <Icon name={icon} />
                  {label}
                </>
              );
              return destination ? (
                <NavLink key={enLabel} to={destination}>
                  {content}
                </NavLink>
              ) : (
                <button
                  type="button"
                  key={enLabel}
                  onClick={() => unavailable(label)}
                >
                  {content}
                </button>
              );
            })}
          </div>
        ))}
      </nav>
      <footer>
        <div
          className="preference"
          role="group"
          aria-label={sk ? 'Jazyk' : 'Language'}
        >
          <button type="button" aria-pressed={sk} onClick={() => setLang('sk')}>
            <Icon name="24cc8" />
            SK
          </button>
          <button
            type="button"
            aria-pressed={!sk}
            onClick={() => setLang('en')}
          >
            <Icon name="d1dcd" />
            EN
          </button>
        </div>
        <div
          className="preference"
          role="group"
          aria-label={sk ? 'Téma' : 'Theme'}
        >
          <button
            type="button"
            aria-pressed={!light}
            onClick={() => setLight(false)}
          >
            <Icon name="185fa" />
            {sk ? 'Tmavá' : 'Dark'}
          </button>
          <button
            type="button"
            aria-pressed={light}
            onClick={() => setLight(true)}
          >
            <Icon name="6626b" />
            {sk ? 'Svetlá' : 'Light'}
          </button>
        </div>
        {account ? (
          <details
            className="account-menu"
            ref={menu}
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget))
                e.currentTarget.open = false;
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape' && menu.current) {
                menu.current.open = false;
                menu.current.querySelector('summary')?.focus();
              }
            }}
          >
            <summary>
              <Avatar account={account} />
              <strong>{account.username}</strong>
            </summary>
            <div className="account-links">
              <Link
                to="/profile"
                onClick={() => {
                  if (menu.current) menu.current.open = false;
                }}
              >
                {sk ? 'Môj profil' : 'My profile'}
              </Link>
              <Link
                to="/account/settings"
                onClick={() => {
                  if (menu.current) menu.current.open = false;
                }}
              >
                {sk ? 'Nastavenia účtu' : 'Account settings'}
              </Link>
              <button
                onClick={async () => {
                  try {
                    const result = await fetch('/api/v1/auth/logout', {
                      method: 'POST',
                      headers: { 'X-CSRF-Token': accountCsrf() },
                    });
                    if (!result.ok) throw new Error();
                    window.location.assign('/');
                  } catch {
                    window.alert(
                      sk
                        ? 'Odhlásenie zlyhalo. Skús znova.'
                        : 'Sign-out failed. Please retry.',
                    );
                  }
                }}
              >
                {sk ? 'Odhlásiť sa' : 'Sign out'}
              </button>
            </div>
          </details>
        ) : (
          <Link to={authPaths.login} className="sign-in">
            <Icon name="bd66d" />
            {signIn}
          </Link>
        )}
      </footer>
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
  const hideSuggestions =
    !!term || photos.length > 0 || activeConversation || pending;
  const input = composer;
  const isCategories = useMatch('/categories') !== null;
  const isHome = useMatch('/') !== null;
  const isListing = useMatch('/listings/:id') !== null;
  const showDiscoveryGreeting = isHome || isCategories || isListing;
  const mascot = historyScreen
    ? 'history-mascot.png'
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
    search(value, images);
    setTerm('');
    setPhotos([]);
  }
  return (
    <aside className="assistant" aria-label="KAPO AI">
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
        <button
          type="button"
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
      {transcript}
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
