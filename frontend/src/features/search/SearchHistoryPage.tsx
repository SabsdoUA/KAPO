import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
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
    filter: 'Hľadať v histórii…',
    clearSearch: 'Vymazať hľadanie',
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
    older: 'Načítať staršie',
  },
  en: {
    collection: 'My collection',
    title: 'My searches',
    newSearch: 'New search',
    filter: 'Search history…',
    clearSearch: 'Clear search',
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
    older: 'Load older',
  },
};
type Copy = (typeof copy)[Locale];

const conversationLink = (id: string) =>
  '/?conversation=' + encodeURIComponent(id);

/* 16px line icons drawn with currentColor so they follow both themes. */
const paths = {
  search: (
    <>
      <circle cx="7.25" cy="7.25" r="4.75" />
      <path d="m10.75 10.75 3.5 3.5" />
    </>
  ),
  close: <path d="m4.5 4.5 7 7m0-7-7 7" />,
  plus: <path d="M8 3.25v9.5M3.25 8h9.5" />,
  more: (
    <>
      <circle cx="3.5" cy="8" r=".9" fill="currentColor" />
      <circle cx="8" cy="8" r=".9" fill="currentColor" />
      <circle cx="12.5" cy="8" r=".9" fill="currentColor" />
    </>
  ),
  open: (
    <path d="M9.5 3.25h3.25V6.5M12.5 3.5 7.75 8.25M11.5 9.5v2.75a.5.5 0 0 1-.5.5H3.75a.5.5 0 0 1-.5-.5V5a.5.5 0 0 1 .5-.5H6.5" />
  ),
  rename: (
    <path d="M10.25 3.25 12.75 5.75 6 12.5l-3 .5.5-3zM8.75 4.75l2.5 2.5" />
  ),
  remove: (
    <path d="M3 4.5h10M6.5 4.5V3.25h3V4.5M4.5 4.5l.6 8.1a.5.5 0 0 0 .5.4h4.8a.5.5 0 0 0 .5-.4l.6-8.1M6.75 7v3.75M9.25 7v3.75" />
  ),
  chat: (
    <path d="M3 4.25A1.25 1.25 0 0 1 4.25 3h7.5A1.25 1.25 0 0 1 13 4.25v5.5A1.25 1.25 0 0 1 11.75 11H7l-3 2.25V11h.25A1.25 1.25 0 0 1 3 9.75z" />
  ),
};
function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      className="history-icon"
      viewBox="0 0 16 16"
      aria-hidden="true"
      focusable="false"
    >
      {paths[name]}
    </svg>
  );
}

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
      <header className="history-bar">
        <div className="history-heading">
          <small>{t.collection}</small>
          <h1>{t.title}</h1>
          {complete && items.length > 0 && (
            <p aria-live="polite">{conversationCount(items.length, locale)}</p>
          )}
        </div>
        <button className="history-new" type="button" onClick={startNew}>
          <Icon name="plus" />
          <span>{t.newSearch}</span>
        </button>
        {showFilter && (
          <label className="history-filter">
            <Icon name="search" />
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
                className="history-clear"
                aria-label={t.clearSearch}
                onClick={clearFilter}
              >
                <Icon name="close" />
              </button>
            ) : (
              <kbd aria-hidden="true">Ctrl K</kbd>
            )}
          </label>
        )}
      </header>

      {notice && (
        <p
          className="history-notice"
          role={notice === t.deleted ? 'status' : 'alert'}
        >
          {notice}
        </p>
      )}

      {owner && history.isPending ? (
        <ul className="history-skeleton" aria-label={t.loading} role="status">
          {Array.from({ length: 6 }, (_, index) => (
            <li key={index} />
          ))}
        </ul>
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
              className="history-more"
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
            <Icon name={term ? 'search' : 'chat'} />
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
  const [above, setAbove] = useState(false);
  const row = useRef<HTMLLIElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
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

  useLayoutEffect(() => {
    if (!menu) return;
    const bounds = trigger.current?.getBoundingClientRect();
    setAbove(!!bounds && window.innerHeight - bounds.bottom < 150);
    list.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    function outside(event: PointerEvent) {
      if (!row.current?.contains(event.target as Node)) setMenu(false);
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [menu]);

  useEffect(() => {
    if (editing) {
      settled.current = false;
      field.current?.focus();
      field.current?.select();
    } else if (wasEditing.current) link.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  function choose(action: () => void) {
    setMenu(false);
    action();
  }
  function onMenuKey(event: KeyboardEvent<HTMLDivElement>) {
    const options = [
      ...(list.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ??
        []),
    ];
    const index = options.indexOf(document.activeElement as HTMLElement);
    const move = (to: number) =>
      options[(to + options.length) % options.length]?.focus();
    if (event.key === 'ArrowDown') move(index + 1);
    else if (event.key === 'ArrowUp') move(index - 1);
    else if (event.key === 'Home') move(0);
    else if (event.key === 'End') move(options.length - 1);
    else if (event.key === 'Escape' || event.key === 'Tab') {
      setMenu(false);
      if (event.key === 'Escape') trigger.current?.focus();
      return;
    } else return;
    event.preventDefault();
  }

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
        <Icon name="rename" />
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
    <li
      ref={row}
      className="history-row"
      data-active={menu || editing || undefined}
    >
      {body}
      {!editing && (
        <div className="history-actions">
          <button
            ref={trigger}
            type="button"
            className="history-menu-button"
            aria-label={t.more + ' · ' + entry.title}
            aria-haspopup="menu"
            aria-expanded={menu}
            onClick={() => setMenu((open) => !open)}
          >
            <Icon name="more" />
          </button>
          {menu && (
            <div
              ref={list}
              role="menu"
              aria-label={t.more}
              className={'history-menu' + (above ? ' history-menu-above' : '')}
              onKeyDown={onMenuKey}
            >
              <Link
                role="menuitem"
                tabIndex={-1}
                to={conversationLink(entry.id)}
                onClick={() => setMenu(false)}
              >
                <Icon name="open" />
                {t.open}
              </Link>
              <button
                role="menuitem"
                tabIndex={-1}
                type="button"
                onClick={() => choose(onEdit)}
              >
                <Icon name="rename" />
                {t.rename}
                <kbd aria-hidden="true">F2</kbd>
              </button>
              <hr />
              <button
                role="menuitem"
                tabIndex={-1}
                type="button"
                className="history-danger"
                onClick={() => choose(onDelete)}
              >
                <Icon name="remove" />
                {t.remove}
              </button>
            </div>
          )}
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
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  useEffect(() => {
    opener.current = document.activeElement;
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    return () => {
      if (opener.current instanceof HTMLElement && opener.current.isConnected)
        opener.current.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      className="history-dialog"
      aria-labelledby="history-dialog-title"
      aria-describedby="history-dialog-body"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onClose();
      }}
    >
      <h2 id="history-dialog-title">{t.confirmTitle}</h2>
      <p id="history-dialog-body">{t.confirmBody(entry.title)}</p>
      <div>
        <button
          type="button"
          className="history-secondary"
          onClick={onClose}
          autoFocus
        >
          {t.cancel}
        </button>
        <button
          type="button"
          className="history-destructive"
          onClick={onConfirm}
        >
          {t.remove}
        </button>
      </div>
    </dialog>
  );
}
