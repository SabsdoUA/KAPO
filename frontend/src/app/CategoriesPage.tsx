import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useCategories } from './api/catalog';
import { taxonomyCategories } from './categoryTaxonomy';
import { Failure, type PageProps } from './listingUi';

export function Categories({ t, lang }: Pick<PageProps, 't' | 'lang'>) {
  const cats = useCategories();
  const emptyDialog = useRef<HTMLDialogElement>(null);
  const [emptyCategory, setEmptyCategory] = useState('');

  return (
    <section className="categories-page" aria-label={t.categories}>
      {cats.isPending ? (
        <p role="status">{t.loading}</p>
      ) : cats.isError ? (
        <Failure t={t} retry={() => void cats.refetch()} />
      ) : (
        <ul className="category-list">
          {taxonomyCategories(cats.data, lang).map(
            ({ image, label, category }) => {
              const id = category?.id;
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
            },
          )}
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
