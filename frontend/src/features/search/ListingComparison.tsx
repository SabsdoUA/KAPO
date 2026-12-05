import { useEffect, useRef, useState } from 'react';
import type { Comparison, ListingSummary } from '../../app/api/generated';
import { price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import { compareListings } from './SearchSessionProvider';

export function ListingComparison({
  listings,
  locale,
}: {
  listings: ListingSummary[];
  locale: Locale;
}) {
  const [ids, setIds] = useState<string[]>([]);
  const [facts, setFacts] = useState<Comparison[]>([]);
  const [status, setStatus] = useState<'loading' | 'error' | null>(null);
  const request = useRef<AbortController>(null);
  const sk = locale === 'sk';

  useEffect(() => () => request.current?.abort(), []);

  async function load() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setStatus('loading');
    try {
      const result = await compareListings(
        listings.length === 1 ? [listings[0]!.id] : ids,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setFacts(result.items);
      setStatus(null);
    } catch {
      if (!controller.signal.aborted) setStatus('error');
    }
  }

  function toggle(id: string) {
    request.current?.abort();
    setStatus(null);
    setFacts([]);
    setIds((previous) =>
      previous.includes(id)
        ? previous.filter((selected) => selected !== id)
        : [...previous, id],
    );
  }

  const names: Record<string, string> = {
    price_cents: sk ? 'Cena' : 'Price',
    condition: sk ? 'Stav' : 'Condition',
    color: sk ? 'Farba' : 'Color',
    brand: sk ? 'Značka' : 'Brand',
    shipping: sk ? 'Doručenie' : 'Shipping',
    pickup: sk ? 'Osobný odber' : 'Pickup',
  };
  function display(field: string, value: unknown) {
    if (typeof value === 'boolean')
      return value ? (sk ? 'Áno' : 'Yes') : sk ? 'Nie' : 'No';
    if (field === 'price_cents' && typeof value === 'number')
      return price(value, locale);
    if (value === 'new' && field === 'condition') return sk ? 'Nové' : 'New';
    if (value === 'used' && field === 'condition')
      return sk ? 'Použité' : 'Used';
    return String(value);
  }

  return (
    <details>
      <summary>
        {listings.length === 1
          ? sk
            ? 'Overené údaje'
            : 'Verified facts'
          : sk
            ? 'Porovnať ponuky'
            : 'Compare listings'}
      </summary>
      {listings.length > 1 && (
        <fieldset>
          <legend>
            {sk ? 'Vyber 2 až 4 ponuky' : 'Choose 2 to 4 listings'}
          </legend>
          {listings.map((item) => (
            <label key={item.id}>
              <input
                type="checkbox"
                checked={ids.includes(item.id)}
                disabled={ids.length === 4 && !ids.includes(item.id)}
                onChange={() => toggle(item.id)}
              />
              {item.title}
            </label>
          ))}
        </fieldset>
      )}
      <button
        className="button button-sm"
        type="button"
        disabled={
          status === 'loading' || (listings.length > 1 && ids.length < 2)
        }
        onClick={() => void load()}
      >
        {sk ? 'Načítať údaje' : 'Load verified facts'}
      </button>
      {status === 'loading' && (
        <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>
      )}
      {status === 'error' && (
        <p role="status">
          {sk
            ? 'Údaje sa nepodarilo načítať.'
            : 'Could not load listing facts.'}
        </p>
      )}
      {facts.map((row) => (
        <section key={row.listing_id}>
          <h3>{listings.find((item) => item.id === row.listing_id)?.title}</h3>
          <dl>
            {[
              ...Object.entries(row.facts),
              ...row.unknown_fields.map((name) => [name, null] as const),
            ].map(([field, value]) => (
              <div key={field}>
                <dt>{names[field] ?? field.replace(/^attributes\./, '')}</dt>
                <dd>
                  {value === null
                    ? sk
                      ? 'Neznáme'
                      : 'Unknown'
                    : display(field, value)}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </details>
  );
}
