import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { accountCsrf } from '../../app/api/accounts';
import { useCategories } from '../../app/api/catalog';
import type {
  NotificationPage,
  SavedSearch,
  SavedSearchPage,
  SearchCriteria,
} from '../../app/api/generated';
import type { Locale } from '../../locales';
import { useNotificationPreference } from './notificationPreference';

async function request<T>(
  path: string,
  method = 'GET',
  data?: object,
  headers?: Record<string, string>,
): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    method,
    cache: 'no-store',
    headers: {
      ...(method === 'GET' ? {} : { 'X-CSRF-Token': accountCsrf() }),
      ...(data === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...headers,
    },
    ...(data === undefined ? {} : { body: JSON.stringify(data) }),
  });
  if (!response.ok) throw new Error(String(response.status));
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function SaveSearchButton({
  criteria,
  locale,
  offerAlert = false,
}: {
  criteria: SearchCriteria;
  locale: Locale;
  offerAlert?: boolean;
}) {
  const sk = locale === 'sk';
  const client = useQueryClient();
  const [key] = useState(() => crypto.randomUUID());
  const save = useMutation({
    mutationFn: () =>
      request<SavedSearch>(
        'saved-searches',
        'POST',
        { criteria, explicit_confirmation: true },
        { 'Idempotency-Key': key },
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['saved-searches'] }),
  });
  if (offerAlert) {
    return (
      <div>
        {save.isSuccess ? (
          <p role="status">
            {sk ? 'Upozornenia sú zapnuté.' : 'Alerts are on.'}{' '}
            <Link to="/saved-searches/alerts">
              {sk ? 'Otvoriť schránku' : 'Open inbox'}
            </Link>
          </p>
        ) : (
          <>
            <p>
              {sk
                ? 'Keď sa objaví zodpovedajúca ponuka, pošleme ti upozornenie do schránky KAPO.'
                : 'When a matching listing appears, we’ll send an alert to your KAPO inbox.'}
            </p>
            <button
              type="button"
              onClick={() => save.mutate()}
              disabled={save.isPending}
            >
              {sk ? 'Áno, upozorni ma' : 'Yes, notify me'}
            </button>
            {save.isError && (
              <p role="alert">
                {sk
                  ? 'Upozornenia sa nepodarilo zapnúť. Skús znova.'
                  : 'Could not turn on alerts. Try again.'}
              </p>
            )}
          </>
        )}
      </div>
    );
  }
  return (
    <details>
      <summary>
        {sk ? 'Sledovať toto vyhľadávanie' : 'Watch this search'}
      </summary>
      <p>
        {sk
          ? 'Upozorníme ťa na nové zodpovedajúce ponuky.'
          : 'You’ll get alerts for new matching listings.'}
      </p>
      <CriteriaSummary criteria={criteria} locale={locale} />
      <button
        type="button"
        onClick={() => save.mutate()}
        disabled={save.isPending || save.isSuccess}
      >
        {sk ? 'Potvrdiť uloženie' : 'Confirm saved search'}
      </button>
      {save.isSuccess && (
        <p role="status">{sk ? 'Vyhľadávanie uložené.' : 'Search saved.'}</p>
      )}
      {save.isError && (
        <p role="status">
          {sk
            ? 'Vyhľadávanie sa nepodarilo uložiť.'
            : 'Could not save the search.'}
        </p>
      )}
    </details>
  );
}

export function CriteriaSummary({
  criteria,
  locale,
}: {
  criteria: SearchCriteria;
  locale: Locale;
}) {
  const sk = locale === 'sk';
  const categories = useCategories();
  const category = categories.data?.find(
    (row) => row.id === criteria.category_id,
  );
  return (
    <ul>
      {criteria.query && <li>{criteria.query}</li>}
      {criteria.category_id && (
        <li>{category?.labels[locale] ?? criteria.category_id}</li>
      )}
      {criteria.min_cents !== undefined && (
        <li>
          {sk ? 'Od' : 'From'} €{criteria.min_cents / 100}
        </li>
      )}
      {criteria.max_cents !== undefined && (
        <li>
          {sk ? 'Najviac' : 'Up to'} €{criteria.max_cents / 100}
        </li>
      )}
      {criteria.published_within_days !== undefined && (
        <li>
          {criteria.published_within_days === 1
            ? sk
              ? 'Pridané za posledný deň'
              : 'Added in the last day'
            : sk
              ? `Pridané za posledných ${criteria.published_within_days} dní`
              : `Added in the last ${criteria.published_within_days} days`}
        </li>
      )}
      {criteria.geography && <li>{criteria.geography}</li>}
      {criteria.brand && <li>{criteria.brand}</li>}
      {criteria.color && <li>{criteria.color}</li>}
      {criteria.condition.length > 0 && (
        <li>
          {criteria.condition
            .map((item) =>
              item === 'new' ? (sk ? 'nové' : 'new') : sk ? 'použité' : 'used',
            )
            .join(', ')}
        </li>
      )}
      {criteria.fulfillment.length > 0 && (
        <li>
          {criteria.fulfillment
            .map(
              (item) =>
                ({
                  shipping: sk ? 's doručením' : 'shipping',
                  pickup: sk ? 'osobný odber' : 'pickup',
                  no_shipping: sk ? 'bez doručenia' : 'no shipping',
                  no_pickup: sk ? 'bez osobného odberu' : 'no pickup',
                })[item] ?? item,
            )
            .join(', ')}
        </li>
      )}
      {Object.entries(criteria.attributes).map(([key, value]) => (
        <li key={key}>
          {key} {String(value)}
        </li>
      ))}
    </ul>
  );
}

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
            type="number"
            min="0"
            step="1"
            value={maximum}
            onChange={(event) => setMaximum(event.target.value)}
          />
        </label>
        <button type="submit" disabled={busy}>
          {sk ? 'Uložiť cenu' : 'Save price'}
        </button>
      </form>
      <button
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
      <button type="button" disabled={busy} onClick={() => change(null)}>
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
      <h1>{sk ? 'Moje vyhľadávania' : 'My searches'}</h1>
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
        <button type="button" onClick={() => setCursor(list.data!.next_cursor)}>
          {sk ? 'Ďalšia strana' : 'Next page'}
        </button>
      )}
      {cursor && (
        <button type="button" onClick={() => setCursor(null)}>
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
          type="button"
          onClick={() => setNoticeCursor(inbox.data!.next_cursor)}
        >
          {sk ? 'Ďalšia strana' : 'Next page'}
        </button>
      )}
      {noticeCursor && (
        <button type="button" onClick={() => setNoticeCursor(null)}>
          {sk ? 'Prvá strana' : 'First page'}
        </button>
      )}
    </section>
  );
}
