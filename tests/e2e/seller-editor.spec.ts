import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

async function signedInSeller(page: Page) {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      json: { email: "seller@kapo.invalid", username: "seller" },
    }),
  );
  await page.route("**/api/v1/categories**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route("**/api/v1/me/listings/dashboard**", (route) =>
    route.fulfill({ json: { days: [], items: [], next_cursor: null } }),
  );
}

test("seller recovery preserves local text after a stale explicit save", async ({
  page,
}) => {
  await signedInSeller(page);
  const id = "45ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const path = "/api/v1/listing-drafts";
  const draft = {
    id,
    version: 0,
    photos: [],
    proposed_fields: {
      title: "Saved lamp",
      description: "Original description",
    },
    confirmed_fields: [],
    missing_required: ["photos"],
    pricing_advice: [],
    updated_at: "2026-11-21T00:00:00Z",
    confirmation_hash: "a".repeat(64),
  };
  let saved = false;
  await page.route(`**${path}/${id}`, async (route) => {
    if (route.request().method() === "GET")
      return route.fulfill({ json: draft });
    const version = route.request().headers()["if-match"];
    if (version === "0") {
      draft.version = 1;
      draft.proposed_fields.title = "Other tab";
      draft.proposed_fields.description = "Description from the other tab";
      return route.fulfill({ status: 412, json: { code: "STALE_VERSION" } });
    }
    expect(version).toBe("1");
    draft.version = 2;
    draft.proposed_fields.title = route.request().postDataJSON().fields.title;
    saved = true;
    return route.fulfill({ json: draft });
  });
  await page.goto(`/my-listings/${id}/edit`);
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toHaveValue("Saved lamp");
  await title.fill("My local title");
  const save = page.getByRole("button", { name: "Save draft" });
  await save.click();
  await expect(page.getByRole("alert")).toContainText("This draft changed");
  await expect(title).toHaveValue("My local title");
  await page.getByRole("button", { name: "Load latest version" }).click();
  await expect(title).toHaveValue("My local title");
  await expect(page.getByRole("textbox", { name: "Description" })).toHaveValue(
    "Description from the other tab",
  );
  expect(saved).toBe(false);
  await save.click();
  await expect.poll(() => saved).toBe(true);
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
});

test("a failed first save retries the same draft creation", async ({
  page,
}) => {
  await signedInSeller(page);
  const collection = "**/api/v1/listing-drafts";
  const draft = {
    id: "45ccda0e-8f52-40d9-8417-55edbb3c0bbb",
    version: 0,
    photos: [],
    proposed_fields: {},
    confirmed_fields: [],
    missing_required: ["title", "photos"],
    pricing_advice: [],
    updated_at: "2026-11-21T00:00:00Z",
    confirmation_hash: "a".repeat(64),
  };
  const keys: string[] = [];
  await page.route(collection, async (route) => {
    keys.push(route.request().headers()["idempotency-key"]);
    return keys.length === 1 ? route.abort() : route.fulfill({ json: draft });
  });
  await page.route(collection + "/" + draft.id, (route) =>
    route.fulfill({
      json: {
        ...draft,
        version: 1,
        proposed_fields: route.request().postDataJSON().fields,
      },
    }),
  );

  await page.goto("/my-listings");
  await page.getByRole("button", { name: "New listing", exact: true }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await title.fill("Recovered lamp");
  expect(keys).toHaveLength(0);
  const save = page.getByRole("button", { name: "Save draft" });
  await save.click();
  await expect(page.getByRole("alert")).toContainText(
    "Select Save draft to retry",
  );
  await expect(title).toHaveValue("Recovered lamp");
  await title.press("End");
  await title.press("!");
  await save.click();
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
  await expect(title).toHaveValue("Recovered lamp!");
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
});
