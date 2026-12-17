import { PagePending } from '../../components/primitives';
import { useEffect, useState } from 'react';
import { price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import {
  listOpenDisputes,
  OrderError,
  resolveDispute,
  type OpenDispute,
} from '../orders/api';
import { errorMessage } from '../orders/labels';
import { disputeReasons } from '../orders/ProtectionPanel';
import '../orders/orders.css';

/** Staff queue of open disputes; each resolution is explicit and explained. */
export function DisputeConsole({ lang }: { lang: Locale }) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const [items, setItems] = useState<OpenDispute[]>();
  const [error, setError] = useState('');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    listOpenDisputes(controller.signal)
      .then((value) => setItems(value.items))
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(reason instanceof OrderError ? reason.code : 'NETWORK');
      });
    return () => controller.abort();
  }, []);

  async function resolve(row: OpenDispute, outcome: 'refunded' | 'released') {
    setBusy(row.order_id);
    setError('');
    try {
      const value = await resolveDispute(
        row.order_id,
        outcome,
        (notes[row.order_id] ?? '').trim(),
      );
      setItems(value.items);
    } catch (reason) {
      setError(reason instanceof OrderError ? reason.code : 'NETWORK');
    } finally {
      setBusy('');
    }
  }

  return (
    <section className="checkout">
      <h1>{t('Reklamácie', 'Disputes')}</h1>
      {error && (
        <p role="alert" className="field-error">
          {errorMessage(lang, error)}
        </p>
      )}
      {!items && !error && (
        <PagePending>{t('Načítavam…', 'Loading…')}</PagePending>
      )}
      {items?.length === 0 && (
        <p>{t('Žiadne otvorené reklamácie.', 'No open disputes.')}</p>
      )}
      {items?.map((row) => (
        <article
          key={row.order_id}
          className="checkout-section"
          aria-label={`${row.number} ${row.title}`}
        >
          <h2>
            {row.number} · {row.title} · {price(row.total_cents, lang)}
          </h2>
          <p>
            <strong>{disputeReasons[row.reason][sk ? 0 : 1]}</strong>:{' '}
            {row.details}
          </p>
          <label className="field">
            {t('Zdôvodnenie rozhodnutia', 'Reason for the decision')}
            <textarea
              className="input"
              maxLength={500}
              value={notes[row.order_id] ?? ''}
              onChange={(event) =>
                setNotes((current) => ({
                  ...current,
                  [row.order_id]: event.target.value,
                }))
              }
            />
          </label>
          <div className="checkout-actions">
            <button
              type="button"
              className="button button-primary"
              disabled={busy === row.order_id || !notes[row.order_id]?.trim()}
              onClick={() => resolve(row, 'refunded')}
            >
              {t('Vrátiť peniaze kupujúcemu', 'Refund the buyer')}
            </button>
            <button
              type="button"
              className="button"
              disabled={busy === row.order_id || !notes[row.order_id]?.trim()}
              onClick={() => resolve(row, 'released')}
            >
              {t('Uvoľniť platbu predajcovi', 'Release to the seller')}
            </button>
          </div>
        </article>
      ))}
    </section>
  );
}
