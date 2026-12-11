import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import type { Locale } from '../../locales';
import {
  loadReviews,
  OrderError,
  protectionAction,
  submitReview,
  type Order,
  type Reputation,
  type Review,
} from './api';
import { errorMessage } from './labels';
import './reviews.css';

/** One query for the listing summary, the seller view and the own profile. */
function useReviews(userId: string) {
  return useInfiniteQuery({
    queryKey: ['seller-reviews', userId],
    queryFn: ({ pageParam, signal }) => loadReviews(userId, pageParam, signal),
    initialPageParam: '',
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: Boolean(userId),
  });
}

const count = (
  lang: Locale,
  n: number,
  sk: [string, string, string],
  en: [string, string],
) =>
  `${n} ${
    lang === 'sk'
      ? n === 1
        ? sk[0]
        : n >= 2 && n <= 4
          ? sk[1]
          : sk[2]
      : n === 1
        ? en[0]
        : en[1]
  }`;

const ratings = (lang: Locale, n: number) =>
  count(
    lang,
    n,
    ['hodnotenie', 'hodnotenia', 'hodnotení'],
    ['rating', 'ratings'],
  );
const sales = (lang: Locale, n: number) =>
  count(
    lang,
    n,
    ['dokončený predaj', 'dokončené predaje', 'dokončených predajov'],
    ['completed sale', 'completed sales'],
  );
const average = (lang: Locale, value: number) =>
  value.toLocaleString(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });

export function Stars({ value, lang }: { value: number; lang: Locale }) {
  const full = Math.round(value);
  return (
    <span
      className="stars"
      role="img"
      aria-label={
        lang === 'sk'
          ? `${average(lang, value)} z 5 hviezdičiek`
          : `${average(lang, value)} out of 5 stars`
      }
    >
      {[1, 2, 3, 4, 5].map((star) => (
        <span key={star} aria-hidden="true" data-on={star <= full || undefined}>
          ★
        </span>
      ))}
    </span>
  );
}

function ReputationLine({
  reputation,
  lang,
}: {
  reputation: Reputation;
  lang: Locale;
}) {
  return (
    <span className="reputation-line">
      {reputation.average_rating === null ? (
        <span>{lang === 'sk' ? 'Zatiaľ bez recenzií' : 'No reviews yet'}</span>
      ) : (
        <>
          <Stars value={reputation.average_rating} lang={lang} />
          <strong>{average(lang, reputation.average_rating)}</strong>
          <span>· {ratings(lang, reputation.review_count)}</span>
        </>
      )}
      <span>· {sales(lang, reputation.completed_sales)}</span>
    </span>
  );
}

/** The rating line in the listing's seller section, with the way to all reviews. */
export function SellerReputation({
  userId,
  lang,
}: {
  userId: string;
  lang: Locale;
}) {
  const query = useReviews(userId);
  const first = query.data?.pages[0];
  if (!first) return null;
  return (
    <div className="seller-reputation">
      <ReputationLine reputation={first.reputation} lang={lang} />
      <Link className="text-link" to={`/sellers/${encodeURIComponent(userId)}`}>
        {first.reputation.review_count > 0
          ? lang === 'sk'
            ? 'Zobraziť recenzie'
            : 'See reviews'
          : lang === 'sk'
            ? 'Profil predajcu'
            : 'Seller profile'}
      </Link>
    </div>
  );
}

const date = (value: string, lang: Locale) =>
  new Date(value).toLocaleDateString(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    dateStyle: 'medium',
  });

function ReviewItem({ review, lang }: { review: Review; lang: Locale }) {
  return (
    <li className="review-item">
      <div className="review-item-head">
        <Stars value={review.rating} lang={lang} />
        <strong>
          {review.author_name || (lang === 'sk' ? 'Kupujúci' : 'Buyer')}
        </strong>
        <time dateTime={review.created_at}>
          {date(review.created_at, lang)}
        </time>
      </div>
      <p>{review.text}</p>
    </li>
  );
}

/** Rating, completed sales and the reviews a seller received, newest first. */
export function SellerReviews({
  userId,
  lang,
}: {
  userId: string;
  lang: Locale;
}) {
  const sk = lang === 'sk';
  const query = useReviews(userId);
  if (query.isError)
    return (
      <p role="alert" className="failure">
        {errorMessage(
          lang,
          query.error instanceof OrderError ? query.error.code : 'NETWORK',
        )}{' '}
        <button
          type="button"
          className="button button-sm"
          onClick={() => void query.refetch()}
        >
          {sk ? 'Skúsiť znova' : 'Try again'}
        </button>
      </p>
    );
  const pages = query.data?.pages;
  if (!pages) return <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>;
  const reputation = pages[0]!.reputation;
  const items = pages.flatMap((page) => page.items);
  return (
    <div className="seller-reviews">
      <div className="seller-reviews-summary">
        <ReputationLine reputation={reputation} lang={lang} />
      </div>
      {items.length > 0 && (
        <ul className="review-list">
          {items.map((review) => (
            <ReviewItem key={review.id} review={review} lang={lang} />
          ))}
        </ul>
      )}
      {query.hasNextPage && (
        <button
          type="button"
          className="button"
          disabled={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
        >
          {query.isFetchingNextPage
            ? sk
              ? 'Načítavam…'
              : 'Loading…'
            : sk
              ? 'Načítať ďalšie'
              : 'Load more'}
        </button>
      )}
    </div>
  );
}

/** The detailed seller view opened from a listing's seller section. */
export function SellerReviewsPage({ lang }: { lang: Locale }) {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const name = useReviews(id).data?.pages[0]?.profile_name;
  const sk = lang === 'sk';
  return (
    <section className="checkout seller-reviews-page">
      <header className="checkout-header">
        <button
          type="button"
          className="text-link"
          onClick={() => void navigate(-1)}
        >
          {sk ? '← Späť' : '← Back'}
        </button>
        <h1>{name || (sk ? 'Predajca' : 'Seller')}</h1>
        <p>{sk ? 'Hodnotenia od kupujúcich' : 'Ratings from buyers'}</p>
      </header>
      <SellerReviews userId={id} lang={lang} />
    </section>
  );
}

function ReviewForm({
  order,
  lang,
  onDone,
}: {
  order: Order;
  lang: Locale;
  onDone: (review: Review) => void;
}) {
  const sk = lang === 'sk';
  const client = useQueryClient();
  const key = useRef(crypto.randomUUID());
  const [rating, setRating] = useState(0);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!rating || !text.trim()) {
      setError('INVALID_FIELDS');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const review = await submitReview(
        order.id,
        key.current,
        rating,
        text.trim(),
      );
      await client.invalidateQueries({
        queryKey: ['seller-reviews', review.recipient_id],
      });
      onDone(review);
    } catch (reason) {
      setError(reason instanceof OrderError ? reason.code : 'NETWORK');
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="review-form" onSubmit={(event) => void submit(event)}>
      <fieldset className="review-stars" disabled={busy}>
        <legend>{sk ? 'Hodnotenie predajcu' : 'Rate the seller'}</legend>
        <div>
          {[1, 2, 3, 4, 5].map((star) => (
            <label key={star} data-on={star <= rating || undefined}>
              <input
                type="radio"
                name={`rating-${order.id}`}
                value={star}
                checked={rating === star}
                onChange={() => setRating(star)}
              />
              <span aria-hidden="true">★</span>
              <span className="sr-only">
                {sk ? `${star} z 5` : `${star} out of 5`}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="field">
        {sk ? 'Napíš recenziu' : 'Written review'}
        <textarea
          className="input"
          maxLength={2000}
          value={text}
          disabled={busy}
          placeholder={
            sk
              ? 'Ako prebehol nákup a v akom stave predmet prišiel?'
              : 'How did the purchase go and what condition was the item in?'
          }
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <button type="submit" className="button button-primary" disabled={busy}>
        {busy
          ? sk
            ? 'Odosielam…'
            : 'Sending…'
          : sk
            ? 'Odoslať recenziu'
            : 'Send review'}
      </button>
      {error && (
        <p role="alert" className="field-error">
          {errorMessage(lang, error)}
        </p>
      )}
    </form>
  );
}

/** "Leave a review" in My purchases: the form opens under the purchase. */
export function PurchaseReview({
  order,
  lang,
  onUpdate,
}: {
  order: Order;
  lang: Locale;
  onUpdate: (order: Order) => void;
}) {
  const sk = lang === 'sk';
  const [open, setOpen] = useState(false);
  if (order.review)
    return (
      <p className="purchase-review">
        {sk ? 'Tvoje hodnotenie' : 'Your rating'}{' '}
        <Stars value={order.review.rating} lang={lang} />
      </p>
    );
  if (!order.completed) return null;
  return (
    <div className="purchase-review">
      {open ? (
        <ReviewForm
          order={order}
          lang={lang}
          onDone={(review) => onUpdate({ ...order, review })}
        />
      ) : (
        <button
          type="button"
          className="button button-sm"
          onClick={() => setOpen(true)}
        >
          {sk ? 'Ohodnotiť predajcu' : 'Leave a review'}
        </button>
      )}
    </div>
  );
}

/** On the order: confirm receipt of an unpaid purchase, then review it. */
export function OrderReview({
  order,
  lang,
  onUpdate,
}: {
  order: Order;
  lang: Locale;
  onUpdate: (order: Order) => void;
}) {
  const sk = lang === 'sk';
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const buyer = order.role === 'buyer';
  const shipped =
    order.shipment?.handover === 'seller_reported' ||
    order.shipment?.handover === 'carrier_confirmed';
  // A paid order confirms receipt in its buyer protection panel.
  const canConfirm =
    buyer &&
    order.status === 'accepted' &&
    !order.payment?.paid &&
    shipped &&
    !order.received_at;
  if (!canConfirm && !order.review && !(buyer && order.completed)) return null;
  async function confirm() {
    setBusy(true);
    setError('');
    try {
      onUpdate(await protectionAction(order.id, 'receipt'));
    } catch (reason) {
      setError(reason instanceof OrderError ? reason.code : 'NETWORK');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      className="checkout-section order-review"
      aria-label={sk ? 'Hodnotenie' : 'Review'}
    >
      <h3>{sk ? 'Hodnotenie' : 'Review'}</h3>
      {canConfirm ? (
        <>
          <p className="checkout-hint">
            {sk
              ? 'Keď ti tovar príde, potvrď prevzatie. Potom môžeš predajcu ohodnotiť.'
              : 'Once the item arrives, confirm that you received it. Then you can rate the seller.'}
          </p>
          <button
            type="button"
            className="button button-primary"
            disabled={busy}
            onClick={() => void confirm()}
          >
            {sk ? 'Tovar som prevzal' : 'I received the item'}
          </button>
          {error && (
            <p role="alert" className="field-error">
              {errorMessage(lang, error)}
            </p>
          )}
        </>
      ) : order.review ? (
        <ul className="review-list">
          <ReviewItem review={order.review} lang={lang} />
        </ul>
      ) : (
        <ReviewForm
          order={order}
          lang={lang}
          onDone={(review) => onUpdate({ ...order, review })}
        />
      )}
    </section>
  );
}
