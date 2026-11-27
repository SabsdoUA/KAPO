import assert from 'node:assert/strict';
import { URL } from 'node:url';
import {
  accountCsrf,
  accountGooglePath,
  sendAccountCommand,
} from '../src/app/api/accounts.ts';

assert.equal(accountCsrf('other=ignore; __Host-kapo_csrf=fixture'), 'fixture');
assert.equal(accountCsrf('kapo_csrf=untrusted'), '');
const destination = new URL(
  accountGooglePath('link', '/account/settings'),
  'https://kapo.invalid',
);
assert.equal(destination.pathname, '/api/v1/auth/google/start');
assert.equal(destination.searchParams.get('purpose'), 'link');
assert.equal(destination.searchParams.get('return_path'), '/account/settings');

globalThis.document = { cookie: '__Host-kapo_csrf=fixture' };
globalThis.fetch = async (url, options) => {
  assert.equal(url, '/api/v1/auth/reset-password');
  assert.equal(options.method, 'POST');
  assert.equal(options.headers['X-CSRF-Token'], 'fixture');
  assert.equal(options.credentials, 'same-origin');
  assert.deepEqual(JSON.parse(options.body), {
    token: 'test-token',
    new_password: 'fixture only',
  });
  return { ok: true };
};
assert.equal(
  (
    await sendAccountCommand('reset-password', {
      token: 'test-token',
      new_password: 'fixture only',
    })
  ).ok,
  true,
);
