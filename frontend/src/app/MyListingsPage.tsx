import { useQuery } from '@tanstack/react-query';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useCategories } from './api/catalog';
import type { SellerListing } from './api/generated';
import {
  changeListingStatus,
  deleteListing,
  loadSellerDashboard,
  type SellerAction,
} from './api/seller';
import { SupplyError } from './api/supply';
import { taxonomyCategories } from './categoryTaxonomy';
import type { Lang } from './HomeChrome';
import { price } from './listingUi';
import { startNewListing } from './newListingShortcut';
import './myListings.css';

type State = SellerListing['state'];
type Tab = 'all' | 'active' | 'review' | 'drafts' | 'paused' | 'sold';
type Sort =
  'newest' | 'oldest' | 'price_desc' | 'price_asc' | 'views' | 'saves';

const tabStates: Record<Exclude<Tab, 'all'>, State[]> = {
  active: ['active'],
  review: ['in_review'],
  drafts: ['draft', 'needs_changes'],
  paused: ['paused', 'withdrawn', 'hidden'],
  sold: ['sold'],
};

const copy = {
  en: {
    title: 'My listings',
    count: (n: number) => `${n} ${n === 1 ? 'listing' : 'listings'}`,
    create: 'New listing',
    tabs: {
      all: 'All',
      active: 'Active',
      review: 'In review',
      drafts: 'Drafts',
      paused: 'Paused',
      sold: 'Sold',
    } satisfies Record<Tab, string>,
    states: {
      draft: 'Draft',
      in_review: 'In review',
      needs_changes: 'Needs changes',
      active: 'Active',
      paused: 'Paused',
      sold: 'Sold',
      withdrawn: 'Withdrawn',
      hidden: 'Hidden by KAPO',
    } satisfies Record<State, string>,
    editsInReview: 'Edits in review',
    unpublished: 'Unpublished changes',
    activeNow: 'Active now',
    views30: 'Views · 30 days',
    saves: 'Saved by buyers',
    attention: 'Need attention',
    viewsChart: (n: number) => `${n} views in the last 30 days`,
    rowChart: (n: number) => `${n} views in the last 14 days`,
    views: (n: number) => `${n} ${n === 1 ? 'view' : 'views'}`,
    favorites: (n: number) => `${n} ${n === 1 ? 'save' : 'saves'}`,
    search: 'Search your listings',
    searchShort: 'Search listings',
    category: 'Category',
    allCategories: 'All categories',
    sort: 'Sort',
    sorts: {
      newest: 'Newest',
      oldest: 'Oldest',
      price_desc: 'Price: high to low',
      price_asc: 'Price: low to high',
      views: 'Most viewed',
      saves: 'Most saved',
    } satisfies Record<Sort, string>,
    published: 'Published',
    edited: 'Edited',
    noPrice: 'No price',
    untitled: 'Untitled draft',
    noPhoto: 'No photo',
    edit: 'Edit',
    continue: 'Continue',
    more: 'More actions',
    view: 'View listing',
    actions: {
      pause: 'Pause',
      resume: 'Resume',
      mark_sold: 'Mark as sold',
      mark_available: 'Mark as available',
    } satisfies Record<SellerAction, string>,
    done: {
      pause: 'Listing paused. Buyers no longer see it.',
      resume: 'Listing is active again.',
      mark_sold: 'Listing marked as sold.',
      mark_available: 'Listing is available again.',
    } satisfies Record<SellerAction, string>,
    delete: 'Delete',
    deleteTitle: 'Delete this listing?',
    deleteBody:
      'The listing, its photos and statistics will be removed permanently. This cannot be undone.',
    deleteConfirm: 'Delete permanently',
    deleting: 'Deleting…',
    cancel: 'Cancel',
    deleted: 'Listing deleted.',
    stale: 'This listing changed elsewhere. The latest version is shown.',
    conflict: 'This listing cannot change to that status right now.',
    failed: 'Something went wrong. Try again.',
    loading: 'Loading your listings…',
    loadFailed: 'Could not load your listings.',
    retry: 'Try again',
    signIn: 'Sign in to see your listings',
    emptyTitle: 'Nothing for sale yet',
    emptyBody:
      'Add a few photos and a price. Your listings, their views and saves will appear here.',
    emptyCta: 'Create your first listing',
    noMatch: 'No listings match these filters.',
    clear: 'Clear filters',
  },
  sk: {
    title: 'Moje inzeráty',
    count: (n: number) =>
      `${new Intl.NumberFormat('sk').format(n)} ${
        n === 1 ? 'inzerát' : n >= 2 && n <= 4 ? 'inzeráty' : 'inzerátov'
      }`,
    create: 'Nový inzerát',
    tabs: {
      all: 'Všetky',
      active: 'Aktívne',
      review: 'V kontrole',
      drafts: 'Koncepty',
      paused: 'Pozastavené',
      sold: 'Predané',
    },
    states: {
      draft: 'Koncept',
      in_review: 'V kontrole',
      needs_changes: 'Potrebuje úpravy',
      active: 'Aktívny',
      paused: 'Pozastavený',
      sold: 'Predaný',
      withdrawn: 'Stiahnutý',
      hidden: 'Skrytý KAPO',
    },
    editsInReview: 'Úpravy sa kontrolujú',
    unpublished: 'Nezverejnené zmeny',
    activeNow: 'Aktívne teraz',
    views30: 'Zobrazenia · 30 dní',
    saves: 'Uložili si kupujúci',
    attention: 'Treba dokončiť',
    viewsChart: (n: number) => `${n} zobrazení za posledných 30 dní`,
    rowChart: (n: number) => `${n} zobrazení za posledných 14 dní`,
    views: (n: number) =>
      `${n} ${n === 1 ? 'zobrazenie' : n >= 2 && n <= 4 ? 'zobrazenia' : 'zobrazení'}`,
    favorites: (n: number) =>
      `${n} ${n === 1 ? 'uloženie' : n >= 2 && n <= 4 ? 'uloženia' : 'uložení'}`,
    search: 'Hľadať v mojich inzerátoch',
    searchShort: 'Hľadať inzerát',
    category: 'Kategória',
    allCategories: 'Všetky kategórie',
    sort: 'Zoradiť',
    sorts: {
      newest: 'Najnovšie',
      oldest: 'Najstaršie',
      price_desc: 'Cena: od najvyššej',
      price_asc: 'Cena: od najnižšej',
      views: 'Najviac zobrazení',
      saves: 'Najviac uložení',
    },
    published: 'Zverejnené',
    edited: 'Upravené',
    noPrice: 'Bez ceny',
    untitled: 'Koncept bez názvu',
    noPhoto: 'Bez fotky',
    edit: 'Upraviť',
    continue: 'Pokračovať',
    more: 'Ďalšie akcie',
    view: 'Zobraziť inzerát',
    actions: {
      pause: 'Pozastaviť',
      resume: 'Obnoviť',
      mark_sold: 'Označiť ako predané',
      mark_available: 'Označiť ako dostupné',
    },
    done: {
      pause: 'Inzerát je pozastavený. Kupujúci ho nevidia.',
      resume: 'Inzerát je opäť aktívny.',
      mark_sold: 'Inzerát je označený ako predaný.',
      mark_available: 'Inzerát je opäť dostupný.',
    },
    delete: 'Odstrániť',
    deleteTitle: 'Odstrániť tento inzerát?',
    deleteBody:
      'Inzerát, jeho fotky a štatistiky sa natrvalo odstránia. Túto akciu nemožno vrátiť.',
    deleteConfirm: 'Natrvalo odstrániť',
    deleting: 'Odstraňuje sa…',
    cancel: 'Zrušiť',
    deleted: 'Inzerát bol odstránený.',
    stale: 'Inzerát sa medzitým zmenil. Zobrazujeme aktuálnu verziu.',
    conflict: 'Stav tohto inzerátu sa teraz nedá zmeniť.',
    failed: 'Niečo sa nepodarilo. Skús to znova.',
    loading: 'Načítavajú sa tvoje inzeráty…',
    loadFailed: 'Inzeráty sa nepodarilo načítať.',
    retry: 'Skúsiť znova',
    signIn: 'Prihlás sa a uvidíš svoje inzeráty',
    emptyTitle: 'Zatiaľ nič nepredávaš',
    emptyBody:
      'Pridaj pár fotiek a cenu. Tvoje inzeráty, ich zobrazenia a uloženia nájdeš tu.',
    emptyCta: 'Vytvoriť prvý inzerát',
    noMatch: 'Týmto filtrom nezodpovedá žiadny inzerát.',
    clear: 'Zrušiť filtre',
  },
};
type Copy = (typeof copy)['en'];

const editable: State[] = [
  'draft',
  'needs_changes',
  'in_review',
  'active',
  'paused',
];

function actionsFor(item: SellerListing): SellerAction[] {
  switch (item.state) {
    case 'active':
      return ['pause', 'mark_sold'];
    case 'paused':
      return ['resume', 'mark_sold'];
    case 'sold':
      return item.seller_marked_sold ? ['mark_available'] : [];
    default:
      return [];
  }
}

const fold = (value: string) =>
  value
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

function Glyph({
  name,
}: {
  name: 'eye' | 'heart' | 'plus' | 'more' | 'search' | 'edit';
}) {
  const paths = {
    eye: (
      <>
        <path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z" />
        <circle cx="12" cy="12" r="2.75" />
      </>
    ),
    heart: (
      <path d="M12 19.5s-7.5-4.4-7.5-10a4.2 4.2 0 0 1 7.5-2.6 4.2 4.2 0 0 1 7.5 2.6c0 5.6-7.5 10-7.5 10z" />
    ),
    plus: <path d="M12 5v14M5 12h14" />,
    more: (
      <>
        <circle cx="5.5" cy="12" r="1.1" />
        <circle cx="12" cy="12" r="1.1" />
        <circle cx="18.5" cy="12" r="1.1" />
      </>
    ),
    search: (
      <>
        <circle cx="11" cy="11" r="6" />
        <path d="m15.5 15.5 4 4" />
      </>
    ),
    edit: <path d="M5 19h3.5L19 8.5 15.5 5 5 15.5zM13.5 7l3.5 3.5" />,
  };
  return (
    <svg className="ml-glyph" viewBox="0 0 24 24" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

/** Daily bars scaled to the busiest day; empty days keep a faint baseline. */
function Bars({
  values,
  label,
  className,
}: {
  values: number[];
  label: string;
  className: string;
}) {
  const peak = Math.max(1, ...values);
  const width = values.length * 4;
  return (
    <svg
      className={className}
      viewBox={`0 0 ${width} 24`}
      preserveAspectRatio="none"
      role="img"
      aria-label={label}
    >
      {values.map((value, index) => {
        const height = value ? Math.max(3, (value / peak) * 24) : 1;
        return (
          <rect
            key={index}
            x={index * 4 + 0.5}
            y={24 - height}
            width="3"
            height={height}
            rx="1"
            data-empty={value === 0 || undefined}
          />
        );
      })}
    </svg>
  );
}

export function MyListingsPage({
  lang,
  sessionKey,
}: {
  lang: Lang;
  sessionKey: string;
}) {
  const t = copy[lang];
  const navigate = useNavigate();
  const dashboard = useQuery({
    queryKey: ['seller-dashboard', sessionKey],
    queryFn: ({ signal }) => loadSellerDashboard(signal),
    retry: false,
  });
  const categories = useCategories();
  const [tab, setTab] = useState<Tab>('all');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState<Sort>('newest');
  const [busy, setBusy] = useState<string>();
  const [notice, setNotice] = useState<{ text: string; error?: boolean }>();
  const [deleting, setDeleting] = useState<SellerListing>();

  const items = useMemo(() => dashboard.data?.items ?? [], [dashboard.data]);
  const labels = useMemo(() => {
    const map = new Map<string, string>();
    for (const entry of taxonomyCategories(categories.data, lang)) {
      if (entry.category) map.set(entry.category.id, entry.label);
    }
    for (const entry of categories.data ?? []) {
      if (!map.has(entry.id)) map.set(entry.id, entry.labels[lang]);
    }
    return map;
  }, [categories.data, lang]);
  const usedCategories = [
    ...new Set(items.map((item) => item.category_id).filter(Boolean)),
  ]
    .map((id) => [id!, labels.get(id!) ?? ''] as const)
    .filter(([, label]) => label)
    .sort((a, b) => a[1].localeCompare(b[1], lang));

  const counts = Object.fromEntries(
    (Object.keys(t.tabs) as Tab[]).map((key) => [
      key,
      key === 'all'
        ? items.length
        : items.filter((item) => tabStates[key].includes(item.state)).length,
    ]),
  ) as Record<Tab, number>;

  const needle = fold(query.trim());
  const visible = items
    .filter(
      (item) =>
        (tab === 'all' || tabStates[tab].includes(item.state)) &&
        (!category || item.category_id === category) &&
        (!needle || fold(item.title + ' ' + item.location).includes(needle)),
    )
    .sort((a, b) => {
      switch (sort) {
        case 'oldest':
          return a.created_at.localeCompare(b.created_at);
        case 'price_desc':
          return (b.price_cents ?? -1) - (a.price_cents ?? -1);
        case 'price_asc':
          return (a.price_cents ?? Infinity) - (b.price_cents ?? Infinity) || 0;
        case 'views':
          return b.views_total - a.views_total;
        case 'saves':
          return b.favorites_total - a.favorites_total;
        default:
          return b.created_at.localeCompare(a.created_at);
      }
    });

  const days = dashboard.data?.days ?? [];
  const daily = days.map((_, index) =>
    sum(items.map((item) => item.views[index] ?? 0)),
  );
  const views30 = sum(daily);
  const favoritesTotal = sum(items.map((item) => item.favorites_total));
  const attention = items.filter(
    (item) => item.state === 'needs_changes' || item.unpublished_changes,
  ).length;

  async function run(
    item: SellerListing,
    work: () => Promise<unknown>,
    success: string,
  ) {
    setBusy(item.id);
    setNotice(undefined);
    try {
      await work();
      setNotice({ text: success });
    } catch (error) {
      setNotice({
        error: true,
        text:
          error instanceof SupplyError && error.status === 412
            ? t.stale
            : error instanceof SupplyError && error.status === 409
              ? t.conflict
              : t.failed,
      });
    } finally {
      await dashboard.refetch();
      setBusy(undefined);
    }
  }

  const filtered = tab !== 'all' || !!category || !!needle;
  const header = (
    <header className="ml-bar">
      <div className="ml-title">
        <h1>{t.title}</h1>
        {dashboard.data && items.length > 0 && (
          <p aria-live="polite">{t.count(items.length)}</p>
        )}
      </div>
      <button
        type="button"
        className="ml-button ml-button-primary"
        onClick={() => navigate(startNewListing())}
      >
        <Glyph name="plus" />
        {t.create}
      </button>
    </header>
  );

  if (!dashboard.data) {
    const unauthenticated =
      dashboard.error instanceof SupplyError && dashboard.error.status === 401;
    return (
      <section className="my-listings">
        {header}
        {dashboard.isPending ? (
          <p role="status" className="ml-muted">
            {t.loading}
          </p>
        ) : unauthenticated ? (
          <Link to="/sign-in?next=my-listings">{t.signIn}</Link>
        ) : (
          <p role="alert" className="ml-muted">
            {t.loadFailed}{' '}
            <button
              type="button"
              className="ml-link"
              onClick={() => void dashboard.refetch()}
            >
              {t.retry}
            </button>
          </p>
        )}
      </section>
    );
  }

  return (
    <section className="my-listings" aria-busy={dashboard.isFetching}>
      {header}
      {items.length === 0 ? (
        <div className="ml-empty">
          <span className="ml-empty-icon" aria-hidden="true">
            <Glyph name="plus" />
          </span>
          <h2>{t.emptyTitle}</h2>
          <p>{t.emptyBody}</p>
          <button
            type="button"
            className="ml-button ml-button-primary"
            onClick={() => navigate(startNewListing())}
          >
            {t.emptyCta}
          </button>
        </div>
      ) : (
        <>
          <dl className="ml-overview">
            <div>
              <dt>{t.activeNow}</dt>
              <dd>{counts.active}</dd>
            </div>
            <div className="ml-overview-views">
              <dt>{t.views30}</dt>
              <dd>
                {views30}
                <Bars
                  values={daily}
                  label={t.viewsChart(views30)}
                  className="ml-chart"
                />
              </dd>
            </div>
            <div>
              <dt>{t.saves}</dt>
              <dd>{favoritesTotal}</dd>
            </div>
            <div>
              <dt>{t.attention}</dt>
              <dd data-alert={attention > 0 || undefined}>{attention}</dd>
            </div>
          </dl>

          <div className="ml-toolbar">
            <div className="ml-tabs" role="group" aria-label={t.title}>
              {(Object.keys(t.tabs) as Tab[]).map((key) =>
                key === 'all' || counts[key] > 0 || tab === key ? (
                  <button
                    type="button"
                    key={key}
                    aria-pressed={tab === key}
                    onClick={() => setTab(key)}
                  >
                    {t.tabs[key]}
                    <span>{counts[key]}</span>
                  </button>
                ) : null,
              )}
            </div>
            <div className="ml-controls">
              <label className="ml-search">
                <Glyph name="search" />
                <input
                  type="search"
                  aria-label={t.search}
                  placeholder={t.searchShort}
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              {usedCategories.length > 1 && (
                <select
                  aria-label={t.category}
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  <option value="">{t.allCategories}</option>
                  {usedCategories.map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label={t.sort}
                value={sort}
                onChange={(event) => setSort(event.target.value as Sort)}
              >
                {(Object.keys(t.sorts) as Sort[]).map((key) => (
                  <option key={key} value={key}>
                    {t.sorts[key]}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {notice && (
            <p
              className="ml-notice"
              data-error={notice.error || undefined}
              role={notice.error ? 'alert' : 'status'}
            >
              {notice.text}
            </p>
          )}

          {visible.length === 0 ? (
            <p className="ml-muted ml-nomatch">
              {t.noMatch}{' '}
              {filtered && (
                <button
                  type="button"
                  className="ml-link"
                  onClick={() => {
                    setTab('all');
                    setCategory('');
                    setQuery('');
                  }}
                >
                  {t.clear}
                </button>
              )}
            </p>
          ) : (
            <ul className="ml-list">
              {visible.map((item) => (
                <Row
                  key={item.id}
                  item={item}
                  t={t}
                  lang={lang}
                  category={
                    item.category_id ? labels.get(item.category_id) : undefined
                  }
                  busy={busy === item.id}
                  locked={busy !== undefined}
                  onAction={(action) =>
                    void run(
                      item,
                      () => changeListingStatus(item, action),
                      t.done[action],
                    )
                  }
                  onDelete={() => setDeleting(item)}
                />
              ))}
            </ul>
          )}
        </>
      )}
      {deleting && (
        <DeleteDialog
          t={t}
          item={deleting}
          onCancel={() => setDeleting(undefined)}
          onConfirm={async () => {
            const target = deleting;
            await run(target, () => deleteListing(target.id), t.deleted);
            setDeleting(undefined);
          }}
        />
      )}
    </section>
  );
}

function Row({
  item,
  t,
  lang,
  category,
  busy,
  locked,
  onAction,
  onDelete,
}: {
  item: SellerListing;
  t: Copy;
  lang: Lang;
  category: string | undefined;
  busy: boolean;
  locked: boolean;
  onAction: (action: SellerAction) => void;
  onDelete: () => void;
}) {
  const navigate = useNavigate();
  const [menu, setMenu] = useState(false);
  const menuId = useId();
  const menuRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!menu) return;
    const close = (event: Event) => {
      if (
        event instanceof KeyboardEvent
          ? event.key === 'Escape'
          : !menuRef.current?.contains(event.target as Node)
      )
        setMenu(false);
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('pointerdown', close);
      document.removeEventListener('keydown', close);
    };
  }, [menu]);

  const canEdit = editable.includes(item.state);
  const editPath = `/my-listings/${item.id}/edit`;
  const live = item.state === 'active';
  const target = live ? `/listings/${item.id}` : canEdit ? editPath : undefined;
  const date = new Intl.DateTimeFormat(lang === 'sk' ? 'sk-SK' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(item.published_at ?? item.updated_at));
  const recent = item.views.slice(-14);
  const actions = actionsFor(item);
  const meta = [
    category,
    item.condition === 'new'
      ? lang === 'sk'
        ? 'Nové'
        : 'New'
      : item.condition === 'used'
        ? lang === 'sk'
          ? 'Použité'
          : 'Used'
        : undefined,
    item.location,
  ].filter(Boolean);
  const title = item.title || t.untitled;
  const photo = item.image_url ? (
    <img src={item.image_url} alt="" loading="lazy" />
  ) : (
    <span>{t.noPhoto}</span>
  );

  return (
    <li className="ml-row" data-state={item.state} aria-busy={busy}>
      {target ? (
        <Link className="ml-thumb" to={target} tabIndex={-1} aria-hidden="true">
          {photo}
        </Link>
      ) : (
        <div className="ml-thumb">{photo}</div>
      )}
      <div className="ml-main">
        <h2>{target ? <Link to={target}>{title}</Link> : title}</h2>
        {meta.length > 0 && <p className="ml-meta">{meta.join(' · ')}</p>}
        <p className="ml-status">
          <span className="ml-chip" data-state={item.state}>
            {t.states[item.state]}
          </span>
          {item.review_pending && item.state !== 'in_review' && (
            <span className="ml-flag">{t.editsInReview}</span>
          )}
          {item.unpublished_changes && (
            <span className="ml-flag" data-alert>
              {t.unpublished}
            </span>
          )}
          <span className="ml-date">
            {item.published_at ? t.published : t.edited} {date}
          </span>
        </p>
      </div>
      <strong className="ml-price">
        {item.price_cents === null ? (
          <span className="ml-muted">{t.noPrice}</span>
        ) : (
          price(item.price_cents, lang)
        )}
      </strong>
      <div className="ml-stats">
        <span title={t.views(item.views_total)}>
          <Glyph name="eye" />
          <span className="ml-sr">{t.views(item.views_total)}</span>
          <span aria-hidden="true">{item.views_total}</span>
        </span>
        <Bars
          values={recent}
          label={t.rowChart(sum(recent))}
          className="ml-spark"
        />
        <span title={t.favorites(item.favorites_total)}>
          <Glyph name="heart" />
          <span className="ml-sr">{t.favorites(item.favorites_total)}</span>
          <span aria-hidden="true">{item.favorites_total}</span>
        </span>
      </div>
      <div className="ml-actions" ref={menuRef}>
        {canEdit && (
          <button
            type="button"
            className="ml-button"
            disabled={locked}
            onClick={() => navigate(editPath)}
          >
            <Glyph name="edit" />
            {item.state === 'draft' || item.state === 'needs_changes'
              ? t.continue
              : t.edit}
          </button>
        )}
        <button
          type="button"
          className="ml-icon-button"
          aria-label={`${t.more}: ${title}`}
          title={t.more}
          aria-expanded={menu}
          aria-controls={menu ? menuId : undefined}
          disabled={locked}
          onClick={() => setMenu(!menu)}
        >
          {busy ? <span className="ml-spinner" /> : <Glyph name="more" />}
        </button>
        {menu && (
          <div className="ml-menu" id={menuId} role="menu">
            {live && (
              <Link role="menuitem" to={`/listings/${item.id}`}>
                {t.view}
              </Link>
            )}
            {actions.map((action) => (
              <button
                type="button"
                role="menuitem"
                key={action}
                onClick={() => {
                  setMenu(false);
                  onAction(action);
                }}
              >
                {t.actions[action]}
              </button>
            ))}
            <button
              type="button"
              role="menuitem"
              data-danger
              onClick={() => {
                setMenu(false);
                onDelete();
              }}
            >
              {t.delete}
            </button>
          </div>
        )}
      </div>
    </li>
  );
}

function DeleteDialog({
  t,
  item,
  onCancel,
  onConfirm,
}: {
  t: Copy;
  item: SellerListing;
  onCancel: () => void;
  onConfirm: () => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [pending, setPending] = useState(false);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="ml-dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        if (!pending) onCancel();
      }}
    >
      <h2 id={titleId}>{t.deleteTitle}</h2>
      <p className="ml-dialog-item">{item.title || t.untitled}</p>
      <p>{t.deleteBody}</p>
      <div className="ml-dialog-actions">
        <button
          type="button"
          className="ml-button"
          disabled={pending}
          onClick={onCancel}
          autoFocus
        >
          {t.cancel}
        </button>
        <button
          type="button"
          className="ml-button ml-button-danger"
          disabled={pending}
          onClick={() => {
            setPending(true);
            void onConfirm();
          }}
        >
          {pending ? t.deleting : t.deleteConfirm}
        </button>
      </div>
    </dialog>
  );
}
