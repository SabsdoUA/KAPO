import { PagePending } from '../../components/primitives';
import { useQuery } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import type { ListingFields, ModerationCase } from '../../app/api/generated';
import { SupplyError, supplyRequest } from '../../app/api/supply';
import type { Lang } from '../../app/HomeChrome';
import '../../app/sell.css';

type ReviewCase = ModerationCase & {
  rule_version: number;
  review?: { fields: ListingFields; photos: { id: string; url: string }[] };
};

const copy = {
  en: {
    heading: 'Moderation queue',
    empty: 'No listings are waiting for review.',
    denied: 'Your account does not have access to this queue.',
    login: 'Sign in',
    loading: 'Loading review queue…',
    failure: 'Could not load moderation data.',
    retry: 'Try again',
    back: 'Queue',
    reason: 'Reason for the seller',
    outcome: 'Decision',
    approved: 'Approve',
    rejected: 'Reject',
    review_required: 'Request further review',
    pending: 'Pending',
    prohibited: 'Prohibited item',
    unavailable: 'Check unavailable',
    submit: 'Record decision',
    saved: 'Decision recorded.',
    stale: 'The case changed. Review the latest version.',
    price: 'Price',
    rule: 'Rule version',
    revision: 'Revision',
    photo: 'Submitted photo',
  },
  sk: {
    heading: 'Front moderovania',
    empty: 'Žiadne inzeráty nečakajú na kontrolu.',
    denied: 'Tvoj účet nemá prístup k tomuto frontu.',
    login: 'Prihlásiť sa',
    loading: 'Načítava sa front…',
    failure: 'Údaje o moderovaní sa nepodarilo načítať.',
    retry: 'Skúsiť znova',
    back: 'Späť do frontu',
    reason: 'Dôvod pre predávajúceho',
    outcome: 'Rozhodnutie',
    approved: 'Schváliť',
    rejected: 'Zamietnuť',
    review_required: 'Vyžiadať ďalšiu kontrolu',
    pending: 'Čaká na kontrolu',
    prohibited: 'Zakázaný tovar',
    unavailable: 'Kontrola je nedostupná',
    submit: 'Uložiť rozhodnutie',
    saved: 'Rozhodnutie je uložené.',
    stale: 'Prípad sa zmenil. Skontroluj aktuálnu verziu.',
    price: 'Cena',
    rule: 'Verzia pravidla',
    revision: 'Revízia',
    photo: 'Odoslaná fotka',
  },
};

export function ReviewQueue({
  lang,
  sessionKey,
}: {
  lang: Lang;
  sessionKey: string;
}) {
  const t = copy[lang];
  const [selected, setSelected] = useState<string>();
  const queue = useQuery({
    queryKey: ['review-queue', sessionKey],
    queryFn: ({ signal }) =>
      supplyRequest<{ items: ReviewCase[] }>('/api/v1/ops/moderation/cases', {
        signal,
      }),
    retry: false,
    gcTime: 0,
  });
  if (queue.error instanceof SupplyError && queue.error.status === 401) {
    return (
      <article className="sell-page">
        <Link to="/sign-in">{t.login}</Link>
      </article>
    );
  }
  if (queue.error instanceof SupplyError && queue.error.status === 403) {
    return (
      <article className="sell-page">
        <p role="alert">{t.denied}</p>
      </article>
    );
  }
  return (
    <article className="sell-page">
      <h1>{t.heading}</h1>
      {queue.isPending && <PagePending>{t.loading}</PagePending>}
      {queue.isError && (
        <>
          <p role="alert">{t.failure}</p>
          <button
            className="button button-sm"
            type="button"
            onClick={() => void queue.refetch()}
          >
            {t.retry}
          </button>
        </>
      )}
      {queue.data &&
        (selected ? (
          <ReviewDetail
            key={selected}
            id={selected}
            lang={lang}
            sessionKey={sessionKey}
            onBack={() => {
              setSelected(undefined);
              void queue.refetch();
            }}
          />
        ) : (
          <section className="sell-section">
            {queue.data.items.length === 0 ? (
              <p>{t.empty}</p>
            ) : (
              <ul>
                {queue.data.items.map((row) => (
                  <li key={row.id}>
                    <button
                      className="button button-sm"
                      type="button"
                      onClick={() => setSelected(row.id)}
                    >
                      {t[row.status]} · {row.revision_id}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
    </article>
  );
}

function ReviewDetail({
  id,
  lang,
  sessionKey,
  onBack,
}: {
  id: string;
  lang: Lang;
  sessionKey: string;
  onBack: () => void;
}) {
  const t = copy[lang];
  const review = useQuery({
    queryKey: ['staff-case', sessionKey, id],
    queryFn: ({ signal }) =>
      supplyRequest<ReviewCase>(
        `/api/v1/moderation/cases/${encodeURIComponent(id)}?view=review`,
        { signal },
      ),
    retry: false,
    gcTime: 0,
  });
  const [reason, setReason] = useState('');
  const [outcome, setOutcome] = useState<
    'approved' | 'rejected' | 'review_required'
  >('approved');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const operation = useRef(crypto.randomUUID());
  const row = review.data;
  const fields = row?.review?.fields;

  async function decide(event: FormEvent) {
    event.preventDefault();
    if (!row || !fields || busy) return;
    setBusy(true);
    setError('');
    try {
      await supplyRequest(
        `/api/v1/ops/moderation/cases/${encodeURIComponent(id)}/decisions`,
        {
          method: 'POST',
          version: row.version,
          operation: operation.current,
          body: {
            revision_id: row.revision_id,
            rule_version: row.rule_version,
            outcome,
            reason,
          },
        },
      );
      setStatus(t.saved);
      operation.current = crypto.randomUUID();
      await review.refetch();
    } catch (problem) {
      if (problem instanceof SupplyError && problem.status === 412) {
        operation.current = crypto.randomUUID();
        setError(t.stale);
        await review.refetch();
      } else {
        setError(t.failure);
      }
    } finally {
      setBusy(false);
    }
  }

  const actionable =
    row?.status === 'pending' || row?.status === 'review_required';
  return (
    <section className="sell-section">
      <button className="button button-sm" type="button" onClick={onBack}>
        {t.back}
      </button>
      {review.isPending && <PagePending>{t.loading}</PagePending>}
      {review.isError && <p role="alert">{t.failure}</p>}
      {row && fields && (
        <>
          <h2>{fields.title}</h2>
          <p>{fields.description}</p>
          <p>
            {fields.location} · {t.price} €
            {((fields.price?.amount_cents ?? 0) / 100).toFixed(2)}
          </p>
          <p>
            {t.rule} {row.rule_version} · {t.revision} {row.revision_id}
          </p>
          <dl>
            {Object.entries(fields.attributes ?? {}).map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{String(value)}</dd>
              </div>
            ))}
          </dl>
          <ul className="sell-photos">
            {row.review?.photos.map((photo) => (
              <li key={photo.id}>
                <img src={photo.url} alt={t.photo} />
              </li>
            ))}
          </ul>
          {actionable && (
            <form onSubmit={decide}>
              <fieldset disabled={busy}>
                <label>
                  {t.outcome}
                  <select
                    value={outcome}
                    onChange={(event) => {
                      const selected = event.target.value;
                      if (
                        selected === 'approved' ||
                        selected === 'rejected' ||
                        selected === 'review_required'
                      ) {
                        setOutcome(selected);
                        operation.current = crypto.randomUUID();
                      }
                    }}
                  >
                    <option value="approved">{t.approved}</option>
                    <option value="rejected">{t.rejected}</option>
                    <option value="review_required">{t.review_required}</option>
                  </select>
                </label>
                <label>
                  {t.reason}
                  <textarea
                    required
                    maxLength={500}
                    value={reason}
                    onChange={(event) => {
                      setReason(event.target.value);
                      operation.current = crypto.randomUUID();
                    }}
                  />
                </label>
                <button className="button button-primary" type="submit">
                  {t.submit}
                </button>
              </fieldset>
            </form>
          )}
          {row.reason && <p>{row.reason}</p>}
          {status && <p role="status">{status}</p>}
          {error && <p role="alert">{error}</p>}
        </>
      )}
    </section>
  );
}
