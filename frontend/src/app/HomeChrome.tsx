import { useRef, useState, type FormEvent } from 'react';
import { Link, NavLink, useMatch } from 'react-router-dom';
import { authPaths } from './AuthPage';

export type Lang = 'sk' | 'en';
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
      ['Moje vyhľadávania', 'My searches', 'bd96b'],
    ],
  ],
  [
    'Pracovný priestor',
    'Workspace',
    [
      ['Prehľad účtu', 'Account overview', '61845'],
      ['Správy', 'Messages', '6549d'],
      ['Moje inzeráty', 'My listings', '22487'],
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
  lang,
  light,
  setLang,
  setLight,
  unavailable,
}: {
  lang: Lang;
  light: boolean;
  setLang: (value: Lang) => void;
  setLight: (value: boolean) => void;
  unavailable: (label: string) => void;
}) {
  const sk = lang === 'sk';
  const sell = sk ? 'Predať predmet' : 'Sell an item';
  const signIn = sk ? 'Prihlásiť sa' : 'Sign in';
  return (
    <aside className="sidebar">
      <Link className="brand" aria-label="KAPO" to="/">
        kapo.
      </Link>
      <Link to="/sell" className="sell">
        <Icon name="85e69" />
        {sell}
      </Link>
      <nav aria-label={sk ? 'Hlavné menu' : 'Main menu'}>
        {navGroups.map(([slovak, english, entries]) => (
          <div className="nav-group" key={english}>
            {english && <p>{sk ? slovak : english}</p>}
            {entries.map(([skLabel, enLabel, icon, route]) => {
              const label = sk ? skLabel : enLabel;
              const content = (
                <>
                  <Icon name={icon} />
                  {label}
                </>
              );
              return route ? (
                <NavLink key={enLabel} to={route}>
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
        <Link to={authPaths.login} className="sign-in">
          <Icon name="bd66d" />
          {signIn}
        </Link>
      </footer>
    </aside>
  );
}

const actions = [
  [
    'd583c',
    'Nájsť produkt',
    'Opíš, čo hľadáš. Nájdeme to spolu.',
    'Find a product',
    'Describe what you’re looking for.',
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
    'Vyjednať cenu',
    'Pomôžem ti navrhnúť lepšiu cenu.',
    'Negotiate a price',
    'Get help proposing a better price.',
  ],
] as const;

export function Assistant({
  lang,
  query,
  search,
  unavailable,
}: {
  lang: Lang;
  query: string;
  search: (value: string) => void;
  unavailable: (label: string) => void;
}) {
  const sk = lang === 'sk';
  const [term, setTerm] = useState(query);
  const input = useRef<HTMLInputElement>(null);
  const isCategories = useMatch('/categories') !== null;
  const isHome = useMatch('/') !== null;
  const isListing = useMatch('/listings/:id') !== null;
  const showDiscoveryGreeting = isHome || isCategories || isListing;
  const mascot = isListing
    ? 'b912b.png'
    : isCategories
      ? 'b009e.png'
      : '43f1b.webp';
  const greeting = showDiscoveryGreeting
    ? sk
      ? ['Čo dnes', 'objavíme?']
      : ['What shall we', 'discover today?']
    : sk
      ? ['Ahoj! Môžem ti', 'pomôcť?']
      : ['Hi! Can I', 'help?'];
  function submit(event: FormEvent) {
    event.preventDefault();
    search(term);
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
            search('');
            input.current?.focus();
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
      <div className="assistant-content">
        <h2>{sk ? 'S čím ti pomôžem?' : 'How can I help?'}</h2>
        <div className="quick-actions">
          {actions.map(([icon, title, desc, titleEn, descEn], index) => (
            <button
              type="button"
              key={icon}
              onClick={() =>
                index === 0
                  ? input.current?.focus()
                  : unavailable(sk ? title : titleEn)
              }
            >
              <Icon name={icon} />
              <strong>{sk ? title : titleEn}</strong>
              <small>{sk ? desc : descEn}</small>
            </button>
          ))}
        </div>
      </div>
      <footer className="assistant-footer">
        <form onSubmit={submit}>
          <button
            type="button"
            className="attach"
            aria-label={sk ? 'Pripojiť obrázok' : 'Attach image'}
            onClick={() =>
              unavailable(sk ? 'Vyhľadávanie obrázkom' : 'Image search')
            }
          >
            <Icon name="f7f5d" />
          </button>
          <input
            ref={input}
            type="search"
            aria-label={sk ? 'Hľadať v katalógu' : 'Search catalog'}
            placeholder={
              sk ? 'Napíš, čo hľadáš...' : 'Type what you’re looking for…'
            }
            value={term}
            onChange={(event) => setTerm(event.target.value)}
          />
          <button
            type="submit"
            className="send"
            aria-label={sk ? 'Hľadať' : 'Search'}
          >
            <Icon name="c6834" />
          </button>
        </form>
        <small>
          {sk
            ? 'V Alpha je dostupné vyhľadávanie v katalógu.'
            : 'Catalog search is available in Alpha.'}
        </small>
      </footer>
    </aside>
  );
}
