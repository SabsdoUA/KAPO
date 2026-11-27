import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { Sidebar } from '../src/app/HomeChrome';
import {
  ProfileEditor,
  ProfilePage,
  sessionAccount,
  type Account,
} from '../src/app/ProfilePage';

const account = {
  username: 'market_seller',
  email: 'private@example.test',
  avatar_url: null,
};
const noop = () => {};
function menu(user: Account | null, avatar: string | null = null) {
  return renderToStaticMarkup(
    <MemoryRouter>
      <Sidebar
        account={user && { ...user, avatar_url: avatar }}
        lang="en"
        light={false}
        setLang={noop}
        setLight={noop}
        unavailable={noop}
      />
    </MemoryRouter>,
  );
}
const guest = menu(null);
assert.match(
  menu(sessionAccount({ email: 'legacy@example.test' })),
  /<summary>.*legacy.*<\/summary>/,
);
assert.equal(sessionAccount({ email: null }), null);
assert.match(guest, /href="\/sign-in"/);
assert.doesNotMatch(guest, /<summary/);
const member = menu(account);
assert.match(member, /<summary>.*market_seller.*<\/summary>/);
assert.match(member, /href="\/profile"/);
assert.match(member, /href="\/account\/settings"/);
assert.match(member, /Sign out/);
assert.doesNotMatch(member, /private@example.test|href="\/sign-in"/);
assert.match(
  menu(account, '/api/v1/me/profile/avatar?v=2'),
  /src="\/api\/v1\/me\/profile\/avatar\?v=2"/,
);
assert.match(
  renderToStaticMarkup(
    <MemoryRouter>
      <ProfilePage lang="en" onSave={noop} />
    </MemoryRouter>,
  ),
  /Loading/,
);
console.log(
  'Profile navigation, guest/member state, avatars and loading checks passed.',
);

const saved = {
  ...account,
  revision: 1,
  first_name: 'Saved',
  last_name: 'Name',
  country: 'Slovakia',
  city: 'Košice',
  postal_code: '04001',
  shipping_address: 'Example 4',
  phone: '+421900000000',
};
function page(path: string) {
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[path]}>
      <ProfileEditor
        profile={saved}
        lang="en"
        onUpdate={noop}
        onExpired={noop}
      />
    </MemoryRouter>,
  );
}
assert.match(page('/profile'), /value="Saved"/);
assert.match(page('/profile'), /value="Example 4"/);
assert.match(page('/profile'), /Upload picture/);
assert.match(page('/profile'), /Save changes/);
assert.match(page('/profile'), /href="\/account\/settings"/);
