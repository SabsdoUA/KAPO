import {
  test,
  expect,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";
const session_id = "a160a582-457e-49d5-8860-cc10bda8d8bc";
const listing = {
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b21",
  title: "Lipstick",
  price: { amount_cents: 990, currency: "EUR" },
  condition: "new",
  location: "Košice",
  image_url: "/alpha/03cec.webp",
  seller: { id: "seller", display_name: "Seller" },
  purchase_eligible: true,
  fulfillment_options: [],
};
async function setup(page: Page, theme: string, turns: object[]) {
  await page.route("**/api/v1/me", (r) =>
    r.fulfill({ json: { username: "test", email: "test@kapo.invalid", preferences: { theme } } }),
  );
  await page.route(/\/api\/v1\/(categories|listings)(\?|$)/, (r) =>
    r.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/search/sessions", (r) =>
    r.fulfill({ status: 201, json: { session_id, version: 0 } }),
  );
  let version = 0;
  await page.route("**/sessions/*/turns", (r) =>
    r.fulfill({
      json: {
        session_id,
        version: ++version,
        criteria: {
          condition: [],
          fulfillment: [],
          attributes: {},
          sort: "relevance",
        },
        exact_matches: [],
        similar_matches: [],
        alternatives: [],
        ...turns[version - 1],
      },
    }),
  );
}
async function ask(page: Page, query: string) {
  const input = page.locator(".search-composer textarea");
  await input.fill(query);
  await input.press("Enter");
}

for (const locale of ["sk", "en"])
  for (const theme of ["dark", "light"]) {
    test(
      "keyboard and save states " + locale + " " + theme,
      async ({ page }) => {
        const sk = locale === "sk";
        await page.addInitScript(
          ({ locale, theme }) => {
            localStorage.setItem("kapo.theme", theme);
            localStorage.setItem("kapo.lang", locale);
          },
          { locale, theme },
        );
        const criteria = {
          query: "lipstick",
          condition: [],
          fulfillment: [],
          attributes: {},
          sort: "relevance",
        };
        await setup(page, theme, [
          { criteria, exact_matches: [listing] },
          {
            criteria: {
              ...criteria,
              query: "long".repeat(35),
              max_cents: 1500,
              geography: "Bratislava",
              brand: "Sample",
              color: "red",
              condition: ["new"],
            },
            exact_matches: [listing],
          },
        ]);
        let release!: () => void;
        const wait = new Promise<void>((resolve) => {
          release = resolve;
        });
        const keys: string[] = [];
        await page.route("**/api/v1/saved-searches", async (r) => {
          const req = r.request();
          if (req.method() !== "POST")
            return r.fulfill({ json: { items: [], next_cursor: null } });
          expect(req.postDataJSON()).toEqual({
            criteria,
            explicit_confirmation: true,
            channels: ["kapo"],
          });
          keys.push(req.headers()["idempotency-key"]);
          await wait;
          return r.fulfill(
            keys.length === 1
              ? { status: 503 }
              : { status: 201, json: { id: "test" } },
          );
        });
        await page.goto("/");
        await ask(page, "ruz");
        const footer = page.locator(".assistant-footer");
        const watch = footer.locator(".watch-search");
        const summary = watch.locator("summary");
        const button = watch.getByRole("button");
        const hint = footer.locator(".watch-search + small");
        async function layout() {
          await expect(hint).toBeVisible();
          if (page.viewportSize()!.width > 1050)
            await expect(hint).toBeInViewport({ ratio: 1 });
          const bounds = await footer.evaluate((el) => {
            const rect = (selector: string) =>
              el.querySelector(selector)!.getBoundingClientRect();
            const form = rect("form"),
              panel = rect("details");
            return [
              form.x - panel.x,
              form.width - panel.width,
              rect("details + small").top > panel.bottom,
              el.scrollWidth <= el.clientWidth,
              el.querySelector("details")!.scrollWidth <=
                el.querySelector("details")!.clientWidth,
            ];
          });
          expect(bounds).toEqual([0, 0, true, true, true]);
        }
        await expect(summary).toHaveText(
          sk ? "Sledovať toto vyhľadávanie" : "Watch this search",
        );
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        for (const width of [360, 1440, 3440]) {
          await page.setViewportSize({
            width,
            height: width === 360 ? 800 : 960,
          });
          await expect(button).toBeHidden();
          await layout();
          await summary.press("Enter");
          await expect(summary).toBeFocused();
          await expect(summary).toHaveCSS("outline-style", "solid");
          await expect(button).toBeVisible();
          await layout();
          await summary.press("Space");
        }
        await summary.press("Enter");
        await page.keyboard.press("Tab");
        await expect(button).toBeFocused();
        await button.press("Enter");
        await expect(button).toBeDisabled();
        await expect(button).toHaveText(sk ? "Ukladám…" : "Saving…");
        await layout();
        release();
        await expect(watch.getByRole("alert")).toBeVisible();
        await layout();
        await button.click();
        await expect(watch.getByRole("status")).toHaveText(
          sk ? "Vyhľadávanie uložené." : "Search saved.",
        );
        expect(keys[0]).toBeTruthy();
        expect(keys).toEqual([keys[0], keys[0]]);
        await layout();
        await ask(page, "under 15");
        await expect(button).toBeHidden();
        await summary.press("Enter");
        await expect(watch.locator("li")).toHaveCount(6);
        await summary
          .locator("span")
          .evaluate((el) => (el.textContent = el.textContent!.repeat(3)));
        for (const width of [360, 1440]) {
          await page.setViewportSize({ width, height: 800 });
          await layout();
          await expect(button).toBeVisible();
          await button.scrollIntoViewIfNeeded();
          await expect(button).toBeInViewport({ ratio: 1 });
          await expect(footer.locator("textarea")).toBeEditable();
        }
      },
    );
  }
