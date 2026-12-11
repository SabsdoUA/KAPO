import { useState, type FormEvent } from 'react';
import { price } from '../../app/listingUi';
import type { Locale } from '../../locales';
import {
  openDispute,
  OrderError,
  protectionAction,
  type DisputeReason,
  type Order,
} from './api';
import { errorMessage } from './labels';

export const disputeReasons: Record<DisputeReason, [string, string]> = {
  not_received: ['Zásielka neprišla', 'The parcel did not arrive'],
  not_as_described: ['Nezodpovedá popisu', 'Not as described'],
  damaged: ['Poškodené', 'Damaged'],
  other: ['Iný problém', 'Another problem'],
};

const when = (value: string, lang: Locale) =>
  new Date(value).toLocaleString(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

/** Receipt, the 24-hour inspection, disputes and the seller transfer of a paid order. */
export function ProtectionPanel({
  order,
  lang,
  onUpdate,
}: {
  order: Order;
  lang: Locale;
  onUpdate: (order: Order) => void;
}) {
  const sk = lang === 'sk';
  const t = (skText: string, enText: string) => (sk ? skText : enText);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reason, setReason] = useState<DisputeReason | ''>('');
  const [details, setDetails] = useState('');
  const [disputing, setDisputing] = useState(false);
  const p = order.protection;
  const payment = order.payment;
  if (!p || !payment) return null;
  const buyer = order.role === 'buyer';
  const dispute = p.dispute;
  const windowOpen =
    !p.buyer_accepted_at &&
    !p.paid_out_at &&
    (!p.inspection_ends_at || new Date(p.inspection_ends_at) > new Date());
  const shipped =
    order.shipment?.handover === 'seller_reported' ||
    order.shipment?.handover === 'carrier_confirmed';

  async function run(operation: () => Promise<Order>) {
    setBusy(true);
    setError('');
    try {
      onUpdate(await operation());
      setDisputing(false);
    } catch (reasonError) {
      setError(
        reasonError instanceof OrderError ? reasonError.code : 'NETWORK',
      );
    } finally {
      setBusy(false);
    }
  }

  function submitDispute(event: FormEvent) {
    event.preventDefault();
    if (!reason || details.trim().length < 10) {
      setError('INVALID_FIELDS');
      return;
    }
    void run(() => openDispute(order.id, reason, details.trim()));
  }

  return (
    <section
      className="checkout-section protection"
      aria-label={t('Ochrana kupujúceho', 'Buyer protection')}
    >
      <h3>{t('Ochrana kupujúceho', 'Buyer protection')}</h3>
      <p className="checkout-hint">
        {t(
          'Platba je testovacia. Predajca dostane peniaze až po kontrole tovaru. Tvoje zákonné práva tým nie sú obmedzené.',
          'The payment is a test. The seller is paid only after the item is checked. Your statutory rights are not limited.',
        )}
      </p>
      <ul className="protection-facts">
        {payment.refunded_at && (
          <li>
            {t('Peniaze vrátené', 'Money returned')}:{' '}
            {price(order.total_cents, lang)}
          </li>
        )}
        {payment.refund_pending && (
          <li>{t('Vrátenie peňazí prebieha', 'Refund in progress')}</li>
        )}
        {p.delivered_at && (
          <li>
            {t('Prevzaté', 'Received')}: {when(p.delivered_at, lang)}
          </li>
        )}
        {p.inspection_ends_at && !p.buyer_accepted_at && (
          <li>
            {t('Kontrola do', 'Inspection until')}:{' '}
            {when(p.inspection_ends_at, lang)}
          </li>
        )}
        {p.buyer_accepted_at && (
          <li>{t('Kupujúci tovar prijal', 'The buyer accepted the item')}</li>
        )}
        {p.paid_out_at && (
          <li>
            {buyer
              ? t('Predajca dostal platbu', 'The seller was paid')
              : t(
                  'Peniaze sme ti poslali. Výplata na účet v banke je samostatný krok poskytovateľa.',
                  'We sent you the money. The payout to your bank account is a separate provider step.',
                )}
          </li>
        )}
        {dispute && (
          <li>
            {t('Reklamácia', 'Dispute')}:{' '}
            {disputeReasons[dispute.reason][sk ? 0 : 1]} ·{' '}
            {dispute.status === 'open'
              ? t('posudzujeme ju', 'under review')
              : dispute.status === 'refunded'
                ? t('vyriešená vrátením peňazí', 'resolved with a refund')
                : t('vyriešená v prospech predajcu', 'resolved for the seller')}
            {dispute.resolution_note && ` – ${dispute.resolution_note}`}
          </li>
        )}
      </ul>
      {buyer && order.status === 'accepted' && !payment.refunded_at && (
        <div className="checkout-actions">
          {!p.delivered_at && shipped && (
            <button
              type="button"
              className="button button-primary"
              disabled={busy}
              onClick={() => run(() => protectionAction(order.id, 'receipt'))}
            >
              {t('Tovar som prevzal', 'I received the item')}
            </button>
          )}
          {p.delivered_at && windowOpen && !dispute && (
            <button
              type="button"
              className="button"
              disabled={busy}
              onClick={() =>
                run(() => protectionAction(order.id, 'inspection-acceptance'))
              }
            >
              {t('Všetko je v poriadku', 'Everything is fine')}
            </button>
          )}
          {windowOpen && !dispute && !disputing && (
            <button
              type="button"
              className="button button-quiet"
              onClick={() => setDisputing(true)}
            >
              {t('Nahlásiť problém', 'Report a problem')}
            </button>
          )}
        </div>
      )}
      {disputing && (
        <form onSubmit={submitDispute} className="protection-dispute">
          <label className="field">
            {t('Čo sa stalo?', 'What happened?')}
            <select
              className="input"
              value={reason}
              onChange={(event) =>
                setReason(event.target.value as DisputeReason)
              }
            >
              <option value="">{t('Vyber', 'Choose')}</option>
              {(Object.keys(disputeReasons) as DisputeReason[])
                .filter((key) => p.delivered_at || key === 'not_received')
                .map((key) => (
                  <option key={key} value={key}>
                    {disputeReasons[key][sk ? 0 : 1]}
                  </option>
                ))}
            </select>
          </label>
          <label className="field">
            {t('Popis (aspoň 10 znakov)', 'Details (at least 10 characters)')}
            <textarea
              className="input"
              maxLength={2000}
              value={details}
              onChange={(event) => setDetails(event.target.value)}
            />
          </label>
          <button
            type="submit"
            className="button button-primary"
            disabled={busy}
          >
            {t('Odoslať reklamáciu', 'Send the dispute')}
          </button>
        </form>
      )}
      {error && (
        <p role="alert" className="field-error">
          {errorMessage(lang, error)}
        </p>
      )}
    </section>
  );
}
