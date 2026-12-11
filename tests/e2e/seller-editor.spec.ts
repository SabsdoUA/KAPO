import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

// The seller pages require a session and load the owner's dashboard.
async function signedInSeller(page) {
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "seller@example.test", username: "Seller" } }),
  );
  await page.route("**/api/v1/me/listings/dashboard*", (route) =>
    route.fulfill({ json: { days: [], items: [], next_cursor: null } }),
  );
}

test("seller recovery preserves local text after a stale explicit save", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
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
  await page.route(`**${path}`, (route) =>
    route.fulfill({ json: { items: [draft], next_cursor: null } }),
  );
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
  await signedInSeller(page);
  await page.goto(`/my-listings/${id}/edit`);
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toHaveValue("Saved lamp");
  await title.fill("My local title");
  const save = page.getByRole("button", { name: "Save draft" });
  await save.click();
  await expect(page.getByRole("alert")).toContainText("This draft changed");
  await expect(title).toHaveValue("My local title");
  await page.getByRole("button", { name: "Load latest version" }).click();
  expect(saved).toBe(false);
  await save.click();
  await expect.poll(() => saved).toBe(true);
  await expect(title).toHaveValue("My local title");
  await expect(page.getByRole("textbox", { name: "Description" })).toHaveValue(
    "Description from the other tab",
  );
});

test("draft creation and updates require an explicit save and can be retried", async ({
  page,
}) => {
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
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const keys: string[] = [];
  await page.route(collection, async (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ json: { items: [], next_cursor: null } });
    }
    keys.push(route.request().headers()["idempotency-key"]);
    return keys.length === 1 ? route.abort() : route.fulfill({ json: draft });
  });
  let saves = 0;
  await page.route(collection + "/" + draft.id, async (route) => {
    saves++;
    if (saves === 1) {
      return route.fulfill({
        status: 503,
        json: { code: "SERVICE_UNAVAILABLE" },
      });
    }
    return route.fulfill({
      json: {
        ...draft,
        version: 1,
        proposed_fields: route.request().postDataJSON().fields,
      },
    });
  });

  await signedInSeller(page);
  await page.goto("/my-listings");
  const create = page.getByRole("main").getByRole("button", { name: "New listing", exact: true });
  await create.click();
  const title = page.getByRole("textbox", { name: "Title" });
  await title.fill("Discarded lamp");
  await expect(
    page.getByText("Unsaved changes", { exact: true }),
  ).toBeVisible();
  await page.waitForTimeout(1000);
  expect(keys).toHaveLength(0);
  expect(saves).toBe(0);
  await page.getByRole("button", { name: "My listings", exact: true }).click();
  await create.click();
  await expect(title).toHaveValue("");
  expect(keys).toHaveLength(0);

  await title.fill("Recovered lamp");
  const save = page.getByRole("button", { name: "Save draft" });
  await save.click();
  await expect(page.getByRole("alert")).toContainText(
    "Select Save draft to retry",
  );
  expect(keys).toHaveLength(1);
  await save.click();
  await expect(page.getByRole("alert")).toContainText(
    "Select Save draft to retry",
  );
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);

  await title.fill("Recovered lamp!");
  await save.click();
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
  await expect(title).toHaveValue("Recovered lamp!");
  expect(saves).toBe(2);

  await title.fill("Discarded update");
  await page.waitForTimeout(1000);
  await page.getByRole("button", { name: "My listings", exact: true }).click();
  expect(saves).toBe(2);
});
