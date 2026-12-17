import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

test.use({
  launchOptions: {
    ignoreDefaultArgs: ["--hide-scrollbars"],
    args: ["--disable-features=OverlayScrollbar,FluentOverlayScrollbar"],
  },
});

const sessionId = "a160a582-457e-49d5-8860-cc10bda8d8bc";
const listing = {
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b21",
  title: "Test desk",
  price: { amount_cents: 2000, currency: "EUR" },
  condition: "used",
  location: "Nitra",
  image_url: "/alpha/03cec.webp",
  seller: { id: "seller", display_name: "Seller" },
  purchase_eligible: true,
  fulfillment_options: [],
};

const result = {
  session_id: sessionId,
  version: 1,
  criteria: { condition: [], fulfillment: [], attributes: {}, sort: "relevance" },
  exact_matches: [],
  alternatives: [],
};

async function routes(page: Page) {
  await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
  await page.route(/\/api\/v1\/(categories|listings)(\?|$)/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/search/sessions", (route) =>
    route.fulfill({ status: 201, json: { session_id: sessionId, version: 0 } }),
  );
}

function gate() {
  let open = () => {};
  const wait = new Promise<void>((resolve) => (open = resolve));
  return { wait, open };
}

test("search reports slow, empty, failed and timed-out requests and retries in the same conversation", async ({
  page,
}) => {
  await routes(page);
  await page.clock.install();
  await page.setViewportSize({ width: 390, height: 844 });
  const slow = gate();
  let requests = 0;
  await page.route("**/sessions/*/turns", async (route) => {
    requests++;
    if (requests === 1) {
      await slow.wait;
      return route.fulfill({ json: result });
    }
    if (requests === 2) return route.fulfill({ status: 503 });
    if (requests === 3) return route.fulfill({ status: 504 });
    return route.fulfill({
      json: { ...result, version: 2, exact_matches: [listing] },
    });
  });
  await page.goto("/");
  const input = page.locator(".search-composer textarea");
  const status = page.locator(".search-feedback").getByRole("status");
  await input.fill("Find a desk");
  await input.press("Enter");
  await expect(status).toHaveText("Hľadáme produkty…");
  const pendingY = (await input.boundingBox())!.y;
  await page.clock.runFor(4_000);
  await expect(status).toHaveText("Hľadáme produkty…");

  await page.locator(".mobile-menu-toggle").click();
  await page.getByRole("button", { name: "English", exact: true }).click();
  await expect(status).toHaveText("Searching for products…");
  await page.locator(".mobile-menu-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  slow.open();
  await expect(status).toHaveText("No matching listings found.");
  await expect(page.getByLabel("Conversation", { exact: true }).getByText("Find a desk")).toBeVisible();
  expect(Math.abs((await input.boundingBox())!.y - pendingY)).toBeLessThan(3);

  await input.fill("Newer desk");
  await input.press("Enter");
  await expect(status).toHaveText("AI search is temporarily unavailable.");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(status).toHaveText("The search timed out.");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(status).toHaveText("Search results are ready.");
  await expect(page.getByRole("link", { name: /Test desk/ })).toBeVisible();
  expect(requests).toBe(4);
});

test("a late model review cannot overwrite the next search", async ({ page }) => {
  await routes(page);
  const review = gate();
  const next = gate();
  await page.route("**/sessions/*/review", async (route) => {
    await review.wait;
    await route.fulfill({ json: { ...result, answer: "Old review" } }).catch(() => {});
  });
  let count = 0;
  await page.route("**/sessions/*/turns", async (route) => {
    if (++count === 1)
      return route.fulfill({ json: { ...result, model_review_pending: true } });
    await next.wait;
    return route.fulfill({ json: { ...result, version: 2, answer: "New reply" } });
  });
  await page.goto("/");
  const input = page.locator(".search-composer textarea");
  const status = page.locator(".search-feedback").getByRole("status");
  await input.fill("First request");
  await input.press("Enter");
  await expect(status).toContainText("AI ešte overuje");
  await input.fill("Second request");
  await input.press("Enter");
  await expect(status).toHaveText("Hľadáme produkty…");
  review.open();
  await expect(status).toHaveText("Hľadáme produkty…");
  next.open();
  await expect(status).toHaveText("New reply");
  await expect(page.locator(".history-thread").getByText("Old review")).toHaveCount(0);
});

for (const mobile of [false, true]) {
  test(`preferences preserve navigation, drafts and focus (${mobile ? "mobile" : "desktop"})`, async ({
    page,
  }) => {
    await routes(page);
    await page.setViewportSize(mobile ? { width: 320, height: 760 } : { width: 1440, height: 900 });
    await page.goto("/");
    const input = page.locator(".search-composer textarea");
    await input.fill("Unsent search");
    const html = page.locator("html");
    const en = page.getByRole("button", { name: "English", exact: true });
    const sk = page.getByRole("button", { name: "slovenčina", exact: true });
    const menu = page.locator(".mobile-menu-toggle");
    const themes = page.locator(".theme-preference button");

    async function switchBoth() {
      await themes.first().waitFor({ state: "attached" });
      if (mobile && await menu.count() && await menu.getAttribute("aria-expanded") === "false") await menu.click();
      await expect(sk).toHaveText("SK");
      await expect(en).toHaveText("EN");
      await expect(sk.locator("img")).toBeVisible();
      await expect(en.locator("img")).toBeVisible();
      const bounds = await en.evaluate((element) => {
        const button = element.getBoundingClientRect();
        return button.left >= 0 && button.right <= innerWidth && element.scrollWidth <= element.clientWidth;
      });
      expect(bounds).toBe(true);
      await en.focus();
      await en.press("Enter");
      await expect(en).toBeFocused();
      await expect(html).toHaveAttribute("lang", "en");
      if (await input.count()) {
        expect(await page.locator(".search-composer .send").evaluate((button) => {
          const box = button.getBoundingClientRect();
          const assistant = button.closest(".assistant")!.getBoundingClientRect();
          return box.left >= assistant.left && box.right <= assistant.right;
        })).toBe(true);
      }
      await themes.nth(1).click();
      await expect(html).toHaveAttribute("data-theme", "light");
      await themes.nth(0).click();
      await expect(html).toHaveAttribute("data-theme", "dark");
      await sk.click();
      await expect(html).toHaveAttribute("lang", "sk");
    }

    await page.evaluate(() => {
      const root = document.documentElement;
      const animate = root.animate.bind(root);
      root.animate = (frames, options) => {
        if (typeof options === "object" &&
            options.pseudoElement === "::view-transition-new(root)" &&
            !Array.isArray(frames) && frames?.clipPath)
          root.dataset.testThemeReveal = "circle";
        return animate(frames, options);
      };
    });
    await switchBoth();
    await expect(html).toHaveAttribute("data-test-theme-reveal", "circle");
    await page.evaluate(() => {
      const language = document.querySelectorAll<HTMLButtonElement>(".language-switch button");
      language[1]!.click();
      language[0]!.click();
    });
    await expect(html).toHaveAttribute("lang", "sk");
    await expect(input).toHaveValue("Unsent search");
    await page.goto("/?sort=newest");
    await switchBoth();
    await expect(page).toHaveURL(/\?sort=newest$/);

    await page.goto("/sign-in");
    const email = page.locator("#auth-email");
    await email.fill("unsaved@example.test");
    await switchBoth();
    await expect(email).toHaveValue("unsaved@example.test");
    await page.evaluate(() => {
      const buttons = document.querySelectorAll<HTMLButtonElement>(".theme-preference button");
      buttons[1]!.click();
      buttons[0]!.click();
      buttons[1]!.click();
    });
    await expect(html).toHaveAttribute("data-theme", "light");
    await en.click();
    await page.reload();
    await expect(html).toHaveAttribute("lang", "en");
    await expect(html).toHaveAttribute("data-theme", "light");

    await page.evaluate(() => Object.defineProperty(document, "startViewTransition", { value: undefined }));
    await themes.nth(0).click();
    await expect(html).toHaveAttribute("data-theme", "dark");
    await expect(html).not.toHaveAttribute("data-theme-reveal");

    await page.emulateMedia({ reducedMotion: "reduce" });
    await sk.click();
    expect(await page.locator(".language-switch").evaluate(
      (element) => getComputedStyle(element, "::before").transitionDuration,
    )).toBe("0s");
    await themes.nth(1).click();
    await expect(html).toHaveAttribute("data-theme", "light");
    await expect(html).not.toHaveAttribute("data-theme-reveal");
  });
}

test("catalog and listing keep loading geometry and confirm a saved favorite", async ({ page }) => {
  const catalog = gate();
  const detail = gate();
  const favorite = gate();
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "buyer@example.test", username: "Buyer" } }),
  );
  await page.route(/\/api\/v1\/favorites\?/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/favorites/" + listing.id, async (route) => {
    await favorite.wait;
    return route.fulfill({ json: { listing_id: listing.id, listing } });
  });
  await page.route(/\/api\/v1\/listings\?/, async (route) => {
    await catalog.wait;
    return route.fulfill({ json: { items: [listing], next_cursor: null } });
  });
  await page.route("**/api/v1/listings/" + listing.id, async (route) => {
    await detail.wait;
    return route.fulfill({ json: { ...listing, gallery: [], attributes: {}, description: "Wooden desk", category: { labels: { sk: "Nábytok", en: "Furniture" } } } });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const placeholder = page.locator(".catalog-placeholder-photo").first();
  await expect(placeholder).toBeVisible();
  const photoHeight = (await placeholder.boundingBox())!.height;
  catalog.open();
  const card = page.getByRole("link", { name: /Test desk/ });
  await expect(card).toBeVisible();
  expect(Math.abs((await card.locator("img").boundingBox())!.height - photoHeight)).toBeLessThan(2);

  const save = page.locator(".heart");
  await save.click();
  await expect(save).toHaveAttribute("aria-busy", "true");
  await expect(save).toHaveAttribute("aria-pressed", "false");
  favorite.open();
  await expect(save).toHaveAttribute("aria-pressed", "true");
  await expect(save).toHaveAttribute("aria-busy", "false");

  await card.click();
  const detailPhoto = page.locator(".detail-photo.skeleton");
  await expect(detailPhoto).toBeVisible();
  await expect(page.locator("main > .detail")).toHaveCSS("animation-name","none");
  const detailHeight = (await detailPhoto.boundingBox())!.height;
  detail.open();
  await expect(page.locator("main > .detail")).toHaveCSS("animation-name","none");
  await expect(page.getByRole("heading", { name: listing.title })).toBeVisible();
  expect(Math.abs((await page.locator(".detail-photo").boundingBox())!.height - detailHeight)).toBeLessThan(2);
});

test("seller form keeps a draft through preferences and reports a failed photo upload", async ({ page }) => {
  const transfer = gate();
  const draftId = "45ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const draft = {
    id: draftId, version: 0, photos: [], proposed_fields: {},
    confirmed_fields: [], missing_required: ["photos"],
    pricing_advice: [], confirmation_hash: "a".repeat(64),
  };
  await routes(page);
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "seller@example.test", username: "Seller" } }),
  );
  const collection = "**/api/v1/listing-drafts";
  await page.route(collection, (route) => route.fulfill({ status: 201, json: draft }));
  await page.route(collection + "/" + draftId, (route) => route.fulfill({ json: draft }));
  await page.route(collection + "/" + draftId + "/images", (route) =>
    route.fulfill({ json: { image_id: "photo", upload_url: "/mock-photo-transfer" } }),
  );
  await page.route("**/mock-photo-transfer", async (route) => {
    await transfer.wait;
    return route.fulfill({ status: 503 });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Sell an item" }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await title.fill("Unsaved desk");
  await page.getByRole("button", { name: "slovenčina", exact: true }).click();
  await page.locator(".theme-preference button").nth(1).click();
  await page.getByRole("button", { name: "English", exact: true }).click();
  await expect(title).toHaveValue("Unsaved desk");
  await page.locator('.listing-editor input[type="file"]').setInputFiles("frontend/public/alpha/03cec.webp");
  const save = page.getByRole("button", { name: "Save draft" });
  await save.click();
  await expect(save).toHaveAttribute("aria-busy", "true");
  await expect(page.getByRole("progressbar", { name: "Uploading" })).toBeVisible();
  transfer.open();
  await expect(page.getByRole("progressbar", { name: "Uploading" })).toHaveCount(0);
  await expect(page.locator(".listing-editor").getByRole("alert").first()).toBeVisible();
  await expect(title).toHaveValue("Unsaved desk");
});

test.describe("assistant sidebar", () => {
  test("suggestions do not acquire a scrollbar during rapid fades", async ({ page }) => {
    await routes(page);
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto("/");
    const input = page.locator(".search-composer textarea");
    const panel = page.locator(".assistant-welcome-body");
    await expect(panel).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await panel.evaluate((element) => {
      const samples: number[][] = [];
      const sample = () => {
        const input = document.querySelector(".search-composer textarea")!;
        samples.push([element.offsetWidth - element.clientWidth, input.clientWidth, input.getBoundingClientRect().top]);
        if (samples.length < 90) requestAnimationFrame(sample);
      };
      Object.assign(element, { samples });
      sample();
    });
    for (const text of ["x", "", "x", "", "x", ""]) {
      await input.fill(text);
      await page.waitForTimeout(70);
    }
    await expect(panel).toBeVisible();
    await expect(input).toBeFocused();
    const samples = await panel.evaluate((element) =>
      (element as HTMLElement & { samples: number[][] }).samples,
    );
    expect(samples.length).toBeGreaterThan(3);
    expect(new Set(samples.map((s) => s.join(","))).size).toBe(1);
    expect(samples[0][0]).toBe(0);
    // Force genuine overflow and reach the last suggestion with the keyboard.
    await page.addStyleTag({ content: ".quick-actions > * { min-height: 340px !important; }" });
    await expect.poll(() => panel.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true);
    await panel.locator(".quick-actions > *").first().focus();
    for (let i = 0; i < 3; i++) await page.keyboard.press("Tab");
    await expect.poll(() => panel.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  });

  test("reset cancels the pending indicator and late replies cannot replace a fresh turn", async ({ page }) => {
    await routes(page);
    await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
    const first = gate();
    const started = gate();
    let count = 0;
    await page.route("**/sessions/*/turns", async (route) => {
      if (++count === 1) {
        started.open();
        await first.wait;
        return route.fulfill({ json: { ...result, answer: "Stale reply" } }).catch(() => {});
      }
      return route.fulfill({ json: { ...result, answer: "Fresh reply" } });
    });
    await page.goto("/");
    const input = page.locator(".search-composer textarea");
    const indicator = page.locator(".product-search-icon");
    await input.fill("old desk");
    await input.press("Enter");
    await started.wait;
    await expect(indicator).toBeVisible();
    await expect(page.locator(".search-feedback [role=status]")).toHaveText("Searching for products…");
    await expect(input).toBeEditable();
    await page.locator(".assistant-reset").click();
    await expect(indicator).toHaveCount(0);
    await expect(input).toBeFocused();
    await input.fill("new desk");
    await input.press("Enter");
    await expect(page.locator(".history-thread")).toContainText("Fresh reply");
    first.open();
    await expect(indicator).toHaveCount(0);
    await expect(page.locator(".history-thread")).not.toContainText("Stale reply");
  });

  test("mobile search survives rapid close and reopen with reduced motion", async ({ page }) => {
    await routes(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript(() => localStorage.setItem("kapo.theme", "light"));
    const pending = gate();
    await page.route("**/sessions/*/turns", async (route) => {
      await pending.wait;
      await route.fulfill({ json: { ...result, answer: "Long reply ".repeat(120) } });
    });
    await page.goto("/");
    const input = page.locator(".search-composer textarea");
    await input.fill("stôl");
    await input.press("Enter");
    const dots = page.locator(".search-activity i").first();
    await expect(dots).toHaveCSS("animation-name", "none");
    const toggle = page.locator(".assistant-toggle");
    const thread = page.locator(".history-thread");
    await toggle.focus();
    await toggle.press("Enter");
    await expect(thread).toBeHidden();
    await expect(input).toBeEditable();
    await page.emulateMedia({ reducedMotion: "no-preference" });
    for (let i = 0; i < 3; i++) await toggle.press("Enter");
    await expect(toggle).toBeFocused();
    await expect(thread).toBeVisible();
    await expect(dots).toHaveCSS("animation-name", "search-dot");
    pending.open();
    await expect(dots).toHaveCount(0);
    await expect(thread).toContainText("Long reply");
    await thread.focus();
    await thread.press("Home");
    await expect.poll(() => thread.evaluate((e) => e.scrollTop)).toBe(0);
    await thread.press("End");
    await expect.poll(() => thread.evaluate((e) => e.scrollTop)).toBeGreaterThan(0);
  });
});

test("mobile catalog reserves the count and keeps cards and focus during sorting", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await routes(page);
  const initial = gate();
  const sorting = gate();
  await page.route(/\/api\/v1\/listings\?/, async (route) => {
    const newest = route.request().url().includes("sort=newest");
    await (newest ? sorting : initial).wait;
    return route.fulfill({ json: { items: [listing], next_cursor: null } });
  });
  await page.goto("/");
  const grid = page.locator(".catalog .grid");
  await expect(grid).toBeVisible();
  const y = (await grid.boundingBox())!.y;
  initial.open();
  const card = page.getByRole("link", { name: /Test desk/ });
  await expect(card).toBeVisible();
  expect(Math.abs((await grid.boundingBox())!.y - y)).toBeLessThan(2);
  const main = await page.locator("main").elementHandle();
  const sort = page.locator(".sort-tabs button").nth(1);
  await sort.press("Enter");
  await expect(page.locator(".catalog")).toHaveAttribute("aria-busy", "true");
  await expect(card).toBeVisible();
  await expect(sort).toBeFocused();
  sorting.open();
  await expect(page.locator(".catalog")).toHaveAttribute("aria-busy", "false");
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await page.goForward();
  await expect(page).toHaveURL(/sort=newest/);
  expect(await main.evaluate((node) => node.isConnected)).toBe(true);
});

test("hidden profile art waits for desktop and the form reserves mobile space", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const profile = { username: "buyer", email: "buyer@example.test", first_name: "Test" };
  const ready = gate();
  const images: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("profile-mascot")) images.push(request.url());
  });
  await page.route("**/api/v1/me", (route) => route.fulfill({ json: profile }));
  await page.route("**/api/v1/me/profile", async (route) => {
    await ready.wait;
    return route.fulfill({ json: profile });
  });
  await page.goto("/profile");
  await expect(page.locator(".profile-page [data-page-pending]")).toBeVisible();
  await expect(page.locator(".assistant")).not.toBeInViewport();
  ready.open();
  await expect(page.locator(".profile-page input").first()).toBeVisible();
  expect(images).toHaveLength(0);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect.poll(() => images.length).toBe(1);
});
