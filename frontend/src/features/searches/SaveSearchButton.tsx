/* The "watch this search" control shown with search results, and the
   request helper and criteria summary it shares with the alerts page. */
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { accountCsrf } from '../../app/api/accounts';
import { useCategories } from '../../app/api/catalog';
import type { SavedSearch, SearchCriteria } from '../../app/api/generated';
import type { Locale } from '../../locales';

export async function request<T>(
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
        { criteria, explicit_confirmation: true, channels: ['kapo'] },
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
              className="button button-sm"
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
    <details className="watch-search">
      <summary>
        <span>{sk ? 'Sledovať toto vyhľadávanie' : 'Watch this search'}</span>
      </summary>
      <div className="watch-search-body">
        <p>
          {sk
            ? 'Upozorníme ťa na nové zodpovedajúce ponuky.'
            : 'You’ll get alerts for new matching listings.'}
        </p>
        <CriteriaSummary criteria={criteria} locale={locale} />
        <div className="watch-search-save">
          {!save.isSuccess && (
            <button
              className="button button-sm"
              type="button"
              onClick={() => save.mutate()}
              disabled={save.isPending}
            >
              {save.isPending
                ? sk
                  ? 'Ukladám…'
                  : 'Saving…'
                : sk
                  ? 'Potvrdiť uloženie'
                  : 'Confirm saved search'}
            </button>
          )}
          <p role="status">
            {save.isPending && (
              <span className="sr-only">{sk ? 'Ukladám…' : 'Saving…'}</span>
            )}
            {save.isSuccess && (sk ? 'Vyhľadávanie uložené.' : 'Search saved.')}
          </p>
          {save.isError && (
            <p role="alert">
              {sk
                ? 'Vyhľadávanie sa nepodarilo uložiť.'
                : 'Could not save the search.'}
            </p>
          )}
        </div>
      </div>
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
