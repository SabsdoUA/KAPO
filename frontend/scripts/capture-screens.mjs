/* global fetch, localStorage */
// Captures key KAPO screens for before/after comparison.
// Usage: node scripts/capture-screens.mjs <origin> <label>
// Output: ../artifacts/screens/<label>/<screen>-<viewport>-<theme>-<locale>.png
import console from 'node:console';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import process from 'node:process';
import { chromium } from '@playwright/test';
import { root, signedInState } from './browser-session.mjs';

const [origin = 'http://localhost:4173', label = 'run', only = ''] =
  process.argv.slice(2);
const selected = new Set(only.split(',').filter(Boolean));
const output = join(root, 'artifacts', 'screens', label);
const viewports = {
  mobile: { width: 390, height: 844 },
  tablet: { width: 820, height: 1180 },
  desktop: { width: 1440, height: 900 },
};

const browser = await chromium.launch({ channel: 'chrome', headless: true });
let session;
const catalog = await (await fetch(origin + '/api/v1/listings?limit=1')).json();
const listing = catalog.items[0]?.id;
const screens = [
  ['home', '/', false],
  ['categories', '/categories', false],
  ['listing', '/listings/' + listing, false],
  ['history', '/saved-searches', false],
  ['sign-in', '/sign-in', false],
  ['favorites', '/favorites', true],
  ['my-listings', '/my-listings', true],
  ['profile', '/profile', true],
  ['settings', '/account/settings', true],
];
const variants = [
  ['mobile', 'dark', 'sk'],
  ['tablet', 'dark', 'sk'],
  ['desktop', 'dark', 'sk'],
  ['desktop', 'light', 'sk'],
  ['desktop', 'dark', 'en'],
  ['mobile', 'light', 'en'],
];
await mkdir(output, { recursive: true });
for (const [viewport, theme, locale] of variants) {
  for (const [name, path, signedIn] of screens) {
    if (selected.size && !selected.has(name)) continue;
    if (signedIn) session ??= await signedInState(browser);
    const context = await browser.newContext({
      viewport: viewports[viewport],
      storageState: signedIn ? session : undefined,
      reducedMotion: 'reduce',
    });
    await context.addInitScript(
      ([theme, locale]) => {
        localStorage.setItem('kapo.theme', theme);
        localStorage.setItem('kapo.lang', locale);
      },
      [theme, locale],
    );
    const page = await context.newPage();
    await page.goto(origin + path, { waitUntil: 'load' });
    await page.waitForTimeout(2500);
    const file = `${name}-${viewport}-${theme}-${locale}.png`;
    await page.screenshot({ path: join(output, file) });
    await context.close();
    console.info(file);
  }
}
await browser.close();
