import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const freeId = "36933578-c902-5316-a56b-5c0b1afac673";
const homeId = "8f0e2a43-9d5c-5a36-9f0b-6a3f2f1c4d10";
const category = (id: string, sk: string, en: string) => ({
  id,
  parent_id: null,
  labels: { sk, en },
  attribute_schema_version: 1,
  attributes: {},
  fulfillment_options: ["pickup", "shipping"],
});

async function openDraft(page, fields: Record<string, unknown>) {
  const id = "45ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const draft = {
    id,
    version: 0,
    photos: [],
    proposed_fields: { title: "Stolička", description: "Drevená", ...fields },
    confirmed_fields: [],
    missing_required: ["photos"],
    pricing_advice: [],
    updated_at: "2026-12-08T00:00:00Z",
    confirmation_hash: "a".repeat(64),
  };
  const saves: Record<string, unknown>[] = [];
  await page.route("**/api/v1/categories*", (route) =>
    route.fulfill({
      json: {
        items: [
          category(homeId, "Dom a domácnosť", "Home"),
          category(freeId, "Darujem zadarmo", "Free to give away"),
        ],
        next_cursor: null,
      },
    }),
  );
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { id: "seller", email: "seller@example.invalid" } }),
  );
  await page.route("**/api/v1/listing-drafts", (route) =>
    route.fulfill({ status: 201, json: draft }),
  );
  await page.route(`**/api/v1/listing-drafts/${id}`, (route) => {
    if (route.request().method() === "GET")
      return route.fulfill({ json: draft });
    const sent = route.request().postDataJSON().fields;
    saves.push(sent);
    draft.version += 1;
    draft.proposed_fields = sent;
    return route.fulfill({ json: draft });
  });
  await page.addInitScript(() =>
    sessionStorage.setItem("kapo.new-listing-operation", "fixture"),
  );
  await page.goto("/sell?new=fixture");
  await page.getByRole("textbox", { name: /Názov|Title/ }).waitFor();
  return saves;
}

test("the free category fixes the price at 0 € and other categories restore it", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));
  const saves = await openDraft(page, {
    category_id: homeId,
    price: { currency: "EUR", amount_cents: 2500 },
  });
  const price = page.getByRole("textbox", { name: "Cena" });
  await expect(price).toHaveValue("25");
  await expect(
    page.getByRole("button", { name: "Navrhnúť cenu" }),
  ).toBeVisible();

  await page.getByLabel("Kategória").selectOption(freeId);
  await expect(price).toHaveCount(0);
  await expect(page.locator("output#listing-price")).toHaveText(/^0\s€$/);
  await expect(
    page.getByText("V tejto kategórii je cena vždy 0 €."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Navrhnúť cenu" })).toHaveCount(
    0,
  );
  await expect
    .poll(() => saves.at(-1))
    .toMatchObject({ category_id: freeId, price: { amount_cents: 0 } });

  await page.getByLabel("Kategória").selectOption(homeId);
  await expect(price).toBeEditable();
  await expect(price).toHaveValue("25");
  await expect(
    page.getByRole("button", { name: "Navrhnúť cenu" }),
  ).toBeVisible();
  await expect
    .poll(() => saves.at(-1))
    .toMatchObject({ category_id: homeId, price: { amount_cents: 2500 } });
  await price.fill("30");
  await expect(price).toHaveValue("30");
});

test("a reopened free draft shows 0 € in English and saves an old price as 0", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const saves = await openDraft(page, {
    category_id: freeId,
    price: { currency: "EUR", amount_cents: 4000 },
  });
  await expect(page.locator("output#listing-price")).toHaveText("€0");
  await expect(
    page.getByText("The price is always €0 in this category."),
  ).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Price" })).toHaveCount(0);
  await expect
    .poll(() => saves.at(-1))
    .toMatchObject({ price: { amount_cents: 0 } });

  await page.getByLabel("Category").selectOption(homeId);
  const price = page.getByRole("textbox", { name: "Price" });
  await expect(price).toBeEditable();
  await expect(price).toHaveValue("");
});
