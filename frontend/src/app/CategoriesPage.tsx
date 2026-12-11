import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useCategories } from './api/catalog';
import { taxonomyCategories } from './categoryTaxonomy';
import { Dialog } from '../components/Dialog';
import { en, sk } from './messages';
import { LanguageLabel } from './presentation';
import { Failure, type PageProps } from './listingUi';

export function Categories({ t, lang }: Pick<PageProps, 't' | 'lang'>) {
  const cats = useCategories();
  // The category whose empty-state dialog is open, by its label.
  const [emptyCategory, setEmptyCategory] = useState<string | null>(null);

  return (
    <section className="categories-page" aria-labelledby="categories-title">
      <header className="page-bar">
        <div className="page-title">
          <h1 id="categories-title">
            <LanguageLabel lang={lang} sk={sk.categories} en={en.categories} />
          </h1>
        </div>
      </header>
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
                      onClick={() => setEmptyCategory(label)}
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
      {emptyCategory !== null && (
        <Dialog
          labelledBy="empty-category-title"
          onClose={() => setEmptyCategory(null)}
        >
          <h2 id="empty-category-title">{emptyCategory}</h2>
          <p>
            {lang === 'sk'
              ? 'V tejto kategórii zatiaľ nie sú ponuky.'
              : 'There are no listings in this category yet.'}
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button button-primary"
              autoFocus
              onClick={() => setEmptyCategory(null)}
            >
              {lang === 'sk' ? 'Zavrieť' : 'Close'}
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
