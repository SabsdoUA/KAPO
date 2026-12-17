import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const profile = {
  username: "audit_member",
  email: "audit@kapo.invalid",
  avatar_url: null,
  revision: 1,
  first_name: "Private first name",
  last_name: "",
  phone: "",
  country: "",
  city: "",
  shipping_address: "",
  postal_code: "",
};
const preferences = {
  locale: "en",
  theme: "dark",
  version: 0,
  personalization_enabled: false,
  conversation_opt_in: false,
};

test("reload keeps the shell visible and waits for identity before opening a private profile", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  let sessions = 0;
  await page.route("**/api/v1/me", async (route) => {
    sessions++;
    await pending;
    await route.fulfill({ json: { ...profile, preferences } });
  });
  await page.route("**/api/v1/me/profile", (route) => {
    reads++;
    return route.fulfill({ json: profile });
  });
  await page.goto("/profile?from=reload", { waitUntil: "domcontentloaded" });
  try {
    await expect(page.locator("main [aria-busy=true]")).toBeVisible();
    await expect(page.locator(".sidebar")).toBeVisible();
    await expect(page.locator("#root > p, .sidebar .sign-in")).toHaveCount(0);
    expect(reads).toBe(0);
  } finally {
    release();
  }
  await expect(page.locator(".profile-editor")).toBeVisible();
  await page.reload();
  await expect(page.locator(".profile-editor")).toBeVisible();
  await expect(page).toHaveURL(/\/profile\?from=reload$/);
  expect(sessions).toBe(2);
});

for (const width of [1440, 1280, 1024, 768, 390]) {
  for (const locale of ["sk", "en"]) {
    for (const theme of ["dark", "light"]) {
      test(`profile and settings navigation at ${width}px in ${locale}/${theme}`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height: 952 });
        await page.emulateMedia({ reducedMotion: "reduce" });
        await page.addInitScript(
          ({ locale, theme }) => {
            localStorage.setItem("kapo.lang", locale);
            localStorage.setItem("kapo.theme", theme);
          },
          { locale, theme },
        );
        await page.route("**/api/v1/me", (route) =>
          route.fulfill({
            json: {
              ...profile,
              preferences: { ...preferences, locale, theme },
            },
          }),
        );
        await page.route("**/api/v1/me/profile", (route) =>
          route.fulfill({ json: profile }),
        );
        await page.route("**/api/v1/favorites**", (route) =>
          route.fulfill({
            json: { items: [], next_cursor: null },
          }),
        );
        await page.goto("/profile");
        await expect(
          page.getByLabel(locale === "sk" ? "Meno" : "First name", {
            exact: true,
          }),
        ).toHaveValue(profile.first_name);
        if (width <= 660) {
          await page
            .getByRole("button", {
              name: locale === "sk" ? "Hlavné menu" : "Main menu",
            })
            .click();
        }
        const navigation = page.getByRole("navigation", {
          name: locale === "sk" ? "Hlavné menu" : "Main menu",
        });
        await navigation
          .getByRole("link", {
            name: locale === "sk" ? "Nastavenia" : "Settings",
            exact: true,
          })
          .click();
        await expect(page).toHaveURL(/\/account\/settings$/);
        const link = page.getByRole("link", {
          name:
            locale === "sk"
              ? "Prepojiť účet Google"
              : "Link your Google account",
        });
        await expect(link).toBeVisible();
        expect(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        ).toBe(true);
        await link.click();
        await expect(page).toHaveURL(/\/link-google$/);
        await expect(
          page.getByRole("button", { name: /Google/ }),
        ).toBeEnabled();
        await expect(page.locator("html")).toHaveAttribute("lang", locale);
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      });
    }
  }
}

test("profile data resets when the active account changes or expires", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  let account: typeof profile | null = { ...profile };
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      status: account ? 200 : 401,
      json: account ? { ...account, preferences } : {},
    }),
  );
  await page.route("**/api/v1/me/profile", (route) =>
    route.fulfill({
      status: account ? 200 : 401,
      json: account ?? {},
    }),
  );
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({
      json: { items: [], next_cursor: null },
    }),
  );
  await page.goto("/profile");
  const firstName = page.getByLabel("First name", { exact: true });
  await expect(firstName).toHaveValue(profile.first_name);
  account = {
    ...profile,
    email: "second@kapo.invalid",
    first_name: "Second account",
  };
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(firstName).toHaveValue("Second account");
  account = null;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(firstName).toHaveCount(0);
  await expect(
    page.getByRole("main").getByRole("link", { name: "Sign in" }),
  ).toBeVisible();
});

test("existing selling shortcuts open the seller page", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 952 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.route("**/api/v1/listing-drafts", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: /Help me sell/ }).click();
  await expect(page).toHaveURL(/\/sell\?new=/);
  await expect(
    page.getByRole("link", { name: "Sign in to sell" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "KAPO", exact: true }).click();
  await page.getByRole("link", { name: "My listings", exact: true }).click();
  await expect(page).toHaveURL(/\/my-listings$/);
});

test("mobile home keeps search visible while the menus are collapsed", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 664 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.route(/\/api\/v1\/(categories|listings)(\?|$)/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.goto("/");

  const search = page.getByRole("textbox", { name: "Search catalog" });
  const suggestions = page.getByRole("heading", { name: "How can I help?" });
  await expect(search).toBeInViewport();
  await expect(suggestions).toBeHidden();
  await page.getByRole("button", { name: "Expand assistant" }).click();
  await expect(suggestions).toBeVisible();
  await page.getByRole("button", { name: "Collapse assistant" }).click();
  await expect(suggestions).toBeHidden();
  await expect(search).toBeInViewport();

  const menu = page.getByRole("button", { name: "Main menu" });
  const settings = page.getByRole("link", { name: "Settings", exact: true });
  await expect(settings).toBeHidden();
  await menu.click();
  await expect(settings).toBeVisible();
  await settings.focus();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await expect(settings).toBeHidden();
});

test("home keeps sorting in the catalog banner and the AI composer below the action cards", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1920, height: 900 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));
  await page.route(/\/api\/v1\/(categories|listings)(\?|$)/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.goto("/");

  const banner = page.locator(".catalog .hero");
  await expect(banner.getByRole("heading")).toHaveAccessibleName(
    "Tvoje prianie. AI nájde to pravé.",
  );
  await expect(
    banner.getByRole("button", { name: "Najnovšie" }),
  ).toBeVisible();
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const actions = assistant.locator(".quick-actions");
  await expect(actions.getByRole("button", { name: /Pomôcť predať/ })).toBeVisible();
  const cards = await actions.locator(":scope > *").evaluateAll((items) =>
    items.map((item) => item.getBoundingClientRect().toJSON()),
  );
  expect(cards[0].y).toBe(cards[1].y);
  expect(cards[0].x).toBeLessThan(cards[1].x);
  const composer = await assistant.getByRole("textbox").boundingBox();
  expect(composer!.y).toBeGreaterThan(cards[3].bottom);
});

test("the KAPO logo returns to the home catalog and keeps the conversation", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  const sessionId = "a160a582-457e-49d5-8860-cc10bda8d8bc";
  const usage = { remaining: 9, reset_at: "2026-12-04T00:00:00Z" };
  await page.route("**/api/v1/search/sessions", (route) =>
    route.fulfill({ json: { session_id: sessionId, version: 0, usage } }),
  );
  await page.route(`**/api/v1/search/sessions/${sessionId}/turns`, (route) => {
    const version = Number(route.request().headers()["if-match"]);
    return route.fulfill({
      json: {
        session_id: sessionId,
        version: version + 1,
        usage,
        criteria: { condition: [], fulfillment: [], attributes: {}, sort: "relevance" },
        exact_matches: [],
        alternatives: [],
      },
    });
  });

  await page.goto("/");
  const logo = page.getByRole("link", { name: "KAPO", exact: true });
  const composer = page.getByRole("textbox", { name: "Search catalog" });
  const conversation = page.getByRole("list").filter({
    hasText: "Looking for an iPhone 13",
  });
  const hero = page.getByRole("heading", { name: "Your wish. AI finds the right match." });
  await composer.fill("Looking for an iPhone 13");
  await composer.press("Enter");
  await expect(conversation).toBeVisible();
  await expect(hero).toBeHidden();

  await logo.click();
  await expect(page).toHaveURL(/\/$/);
  await expect(hero).toBeVisible();
  await expect(conversation).toBeVisible();

  await page.getByRole("link", { name: "My searches", exact: true }).click();
  await expect(page).toHaveURL(/\/saved-searches$/);
  await logo.click();
  await expect(page).toHaveURL(/\/$/);
  await expect(hero).toBeVisible();
  await expect(conversation).toBeVisible();

  const nextTurn = page.waitForRequest((request) =>
    request.url().endsWith(`/search/sessions/${sessionId}/turns`),
  );
  await composer.fill("Under €300");
  await composer.press("Enter");
  expect((await nextTurn).headers()["if-match"]).toBe("1");
  await expect(conversation.getByText("Under €300", { exact: true })).toBeVisible();
  await expect(hero).toBeHidden();
});

test("private profile waits for session resolution before accepting an avatar", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  let resolveSession = () => {};
  const session = new Promise<void>((resolve) => {
    resolveSession = resolve;
  });
  let profileReads = 0;
  await page.route("**/api/v1/me", async (route) => {
    await session;
    await route.fulfill({ json: { ...profile, preferences } });
  });
  await page.route("**/api/v1/me/profile", (route) => {
    profileReads += 1;
    return route.fulfill({ json: profile });
  });
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({
      json: { items: [], next_cursor: null },
    }),
  );
  await page.route("**/api/v1/me/profile/avatar", (route) =>
    route.fulfill({
      json: {
        ...profile,
        revision: 2,
        avatar_url: "/api/v1/me/profile/avatar?v=2",
      },
    }),
  );
  await page.goto("/profile");
  await expect(page.getByLabel("First name", { exact: true })).toHaveCount(0);
  expect(profileReads).toBe(0);
  resolveSession();
  await expect(page.getByLabel("First name", { exact: true })).toHaveValue(
    profile.first_name,
  );
  await expect(page.getByLabel("Country", { exact: true })).toBeInViewport();
  await expect(
    page.getByRole("button", { name: "Save changes", exact: true }),
  ).toBeInViewport();
  const readsBeforeUpload = profileReads;
  await page.getByLabel("Upload picture", { exact: true }).setInputFiles({
    name: "avatar.png",
    mimeType: "image/png",
    buffer: Buffer.from("synthetic upload"),
  });
  await expect(
    page.getByRole("button", { name: "Remove picture", exact: true }),
  ).toBeVisible();
  expect(profileReads).toBe(readsBeforeUpload);
});

for (const width of [390, 1440]) {
  for (const theme of ["light", "dark"]) {
    test(`routes render without animating or replacing main at ${width}px in ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.emulateMedia({ reducedMotion: "no-preference" });
      await page.addInitScript((theme) => {
        localStorage.setItem("kapo.lang", "en");
        localStorage.setItem("kapo.theme", theme);
        document.addEventListener("animationstart", (event) => {
          if ((event.target as Element).matches("main, main > :last-child, .auth-content")) {
            document.documentElement.dataset.routeAnimation = event.animationName;
          }
        });
      }, theme);
      await page.route("**/api/v1/**", (route) =>
        route.fulfill({ json: { items: [], next_cursor: null } }),
      );
      await page.route("**/api/v1/me", (route) =>
        route.fulfill({ json: { ...profile, preferences: { ...preferences, theme } } }),
      );
      await page.route("**/api/v1/me/profile", (route) => route.fulfill({ json: profile }));
      const main = page.locator("#main-content");
      const entered = async (path: string) => {
        await page.waitForURL(url=>url.pathname===path);
        const content = main.locator(":scope > :last-child");
        await expect(content).toBeVisible();
        await expect(main.locator("[data-page-pending]")).toHaveCount(0);
        await expect(main).toHaveAttribute("data-original", "yes");
        await expect(main).toHaveCSS("animation-name", "none");
        await expect(content).toHaveCSS("animation-name", "none");
        await expect(content).toHaveCSS("opacity", "1");
        await expect(page.locator("html")).not.toHaveAttribute("data-route-animation", /.+/);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      };
      const navigate = async (path: string) => {
        if (width === 390) await page.locator(".mobile-menu-toggle").click();
        await page.locator(`#primary-navigation a[href="${path}"]`).press("Enter");
        await entered(path);
      };
      await page.goto("/");
      await main.evaluate(node=>node.setAttribute("data-original","yes"));
      await entered("/");
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await navigate("/profile");
      const first = page.getByLabel("First name", { exact: true });
      await first.fill("Unsaved");
      await page.evaluate(() => {
        history.pushState(history.state, "", "?sort=newest");
        dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
      });
      await expect(first).toHaveValue("Unsaved");
      await expect(first).toBeFocused();
      await entered("/profile");
      await page.locator(".sidebar .sell").click();
      await entered("/sell");
      await expect(page.locator("#listing-title")).toBeEditable();
      await navigate("/account/settings");
      await navigate("/saved-searches");
      await page.locator('main a[href="/saved-searches/alerts"]').click();
      await entered("/saved-searches/alerts");
      await page.goBack();
      await entered("/saved-searches");
      await page.goForward();
      await entered("/saved-searches/alerts");
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goBack();
      await expect(page.locator(".history-skeleton")).toHaveCount(0);
      await expect(page.locator('main a[href="/saved-searches/alerts"]')).toBeVisible();
      await entered("/saved-searches");
      await page.reload();
      await expect(page.locator('main a[href="/saved-searches/alerts"]')).toBeVisible();
      await expect(page.locator("html")).not.toHaveAttribute("data-route-animation", /.+/);
    });
  }
}

test("sidebar focus warms only the page code and keeps loading text off screen", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const moduleGate = Promise.withResolvers<void>();
  const dataGate = Promise.withResolvers<void>();
  const moduleUrl = /\/src\/app\/ProfilePage\.tsx(?:\?|$)/;
  let reads = 0;
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { ...profile, preferences } }),
  );
  await page.route(moduleUrl, async (route) => {
    await moduleGate.promise;
    await route.continue();
  });
  await page.route("**/api/v1/me/profile", async (route) => {
    reads++;
    await dataGate.promise;
    await route.fulfill({ json: profile });
  });
  await page.goto("/");
  const link = page.locator('#primary-navigation a[href="/profile"]');
  const pending = page.locator("main [data-page-pending]");
  try {
    const request = page.waitForRequest(moduleUrl);
    await link.focus();
    await request;
    expect(reads).toBe(0);
    await link.press("Enter");
    await expect(pending.getByText("Loading…")).toHaveCSS("clip-path", "inset(50%)");
    await expect(pending.locator(".pending-lines")).toHaveCSS("opacity", "1");
    moduleGate.resolve();
    await expect.poll(() => reads).toBeGreaterThan(0);
    await expect(pending.getByText("Loading…")).toHaveCSS("clip-path", "inset(50%)");
    await expect(pending.locator(".placeholder-title")).toBeVisible();
  } finally {
    moduleGate.resolve();
    dataGate.resolve();
  }
  await expect(page.getByLabel("First name")).toHaveValue(profile.first_name);
  await expect(pending).toHaveCount(0);
});

test("rapid navigation ignores a late profile response", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { ...profile, preferences } }),
  );
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/api/v1/me/profile", async (route) => {
    await delayed;
    await route.fulfill({ json: profile });
  });
  await page.goto("/");
  const request = page.waitForRequest("**/api/v1/me/profile");
  await page.locator('#primary-navigation a[href="/profile"]').click();
  await request;
  await expect(page.locator("main [data-page-pending]")).toBeVisible();
  await page.locator(".sidebar .sell").click();
  release();
  const title = page.locator("#listing-title");
  await title.fill("Desk");
  await expect(title).toHaveValue("Desk");
  await expect(page).toHaveURL(/\/sell/);
});
