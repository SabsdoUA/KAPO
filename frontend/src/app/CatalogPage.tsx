import { useCallback, useState } from 'react';
import { ListingById } from './ListingRoute';
import { listingCondition } from './listingCondition';
import { Link, useSearchParams } from 'react-router-dom';
import type { ListingSummary, SearchResult } from './api/generated';
import { useCatalog, useCategories } from './api/catalog';
import {
  price,
  Bookmark,
  Failure,
  ListingPhoto,
  type PageProps,
} from './listingUi';
import { ListingComparison } from '../features/search/ListingComparison';
import { LanguageLabel } from './presentation';
import { Dialog } from '../components/Dialog';
import './searchResults.css';

function constraintLabel(reason: string, sk: boolean) {
  const field = reason.replace(/ \(unknown\)$/, '');
  const names: Record<string, string> = {
    max_cents: sk ? 'cenový strop' : 'maximum price',
    min_cents: sk ? 'minimálna cena' : 'minimum price',
    brand: sk ? 'značka' : 'brand',
    color: sk ? 'farba' : 'color',
    geography: sk ? 'lokalita' : 'location',
    shipping: sk ? 'doručenie' : 'shipping',
    pickup: sk ? 'osobný odber' : 'pickup',
    condition: sk ? 'stav' : 'condition',
  };
  const label = names[field] ?? field.replace(/^attributes\./, '');
  return field === reason ? label : label + (sk ? ' (neznáme)' : ' (unknown)');
}

export function Card({
  item,
  verifiedFacts,
  reason,
  ...props
}: {
  item: ListingSummary;
  verifiedFacts?: boolean;
  reason?: string | undefined;
} & PageProps) {
  const [open, setOpen] = useState(false);
  // Native lazy loading can fetch several screens beyond the catalog scrollport.
  const [nearby, setNearby] = useState(false);
  const watchPhoto = useCallback((node: HTMLDivElement | null) => {
    if (!node) return;
    if (!window.IntersectionObserver) {
      setNearby(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          observer.disconnect();
          setNearby(true);
        }
      },
      { rootMargin: '120px 0px' },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return (
    <article className="card">
      <Link to={'/listings/' + item.id}>
        {nearby || !item.image_url ? (
          <ListingPhoto src={item.image_url} alt="" lang={props.lang} lazy />
        ) : (
          <div
            className="listing-photo-placeholder"
            aria-hidden="true"
            ref={watchPhoto}
          />
        )}
        <div className="listing-card-copy">
          <strong>{item.title}</strong>
          {(item.review_pending || !item.purchase_eligible) && (
            <small className="listing-unavailable">
              {item.review_pending ? props.t.reviewPending : props.t.notForSale}
            </small>
          )}
          <b>{price(item.price.amount_cents, props.lang)}</b>
          <small>
            {listingCondition(item, props)} · {item.location}
          </small>
          {reason && <p className="listing-reason">{reason}</p>}
        </div>
      </Link>
      <button
        className="preview-button"
        type="button"
        onClick={() => setOpen(true)}
      >
        {props.lang === 'sk' ? 'Rýchly náhľad' : 'Quick view'}
      </button>
      {open && (
        <Dialog wide label={item.title} onClose={() => setOpen(false)}>
          <div className="listing-preview-bar">
            <Link className="button button-sm" to={'/listings/' + item.id}>
              {props.lang === 'sk' ? 'Otvoriť ponuku' : 'Open listing'}
            </Link>
            <button
              type="button"
              className="button button-sm button-quiet"
              autoFocus
              onClick={() => setOpen(false)}
            >
              {props.lang === 'sk' ? 'Zavrieť' : 'Close'}
            </button>
          </div>
          <ListingById id={item.id} {...props} />
          {verifiedFacts && (
            <ListingComparison listings={[item]} locale={props.lang} />
          )}
        </Dialog>
      )}
      <Bookmark id={item.id} {...props} />
    </article>
  );
}
export function Catalog(
  props: PageProps & {
    discovery: SearchResult | undefined;
    resetDiscovery: () => void;
  },
) {
  const { t, lang } = props;
  const [params, set] = useSearchParams();
  const category = params.get('category') || '';
  const sort = params.get('sort') || 'relevance';
  const q = (params.get('q') || '').trim();
  const activeSearch = category || q ? undefined : props.discovery;
  const list = useCatalog(category, sort, q, !activeSearch);
  const cats = useCategories(Boolean(category));
  const previewAlternatives = activeSearch?.catalog_preview_alternatives ?? [];
  const similar = activeSearch?.similar_matches ?? [];
  const previewSimilar = activeSearch?.catalog_preview_similar ?? [];
  const hasPreviews = !!(
    activeSearch?.catalog_previews?.length ||
    previewAlternatives.length ||
    previewSimilar.length
  );
  const items = activeSearch ? activeSearch.exact_matches : list.data;
  // The AI's short note on why a listing suits the buyer's request.
  const reasonFor = (id: string) => {
    const value = activeSearch?.reasons?.[id];
    return typeof value === 'string' ? value : undefined;
  };
  const count = items?.length ?? 0;
  function change(k: string, v: string) {
    props.resetDiscovery();
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    set(next);
  }
  const isSk = lang === 'sk';
  const few = count >= 2 && count <= 4;
  const countLabel = isSk
    ? activeSearch
      ? count === 1
        ? 'presná zhoda'
        : few
          ? 'presné zhody'
          : 'presných zhôd'
      : count === 1
        ? 'položka'
        : few
          ? 'položky'
          : 'položiek'
    : activeSearch
      ? count === 1
        ? 'exact match'
        : 'exact matches'
      : count === 1
        ? 'item'
        : 'items';
  const sorts = [
    ['relevance', isSk ? 'Pre teba' : 'For you'],
    ['newest', isSk ? 'Najnovšie' : 'Newest'],
    ['views', isSk ? 'Populárne' : 'Popular'],
  ] as const;
  const isFiltered = Boolean(category || q);
  const controls = !activeSearch && (
    <div className="hero-controls">
      <div className="segmented sort-tabs" role="group" aria-label={t.sort}>
        {sorts.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={sort === value}
            onClick={() => change('sort', value)}
          >
            {label}
          </button>
        ))}
      </div>
      <span
        className="count"
        aria-live="polite"
        aria-hidden={!items || undefined}
      >
        {count} {countLabel}
      </span>
    </div>
  );
  return (
    <section
      className="catalog"
      aria-busy={!activeSearch && list.isPlaceholderData}
    >
      {!activeSearch && (
        <header className="hero surface-dark">
          <h1>
            <LanguageLabel
              lang={lang}
              sk={
                <>
                  Tvoje prianie.
                  <br />
                  AI nájde to pravé.
                </>
              }
              en={
                <>
                  Your wish.
                  <br />
                  AI finds the right match.
                </>
              }
            />
          </h1>
          {controls}
        </header>
      )}
      {isFiltered && (
        <div className="active-filters">
          {category && (
            <button
              type="button"
              className="chip"
              onClick={() => change('category', '')}
            >
              {cats.data?.find((item) => item.id === category)?.labels[lang] ??
                t.categories}{' '}
              ×
            </button>
          )}
          {q && (
            <button
              type="button"
              className="chip"
              onClick={() => change('q', '')}
            >
              {params.get('q')} ×
            </button>
          )}
        </div>
      )}
      <div className={activeSearch ? 'ai-results' : undefined}>
        {activeSearch && (
          <header className="ai-results-heading">
            <h1>
              {activeSearch.visual_search
                ? isSk
                  ? 'Presné zhody modelu'
                  : 'Exact model matches'
                : isSk
                  ? 'Zodpovedajúce ponuky'
                  : 'Matching listings'}
            </h1>
            <span className="count">
              {count} {countLabel}
            </span>
          </header>
        )}
        {activeSearch && activeSearch.exact_matches.length >= 2 && (
          <ListingComparison
            key={activeSearch.session_id + ':' + activeSearch.version}
            listings={activeSearch.exact_matches}
            locale={lang}
          />
        )}
        {!activeSearch && list.isPending ? (
          <>
            <p role="status" className="sr-only">
              {t.loading}
            </p>
            <div className="grid" aria-hidden="true">
              {Array.from({ length: 6 }, (_, index) => (
                <div className="card catalog-placeholder" key={index}>
                  <div className="skeleton catalog-placeholder-photo" />
                  <div className="listing-card-copy">
                    <div className="skeleton placeholder-title" />
                    <div className="skeleton placeholder-line" />
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : !activeSearch && list.isError ? (
          <Failure t={t} retry={() => void list.refetch()} />
        ) : items?.length ? (
          <div className="grid">
            {items.map((i) => (
              <Card
                key={i.id}
                item={i}
                verifiedFacts={!!activeSearch}
                reason={reasonFor(i.id)}
                {...props}
              />
            ))}
          </div>
        ) : similar.length ? (
          <p className="ai-results-note">
            {isSk
              ? 'Nenašli sme presnú zhodu. Skús tieto podobné ponuky.'
              : 'No exact matches found. Try these similar listings.'}
          </p>
        ) : (
          <p>
            {!hasPreviews &&
              !activeSearch?.alternatives.length &&
              `${t.empty} · `}
            <Link to="/" onClick={props.resetDiscovery}>
              {t.clear}
            </Link>
          </p>
        )}
        {similar.length > 0 && (
          <section aria-labelledby="similar-listings-heading">
            <h2 id="similar-listings-heading">
              {isSk ? 'Podobné ponuky' : 'Similar listings'}
            </h2>
            <div className="grid">
              {similar.map((item) => (
                <Card
                  key={item.id}
                  item={item}
                  verifiedFacts
                  reason={reasonFor(item.id)}
                  {...props}
                />
              ))}
            </div>
          </section>
        )}
        {activeSearch?.alternatives.length ? (
          <section aria-label={isSk ? 'Alternatívy' : 'Alternatives'}>
            <h2>
              {isSk
                ? 'Alternatívy mimo filtrov'
                : 'Alternatives outside your filters'}
            </h2>
            <div className="grid">
              {activeSearch.alternatives.map(
                ({ listing, unmet_constraints }) => (
                  <div key={listing.id}>
                    <Card item={listing} {...props} />
                    {unmet_constraints.length > 0 && (
                      <p>
                        {(isSk ? 'Nespĺňa ' : 'Does not match ') +
                          unmet_constraints
                            .map((reason) => constraintLabel(reason, isSk))
                            .join(', ')}
                      </p>
                    )}
                  </div>
                ),
              )}
            </div>
          </section>
        ) : null}
        {activeSearch && hasPreviews ? (
          <section aria-labelledby="catalog-preview-heading">
            <h2 id="catalog-preview-heading">
              {isSk ? 'Ukážky z katalógu Alpha' : 'Alpha catalog examples'}
            </h2>
            <p>
              {isSk
                ? 'Tieto ukážkové položky nie sú na predaj.'
                : 'These sample items are unavailable for purchase.'}
            </p>
            <div className="grid">
              {activeSearch.catalog_previews?.map((item) => (
                <div key={item.id}>
                  <Card item={item} {...props} />
                  {activeSearch.visual_search && (
                    <p>{isSk ? 'Presná zhoda modelu' : 'Exact model match'}</p>
                  )}
                </div>
              ))}
              {previewSimilar.map((item) => (
                <div key={item.id}>
                  <Card item={item} {...props} />
                  <p>{isSk ? 'Podobný produkt' : 'Similar product'}</p>
                </div>
              ))}
              {previewAlternatives.map(({ listing, unmet_constraints }) => {
                const max = activeSearch.criteria.max_cents;
                const overBudget =
                  unmet_constraints.includes('max_cents') && max != null;
                return (
                  <div key={listing.id}>
                    <Card item={listing} {...props} />
                    {overBudget && (
                      <p>
                        {isSk ? 'Nad rozpočet ' : 'Above your budget of '}
                        {price(max, props.lang)}
                      </p>
                    )}
                    {unmet_constraints
                      .filter((reason) => !overBudget || reason !== 'max_cents')
                      .map((reason) => (
                        <p key={reason}>
                          {(isSk ? 'Nespĺňa ' : 'Does not match ') +
                            constraintLabel(reason, isSk)}
                        </p>
                      ))}
                  </div>
                );
              })}
            </div>
          </section>
        ) : null}
      </div>
    </section>
  );
}
