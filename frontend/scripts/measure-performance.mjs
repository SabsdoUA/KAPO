/* global fetch, performance, PerformanceObserver, requestAnimationFrame, window */
// Measures route loads and key interactions against a running KAPO frontend.
// Usage: node scripts/measure-performance.mjs <origin> <label> [runs]
// Conditions: installed Chrome (Playwright channel "chrome"), a new browser
// context per run (cold HTTP cache), 1440x900 viewport, 4x CPU throttling and
// no network throttling. Results go to ../artifacts/performance/<label>.json.
import console from 'node:console';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import process from 'node:process';
import { URL } from 'node:url';
import { chromium } from '@playwright/test';
import { root, signedInState } from './browser-session.mjs';

const [origin = 'http://localhost:4173', label = 'run', runsArg = '5'] =
  process.argv.slice(2);
const runs = Number(runsArg);
const output = join(root, 'artifacts', 'performance');

const observe = () => {
  const perf = { lcp: 0, cls: 0, longTasks: [], events: [] };
  window.__perf = perf;
  new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) perf.lcp = entry.startTime;
  }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver((list) => {
    for (const entry of list.getEntries())
      if (!entry.hadRecentInput) perf.cls += entry.value;
  }).observe({ type: 'layout-shift', buffered: true });
  new PerformanceObserver((list) => {
    for (const entry of list.getEntries())
      perf.longTasks.push([entry.startTime, entry.duration]);
  }).observe({ type: 'longtask', buffered: true });
  new PerformanceObserver((list) => {
    for (const entry of list.getEntries())
      perf.events.push([entry.name, entry.startTime, entry.duration]);
  }).observe({ type: 'event', durationThreshold: 16, buffered: true });
};

const collect = () => {
  const perf = window.__perf;
  const fcp =
    performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? 0;
  const resources = performance.getEntriesByType('resource');
  const bytes = (filter) =>
    resources
      .filter(filter)
      .reduce(
        (sum, entry) => sum + (entry.transferSize || entry.encodedBodySize),
        0,
      );
  const isAsset = (type) => (entry) =>
    entry.name.includes('/assets/') && entry.name.endsWith('.' + type);
  const api = resources.filter(
    (entry) => entry.name.includes('/api/') && !entry.name.includes('/images/'),
  );
  const seen = new Map();
  for (const entry of api) {
    const url = new URL(entry.name);
    const key = url.pathname + url.search;
    seen.set(key, (seen.get(key) ?? 0) + 1);
  }
  return {
    fcp,
    lcp: perf.lcp,
    cls: perf.cls,
    tbt: perf.longTasks
      .filter(([start]) => start >= fcp)
      .reduce((sum, [, duration]) => sum + Math.max(0, duration - 50), 0),
    requests: resources.length + 1,
    apiRequests: api.length,
    duplicateApi: [...seen.values()].reduce((sum, n) => sum + n - 1, 0),
    duplicates: [...seen].filter(([, n]) => n > 1).map(([key]) => key),
    jsBytes: bytes(isAsset('js')),
    cssBytes: bytes(isAsset('css')),
    jsFiles: resources.filter(isAsset('js')).length,
    cssFiles: resources.filter(isAsset('css')).length,
    fontBytes: bytes((entry) => entry.name.endsWith('.woff2')),
    imageBytes: bytes(
      (entry) =>
        entry.initiatorType === 'img' || /\.(webp|png|svg)$/.test(entry.name),
    ),
  };
};

// Each run gets a new context with an empty HTTP cache; signed-in runs reuse
// only the session cookies.
let session;
async function newPage(browser, signedIn) {
  if (signedIn) session ??= await signedInState(browser);
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    storageState: signedIn ? session : undefined,
  });
  await context.addInitScript(observe);
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: false });
  return { context, page };
}

async function load(browser, path, signedIn) {
  const { context, page } = await newPage(browser, signedIn);
  await page.goto(origin + path, { waitUntil: 'load' });
  await page.waitForTimeout(3000);
  const result = await page.evaluate(collect);
  await context.close();
  return result;
}

async function interactions(browser, listingPath) {
  const { context, page } = await newPage(browser, false);
  const timings = {};
  // Network idle never settles while the assistant keeps a request open,
  // so each step waits for its listings response and the next frame.
  const frame = () =>
    page.evaluate(() => new Promise((r) => requestAnimationFrame(() => r())));
  const listings = () =>
    page.waitForResponse((response) =>
      new URL(response.url()).pathname.endsWith('/api/v1/listings'),
    );
  await page.goto(origin + '/', { waitUntil: 'load' });
  await page.locator('.card').first().waitFor();
  await page.waitForTimeout(800);
  const span = async (name, action, settle) => {
    // Timed in Node: a navigation would reset the page clock.
    const start = performance.now();
    await action();
    await settle();
    timings[name] = performance.now() - start;
  };
  // Catalog sort: click a sort tab and wait for the refreshed grid.
  const tab = page.locator('.sort-tabs button').nth(1);
  let pending;
  await span(
    'sortClick',
    () => {
      pending = listings();
      return tab.click();
    },
    async () => {
      await pending;
      await frame();
    },
  );
  // Classic search through the URL query, as the composer's browse path does.
  let apiWait = 0;
  page.on('requestfinished', async (request) => {
    if (request.url().includes('/api/v1/listings?')) {
      const timing = request.timing();
      apiWait = Math.max(apiWait, timing.responseEnd - timing.requestStart);
    }
  });
  await span(
    'classicSearch',
    () => {
      pending = listings();
      return page.goto(origin + '/?q=stol', { waitUntil: 'commit' });
    },
    async () => {
      await pending;
      await frame();
    },
  );
  timings.classicSearchApi = apiWait;
  // Open a listing from the grid and wait until its title renders.
  await page.goto(origin + '/', { waitUntil: 'load' });
  await page.locator('.card a').first().waitFor();
  await span(
    'openListing',
    () => page.locator('.card a').first().click(),
    () => page.locator('.detail h1').waitFor(),
  );
  // Theme toggle repaint.
  await span(
    'themeToggle',
    () => page.getByRole('button', { name: /light|svetl/i }).click(),
    frame,
  );
  const events = await page.evaluate(() => window.__perf.events);
  timings.maxEventDuration = Math.max(0, ...events.map(([, , d]) => d));
  timings.listingPath = listingPath;
  await context.close();
  return timings;
}

const median = (values) => {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
};

const browser = await chromium.launch({ channel: 'chrome', headless: true });
const catalog = await (await fetch(origin + '/api/v1/listings?limit=1')).json();
const listingPath = '/listings/' + catalog.items[0].id;
const routes = [
  ['/', false],
  ['/categories', false],
  [listingPath, false],
  ['/saved-searches', false],
  ['/sign-in', false],
  ['/favorites', true],
  ['/my-listings', true],
  ['/profile', true],
];
const result = {
  origin,
  label,
  runs,
  conditions:
    'Chrome headless, cold cache per run, 1440x900, CPU 4x, no network throttle',
  routes: {},
};
for (const [path, signedIn] of routes) {
  const samples = [];
  for (let run = 0; run < runs; run += 1)
    samples.push(await load(browser, path, signedIn));
  const key = path === listingPath ? '/listings/:id' : path;
  result.routes[key] = {
    signedIn,
    samples,
    median: Object.fromEntries(
      Object.keys(samples[0])
        .filter((name) => typeof samples[0][name] === 'number')
        .map((name) => [name, median(samples.map((sample) => sample[name]))]),
    ),
    duplicates: samples[0].duplicates,
  };
  console.info(key, JSON.stringify(result.routes[key].median));
}
await mkdir(output, { recursive: true });
await writeFile(join(output, label + '.json'), JSON.stringify(result, null, 2));
const interactionSamples = [];
for (let run = 0; run < runs; run += 1)
  interactionSamples.push(await interactions(browser, listingPath));
result.interactions = {
  samples: interactionSamples,
  median: Object.fromEntries(
    Object.keys(interactionSamples[0])
      .filter((name) => typeof interactionSamples[0][name] === 'number')
      .map((name) => [name, median(interactionSamples.map((s) => s[name]))]),
  ),
};
console.info('interactions', JSON.stringify(result.interactions.median));
await browser.close();
await mkdir(output, { recursive: true });
await writeFile(join(output, label + '.json'), JSON.stringify(result, null, 2));
