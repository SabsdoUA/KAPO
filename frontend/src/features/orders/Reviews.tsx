import { PagePending } from '../../components/primitives';
import {
  useInfiniteQuery,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { useId, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Dialog } from '../../components/Dialog';
import type { Locale } from '../../locales';
import {
  loadReviewOptions,
  loadReviews,
  OrderError,
  protectionAction,
  submitPickupReview,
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
    staleTime: 5_000,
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
  showSales = true,
  reputation,
  lang,
}: {
  showSales?: boolean;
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
      {showSales && <span>· {sales(lang, reputation.completed_sales)}</span>}
    </span>
  );
}

/** Average rating and number of ratings, or "No reviews yet". */
export function SellerRating({
  userId,
  lang,
}: {
  userId: string;
  lang: Locale;
}) {
  const reputation = useReviews(userId).data?.pages[0]?.reputation;
  if (!reputation) return <span className="reputation-line">{'\u00a0'}</span>;
  return (
    <ReputationLine lang={lang} reputation={reputation} showSales={false} />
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
  own,
}: {
  userId: string;
  lang: Locale;
  /** The signed-in user's own reviews: the empty state addresses them. */
  own?: boolean;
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
  if (!pages)
    return <PagePending>{sk ? 'Načítavam…' : 'Loading…'}</PagePending>;
  const reputation = pages[0]!.reputation;
  const items = pages.flatMap((page) => page.items);
  if (own && reputation.review_count === 0)
    return (
      <div className="empty-state">
        <h3>
          {sk
            ? 'Zatiaľ nemáš žiadne recenzie'
            : 'You haven’t received any reviews yet'}
        </h3>
        <p>
          {sk
            ? 'Keď ťa kupujúci ohodnotia, ich recenzie sa zobrazia tu.'
            : 'Reviews from buyers will appear here.'}
        </p>
        {reputation.completed_sales > 0 && (
          <p>{sales(lang, reputation.completed_sales)}</p>
        )}
      </div>
    );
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
      <SellerReviewAction sellerId={id} lang={lang} onlyWhenReviewable />
      <SellerReviews userId={id} lang={lang} />
    </section>
  );
}

type Send = (key: string, rating: number, text: string) => Promise<Review>;

function ReviewForm({
  order,
  send,
  pickup,
  lang,
  onDone,
  onClose,
}: {
  order?: Order;
  /** Sends a review other than an order's, such as an in-person pickup. */
  send?: Send;
  /** Ask the buyer to confirm the in-person pickup first. */
  pickup?: boolean;
  lang: Locale;
  onDone: (review: Review) => void;
  /** In a dialog: Close sits next to the submit button in one footer. */
  onClose?: () => void;
}) {
  const sk = lang === 'sk';
  const client = useQueryClient();
  const key = useRef(crypto.randomUUID());
  const name = useId();
  const [rating, setRating] = useState(0);
  const [text, setText] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pickup && !confirmed) {
      setError('PICKUP_NOT_CONFIRMED');
      return;
    }
    if (!rating || !text.trim()) {
      setError('INVALID_FIELDS');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const review = await (
        send ?? ((k, r, t) => submitReview(order!.id, k, r, t))
      )(key.current, rating, text.trim());
      await client.invalidateQueries({
        queryKey: ['seller-reviews', review.recipient_id],
      });
      await client.invalidateQueries({
        queryKey: ['review-options', review.recipient_id],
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
                name={`rating-${name}`}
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
      {pickup && (
        <label className="review-confirm">
          <input
            type="checkbox"
            checked={confirmed}
            disabled={busy}
            onChange={(event) => setConfirmed(event.target.checked)}
          />
          {sk
            ? 'Potvrdzujem, že som si predmet od predajcu osobne prevzal.'
            : 'I confirm that I picked up the item from this seller in person.'}
        </label>
      )}
      {error && (
        <p role="alert" className="field-error">
          {errorMessage(lang, error)}
        </p>
      )}
      <div className={onClose ? 'dialog-actions' : 'review-submit'}>
        {onClose && (
          <button type="button" className="button" onClick={onClose}>
            {sk ? 'Zavrieť' : 'Close'}
          </button>
        )}
        <button type="submit" className="button button-primary" disabled={busy}>
          {busy
            ? sk
              ? 'Odosielam…'
              : 'Sending…'
            : sk
              ? 'Odoslať recenziu'
              : 'Send review'}
        </button>
      </div>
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

/**
 * "Leave a review" for one seller, with the same rules everywhere: a completed
 * purchase, or an in-person pickup arranged in Messages without an online order.
 * The form opens in a dialog for what can be reviewed now.
 */
export function SellerReviewAction({
  sellerId,
  lang,
  onlyWhenReviewable,
  chatId,
  className = 'button',
}: {
  sellerId: string;
  lang: Locale;
  /** Opened from this chat: its pickup comes first when it can be reviewed. */
  chatId?: string;
  /** Hide the action until something can be reviewed (the public seller view). */
  onlyWhenReviewable?: boolean;
  className?: string;
}) {
  const sk = lang === 'sk';
  const [open, setOpen] = useState(false);
  const options = useQuery({
    queryKey: ['review-options', sellerId],
    queryFn: ({ signal }) => loadReviewOptions(sellerId, signal),
    enabled: Boolean(sellerId) && (open || !!onlyWhenReviewable),
    retry: false,
  });
  const choices = [
    ...(options.data?.orders ?? []).map((row) => ({
      key: `order:${row.order_id}`,
      label: `${row.listing_title} · ${row.number}`,
      orderId: row.order_id,
    })),
    ...(options.data?.pickups ?? []).map((row) => ({
      key: `pickup:${row.conversation_id}`,
      label: `${row.listing_title} · ${sk ? 'osobný odber' : 'in-person pickup'}`,
      conversationId: row.conversation_id,
    })),
  ];
  const [picked, setPicked] = useState(chatId ? `pickup:${chatId}` : '');
  const [done, setDone] = useState(false);
  const choice = choices.find((row) => row.key === picked) ?? choices[0];
  if (onlyWhenReviewable && !choices.length && !done && !open) return null;
  const title = sk ? 'Ohodnotiť predajcu' : 'Leave a review';
  return (
    <>
      <button
        type="button"
        className={className}
        onClick={() => {
          setDone(false);
          setOpen(true);
        }}
      >
        {title}
      </button>
      {open && (
        <Dialog onClose={() => setOpen(false)} labelledBy={`${sellerId}-rv`}>
          <h2 id={`${sellerId}-rv`}>{title}</h2>
          <div className="review-dialog">
            {done ? (
              <p role="status">
                {sk
                  ? 'Ďakujeme, tvoja recenzia je zverejnená.'
                  : 'Thank you, your review is published.'}
              </p>
            ) : options.isError ? (
              <p role="alert">
                {errorMessage(
                  lang,
                  options.error instanceof OrderError
                    ? options.error.code
                    : 'NETWORK',
                )}
              </p>
            ) : !options.data ? (
              <p role="status">{sk ? 'Načítavam…' : 'Loading…'}</p>
            ) : !choice ? (
              <p>
                {sk
                  ? 'Predajcu môžeš ohodnotiť po dokončenom nákupe alebo po osobnom odbere, ktorý ste si dohodli v správach.'
                  : 'You can rate this seller after a completed purchase or an in-person pickup you arranged in Messages.'}
              </p>
            ) : (
              <>
                {choices.length > 1 && (
                  <label className="field">
                    {sk ? 'Čo hodnotíš' : 'What are you reviewing'}
                    <select
                      className="input"
                      value={choice.key}
                      onChange={(event) => setPicked(event.target.value)}
                    >
                      {choices.map((row) => (
                        <option key={row.key} value={row.key}>
                          {row.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {choices.length === 1 && (
                  <p className="dialog-subject">{choice.label}</p>
                )}
                <ReviewForm
                  key={choice.key}
                  lang={lang}
                  pickup={'conversationId' in choice}
                  send={(key, rating, text) =>
                    'conversationId' in choice
                      ? submitPickupReview(
                          sellerId,
                          choice.conversationId,
                          key,
                          rating,
                          text,
                        )
                      : submitReview(choice.orderId, key, rating, text)
                  }
                  onDone={() => setDone(true)}
                  onClose={() => setOpen(false)}
                />
              </>
            )}
            {(done || options.isError || !options.data || !choice) && (
              <div className="dialog-actions">
                <button
                  type="button"
                  className="button"
                  onClick={() => setOpen(false)}
                >
                  {sk ? 'Zavrieť' : 'Close'}
                </button>
              </div>
            )}
          </div>
        </Dialog>
      )}
    </>
  );
}
