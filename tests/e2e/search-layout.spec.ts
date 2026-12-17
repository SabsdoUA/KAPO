import {
  test,
  expect,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";
const session_id = "a160a582-457e-49d5-8860-cc10bda8d8bc";
const listings = Array.from({ length: 9 }, (_, i) => ({
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b2" + i,
  title:
    ["L'Oreal Paris Color Riche", "Očná ceruzka/Eye pencil"][i] ??
    "Listing " + i,
  price: { amount_cents: 990 + i, currency: "EUR" },
  condition: "new",
  location: "Košice",
  image_url: "/alpha/03cec.webp",
  seller: { id: "seller", display_name: "Seller" },
  purchase_eligible: true,
  fulfillment_options: [],
}));
async function setup(page: Page, turns: object[]) {
  await page.route("**/api/v1/me", (r) => r.fulfill({ status: 401 }));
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

for (const lang of ["sk", "en"])
  for (const theme of ["dark", "light"]) {
    test("ruz: distinct results in " + lang + " " + theme, async ({ page }) => {
      await page.addInitScript(
        ({ lang, theme }) => {
          localStorage.setItem("kapo.lang", lang);
          localStorage.setItem("kapo.theme", theme);
        },
        { lang, theme },
      );
      await setup(page, [
        { exact_matches: [listings[0]], similar_matches: [listings[1]] },
      ]);
      await page.goto("/");
      await ask(page, "ruz");
      const results = page.locator(".ai-results");
      await expect(results.locator("h1")).toHaveText(
        lang === "sk" ? "Zodpovedajúce ponuky" : "Matching listings",
      );
      await expect(results.locator(".count")).toHaveText(
        lang === "sk" ? "1 presná zhoda" : "1 exact match",
      );
      await expect(results.locator("h2")).toHaveText(
        lang === "sk" ? "Podobné ponuky" : "Similar listings",
      );
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      for (const width of [390, 768, 1440, 3440]) {
        await page.setViewportSize({
          width,
          height: width === 3440 ? 1280 : 960,
        });
        const layout = await results.evaluate((el) => {
          const box = (s: string) =>
            el.querySelector(s)!.getBoundingClientRect();
          const primary = box(".grid"),
            secondary = box(":scope > section .grid"),
            heading = box("h2");
          return {
            before: heading.top - primary.bottom,
            after: secondary.top - heading.bottom,
            left: [primary.left, secondary.left, heading.left, box("h1").left],
            fraction: box(".card").width / primary.width,
            overflow: [
              el,
              document.documentElement,
              ...el.querySelectorAll("h1,h2,.grid,.count"),
            ].some((n) => n.scrollWidth > n.clientWidth + 1),
          };
        });
        expect(layout.before).toBeGreaterThanOrEqual(width === 390 ? 24 : 32);
        expect(layout.before).toBeLessThanOrEqual(40);
        expect(layout.after).toBeGreaterThanOrEqual(12);
        expect(layout.after).toBeLessThanOrEqual(16);
        expect(new Set(layout.left).size).toBe(1);
        expect(layout.fraction).toBeLessThan(0.51);
        expect(layout.overflow).toBe(false);
      }
    });
  }
test("catalog sort is absent during search and refinements preserve relevance", async ({
  page,
}) => {
  const exact = [
    listings[5],
    listings[2],
    listings[7],
    listings[3],
    listings[4],
  ];
  const similar = [listings[8], listings[1]];
  await setup(page, [
    { exact_matches: exact, similar_matches: similar },
    { exact_matches: [listings[0]], visual_search: true },
    { similar_matches: similar },
    {
      alternatives: [
        { listing: listings[0], unmet_constraints: ["max_cents"] },
      ],
      catalog_previews: [{ ...listings[2], purchase_eligible: false }],
    },
    {},
  ]);
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.goto("/");
  const tabs = page.locator(".sort-tabs");
  await tabs.getByText("Popular").click();
  await expect(tabs.getByText("Popular")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await ask(page, "desk");
  const results = page.locator(".ai-results");
  await expect(
    results.locator(":scope > .grid .listing-card-copy strong"),
  ).toHaveText(exact.map((x) => x.title));
  await expect(results.locator("section .listing-card-copy strong")).toHaveText(
    similar.map((x) => x.title),
  );
  await expect(page.locator(".hero-controls,.sort-tabs")).toHaveCount(0);
  await expect(results.locator("details")).toBeVisible();
  const last = await results
    .locator(":scope > .grid .card")
    .last()
    .boundingBox();
  const heading = await results.locator("h2").boundingBox();
  expect(heading!.y).toBeGreaterThan(last!.y + last!.height);
  await ask(page, "model");
  await expect(results.locator("h1")).toHaveText("Exact model matches");
  await expect(results.locator(".grid")).toHaveCount(1);
  await ask(page, "smaller");
  await expect(results.locator(".ai-results-note")).toBeVisible();
  await expect(results.locator(".count")).toHaveText("0 exact matches");
  await expect(results.locator(":scope > .grid")).toHaveCount(0);
  await expect(results.locator("section .card")).toHaveCount(2);
  await ask(page, "under 5");
  await expect(results.locator("h2")).toHaveText([
    "Alternatives outside your filters",
    "Alpha catalog examples",
  ]);
  await expect(
    results.getByText("These sample items are unavailable for purchase."),
  ).toBeVisible();
  await expect(results.locator(".count")).toHaveText("0 exact matches");
  await ask(page, "no matches");
  await expect(results.locator(".grid,h2")).toHaveCount(0);
  await expect(results.locator("a")).toBeVisible();
  await page.locator(".assistant-reset").click();
  await expect(tabs.locator("button")).toHaveText([
    "For you",
    "Newest",
    "Popular",
  ]);
  await tabs.getByText("Newest").click();
  await expect(tabs.getByText("Newest")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});
