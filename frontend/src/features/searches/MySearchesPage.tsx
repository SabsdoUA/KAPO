import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type {
  NotificationPage,
  SavedSearch,
  SavedSearchPage,
} from '../../app/api/generated';
import type { Locale } from '../../locales';
import { useNotificationPreference } from './notificationPreference';
import { request, CriteriaSummary } from './SaveSearchButton';

function Monitor({
  monitor,
  locale,
  busy,
  change,
}: {
  monitor: SavedSearch;
  locale: Locale;
  busy: boolean;
  change: (patch: object | null) => void;
}) {
  const sk = locale === 'sk';
  const [maximum, setMaximum] = useState(
    monitor.criteria.max_cents?.toString() ?? '',
  );
  return (
    <article>
      <h2>
        {monitor.criteria.query ??
          (sk ? 'Uložené vyhľadávanie' : 'Saved search')}
      </h2>
      <p>
        {monitor.state === 'active'
          ? sk
            ? 'Aktívne'
            : 'Active'
          : sk
            ? 'Pozastavené'
            : 'Paused'}
      </p>
      <CriteriaSummary criteria={monitor.criteria} locale={locale} />
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const criteria = { ...monitor.criteria };
          if (maximum === '') delete criteria.max_cents;
          else criteria.max_cents = Number(maximum);
          change({ criteria });
        }}
      >
        <label>
          {sk ? 'Maximálna cena v centoch' : 'Maximum price in cents'}
          <input
            className="input"
            type="number"
            min="0"
            step="1"
            value={maximum}
            onChange={(event) => setMaximum(event.target.value)}
          />
        </label>
        <button
          className="button button-sm button-primary"
          type="submit"
          disabled={busy}
        >
          {sk ? 'Uložiť cenu' : 'Save price'}
        </button>
      </form>
      <button
        className="button button-sm"
        type="button"
        disabled={busy}
        onClick={() =>
          change({ state: monitor.state === 'active' ? 'paused' : 'active' })
        }
      >
        {monitor.state === 'active'
          ? sk
            ? 'Pozastaviť'
            : 'Pause'
          : sk
            ? 'Obnoviť'
            : 'Resume'}
      </button>
      <button
        className="button button-sm"
        type="button"
        disabled={busy}
        onClick={() => change(null)}
      >
        {sk ? 'Odstrániť' : 'Delete'}
      </button>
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
  const { preference, update } = useNotificationPreference(owner);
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
  return (
    <section className="catalog">
      <header className="page-bar">
        <div className="page-title">
          <h1>{sk ? 'Moje vyhľadávania' : 'My searches'}</h1>
        </div>
      </header>
      {(list.isPending || inbox.isPending || preference.isPending) && (
        <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>
      )}
      {(list.isError ||
        inbox.isError ||
        preference.isError ||
        mutate.isError ||
        update.isError) && (
        <p role="status">
          {sk
            ? 'Zmeny sa nepodarilo načítať alebo uložiť.'
            : 'Could not load or save the latest changes.'}
        </p>
      )}
      {list.data?.items.length === 0 && (
        <p>
          {sk
            ? 'Zatiaľ nemáš uložené vyhľadávania.'
            : 'You have no saved searches yet.'}
        </p>
      )}
      {list.data?.items.map((monitor) => (
        <Monitor
          key={monitor.id + ':' + monitor.version}
          monitor={monitor}
          locale={locale}
          busy={mutate.isPending}
          change={(data) =>
            mutate.mutate({
              path: 'saved-searches/' + monitor.id,
              method: data ? 'PATCH' : 'DELETE',
              ...(data ? { data, version: monitor.version } : {}),
            })
          }
        />
      ))}
      {list.data?.next_cursor && (
        <button
          className="button button-sm"
          type="button"
          onClick={() => setCursor(list.data!.next_cursor)}
        >
          {sk ? 'Ďalšia strana' : 'Next page'}
        </button>
      )}
      {cursor && (
        <button
          className="button button-sm"
          type="button"
          onClick={() => setCursor(null)}
        >
          {sk ? 'Prvá strana' : 'First page'}
        </button>
      )}
      <h2>{sk ? 'Upozornenia' : 'Notifications'}</h2>
      {preference.data && (
        <label>
          <input
            type="checkbox"
            checked={preference.data.saved_search_email_enabled}
            disabled={update.isPending}
            onChange={(event) => update.mutate(event.target.checked)}
          />
          {sk ? 'Posielať zhody aj e-mailom' : 'Email me new matches'}
        </label>
      )}
      {inbox.data?.items.length === 0 && (
        <p>
          {sk ? 'Zatiaľ nemáš upozornenia.' : 'You have no notifications yet.'}
        </p>
      )}
      {inbox.data?.items.map((notice) => (
        <p key={notice.id}>
          <Link to={'/listings/' + notice.subject_ref}>{notice.message}</Link>{' '}
          {!notice.read_at && (
            <button
              className="button button-sm"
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
    </section>
  );
}
