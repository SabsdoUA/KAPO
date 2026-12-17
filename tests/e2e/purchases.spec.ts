import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const order = {
  id: "7c1e0f4e-2b8a-4c55-9d0e-3f1a2b3c4d01",
  number: "KP-TEST01",
  role: "buyer",
  status: "awaiting_seller",
  version: 1,
  listing: {
    id: "l1",
    title: "Lampa s veľmi dlhým názvom do obývacej izby",
    image_url: "",
  },
  total_cents: 12500,
  currency: "EUR",
  delivery: { carrier: "packeta", service: "pickup_point" },
  completed: false,
  review: null,
};

async function open(page: Page, lang: string, items: object[]) {
  await page.addInitScript(
    (value) => localStorage.setItem("kapo.lang", value),
    lang,
  );
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "buyer@example.test", username: "buyer" } }),
  );
  await page.route("**/api/v1/orders?*", (route) =>
    route.fulfill({ json: { items } }),
  );
  await page.goto("/purchases");
}

const overflow = (page: Page) =>
  page.evaluate(() => {
    const main = document.querySelector("main")!;
    return main.scrollWidth - main.clientWidth;
  });

for (const [lang, title, empty, browse] of [
  ["sk", "Moje nákupy", "Zatiaľ žiadne nákupy", "Prehliadať ponuky"],
  ["en", "My purchases", "No purchases yet", "Browse listings"],
] as const) {
  test(`empty purchases show one centred card (${lang})`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await open(page, lang, []);
    await expect(
      page.getByRole("heading", { level: 1, name: title }),
    ).toHaveClass("sr-only");
    const card = page.locator(".empty-state");
    await expect(card.getByRole("heading", { name: empty })).toBeVisible();
    await expect(card.getByRole("link", { name: browse })).toHaveAttribute(
      "href",
      "/",
    );
    const main = (await page.locator("main").boundingBox())!;
    const box = (await card.boundingBox())!;
    expect(
      Math.abs(box.x + box.width / 2 - main.x - main.width / 2),
    ).toBeLessThan(10);
    expect(
      Math.abs(box.y + box.height / 2 - main.y - main.height / 2),
    ).toBeLessThan(10);
    await page.setViewportSize({ width: 320, height: 700 });
    expect(await overflow(page)).toBeLessThanOrEqual(0);
  });
}

test("purchases list orders and the review action", async ({ page }) => {
  await open(page, "en", [
    order,
    { ...order, id: "done", status: "accepted", completed: true },
  ]);
  await expect(page.locator(".order-row")).toHaveCount(2);
  await expect(page.locator(".empty-state")).toHaveCount(0);
  await expect(page.locator(".order-row").first()).toHaveAttribute(
    "href",
    `/orders/${order.id}`,
  );
  await expect(
    page.getByRole("button", { name: "Leave a review" }),
  ).toBeVisible();
  await page.setViewportSize({ width: 320, height: 700 });
  expect(await overflow(page)).toBeLessThanOrEqual(0);
});

test("my listings centre the empty card only without listings", async ({
  page,
}) => {
  let items: object[] = [];
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.route("**/api/v1/me/listings/dashboard*", (route) =>
    route.fulfill({ json: { days: [], items, next_cursor: null } }),
  );
  await open(page, "sk", []);
  await page.goto("/my-listings");
  const card = page.locator(".my-listings > .empty-state");
  await expect(
    card.getByRole("heading", { name: "Zatiaľ nič nepredávaš" }),
  ).toBeVisible();
  await expect(card).toHaveCSS("text-align", "center");
  const main = (await page.locator("main").boundingBox())!;
  const box = (await card.boundingBox())!;
  expect(
    Math.abs(box.x + box.width / 2 - main.x - main.width / 2),
  ).toBeLessThan(10);
  expect(box.y - main.y).toBeGreaterThan(200);
  await page.setViewportSize({ width: 320, height: 700 });
  expect(await overflow(page)).toBeLessThanOrEqual(0);

  items = [
    {
      id: "l1",
      version: 1,
      state: "active",
      title: "Lampa",
      price_cents: 12500,
      category_id: null,
      condition: "used",
      location: "Košice",
      image_url: null,
      photo_count: 0,
      created_at: "2026-12-10T10:00:00Z",
      updated_at: "2026-12-10T10:00:00Z",
      published_at: "2026-12-10T10:00:00Z",
      review_pending: false,
      moderation_status: "approved",
      unpublished_changes: false,
      seller_marked_sold: false,
      views_total: 0,
      views: [],
      favorites_total: 0,
    },
  ];
  await page.reload();
  await expect(
    page.locator("main").getByText("Lampa", { exact: true }).first(),
  ).toBeVisible();
  await expect(card).toHaveCount(0);
  await expect(page.locator("main")).not.toHaveCSS("display", "flex");

  // Long lists must scroll inside main, including after the entrance animation ends.
  items = Array.from({ length: 24 }, (_, i) => ({
    ...items[0],
    id: "listing-" + i,
    title: "Lamp " + i,
  }));
  await page.reload();
  const pane = page.locator("main");
  const last = pane.locator(".ml-more").last();
  await expect(pane.locator(".ml-row")).toHaveCount(24);
  await pane.locator(".my-listings").evaluate(async (el) => {
    await Promise.all(
      el.getAnimations().map((animation) => animation.finished),
    );
  });
  for (const [width, height] of [
    [3440, 1270],
    [1440, 900],
    [768, 900],
    [390, 844],
    [320, 620],
  ]) {
    await page.setViewportSize({ width, height });
    await pane.focus();
    await page.keyboard.press("Home");
    await expect.poll(() => pane.evaluate((el) => el.scrollTop)).toBe(0);
    await page.keyboard.press("End");
    await expect(last).toBeInViewport({ ratio: 1 });
    await expect(pane.locator(".page-bar")).toBeInViewport({ ratio: 1 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollHeight - innerHeight,
      ),
    ).toBe(0);
    expect(await page.evaluate(() => scrollY)).toBe(0);
    await last.click();
    const menu = page.getByRole("menu");
    await expect(menu).toBeInViewport({ ratio: 1 });
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(last).toBeFocused();
  }
});
