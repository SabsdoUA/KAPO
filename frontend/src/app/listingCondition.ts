import type { ListingSummary } from './api/generated';
import type { PageProps } from './listingUi';
const demoConditions: Record<string, number> = {
  '03cec.webp': 0,
  '1148b.webp': 1,
  'e7b0f.webp': 2,
  '071ee.webp': 0,
  'a1f16.webp': 2,
  '38fcf.webp': 1,
  'f04f3.webp': 2,
  '786fb.webp': 1,
  '3abfe.webp': 0,
  'a94cb.png': 1,
  'dc955.png': 2,
};

export function listingCondition(item: ListingSummary, props: PageProps) {
  const labels =
    props.lang === 'sk'
      ? ['Ako nové', 'Veľmi dobrý stav', 'Dobrý stav']
      : ['Like new', 'Very good condition', 'Good condition'];
  return item.condition === 'new'
    ? props.lang === 'sk'
      ? 'Nové'
      : 'New'
    : (labels[demoConditions[item.image_url.split('/').at(-1) ?? ''] ?? -1] ??
        props.t.used);
}
