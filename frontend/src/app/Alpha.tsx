import { useEffect, useState } from 'react';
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
import { SellPage } from './SellPage';
import { Catalog } from './CatalogPage';
import { Categories } from './CategoriesPage';
import { Detail } from './ListingDetailPage';
import { sk, en } from './messages';
import { recall, persist } from './storage';
import './alpha.css';

export function Alpha() {
  const [lang, setLang] = useState<Lang>(() =>
    recall('kapo.lang') === 'en' ? 'en' : 'sk',
  );
  const [light, setLight] = useState(() => recall('kapo.theme') === 'light');
  const [saved, setSaved] = useState<string[]>(() => {
    try {
      const a: unknown = JSON.parse(recall('kapo.alpha.saved') || '[]');
      return Array.isArray(a)
        ? a.filter((x): x is string => typeof x === 'string')
        : [];
    } catch {
      return [];
    }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    document.documentElement.lang = lang;
    persist('kapo.lang', lang);
    persist('kapo.theme', light ? 'light' : 'dark');
  }, [lang, light]);
  useEffect(() => persist('kapo.alpha.saved', JSON.stringify(saved)), [saved]);
  const t = lang === 'sk' ? sk : en;
  const props = {
    t,
    lang,
    saved,
    toggle: (id: string) =>
      setSaved((a) =>
        a.includes(id) ? a.filter((x) => x !== id) : [...a, id],
      ),
  };
  const nav = useNavigate();
  const loc = useLocation();
  const query = new URLSearchParams(loc.search).get('q') || '';
  const [notice, setNotice] = useState('');
  function unavailable(label: string) {
    setNotice(
      lang === 'sk'
        ? `${label} bude dostupné v ďalšej verzii.`
        : `${label} will be available in a future version.`,
    );
  }
  function search(value: string) {
    const term = value.trim();
    nav('/' + (term ? '?q=' + encodeURIComponent(term) : ''));
  }
  const authMode = matchPath(authPaths.login, loc.pathname)
    ? 'login'
    : matchPath(authPaths.register, loc.pathname)
      ? 'register'
      : null;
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
    <div className="shell">
      <Sidebar
        lang={lang}
        light={light}
        setLang={setLang}
        setLight={setLight}
        unavailable={unavailable}
      />
      <main key={loc.pathname} tabIndex={0}>
        <Routes>
          <Route path="/" element={<Catalog {...props} />} />
          <Route path="/categories" element={<Categories {...props} />} />
          <Route path="/sell" element={<SellPage lang={lang} />} />
          <Route path="/favorites" element={<Catalog {...props} favorites />} />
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
      </main>
      <Assistant
        key={query}
        lang={lang}
        query={query}
        search={search}
        unavailable={unavailable}
      />
      {notice && (
        <div className="notice" role="status">
          {notice}
          <button
            type="button"
            aria-label={lang === 'sk' ? 'Zavrieť' : 'Close'}
            onClick={() => setNotice('')}
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}
