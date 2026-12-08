import type { Category } from './api/generated';
import type { Lang } from './HomeChrome';

// The single KAPO category taxonomy. The artwork and order follow the Figma
// taxonomy. The optional last value is the shorter English label that the
// Marketplace API uses for categories seeded before this list existed.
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

/** Marketplace ID of "Darujem zadarmo": its listings are always priced at 0 €. */
export const FREE_CATEGORY_ID = '36933578-c902-5316-a56b-5c0b1afac673';

export const isFreeCategory = (id: string | undefined) =>
  id === FREE_CATEGORY_ID;

export type TaxonomyCategory = {
  image: string;
  label: string;
  category: Category | undefined;
};

/** The KAPO taxonomy in display order, joined to Marketplace categories. */
export function taxonomyCategories(
  categories: Category[] | undefined,
  lang: Lang,
): TaxonomyCategory[] {
  const byLabel = new Map(
    categories?.map((category) => [category.labels.en, category]),
  );
  return categoryTiles.map(([image, skLabel, enLabel, apiLabel]) => ({
    image,
    label: lang === 'sk' ? skLabel : enLabel,
    category: byLabel.get(apiLabel ?? enLabel),
  }));
}
