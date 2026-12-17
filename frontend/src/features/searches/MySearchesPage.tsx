import { PagePending } from '../../components/primitives';
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type {
  Account,
  NotificationPage,
  SavedSearch,
  SavedSearchPage,
} from '../../app/api/generated';
import type { Locale } from '../../locales';
import { useNotificationPreference } from './notificationPreference';
import { request, CriteriaSummary } from './SaveSearchButton';

import { Glyph } from '../../components/Glyph';
import { WatchForm, Thumbnail } from './WatchForm';
import './watches.css';

function Monitor({
  monitor,
  locale,
  busy,
  change,
  edit,
  emailDefault,
  saved,
  failed,
}: {
  monitor: SavedSearch;
  locale: Locale;
  busy: boolean;
  change: (patch: object | null) => void;
  edit: () => void;
  emailDefault: boolean | undefined;
  saved: boolean;
  failed: boolean;
}) {
  const sk = locale === 'sk';
  const [confirm, setConfirm] = useState(false);
  const active = monitor.state === 'active';
  const {
    query,
    min_cents: min,
    max_cents: max,
    ...filters
  } = monitor.criteria;
  const money = new Intl.NumberFormat(sk ? 'sk-SK' : 'en-IE', {
    style: 'currency',
    currency: 'EUR',
  });
  const price = (n: number) => money.format(n / 100);
  const budget =
    min !== undefined && max !== undefined
      ? price(min) + ' – ' + price(max)
      : min !== undefined
        ? (sk ? 'Od ' : 'From ') + price(min)
        : max !== undefined
          ? (sk ? 'Do ' : 'Up to ') + price(max)
          : sk
            ? 'Bez cenového limitu'
            : 'No price limit';
  return (
    <article className="watch-card">
      <div className="watch-line">
        {monitor.reference_image && (
          <Thumbnail image={monitor.reference_image} locale={locale} />
        )}
        <h3>{query || (sk ? 'Uložené vyhľadávanie' : 'Saved search')}</h3>
        <span className={active ? 'watch-state active' : 'watch-state'}>
          {active ? (sk ? 'Aktívne' : 'Active') : sk ? 'Pozastavené' : 'Paused'}
        </span>
      </div>
      <CriteriaSummary criteria={filters} locale={locale} />
      {monitor.image_term && (
        <p>
          {sk ? 'Rozpoznané na fotke' : 'Detected in image'} ·{' '}
          {monitor.image_term}
        </p>
      )}
      <div className="watch-meta">
        <strong>{budget}</strong>
        {(!monitor.channels || monitor.channels.includes('kapo')) && (
          <span>{sk ? 'Na KAPO' : 'On KAPO'}</span>
        )}
        {(monitor.channels?.includes('email') ?? emailDefault) && (
          <span>{sk ? 'E-mailom' : 'By email'}</span>
        )}
      </div>
      {active && !monitor.has_matches && (
        <p>
          {sk
            ? 'Keď sa objaví zodpovedajúca ponuka, upozorníme ťa.'
            : 'We’ll notify you when a matching listing appears.'}
        </p>
      )}
      {failed && (
        <p role="alert">
          {sk
            ? 'Zmena zlyhala. Skús to znova.'
            : 'Change failed. Please try again.'}
        </p>
      )}
      <div className="watch-actions">
        {confirm ? (
          <>
            <strong>
              {sk ? 'Odstrániť vyhľadávanie?' : 'Delete this search?'}
            </strong>
            <button
              className="button"
              disabled={busy}
              onClick={() => setConfirm(false)}
            >
              {sk ? 'Zrušiť' : 'Cancel'}
            </button>
            <button
              className="button button-primary"
              disabled={busy}
              onClick={() => change(null)}
            >
              {sk ? 'Odstrániť' : 'Delete'}
            </button>
          </>
        ) : (
          <>
            <button
              className="button"
              disabled={
                busy || (!monitor.channels && emailDefault === undefined)
              }
              onClick={edit}
            >
              <Glyph name="edit" />
              {sk ? 'Upraviť' : 'Edit'}
            </button>
            <button
              className="button"
              disabled={busy}
              onClick={() => change({ state: active ? 'paused' : 'active' })}
            >
              {active
                ? sk
                  ? 'Pozastaviť'
                  : 'Pause'
                : sk
                  ? 'Obnoviť'
                  : 'Resume'}
            </button>
            <button
              className="button"
              disabled={busy}
              onClick={() => setConfirm(true)}
            >
              <Glyph name="remove" />
              {sk ? 'Odstrániť' : 'Delete'}
            </button>
            {saved && (
              <span className="watch-saved" role="status">
                <Glyph name="check" />
                {sk ? 'Vyhľadávanie uložené.' : 'Search saved.'}
              </span>
            )}
          </>
        )}
      </div>
    </article>
  );
}
export function MySearchesPage({
  locale,
  owner,
}: {
  locale: Locale;
  owner: string;
}) {
  const sk = locale === 'sk';
  const client = useQueryClient();
  const listKey = ['saved-searches', owner];
  const inboxKey = ['match-inbox', owner, locale];
  const [editor, setEditor] = useState<SavedSearch | 'new' | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const account = useQuery({
    queryKey: ['watch-owner', owner],
    queryFn: () => request<Account>('me'),
  });
  const { preference } = useNotificationPreference(owner);
  const [cursor, setCursor] = useState<string | null>(null);
  const [noticeCursor, setNoticeCursor] = useState<string | null>(null);
  const list = useQuery({
    queryKey: [...listKey, cursor],
    queryFn: () =>
      request<SavedSearchPage>(
        'saved-searches' +
          (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''),
      ),
  });
  const inbox = useQuery({
    refetchInterval: noticeCursor ? false : 30000,
    queryKey: [...inboxKey, noticeCursor],
    queryFn: () =>
      request<NotificationPage>(
        'notifications' +
          (noticeCursor ? '?cursor=' + encodeURIComponent(noticeCursor) : ''),
        'GET',
        undefined,
        { 'Accept-Language': locale },
      ),
  });
  const mutate = useMutation({
    mutationFn: ({
      path,
      method,
      data,
      version,
    }: {
      path: string;
      method: string;
      data?: object;
      version?: number;
    }) =>
      request(
        path,
        method,
        data,
        version === undefined ? undefined : { 'If-Match': String(version) },
      ),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: listKey }),
        client.invalidateQueries({ queryKey: inboxKey }),
      ]),
  });

  const create = () => {
    setSavedId(null);
    setEditor('new');
  };
  const emailDefault = preference.data?.saved_search_email_enabled;
  const form = editor && (
    <WatchForm
      locale={locale}
      {...(editor === 'new' ? {} : { existing: editor })}
      emailDefault={!!emailDefault}
      canEmail={
        account.data?.status === 'active' && !!account.data.email_verified_at
      }
      close={(ok) => {
        if (ok) {
          if (editor === 'new') setCursor(null);
          void client.invalidateQueries({ queryKey: listKey });
        }
        setEditor(null);
        // A new search shows up as its own card; only edits need the message.
        setSavedId(ok && editor !== 'new' ? editor.id : null);
      }}
    />
  );
  return (
    <section className="watches">
      <header className="page-bar">
        <div className="page-title">
          <h1>{sk ? 'Moje vyhľadávania' : 'My searches'}</h1>
        </div>
        <button
          className="button button-primary"
          disabled={!!editor}
          onClick={create}
        >
          <Glyph name="plus" />
          {sk ? 'Vytvoriť vyhľadávanie' : 'Create search'}
        </button>
      </header>
      <div className="watch-grid">
        <div className="watch-list">
          {editor === 'new' && form}
          {list.isPending && (
            <PagePending>
              {sk ? 'Načítavam vyhľadávania…' : 'Loading searches…'}
            </PagePending>
          )}
          {(list.isError || preference.isError) && (
            <p role="alert">
              {sk
                ? 'Nepodarilo sa načítať vyhľadávania alebo predvoľby.'
                : 'Could not load searches or preferences.'}{' '}
              <button
                className="button"
                onClick={() => {
                  void list.refetch();
                  void preference.refetch();
                }}
              >
                {sk ? 'Skúsiť znova' : 'Retry'}
              </button>
            </p>
          )}
          {!editor && list.data?.items.length === 0 && (
            <div className="watch-card watch-empty">
              <h2>
                <Glyph name="search" />
                {sk ? 'Čo hľadáš?' : 'What are you looking for?'}
              </h2>
              <p>
                {sk
                  ? 'Vytvor vyhľadávanie a sleduj nové ponuky aj vtedy, keď dnes nič nenájdeš.'
                  : 'Create a search to follow new listings, even if there are no matches today.'}
              </p>
              <button className="text-link" type="button" onClick={create}>
                {sk ? 'Vytvoriť vyhľadávanie' : 'Create a search'}{' '}
                <span aria-hidden="true">→</span>
              </button>
            </div>
          )}
          {list.data?.items.map((monitor) =>
            editor && editor !== 'new' && editor.id === monitor.id ? (
              <div key={monitor.id}>{form}</div>
            ) : (
              <Monitor
                emailDefault={emailDefault}
                saved={savedId === monitor.id}
                failed={
                  mutate.isError &&
                  mutate.variables.path === 'saved-searches/' + monitor.id
                }
                edit={() => {
                  setSavedId(null);
                  setEditor(monitor);
                }}
                key={monitor.id + ':' + monitor.version}
                monitor={monitor}
                locale={locale}
                busy={mutate.isPending || !!editor}
                change={(data) => {
                  setSavedId(null);
                  mutate.mutate({
                    path: 'saved-searches/' + monitor.id,
                    method: data ? 'PATCH' : 'DELETE',
                    ...(data ? { data, version: monitor.version } : {}),
                  });
                }}
              />
            ),
          )}
          {list.data?.next_cursor && (
            <button
              className="button button-sm"
              type="button"
              disabled={!!editor}
              onClick={() => setCursor(list.data!.next_cursor)}
            >
              {sk ? 'Ďalšia strana' : 'Next page'}
            </button>
          )}
          {cursor && (
            <button
              className="button button-sm"
              type="button"
              disabled={!!editor}
              onClick={() => setCursor(null)}
            >
              {sk ? 'Prvá strana' : 'First page'}
            </button>
          )}
        </div>
        <aside className="watch-card watch-inbox">
          <h2>
            <Glyph name="bell" />
            {sk ? 'Prijaté upozornenia' : 'Received alerts'}
          </h2>
          {inbox.isPending && (
            <PagePending>
              {sk ? 'Načítavam upozornenia…' : 'Loading alerts…'}
            </PagePending>
          )}
          {inbox.isError && (
            <p role="alert">
              {sk
                ? 'Upozornenia sa nepodarilo načítať.'
                : 'Could not load alerts.'}{' '}
              <button className="button" onClick={() => void inbox.refetch()}>
                {sk ? 'Skúsiť znova' : 'Retry'}
              </button>
            </p>
          )}
          {inbox.data?.items.length === 0 && (
            <p>
              {sk
                ? 'Zatiaľ žiadne upozornenia. Tu nájdeš nové zhody pre vyhľadávania s upozorneniami na KAPO.'
                : 'No alerts yet. Matches for searches with KAPO alerts will appear here.'}
            </p>
          )}
          {mutate.isError &&
            mutate.variables.path.startsWith('notifications/') && (
              <p role="alert">
                {sk ? 'Označenie zlyhalo.' : 'Could not mark as read.'}
              </p>
            )}
          {inbox.data?.items.map((notice) => (
            <p key={notice.id}>
              <Link to={'/listings/' + notice.subject_ref}>
                {notice.message}
              </Link>{' '}
              {!notice.read_at && (
                <button
                  className="button button-sm"
                  disabled={mutate.isPending}
                  type="button"
                  onClick={() =>
                    mutate.mutate({
                      path: 'notifications/' + notice.id + '/read',
                      method: 'PUT',
                    })
                  }
                >
                  {sk ? 'Označiť ako prečítané' : 'Mark read'}
                </button>
              )}
            </p>
          ))}
          {inbox.data?.next_cursor && (
            <button
              className="button button-sm"
              type="button"
              onClick={() => setNoticeCursor(inbox.data!.next_cursor)}
            >
              {sk ? 'Ďalšia strana' : 'Next page'}
            </button>
          )}
          {noticeCursor && (
            <button
              className="button button-sm"
              type="button"
              onClick={() => setNoticeCursor(null)}
            >
              {sk ? 'Prvá strana' : 'First page'}
            </button>
          )}
        </aside>
      </div>
    </section>
  );
}
