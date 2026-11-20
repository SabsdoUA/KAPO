import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { useCategories } from './api/catalog';
import { PublicationError, publishListing } from './api/publication';
import type { Lang } from './HomeChrome';
import './sell.css';

const copy = {
  sk: {
    unavailable:
      'Zverej\u0148ovanie na tejto adrese nie je dostupn\u00e9. Otvorte adresu vyp\u00edsan\u00fa po spusten\u00ed aktu\u00e1lneho KAPO Alpha servera.',
    sessionError:
      'Rel\u00e1ciu sa nepodarilo overi\u0165. Povo\u013ete cookies pre t\u00fato str\u00e1nku a sk\u00faste znova.',
    heading: 'Predať predmet',
    photos: 'Fotografie',
    add: 'Pridať fotky',
    cover: 'Hlavná fotka',
    remove: 'Odstrániť fotku',
    about: 'O predmete',
    title: 'Názov predmetu',
    category: 'Kategória',
    condition: 'Stav predmetu',
    select: 'Vyberte kategóriu',
    used: 'Použité',
    fresh: 'Nové',
    brand: 'Značka (voliteľné)',
    model: 'Model (voliteľné)',
    description: 'Opis',
    pricing: 'Cena a odovzdanie',
    price: 'Cena (€)',
    location: 'Mesto alebo obec',
    handover: 'Odovzdanie',
    pickup: 'Osobný odber',
    shipping: 'Doručenie',
    publish: 'Zverejniť inzerát',
    publishing: 'Zverejňuje sa…',
    categoriesError: 'Kategórie sa nepodarilo načítať.',
    retry: 'Skúsiť znova',
    limit: 'Pridajte 1 až 10 fotiek vo formáte JPEG, PNG alebo WebP.',
    photoError: 'Skontrolujte formát a veľkosť fotografií.',
    fieldError:
      'Skontrolujte označené polia. Cena môže mať najviac dve desatinné miesta.',
    generalError: 'Inzerát sa nepodarilo zverejniť. Skúste znova.',
  },
  en: {
    unavailable:
      'Publishing is unavailable at this address. Open the address printed by the current KAPO Alpha server.',
    sessionError:
      'Could not verify your session. Allow cookies for this site and try again.',
    heading: 'Sell an item',
    photos: 'Photos',
    add: 'Add photos',
    cover: 'Main photo',
    remove: 'Remove photo',
    about: 'About the item',
    title: 'Item title',
    category: 'Category',
    condition: 'Item condition',
    select: 'Select a category',
    used: 'Used',
    fresh: 'New',
    brand: 'Brand (optional)',
    model: 'Model (optional)',
    description: 'Description',
    pricing: 'Price and handover',
    price: 'Price (€)',
    location: 'Town or city',
    handover: 'Handover',
    pickup: 'Local pickup',
    shipping: 'Delivery',
    publish: 'Publish listing',
    publishing: 'Publishing…',
    categoriesError: 'Could not load categories.',
    retry: 'Try again',
    limit: 'Add 1–10 JPEG, PNG or WebP photos.',
    photoError: 'Check the photo format and size.',
    fieldError:
      'Check the highlighted fields. The price can have up to two decimal places.',
    generalError: 'Could not publish the listing. Please try again.',
  },
};

type SelectedPhoto = { id: string; file: File };

function PhotoPreview({ file }: { file: File }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const preview = URL.createObjectURL(file);
    setUrl(preview);
    return () => URL.revokeObjectURL(preview);
  }, [file]);
  return url ? <img src={url} alt="" /> : null;
}

export function SellPage({ lang }: { lang: Lang }) {
  const t = copy[lang];
  const categoryQuery = useCategories();
  const client = useQueryClient();
  const navigate = useNavigate();
  const picker = useRef<HTMLInputElement>(null);
  const [photos, setPhotos] = useState<SelectedPhoto[]>([]);
  const mutation = useMutation({
    mutationFn: publishListing,
    onSuccess: ({ id }) => {
      void client.invalidateQueries({ queryKey: ['catalog'] });
      navigate('/listings/' + encodeURIComponent(id));
    },
  });
  const problem =
    mutation.error instanceof PublicationError ? mutation.error : undefined;
  const invalid = (field: string) =>
    problem?.fields.includes(field) || undefined;
  const messages: Record<string, string> = {
    INVALID_FIELDS: t.fieldError,
    PHOTO_COUNT: t.limit,
    PHOTO_SIZE: t.photoError,
    INVALID_PHOTO: t.photoError,
    UPLOAD_TOO_LARGE: t.photoError,
    SESSION_REJECTED: t.sessionError,
    UNAVAILABLE: t.unavailable,
  };
  const errorMessage = (problem && messages[problem.message]) || t.generalError;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending) return;
    const data = new FormData(event.currentTarget);
    photos.forEach(({ file }) => data.append('photos', file));
    mutation.mutate(data);
  }

  return (
    <article className="sell-page">
      <h1>{t.heading}</h1>
      <form onSubmit={submit} aria-busy={mutation.isPending}>
        <fieldset disabled={mutation.isPending}>
          <section className="sell-section">
            <h2>{t.photos}</h2>
            {photos.length > 0 && (
              <ul className="sell-photos">
                {photos.map(({ id, file }, index) => (
                  <li key={id}>
                    <PhotoPreview file={file} />
                    {index === 0 && <small>{t.cover}</small>}
                    <button
                      type="button"
                      aria-label={`${t.remove} ${index + 1}`}
                      onClick={() =>
                        setPhotos((current) =>
                          current.filter((photo) => photo.id !== id),
                        )
                      }
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <input
              ref={picker}
              type="file"
              hidden
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => {
                const selected = Array.from(
                  event.target.files ?? [],
                  (file) => ({ id: crypto.randomUUID(), file }),
                );
                setPhotos((current) => [...current, ...selected]);
                event.target.value = '';
              }}
            />
            <button
              type="button"
              className="sell-add-photos"
              onClick={() => picker.current?.click()}
            >
              {t.add}
            </button>
            <small className="sell-hint">{t.limit}</small>
          </section>

          <section className="sell-section">
            <h2>{t.about}</h2>
            <label>
              {t.title}
              <input
                name="title"
                required
                maxLength={180}
                aria-invalid={invalid('title')}
              />
            </label>
            <div className="sell-fields">
              <label>
                {t.category}
                <select
                  name="category"
                  required
                  defaultValue=""
                  aria-invalid={invalid('category')}
                >
                  <option value="" disabled>
                    {t.select}
                  </option>
                  {categoryQuery.data?.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.labels[lang]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t.condition}
                <select
                  name="condition"
                  defaultValue="used"
                  aria-invalid={invalid('condition')}
                >
                  <option value="used">{t.used}</option>
                  <option value="new">{t.fresh}</option>
                </select>
              </label>
              <label>
                {t.brand}
                <input
                  name="brand"
                  maxLength={80}
                  aria-invalid={invalid('brand')}
                />
              </label>
              <label>
                {t.model}
                <input
                  name="model"
                  maxLength={80}
                  aria-invalid={invalid('model')}
                />
              </label>
            </div>
            {categoryQuery.isError && (
              <p role="alert">
                {t.categoriesError}{' '}
                <button
                  type="button"
                  onClick={() => void categoryQuery.refetch()}
                >
                  {t.retry}
                </button>
              </p>
            )}
            <label>
              {t.description}
              <textarea
                name="description"
                required
                rows={3}
                maxLength={5000}
                aria-invalid={invalid('description')}
              />
            </label>
          </section>

          <section className="sell-section">
            <h2>{t.pricing}</h2>
            <div className="sell-fields">
              <label>
                {t.price}
                <input
                  name="price"
                  inputMode="decimal"
                  required
                  placeholder="35,00"
                  aria-invalid={invalid('price')}
                />
              </label>
              <label>
                {t.location}
                <input
                  name="location"
                  autoComplete="address-level2"
                  required
                  maxLength={100}
                  aria-invalid={invalid('location')}
                />
              </label>
            </div>
            <fieldset className="sell-handover">
              <legend>{t.handover}</legend>
              <div className="sell-fields">
                <label>
                  <input
                    name="pickup"
                    type="checkbox"
                    value="true"
                    defaultChecked
                    aria-invalid={invalid('pickup')}
                  />
                  {t.pickup}
                </label>
                <label>
                  <input name="shipping" type="checkbox" value="true" />
                  {t.shipping}
                </label>
              </div>
            </fieldset>
          </section>
          <footer className="sell-submit">
            {mutation.isError && <p role="alert">{errorMessage}</p>}
            <button
              type="submit"
              disabled={categoryQuery.isPending || categoryQuery.isError}
            >
              {mutation.isPending ? t.publishing : t.publish}
            </button>
          </footer>
        </fieldset>
      </form>
    </article>
  );
}
