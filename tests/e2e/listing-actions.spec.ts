import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

// T155: Quick View and the full page offer the same listing actions.
const base = {
  price: { amount_cents: 4500, currency: "EUR" },
  condition: "used",
  location: "Košice",
  image_url: "/alpha/03cec.webp",
  seller: { id: "9b0d7c55-2f8e-4b7a-9a59-1c51c6f0a001", display_name: "Seller" },
  fulfillment_options: ["shipping"],
  shipping_available: true,
  gallery: [],
  attributes: {},
  description: "Fixture",
  category: { labels: { sk: "Nábytok", en: "Furniture" } },
};
const eligible = {
  ...base,
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b21",
  title: "Eligible desk",
  purchase_eligible: true,
};
const pending = {
  ...base,
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b22",
  title: "Desk under review",
  purchase_eligible: false,
  review_pending: true,
};

async function catalog(page: Page) {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
  await page.route(/\/api\/v1\/categories(\?|$)/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route(/\/api\/v1\/listings\?/, (route) =>
    route.fulfill({ json: { items: [eligible, pending], next_cursor: null } }),
  );
  for (const item of [eligible, pending]) {
    await page.route("**/api/v1/listings/" + item.id, (route) =>
      route.fulfill({ json: item }),
    );
  }
  await page.goto("/");
}

test("quick view offers buy and contact, sends guests to sign-in with the listing and restores focus", async ({
  page,
}) => {
  await catalog(page);
  const card = page.locator(".card").filter({ hasText: eligible.title });
  const open = card.getByRole("button", { name: "Quick view" });
  await open.click();
  const dialog = page.getByRole("dialog", { name: eligible.title });
  const buy = dialog.getByRole("link", { name: "Buy" });
  await expect(buy).toHaveAttribute(
    "href",
    new RegExp(`next=checkout&listing=${eligible.id}`),
  );
  await expect(dialog.getByRole("button", { name: "Message the seller" })).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(open).toBeFocused();
  await expect(page.locator(".card")).toHaveCount(2);
});

test("a listing with edits under review offers no purchase in quick view or on the full page", async ({
  page,
}) => {
  await catalog(page);
  const card = page.locator(".card").filter({ hasText: pending.title });
  await card.getByRole("button", { name: "Quick view" }).click();
  const dialog = page.getByRole("dialog", { name: pending.title });
  await expect(dialog.getByText("Edits are under review")).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Buy" })).toHaveCount(0);
  await page.goto("/listings/" + pending.id);
  await expect(page.getByRole("heading", { name: pending.title })).toBeVisible();
  await expect(page.getByRole("link", { name: "Buy" })).toHaveCount(0);
});
