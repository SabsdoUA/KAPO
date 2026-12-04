import { useRef, useState } from 'react';
import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type { SearchHistoryEntry } from '../../app/api/generated';
import type { Locale } from '../../locales';
import { deleteHistory, listHistory } from './historyApi';
import './searchHistory.css';

const copy = {
  sk: {
    collection: 'Moja kolekcia',
    title: 'Moje vyhľadávania',
    filter: 'Hľadať v histórii…',
    first: 'Čo chceš nájsť ako prvé?',
    description: 'Tu nájdeš svoje predchádzajúce vyhľadávania.',
    start: 'Začať hľadať',
    none: 'Žiadne výsledky',
    unmatched: (term: string) =>
      `V histórii sme nenašli vyhľadávanie so slovom „${term}“.`,
    clear: 'Vymazať filter',
    loading: 'Načítava sa história…',
    failure: 'Históriu sa nepodarilo načítať.',
    retry: 'Skúsiť znova',
    more: 'Ďalšie možnosti',
    remove: 'Odstrániť konverzáciu',
    open: 'Otvoriť konverzáciu',
    confirm: 'Odstrániť túto konverzáciu?',
    deleteFailed: 'Konverzáciu sa nepodarilo odstrániť.',
    older: 'Načítať ďalšie',
    groups: ['Dnes', 'Včera', 'Predchádzajúcich 7 dní', 'Staršie'],
  },
  en: {
    collection: 'My collection',
    title: 'My searches',
    filter: 'Search history…',
    first: 'What would you like to find first?',
    description: 'Your previous searches will appear here.',
    start: 'Start searching',
    none: 'No results',
    unmatched: (term: string) =>
      `We couldn’t find a search for “${term}” in your history.`,
    clear: 'Clear filter',
    loading: 'Loading history…',
    failure: 'Could not load search history.',
    retry: 'Try again',
    more: 'More options',
    remove: 'Delete conversation',
    open: 'Open conversation',
    confirm: 'Delete this conversation?',
    deleteFailed: 'Could not delete the conversation.',
    older: 'Load more',
    groups: ['Today', 'Yesterday', 'Previous 7 days', 'Older'],
  },
};

const conversationLink = (id: string) =>
  '/?conversation=' + encodeURIComponent(id);
const asset = (icon: string) => '/alpha/history-' + icon + '.svg';

function groupEntries(items: SearchHistoryEntry[]) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  const week = new Date(today);
  week.setDate(today.getDate() - 7);
  const groups: [
    SearchHistoryEntry[],
    SearchHistoryEntry[],
    SearchHistoryEntry[],
    SearchHistoryEntry[],
  ] = [[], [], [], []];
  for (const item of items) {
    const date = new Date(item.updated_at);
    groups[
      date >= today ? 0 : date >= yesterday ? 1 : date >= week ? 2 : 3
    ].push(item);
  }
  return groups;
}

function timestamp(value: string, locale: Locale) {
  const date = new Date(value);
  const day = new Intl.DateTimeFormat(locale, {
    day: 'numeric',
    month: 'numeric',
  }).format(date);
  const time = new Intl.DateTimeFormat(locale, {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date);
  return day + ' · ' + time;
}

export function SearchHistoryPage({
  owner,
  locale,
  onStart,
}: {
  owner: string | undefined;
  locale: Locale;
  onStart: () => void;
}) {
  const t = copy[locale];
  const [filter, setFilter] = useState<string | null>(null);
  const filterInput = useRef<HTMLInputElement>(null);
  const term = filter?.trim() ?? '';
  const client = useQueryClient();
  const history = useInfiniteQuery({
    queryKey: ['search-history', owner, term],
    initialPageParam: '',
    queryFn: ({ pageParam, signal }) => listHistory(term, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: Boolean(owner),
    retry: false,
    gcTime: 0,
  });
  const deletion = useMutation({
    mutationFn: deleteHistory,
    onSuccess: () =>
      client.invalidateQueries({ queryKey: ['search-history', owner] }),
  });
  const items = history.data?.pages.flatMap((page) => page.items) ?? [];
  const hasFilter = !!owner && (items.length > 0 || filter !== null);
  function clearFilter() {
    setFilter('');
    filterInput.current?.focus();
  }
  return (
    <article className="search-history">
      <header className="collection-heading">
        <small>{t.collection}</small>
        <h1>{t.title}</h1>
      </header>
      {hasFilter && (
        <label className="history-filter">
          <img src={asset('filter')} alt="" />
          <input
            ref={filterInput}
            type="search"
            aria-label={t.filter}
            placeholder={t.filter}
            value={filter ?? ''}
            maxLength={120}
            onChange={(event) => setFilter(event.target.value)}
          />
        </label>
      )}
      {owner && history.isPending ? (
        <p role="status">{t.loading}</p>
      ) : history.isError && !items.length ? (
        <div className="history-status">
          <p role="alert">{t.failure}</p>
          <button
            className="history-primary"
            type="button"
            onClick={() => void history.refetch()}
          >
            {t.retry}
          </button>
        </div>
      ) : items.length ? (
        <div className="history-groups">
          {groupEntries(items).map(
            (rows, index) =>
              rows.length > 0 && (
                <section key={t.groups[index]}>
                  <h2>{t.groups[index]}</h2>
                  <ul>
                    {rows.map((entry) => (
                      <li key={entry.id} className="history-row">
                        <Link to={conversationLink(entry.id)}>
                          <img src={asset('row')} alt="" />
                          <strong>{entry.title}</strong>
                          <time dateTime={entry.updated_at}>
                            {timestamp(entry.updated_at, locale)}
                          </time>
                        </Link>
                        <details>
                          <summary aria-label={t.more + ' · ' + entry.title}>
                            <img src={asset('more')} alt="" />
                          </summary>
                          <div>
                            <Link to={conversationLink(entry.id)}>
                              {t.open}
                            </Link>
                            <button
                              type="button"
                              disabled={deletion.isPending}
                              onClick={() => {
                                if (window.confirm(t.confirm))
                                  deletion.mutate(entry.id);
                              }}
                            >
                              {t.remove}
                            </button>
                          </div>
                        </details>
                      </li>
                    ))}
                  </ul>
                </section>
              ),
          )}
          {deletion.isError && <p role="alert">{t.deleteFailed}</p>}
          {history.isFetchNextPageError && <p role="alert">{t.failure}</p>}
          {history.hasNextPage && (
            <button
              className="history-primary"
              type="button"
              disabled={history.isFetchingNextPage}
              onClick={() => void history.fetchNextPage()}
            >
              {t.older}
            </button>
          )}
        </div>
      ) : (
        <div className={'history-status' + (term ? ' history-no-results' : '')}>
          <span className="history-status-icon">
            <img src={asset(term ? 'search' : 'chat')} alt="" />
          </span>
          <h2>{term ? t.none : t.first}</h2>
          <p>{term ? t.unmatched(term) : t.description}</p>
          <button
            className="history-primary"
            type="button"
            onClick={term ? clearFilter : onStart}
          >
            {term ? t.clear : t.start}
          </button>
        </div>
      )}
    </article>
  );
}
