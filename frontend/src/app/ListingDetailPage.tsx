import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ChatError, startChat } from '../features/messaging/api';
import { chatError } from '../features/messaging/text';
import { SellerReputation } from '../features/orders/Reviews';
import type { ListingDetail } from './api/generated';
import { useListing } from './api/catalog';
import { authPaths } from './authPaths';
import { recordListingView } from './api/seller';
import { listingCondition } from './listingCondition';
import { price, Failure, ListingPhoto, type PageProps } from './listingUi';
export function Detail(props: PageProps) {
  const { id = '' } = useParams();
  return <ListingById id={id} {...props} />;
}

export function ListingById({ id, ...props }: PageProps & { id: string }) {
  const item = useListing(id);
  const { t } = props;
  if (item.isPending)
    return (
      <article className="detail">
        <p className="sr-only" role="status">
          {t.loading}
        </p>
        <div className="detail-layout" aria-hidden="true">
          <div className="detail-gallery">
            <div className="detail-photo skeleton" />
          </div>
          <div className="detail-info">
            <div className="detail-card detail-summary">
              <div className="skeleton placeholder-title" />
              <div className="skeleton placeholder-line" />
            </div>
            <div className="detail-card detail-buy">
              <div className="skeleton placeholder-action" />
            </div>
          </div>
        </div>
      </article>
    );
  if (item.isError)
    return item.error.message === '404' ? (
      <p>
        {t.listingMissing} <Link to="/">{t.back}</Link>
      </p>
    ) : (
      <Failure
        t={t}
        message={t.listingFailed}
        retry={() => void item.refetch()}
      />
    );
  return <ListingDetails key={id} item={item.data} {...props} />;
}

function ListingDetails({
  item,
  ...props
}: { item: ListingDetail } & PageProps) {
  const { lang, saved, toggle } = props;
  const slovak = lang === 'sk';
  const [photoIndex, setPhotoIndex] = useState(0);
  const [feedback, setFeedback] = useState<'copied' | 'link'>();
  const isDemoMouse = item.image_url === '/alpha/03cec.webp';
  const gallery = [...item.gallery].sort((a, b) => a.position - b.position);
  const photos = [
    ...new Set(
      [
        item.image_url,
        ...gallery.map((photo) => photo.url),
        ...(isDemoMouse ? ['/alpha/498-3137.png', '/alpha/498-3138.png'] : []),
      ].filter(Boolean),
    ),
  ];
  const activePhoto = photoIndex < photos.length ? photoIndex : 0;
  const currentPhoto = photos[activePhoto];
  const isOwner = item.seller.id === props.accountId;
  const navigate = useNavigate();
  const [chatState, setChatState] = useState<'idle' | 'opening' | string>(
    'idle',
  );
  const canMessage =
    !isOwner && (item.purchase_eligible || item.review_pending);
  function messageSeller() {
    if (!props.accountId) {
      navigate(`${authPaths.login}?next=listing&listing=${item.id}`);
      return;
    }
    setChatState('opening');
    startChat(item.id).then(
      (chat) => navigate(`/messages/${chat.id}`),
      (reason: unknown) =>
        setChatState(reason instanceof ChatError ? reason.code : 'NETWORK'),
    );
  }
  const layoutRef = useRef<HTMLDivElement>(null);
  // Between the phone and desktop shells the KAPO AI panel sits above the
  // page. Open the listing scrolled to the page so the whole photo is in
  // view at once; the panel stays one scroll up.
  useEffect(() => {
    if (matchMedia('(min-width: 661px) and (max-width: 1050px)').matches)
      layoutRef.current?.closest('main')?.scrollIntoView({ block: 'start' });
  }, [item.id]);
  useEffect(() => {
    if (!isOwner) recordListingView(item.id);
  }, [isOwner, item.id]);
  const seller = item.seller.display_name;
  const initials = seller
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0))
    .join('')
    .toUpperCase();
  const pickup =
    item.pickup_available &&
    (slovak
      ? isDemoMouse
        ? 'Osobný odber v Košiciach'
        : `Osobný odber · ${item.location}`
      : `Local pickup in ${item.location}`);
  const attributeLabels: Record<string, string> = {
    brand: slovak ? 'Zna\u010dka' : 'Brand',
    model: 'Model',
  };
  const attributes = Object.entries(item.attributes).flatMap(
    ([label, value]) =>
      typeof value === 'string' || typeof value === 'number'
        ? [[attributeLabels[label] ?? label, value] as const]
        : [],
  );
  const specs =
    isDemoMouse && attributes.length === 0
      ? [
          [slovak ? 'Značka' : 'Brand', 'Logitech G'],
          ['Model', 'G305 LIGHTSPEED'],
          [
            slovak ? 'Pripojenie' : 'Connection',
            slovak ? 'USB prijímač' : 'USB receiver',
          ],
          [slovak ? 'Farba' : 'Color', 'Lilac'],
        ]
      : attributes;
  const isSaved = saved.has(item.id);
  const listingUrl = new URL('/listings/' + item.id, location.origin).href;
  async function share() {
    try {
      await navigator.clipboard.writeText(listingUrl);
      setFeedback('copied');
    } catch {
      setFeedback('link');
    }
  }

  const primaryIsMessage =
    canMessage && !(item.purchase_eligible && item.shipping_available);
  const condition = listingCondition(item, props);
  const yes = slovak ? 'Áno' : 'Yes';
  const no = slovak ? 'Nie' : 'No';
  const details: (readonly [string, string | number])[] = [
    [slovak ? 'Stav' : 'Condition', condition],
    [slovak ? 'Kategória' : 'Category', item.category.labels[lang]],
    [slovak ? 'Lokalita' : 'Location', item.location],
    [
      slovak ? 'Osobný odber' : 'Local pickup',
      item.pickup_available ? yes : no,
    ],
    [
      slovak ? 'Doručenie' : 'Delivery',
      item.shipping_available
        ? slovak
          ? 'Dostupné'
          : 'Available'
        : slovak
          ? 'Nedostupné'
          : 'Not available',
    ],
    ...specs.map(([label, value]) => [label, value ?? ''] as const),
  ];

  return (
    <article className="detail">
      <div className="detail-layout" ref={layoutRef}>
        <section
          className="detail-gallery"
          aria-label={slovak ? 'Fotografie produktu' : 'Product photos'}
          data-photos={photos.length > 1 ? 'several' : 'one'}
        >
          <div className="detail-photo">
            {currentPhoto && (
              <img
                key={'backdrop-' + currentPhoto}
                className="detail-photo-backdrop"
                src={currentPhoto}
                alt=""
                aria-hidden="true"
              />
            )}
            <ListingPhoto
              key={currentPhoto}
              src={currentPhoto}
              alt={item.title}
              lang={lang}
            />
            {photos.length > 1 && (
              <span aria-live="polite">
                {activePhoto + 1} / {photos.length}
              </span>
            )}
          </div>
          {photos.length > 1 && (
            <div className="detail-thumbnails">
              {photos.map((url, index) => (
                <button
                  key={url}
                  type="button"
                  aria-pressed={index === activePhoto}
                  aria-label={
                    slovak
                      ? `Zobraziť fotografiu ${index + 1}`
                      : `Show photo ${index + 1}`
                  }
                  onClick={() => setPhotoIndex(index)}
                >
                  <img src={url} alt="" />
                </button>
              ))}
            </div>
          )}
        </section>
        <div className="detail-info">
          <header className="detail-card detail-summary">
            <h1>{item.title}</h1>
            <strong className="detail-price">
              {price(item.price.amount_cents, lang)}
            </strong>
            {(item.review_pending || !item.purchase_eligible) && (
              <p className="listing-unavailable">
                {item.review_pending
                  ? slovak
                    ? 'Úpravy sa kontrolujú. Zatiaľ je zobrazená posledná schválená verzia.'
                    : 'Edits are under review. You’re viewing the last approved version.'
                  : props.t.notForSale}
              </p>
            )}
          </header>
          <section
            className="detail-card detail-buy"
            aria-label={slovak ? 'Akcie' : 'Actions'}
          >
            {isOwner ? (
              <Link
                className="button button-primary detail-contact"
                to="/my-listings"
              >
                {slovak ? 'Spravovať inzerát' : 'Manage listing'}
              </Link>
            ) : (
              item.purchase_eligible &&
              item.shipping_available && (
                <Link
                  className="button button-primary detail-contact"
                  to={
                    props.accountId
                      ? `/checkout/${item.id}`
                      : `${authPaths.login}?next=checkout&listing=${item.id}`
                  }
                >
                  {slovak ? 'Kúpiť' : 'Buy'}
                </Link>
              )
            )}
            {!isOwner && item.purchase_eligible && !item.shipping_available && (
              <p className="detail-note">
                {slovak
                  ? 'Predajca ponúka iba osobný odber. Dohodni sa s ním v správach.'
                  : 'The seller offers in-person pickup only. Arrange it in messages.'}
              </p>
            )}
            {canMessage && (
              <button
                type="button"
                className={
                  primaryIsMessage
                    ? 'button button-primary detail-contact'
                    : 'button detail-message'
                }
                aria-busy={chatState === 'opening'}
                disabled={chatState === 'opening'}
                onClick={messageSeller}
              >
                {slovak ? 'Napísať predajcovi' : 'Message the seller'}
              </button>
            )}
            {chatState !== 'idle' && chatState !== 'opening' && (
              <p role="alert" className="detail-note">
                {chatError(lang, chatState)}
              </p>
            )}
            <div className="detail-actions">
              <button
                type="button"
                className="button"
                disabled={props.favoritesLoading}
                aria-pressed={isSaved}
                aria-busy={props.favoritePending?.(item.id)}
                onClick={() => toggle(item.id)}
              >
                {isSaved
                  ? slovak
                    ? 'Uložené'
                    : 'Saved'
                  : slovak
                    ? 'Uložiť'
                    : 'Save'}
              </button>
              <button
                type="button"
                className="button"
                onClick={() => void share()}
              >
                {slovak ? 'Zdieľať' : 'Share'}
              </button>
            </div>
            {feedback === 'copied' && (
              <small role="status">
                {slovak ? 'Odkaz skopírovaný.' : 'Link copied.'}
              </small>
            )}
            {feedback === 'link' && (
              <>
                <small role="status">
                  {slovak
                    ? 'Odkaz skopíruj z poľa nižšie.'
                    : 'Copy the link from the field below.'}
                </small>
                <input
                  className="input"
                  readOnly
                  aria-label={slovak ? 'Odkaz na inzerát' : 'Listing link'}
                  value={listingUrl}
                  onFocus={(event) => event.currentTarget.select()}
                />
              </>
            )}
          </section>
          {item.description && (
            <section
              className="detail-card detail-about"
              aria-labelledby="detail-about-heading"
            >
              <h2 id="detail-about-heading">
                {slovak ? 'Popis' : 'Description'}
              </h2>
              <p className="detail-description">{item.description}</p>
            </section>
          )}
          <section
            className="detail-card detail-seller"
            aria-labelledby="detail-seller-heading"
          >
            <h2 id="detail-seller-heading">{slovak ? 'Predajca' : 'Seller'}</h2>
            <div className="detail-seller-row">
              <span aria-hidden="true">{initials}</span>
              <div>
                <strong>{seller}</strong>
                <small>{pickup || item.location}</small>
              </div>
            </div>
            <SellerReputation userId={item.seller.id} lang={lang} />
          </section>
          <section
            className="detail-card detail-details"
            aria-labelledby="detail-details-heading"
          >
            <h2 id="detail-details-heading">
              {slovak ? 'Podrobnosti' : 'Details'}
            </h2>
            <dl className="detail-specs">
              {details.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      </div>
    </article>
  );
}
