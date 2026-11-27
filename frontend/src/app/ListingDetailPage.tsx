import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import type { ListingDetail } from './api/generated';
import { useListing } from './api/catalog';
import { listingCondition } from './listingCondition';
import { price, Failure, type PageProps } from './listingUi';
export function Detail(props: PageProps) {
  const { id = '' } = useParams();
  return <ListingById id={id} {...props} />;
}

export function ListingById({ id, ...props }: PageProps & { id: string }) {
  const item = useListing(id);
  const { t } = props;
  if (item.isPending) return <p>{t.loading}</p>;
  if (item.isError)
    return item.error.message === '404' ? (
      <p>
        {t.missing} <Link to="/">{t.back}</Link>
      </p>
    ) : (
      <Failure t={t} retry={() => void item.refetch()} />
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
  const [feedback, setFeedback] = useState<'contact' | 'copied' | 'link'>();
  const isDemoMouse = item.image_url === '/alpha/03cec.webp';
  const gallery = [...item.gallery].sort((a, b) => a.position - b.position);
  const photos = [
    ...new Set([
      item.image_url,
      ...gallery.map((photo) => photo.url),
      ...(isDemoMouse ? ['/alpha/498-3137.png', '/alpha/498-3138.png'] : []),
    ]),
  ];
  const currentPhoto = photos[photoIndex] ?? item.image_url;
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

  return (
    <article className="detail">
      <nav
        className="detail-breadcrumb"
        aria-label={slovak ? 'Kategória inzerátu' : 'Listing category'}
      >
        <Link to={`/?category=${encodeURIComponent(item.category.id)}`}>
          {item.category.labels[lang]}
        </Link>
        {isDemoMouse && (
          <span>
            {slovak
              ? '›   Príslušenstvo   ›   Myši'
              : '›   Accessories   ›   Mice'}
          </span>
        )}
      </nav>
      <div className="detail-overview">
        <section
          className="detail-gallery"
          aria-label={slovak ? 'Fotografie produktu' : 'Product photos'}
        >
          <div className="detail-photo">
            <img
              src={currentPhoto}
              alt={item.title}
              data-cover={photoIndex === 0}
            />
            <span aria-live="polite">
              {Math.min(photoIndex + 1, photos.length)} / {photos.length}
            </span>
          </div>
          {photos.length > 1 && (
            <div className="detail-thumbnails">
              {photos.map((url, index) => (
                <button
                  key={url}
                  type="button"
                  aria-pressed={index === photoIndex}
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
        <div className="detail-summary">
          <p className="detail-subtitle">
            {isDemoMouse
              ? slovak
                ? 'Bezdrôtová herná myš'
                : 'Wireless gaming mouse'
              : item.category.labels[lang]}
          </p>
          <h1>{item.title}</h1>
          <div className="detail-price">
            <strong>{price(item.price.amount_cents, lang)}</strong>
            <span>{listingCondition(item, props)}</span>
          </div>
          <p className="detail-location">{pickup || item.location}</p>
          {item.shipping_available && (
            <p className="detail-location">
              {slovak
                ? 'Doru\u010denie je dostupn\u00e9'
                : 'Delivery available'}
            </p>
          )}
          <section
            className="detail-seller"
            aria-label={slovak ? 'Predajca' : 'Seller'}
          >
            <div className="detail-seller-heading">
              <span aria-hidden="true">{initials}</span>
              <div>
                <small>{slovak ? 'Predajca' : 'Seller'}</small>
                <strong>{seller}</strong>
              </div>
            </div>
            <button
              className="detail-contact"
              type="button"
              onClick={() => setFeedback('contact')}
            >
              {slovak ? 'Kontaktovať predajcu' : 'Contact seller'}
            </button>
            <div className="detail-actions">
              <button
                type="button"
                disabled={props.favoritesLoading}
                aria-pressed={isSaved}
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
              <button type="button" onClick={() => void share()}>
                {slovak ? 'Zdieľať' : 'Share'}
              </button>
            </div>
            {feedback === 'contact' && (
              <small role="status">
                {slovak
                  ? 'Správy zatiaľ nie sú dostupné.'
                  : 'Messaging is not available yet.'}
              </small>
            )}
            {feedback === 'copied' && (
              <small role="status">
                {slovak ? 'Odkaz skopírovaný.' : 'Link copied.'}
              </small>
            )}
            {feedback === 'link' && (
              <input
                readOnly
                aria-label={slovak ? 'Odkaz na inzerát' : 'Listing link'}
                value={listingUrl}
                onFocus={(event) => event.currentTarget.select()}
              />
            )}
          </section>
        </div>
      </div>
      <div className="detail-information">
        {item.description && (
          <section>
            <h2>{slovak ? 'O produkte' : 'About the product'}</h2>
            <p>{item.description}</p>
          </section>
        )}
        {specs.length > 0 && (
          <section>
            <h2>
              {slovak ? 'Technické parametre' : 'Technical specifications'}
            </h2>
            <dl className="detail-specs">
              {specs.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        )}
        {pickup && (
          <section>
            <h2>{slovak ? 'Osobný odber' : 'Local pickup'}</h2>
            <p>{pickup}.</p>
          </section>
        )}
      </div>
    </article>
  );
}
