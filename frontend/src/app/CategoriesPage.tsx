import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useCategories } from './api/catalog';
import { Failure, type PageProps } from './listingUi';
// The artwork and order follow the Figma taxonomy. The Alpha API uses shorter
// English labels for its seeded categories.
const categoryTiles = [
  ['9b674', 'Elektronika a technika', 'Electronics & tech', 'Electronics'],
  [
    'bc057',
    'Oblečenie, obuv a doplnky',
    'Clothing, shoes & accessories',
    'Fashion',
  ],
  ['64104', 'Dom a domácnosť', 'Home & household', 'Home'],
  ['9c3e9', 'Auto, moto a doprava', 'Cars, motorbikes & transport'],
  ['2d94d', 'Detský tovar', 'Kids'],
  [
    '50d6e',
    'Šport, turistika a voľný čas',
    'Sport, outdoor & leisure',
    'Sport',
  ],
  ['9ca9f', 'Stavba a rekonštrukcia', 'Building & renovation'],
  ['76ae0', 'Krása a zdravie', 'Beauty & health'],
  ['bb301', 'Hry a zábava', 'Games & entertainment'],
  ['456dd', 'Hobby a zberateľstvo', 'Hobbies & collecting'],
  ['95286', 'Knihy, hudba a médiá', 'Books, music & media', 'Books & music'],
  ['098bd', 'Chovateľské potreby', 'Pet supplies'],
  ['b910d', 'Darujem zadarmo', 'Free to give away'],
  ['cdb0c', 'Vstupenky a podujatia', 'Tickets & events'],
  ['c8f36', 'Potraviny a nápoje', 'Food & drinks'],
  ['9b749', 'Kancelárske a školské potreby', 'Office & school supplies'],
] as const;

export function Categories({ t, lang }: Pick<PageProps, 't' | 'lang'>) {
  const cats = useCategories();
  const emptyDialog = useRef<HTMLDialogElement>(null);
  const [emptyCategory, setEmptyCategory] = useState('');
  const categoryIds = new Map(
    cats.data?.map((category) => [category.labels.en, category.id]),
  );

  return (
    <section className="categories-page" aria-label={t.categories}>
      {cats.isPending ? (
        <p role="status">{t.loading}</p>
      ) : cats.isError ? (
        <Failure t={t} retry={() => void cats.refetch()} />
      ) : (
        <ul className="category-list">
          {categoryTiles.map(([image, skLabel, enLabel, apiLabel]) => {
            const label = lang === 'sk' ? skLabel : enLabel;
            const id = categoryIds.get(apiLabel ?? enLabel);
            const content = (
              <>
                <img
                  src={`/alpha/${image}.webp`}
                  alt=""
                  loading="lazy"
                  decoding="async"
                />
                <span>{label}</span>
              </>
            );
            return (
              <li key={image}>
                {id ? (
                  <Link
                    className="category-tile"
                    to={`/?category=${encodeURIComponent(id)}`}
                  >
                    {content}
                  </Link>
                ) : (
                  <button
                    type="button"
                    className="category-tile"
                    onClick={() => {
                      setEmptyCategory(label);
                      emptyDialog.current?.showModal();
                    }}
                  >
                    {content}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <dialog
        className="category-dialog"
        ref={emptyDialog}
        aria-labelledby="empty-category-title"
      >
        <h2 id="empty-category-title">{emptyCategory}</h2>
        <p>
          {lang === 'sk'
            ? 'V tejto kategórii zatiaľ nie sú ponuky.'
            : 'There are no listings in this category yet.'}
        </p>
        <form method="dialog">
          <button type="submit">{lang === 'sk' ? 'Zavrieť' : 'Close'}</button>
        </form>
      </dialog>
    </section>
  );
}
