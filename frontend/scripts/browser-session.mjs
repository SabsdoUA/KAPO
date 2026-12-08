/* global document, fetch */
// Shared sign-in for the measurement and screenshot scripts. The session is
// cached in artifacts/ so repeated runs stay under the login rate limit.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import process from 'node:process';
import { fileURLToPath, URL } from 'node:url';

export const root = fileURLToPath(new URL('../../', import.meta.url));
export const apiOrigin =
  process.env.KAPO_DEV_API_ORIGIN || 'http://localhost:8080';
const cache = join(root, 'artifacts', 'performance', 'session.json');

async function stillValid(browser, state) {
  const context = await browser.newContext({ storageState: state });
  const response = await context.request.get(apiOrigin + '/api/v1/me');
  await context.close();
  return response.ok();
}

export async function signedInState(browser, role = 'seller-one') {
  try {
    const state = JSON.parse(await readFile(cache, 'utf8'));
    if (await stillValid(browser, state)) return state;
  } catch {
    // No cached session yet.
  }
  const accounts = JSON.parse(
    await readFile(
      join(root, 'artifacts', 'identity-fixture-credentials.json'),
      'utf8',
    ),
  );
  const account = accounts.find((entry) => entry.role === role);
  const context = await browser.newContext();
  const page = await context.newPage();
  // Account commands accept only the configured public origin. The session
  // cookie is host-scoped, so it also applies to a preview on another port.
  await page.goto(apiOrigin + '/sign-in');
  const status = await page.evaluate(async ({ email, password }) => {
    await fetch('/api/v1/me', { cache: 'no-store' });
    const prefix = '__Host-kapo_csrf=';
    const token =
      document.cookie
        .split(';')
        .map((part) => part.trim())
        .find((part) => part.startsWith(prefix))
        ?.slice(prefix.length) ?? '';
    const response = await fetch('/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
      body: JSON.stringify({ email, password }),
    });
    return response.status;
  }, account);
  if (status >= 400) throw new Error('Sign-in failed: ' + status);
  const state = await context.storageState();
  await context.close();
  await mkdir(dirname(cache), { recursive: true });
  await writeFile(cache, JSON.stringify(state));
  return state;
}
