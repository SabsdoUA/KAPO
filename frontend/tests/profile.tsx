import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { Sidebar } from '../src/app/HomeChrome';
import { ProfileEditor, ProfilePage } from '../src/app/ProfilePage';
import { sessionAccount, type Account } from '../src/app/account';

const account = {
  username: 'market_seller',
  email: 'private@example.test',
  avatar_url: null,
};
const noop = () => {};
function menu(user: Account | null) {
  return renderToStaticMarkup(
    <MemoryRouter>
      <Sidebar
        account={user}
        lang="en"
        light={false}
        setLang={noop}
        setLight={noop}
        createListing={noop}
      />
    </MemoryRouter>,
  );
}
const guest = menu(null);
assert.equal(
  sessionAccount({ email: 'legacy@example.test' })?.username,
  'legacy',
);
assert.equal(sessionAccount({ email: null }), null);
assert.match(guest, /href="\/sign-in"/);
assert.match(
  guest,
  /<a[^>]*href="\/account\/settings"[^>]*><span class="nav-icon"[^>]*><\/span><span class="language-label">.*?<span lang="en" aria-hidden="false">Settings<\/span><\/span><\/a>/,
);
assert.match(
  guest,
  /<button type="button" disabled=""><span class="nav-icon"[^>]*><\/span><span class="language-label">.*?<span lang="en" aria-hidden="false">Auctions<\/span>/,
);
assert.doesNotMatch(guest, /<small>/);
assert.doesNotMatch(guest, /Sign out/);
const member = menu(account);
assert.match(member, /href="\/profile"/);
assert.match(member, /href="\/account\/settings"/);
assert.match(
  member,
  /<\/footer><div class="sidebar-account">.*class="profile-avatar".*<strong>market_seller<\/strong><button[^>]*aria-label="Sign out"[^>]*><svg/,
);
assert.doesNotMatch(member, /<summary|private@example.test|href="\/sign-in"/);
assert.match(
  renderToStaticMarkup(
    <MemoryRouter>
      <ProfilePage lang="en" onSave={noop} />
    </MemoryRouter>,
  ),
  /Loading/,
);
console.log(
  'Profile navigation, guest/member state, sign-out and loading checks passed.',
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
assert.doesNotMatch(page('/profile'), /href="\/account\/settings"/);
