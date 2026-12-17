import { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import type {
  SearchHistoryEntry,
  SearchHistoryPage as HistoryPage,
} from '../../app/api/generated';
import { Dialog } from '../../components/Dialog';
import { Glyph } from '../../components/Glyph';
import { MenuButton } from '../../components/Menu';
import type { Locale } from '../../locales';
import { deleteHistory, listHistory, renameHistory } from './historyApi';
import {
  conversationCount,
  fullTime,
  groupHistory,
  highlightParts,
  shortTime,
} from './historyGroups';
import './searchHistory.css';

const copy = {
  sk: {
    collection: 'Moja kolekcia',
    title: 'Moje vyhľadávania',
    newSearch: 'Nové vyhľadávanie',
    filter: 'Filtrovať konverzácie',
    clearSearch: 'Vyčistiť pole filtra',
    first: 'Čo chceš nájsť ako prvé?',
    description:
      'Opíš, čo hľadáš, a KAPO ti nájde ponuky. Tvoje konverzácie sa uložia sem.',
    start: 'Začať hľadať',
    none: 'Žiadne výsledky',
    unmatched: (term: string) =>
      `V histórii sme nenašli konverzáciu so slovom „${term}“.`,
    clear: 'Vymazať filter',
    loading: 'Načítava sa história…',
    failure: 'Históriu sa nepodarilo načítať.',
    retry: 'Skúsiť znova',
    more: 'Ďalšie možnosti',
    open: 'Otvoriť',
    rename: 'Premenovať',
    renameLabel: 'Nový názov konverzácie',
    renameFailed: 'Konverzáciu sa nepodarilo premenovať.',
    remove: 'Odstrániť',
    confirmTitle: 'Odstrániť konverzáciu?',
    confirmBody: (title: string) =>
      `Konverzácia „${title}“ sa natrvalo odstráni z tvojej histórie.`,
    cancel: 'Zrušiť',
    deleted: 'Konverzácia bola odstránená.',
    deleteFailed: 'Konverzáciu sa nepodarilo odstrániť.',
    older: 'Načítať staršie konverzácie',
  },
  en: {
    collection: 'My collection',
    title: 'My searches',
    newSearch: 'New search',
    filter: 'Filter conversations',
    clearSearch: 'Clear filter input',
    first: 'What would you like to find first?',
    description:
      'Describe what you’re looking for and KAPO will find offers. Your conversations are saved here.',
    start: 'Start searching',
    none: 'No results',
    unmatched: (term: string) =>
      `We couldn’t find a conversation with “${term}” in your history.`,
    clear: 'Clear filter',
    loading: 'Loading history…',
    failure: 'Could not load search history.',
    retry: 'Try again',
    more: 'More options',
    open: 'Open',
    rename: 'Rename',
    renameLabel: 'New conversation name',
    renameFailed: 'Could not rename the conversation.',
    remove: 'Delete',
    confirmTitle: 'Delete conversation?',
    confirmBody: (title: string) =>
      `“${title}” will be permanently removed from your history.`,
    cancel: 'Cancel',
    deleted: 'Conversation deleted.',
    deleteFailed: 'Could not delete the conversation.',
    older: 'Load older conversations',
  },
};
type Copy = (typeof copy)[Locale];

const conversationLink = (id: string) =>
  '/?conversation=' + encodeURIComponent(id);

function Highlight({ text, term }: { text: string; term: string }) {
  return (
    <>
      {highlightParts(text, term).map((part, index) =>
        part.match ? <mark key={index}>{part.text}</mark> : part.text,
      )}
    </>
  );
}

type Pages = InfiniteData<HistoryPage, string>;
function mapRows(
  data: Pages | undefined,
  change: (rows: SearchHistoryEntry[]) => SearchHistoryEntry[],
) {
  return (
    data && {
      ...data,
      pages: data.pages.map((page) => ({ ...page, items: change(page.items) })),
    }
  );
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
  const [term, setTerm] = useState('');
  const [editing, setEditing] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<SearchHistoryEntry | null>(
    null,
  );
  const [notice, setNotice] = useState('');
  const filterInput = useRef<HTMLInputElement>(null);
  const client = useQueryClient();
  const navigate = useNavigate();
  const scope = ['search-history', owner] as const;

  // Wait for a short pause in typing before asking the server.
  useEffect(() => {
    const next = filter?.trim() ?? '';
    const timer = window.setTimeout(() => setTerm(next), next ? 220 : 0);
    return () => window.clearTimeout(timer);
  }, [filter]);

  // Ctrl/⌘+K or "/" jumps to the history search, like AI chat apps.
  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = target?.closest('input, textarea, [contenteditable]');
      if (
        ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') ||
        (event.key === '/' && !typing)
      ) {
        if (!filterInput.current) return;
        event.preventDefault();
        filterInput.current.focus();
        filterInput.current.select();
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const history = useInfiniteQuery({
    queryKey: [...scope, term],
    initialPageParam: '',
    queryFn: ({ pageParam, signal }) => listHistory(term, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: Boolean(owner),
    placeholderData: keepPreviousData,
    retry: false,
    gcTime: 0,
  });

  const rename = useMutation({
    mutationFn: renameHistory,
    onMutate: ({ id, title }) => {
      client.setQueriesData<Pages>({ queryKey: scope }, (data) =>
        mapRows(data, (rows) =>
          rows.map((row) => (row.id === id ? { ...row, title } : row)),
        ),
      );
      setNotice('');
    },
    onError: () => {
      setNotice(t.renameFailed);
      void client.invalidateQueries({ queryKey: scope });
    },
  });
  const deletion = useMutation({
    mutationFn: deleteHistory,
    onMutate: (id) => {
      client.setQueriesData<Pages>({ queryKey: scope }, (data) =>
        mapRows(data, (rows) => rows.filter((row) => row.id !== id)),
      );
    },
    onSuccess: () => setNotice(t.deleted),
    onError: () => setNotice(t.deleteFailed),
    onSettled: () => client.invalidateQueries({ queryKey: scope }),
  });

  const items = history.data?.pages.flatMap((page) => page.items) ?? [];
  const showFilter = !!owner && (items.length > 0 || filter !== null);
  const complete = history.isSuccess && !history.hasNextPage && !term;

  function clearFilter() {
    setFilter('');
    filterInput.current?.focus();
  }
  function startNew() {
    onStart();
    void navigate('/');
  }

  return (
    <article className="search-history" aria-busy={history.isFetching}>
      <header className="page-bar history-bar">
        <div className="page-title">
          <small className="page-eyebrow">{t.collection}</small>
          <h1>{t.title}</h1>
          {complete && items.length > 0 && (
            <p aria-live="polite">{conversationCount(items.length, locale)}</p>
          )}
        </div>
        <div className="history-tools">
          <button
            className="button button-primary history-new"
            type="button"
            onClick={startNew}
          >
            <Glyph name="plus" />
            <span>{t.newSearch}</span>
          </button>
          <Link className="button" to="/saved-searches/alerts">
            <Glyph name="bell" />
            {locale === 'sk' ? 'Uložené vyhľadávania' : 'Saved searches'}
          </Link>
        </div>
      </header>
      <div className="history-panel">
        {showFilter && (
          <div className="input input-shell history-filter">
            <Glyph name="search" />
            <input
              ref={filterInput}
              type="search"
              aria-label={t.filter}
              placeholder={t.filter}
              value={filter ?? ''}
              maxLength={120}
              autoComplete="off"
              enterKeyHint="search"
              onChange={(event) => setFilter(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Escape' && filter) {
                  event.preventDefault();
                  setFilter('');
                }
              }}
            />
            {filter ? (
              <button
                type="button"
                className="icon-button history-clear"
                aria-label={t.clearSearch}
                onClick={clearFilter}
              >
                <Glyph name="close" />
              </button>
            ) : (
              <kbd aria-hidden="true">Ctrl K</kbd>
            )}
          </div>
        )}
        {notice && (
          <p
            className="inline-notice"
            data-tone={notice === t.deleted ? undefined : 'error'}
            role={notice === t.deleted ? 'status' : 'alert'}
          >
            {notice}
          </p>
        )}

        {owner && history.isPending ? (
          <ul className="history-skeleton" aria-label={t.loading} role="status">
            {Array.from({ length: 6 }, (_, index) => (
              <li key={index} className="skeleton" />
            ))}
          </ul>
        ) : history.isError && !items.length ? (
          <div className="empty-state">
            <p role="alert">{t.failure}</p>
            <button
              className="button button-primary"
              type="button"
              onClick={() => void history.refetch()}
            >
              {t.retry}
            </button>
          </div>
        ) : items.length ? (
          <div className="history-groups">
            {groupHistory(items, locale).map((group) => (
              <section key={group.key} aria-labelledby={'history-' + group.key}>
                <h2 id={'history-' + group.key}>{group.label}</h2>
                <ul>
                  {group.rows.map((entry) => (
                    <HistoryRow
                      key={entry.id}
                      entry={entry}
                      term={term}
                      locale={locale}
                      t={t}
                      editing={editing === entry.id}
                      onEdit={() => setEditing(entry.id)}
                      onRename={(title) => {
                        setEditing(null);
                        if (title && title !== entry.title)
                          rename.mutate({ id: entry.id, title });
                      }}
                      onCancel={() => setEditing(null)}
                      onDelete={() => setPendingDelete(entry)}
                    />
                  ))}
                </ul>
              </section>
            ))}
            {history.isFetchNextPageError && <p role="alert">{t.failure}</p>}
            {history.hasNextPage && (
              <button
                className="button history-more"
                type="button"
                disabled={history.isFetchingNextPage}
                onClick={() => void history.fetchNextPage()}
              >
                {t.older}
              </button>
            )}
          </div>
        ) : (
          <div className="empty-state">
            <span className="empty-state-icon" aria-hidden="true">
              <Glyph name={term ? 'search' : 'chat'} />
            </span>
            <h2>{term ? t.none : t.first}</h2>
            <p>{term ? t.unmatched(term) : t.description}</p>
            <button
              className="button button-primary"
              type="button"
              onClick={term ? clearFilter : onStart}
            >
              {term ? t.clear : t.start}
            </button>
          </div>
        )}
      </div>
      {pendingDelete && (
        <ConfirmDelete
          entry={pendingDelete}
          t={t}
          onClose={() => setPendingDelete(null)}
          onConfirm={() => {
            deletion.mutate(pendingDelete.id);
            setPendingDelete(null);
          }}
        />
      )}
    </article>
  );
}

function HistoryRow({
  entry,
  term,
  locale,
  t,
  editing,
  onEdit,
  onRename,
  onCancel,
  onDelete,
}: {
  entry: SearchHistoryEntry;
  term: string;
  locale: Locale;
  t: Copy;
  editing: boolean;
  onEdit: () => void;
  onRename: (title: string) => void;
  onCancel: () => void;
  onDelete: () => void;
}) {
  const [menu, setMenu] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const link = useRef<HTMLAnchorElement>(null);
  const wasEditing = useRef(false);
  // Enter or Escape unmount the field, which may also blur it: act once.
  const settled = useRef(false);
  function commit(value: string) {
    if (settled.current) return;
    settled.current = true;
    onRename(value.replace(/\s+/g, ' ').trim());
  }
  function cancel() {
    settled.current = true;
    onCancel();
  }

  useEffect(() => {
    if (editing) {
      settled.current = false;
      field.current?.focus();
      field.current?.select();
    } else if (wasEditing.current) link.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  let body: ReactNode;
  if (editing) {
    body = (
      <form
        className="history-rename"
        onSubmit={(event) => {
          event.preventDefault();
          commit(field.current?.value ?? '');
        }}
      >
        <Glyph name="rename" />
        <input
          ref={field}
          aria-label={t.renameLabel}
          defaultValue={entry.title}
          maxLength={120}
          onBlur={(event) => commit(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Escape') {
              event.preventDefault();
              cancel();
            }
          }}
        />
      </form>
    );
  } else {
    body = (
      <Link
        ref={link}
        className="history-link"
        to={conversationLink(entry.id)}
        title={entry.title}
        onKeyDown={(event) => {
          if (event.key === 'F2') {
            event.preventDefault();
            onEdit();
          } else if (event.key === 'Delete') {
            event.preventDefault();
            onDelete();
          }
        }}
      >
        <span className="history-title">
          <Highlight text={entry.title} term={term} />
        </span>
        <time
          dateTime={entry.updated_at}
          title={fullTime(entry.updated_at, locale)}
        >
          {shortTime(entry.updated_at, locale)}
        </time>
      </Link>
    );
  }

  return (
    <li className="history-row" data-active={menu || editing || undefined}>
      {body}
      {!editing && (
        <div className="history-actions">
          <MenuButton
            className="icon-button history-menu-button"
            label={t.more + ' · ' + entry.title}
            menuLabel={t.more}
            icon={<Glyph name="more" />}
            onOpenChange={setMenu}
          >
            {(close) => (
              <>
                <Link
                  role="menuitem"
                  tabIndex={-1}
                  to={conversationLink(entry.id)}
                >
                  <Glyph name="open" />
                  {t.open}
                </Link>
                <button
                  role="menuitem"
                  tabIndex={-1}
                  type="button"
                  onClick={() => {
                    close();
                    onEdit();
                  }}
                >
                  <Glyph name="rename" />
                  {t.rename}
                  <kbd aria-hidden="true">F2</kbd>
                </button>
                <hr />
                <button
                  role="menuitem"
                  tabIndex={-1}
                  type="button"
                  data-danger
                  onClick={() => {
                    close();
                    onDelete();
                  }}
                >
                  <Glyph name="remove" />
                  {t.remove}
                </button>
              </>
            )}
          </MenuButton>
        </div>
      )}
    </li>
  );
}

function ConfirmDelete({
  entry,
  t,
  onClose,
  onConfirm,
}: {
  entry: SearchHistoryEntry;
  t: Copy;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog
      onClose={onClose}
      labelledBy="history-dialog-title"
      describedBy="history-dialog-body"
    >
      <h2 id="history-dialog-title">{t.confirmTitle}</h2>
      <p id="history-dialog-body">{t.confirmBody(entry.title)}</p>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose} autoFocus>
          {t.cancel}
        </button>
        <button
          type="button"
          className="button button-danger"
          onClick={onConfirm}
        >
          {t.remove}
        </button>
      </div>
    </Dialog>
  );
}
