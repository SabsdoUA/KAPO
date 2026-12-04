import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { Wishlist } from '../src/app/Wishlist';
import { en } from '../src/app/messages';
import type { Favorite } from '../src/app/api/generated';

const account = {
  email: 'member@example.test',
  username: 'Member',
  avatar_url: null,
};
function render(items: Favorite[], guest = false) {
  return renderToStaticMarkup(
    <MemoryRouter>
      <Wishlist
        account={guest ? null : account}
        lang="en"
        t={en}
        saved={new Set(items.map((row) => row.listing_id))}
        toggle={() => {}}
        query={{
          data: { items, token: 'test' },
          isError: false,
          isPending: false,
          refetch: () => {
            throw Error('unexpected retry');
          },
        }}
      />
    </MemoryRouter>,
  );
}
assert.match(render([], true), /href="\/sign-in"/);
assert.match(render([]), /What will you save first/);
const row: Favorite = {
  listing_id: 'one',
  saved_at: '2026-01-01T00:00:00Z',
  listing: null,
};
assert.match(render([row]), /Listing unavailable/);
const listing = {
  id: 'one',
  revision_id: 'two',
  version: 1,
  title: 'Headphones',
  price: { currency: 'EUR', amount_cents: 12000 },
  condition: 'used',
  location: 'Košice',
  image_url: '/alpha/test.webp',
  seller: { id: 'three', display_name: 'Seller' },
  review_pending: false,
  purchase_eligible: false,
  fulfillment_options: [],
} as const;
const html = render([
  { ...row, listing: { ...listing, fulfillment_options: [] } },
]);
assert.match(html, /Headphones/);
assert.match(html, /aria-label="Remove"/);
assert.match(html, /1 saved listing/);
assert.doesNotMatch(html, /wishlist-compact/);
const many = Array.from({ length: 6 }, (_, index) => ({
  ...row,
  listing_id: 'id' + index,
  listing: { ...listing, id: 'id' + index, fulfillment_options: [] },
}));
assert.match(render(many), /class="grid wishlist-compact"/);
console.log(
  'Wishlist guest, empty, unavailable and saved card rendering passed.',
);
