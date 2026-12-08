import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

// A 1×1 PNG, enough for the form's local preview and the upload request.
const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=",
  "base64",
);
const photo = (name: string) => ({ name, mimeType: "image/png", buffer: png });
const category = {
  id: "0f3c4a3e-6d0b-4c55-9a64-1f7c7f6d2b11",
  parent_id: null,
  labels: { sk: "Elektronika", en: "Electronics" },
  attribute_schema_version: 1,
  attributes: {},
  fulfillment_options: ["pickup", "shipping"],
};

type Photo = { id: string; state: string; derivative_url?: string };
type Stored = {
  id: string;
  version: number;
  photos: Photo[];
  proposed_fields: Record<string, unknown>;
  confirmed_fields: string[];
  moderation?: { revision_id: string; status: string; url: string };
};

/** An in-memory Marketplace that records every write the editor makes. */
async function fakeMarketplace(page: Page) {
  const drafts = new Map<string, Stored>();
  const created = new Map<string, string>();
  const writes: string[] = [];
  const failures = { patch: 0 };
  let counter = 0;
  const uuid = () =>
    `00000000-0000-4000-8000-${String(++counter).padStart(12, "0")}`;
  const view = (draft: Stored) => ({
    ...draft,
    missing_required: [],
    pricing_advice: [],
    updated_at: "2026-12-08T00:00:00Z",
    confirmation_hash: "a".repeat(64),
  });

  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      json: { email: "seller@kapo.invalid", username: "seller" },
    }),
  );
  await page.route("**/api/v1/categories**", (route) =>
    route.fulfill({ json: { items: [category], next_cursor: null } }),
  );
  await page.route("**/api/v1/me/listings/dashboard**", (route) =>
    route.fulfill({
      json: {
        days: [],
        next_cursor: null,
        items: [...drafts.values()].map((draft) => ({
          id: draft.id,
          version: draft.version,
          state: draft.moderation ? "active" : "draft",
          title: draft.proposed_fields.title ?? "",
          price_cents: null,
          category_id: null,
          condition: null,
          location: "",
          image_url: null,
          photo_count: draft.photos.length,
          created_at: "2026-12-08T00:00:00Z",
          updated_at: "2026-12-08T00:00:00Z",
          published_at: null,
          review_pending: false,
          moderation_status: null,
          unpublished_changes: false,
          seller_marked_sold: false,
          views_total: 0,
          views: [],
          favorites_total: 0,
          favorites: [],
        })),
      },
    }),
  );
  await page.route("**/fake-storage/**", (route) =>
    route.fulfill({ status: 200 }),
  );
  await page.route("**/api/v1/moderation-status/**", (route) =>
    route.fulfill({ json: { status: "approved" } }),
  );
  await page.route(/\/api\/v1\/listing-drafts(\/.*)?$/, async (route) => {
    const request = route.request();
    const method = request.method();
    const path = new URL(request.url()).pathname.replace(
      "/api/v1/listing-drafts",
      "",
    );
    const [, id, kind, imageId, action] = path.split("/");
    if (method !== "GET")
      writes.push(`${method} ${kind ?? (id ? "draft" : "create")}`);
    if (!id) {
      if (method === "GET")
        return route.fulfill({
          json: { items: [...drafts.values()].map(view), next_cursor: null },
        });
      const key = request.headers()["idempotency-key"];
      const replay = created.get(key);
      if (replay) return route.fulfill({ json: view(drafts.get(replay)!) });
      const draft: Stored = {
        id: uuid(),
        version: 0,
        photos: [],
        proposed_fields: {},
        confirmed_fields: [],
      };
      drafts.set(draft.id, draft);
      created.set(key, draft.id);
      return route.fulfill({ status: 201, json: view(draft) });
    }
    const draft = drafts.get(id);
    if (!draft)
      return route.fulfill({ status: 404, json: { code: "NOT_FOUND" } });
    const version = request.headers()["if-match"];
    if (version !== undefined && Number(version) !== draft.version)
      return route.fulfill({ status: 412, json: { code: "STALE_VERSION" } });
    if (!kind) {
      if (method === "GET") {
        // The background photo check finishes before the next read.
        for (const item of draft.photos.filter((p) => p.state === "pending")) {
          item.state = "validated";
          item.derivative_url =
            "data:image/png;base64," + png.toString("base64");
          draft.version++;
        }
        return route.fulfill({ json: view(draft) });
      }
      if (failures.patch > 0) {
        failures.patch--;
        return route.fulfill({
          status: 503,
          json: { code: "SERVICE_UNAVAILABLE" },
        });
      }
      const body = request.postDataJSON();
      draft.proposed_fields = { ...draft.proposed_fields, ...body.fields };
      draft.confirmed_fields = body.confirmed_fields ?? draft.confirmed_fields;
      draft.version++;
      return route.fulfill({ json: view(draft) });
    }
    if (kind === "images" && !imageId) {
      const image = uuid();
      draft.photos.push({ id: image, state: "awaiting" });
      return route.fulfill({
        status: 201,
        json: {
          image_id: image,
          upload_url: "/fake-storage/" + image,
          expires_at: "2026-12-09T00:00:00Z",
        },
      });
    }
    if (kind === "images" && action === "complete") {
      const image = draft.photos.find((p) => p.id === imageId)!;
      image.state = "pending";
      return route.fulfill({ status: 202, json: image });
    }
    if (kind === "images" && method === "DELETE") {
      draft.photos = draft.photos.filter((p) => p.id !== imageId);
      draft.version++;
      return route.fulfill({ json: view(draft) });
    }
    if (kind === "submit") {
      const revision = uuid();
      draft.moderation = {
        revision_id: revision,
        status: "approved",
        url: "/api/v1/moderation-status/" + revision,
      };
      return route.fulfill({
        status: 201,
        json: {
          id: revision,
          status: "pending",
          status_url: draft.moderation.url,
        },
      });
    }
    return route.fulfill({ status: 500, json: { code: "UNEXPECTED" } });
  });
  // The editor must never persist anything except through these writes.
  return { drafts, writes, failures };
}

const field = (page: Page, name: string) =>
  page.getByRole("textbox", { name, exact: true });

async function openNewListing(page: Page) {
  await page.goto("/my-listings");
  await page.getByRole("button", { name: "New listing", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Create listing" }),
  ).toBeVisible();
}

test("leaving or reloading an unsaved new listing stores no draft", async ({
  page,
}) => {
  const market = await fakeMarketplace(page);
  await openNewListing(page);
  await expect(page.getByText("Not saved yet", { exact: true })).toBeVisible();
  await expect(
    page.getByText(/saves automatically|ukladá automaticky/),
  ).toHaveCount(0);
  await field(page, "Title").fill("Lamp I never saved");
  await page.getByLabel("Add photos").setInputFiles(photo("lamp.png"));
  await expect(page.getByRole("img", { name: "Photos 1" })).toBeVisible();
  await expect(
    page.getByText("Unsaved changes", { exact: true }),
  ).toBeVisible();
  await page.waitForTimeout(1500);
  await page.reload();
  await expect(field(page, "Title")).toHaveValue("");
  await field(page, "Title").fill("Another unsaved lamp");
  await page.getByRole("button", { name: "My listings", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Create your first listing" }),
  ).toBeVisible();
  expect(market.writes).toEqual([]);
  expect(market.drafts.size).toBe(0);
});

test("only Save draft stores changes and reopening shows the saved version", async ({
  page,
}) => {
  const market = await fakeMarketplace(page);
  await openNewListing(page);
  await field(page, "Title").fill("Desk lamp");
  await field(page, "Description").fill("Warm light, works well.");
  await page.getByLabel("Add photos").setInputFiles(photo("lamp.png"));
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
  expect(market.drafts.size).toBe(1);
  const [saved] = market.drafts.values();
  await expect(page).toHaveURL(new RegExp(`/my-listings/${saved.id}/edit$`));

  // Reload shows the stored draft with its photo.
  await page.reload();
  await expect(field(page, "Title")).toHaveValue("Desk lamp");
  await expect(page.getByRole("img", { name: "Photos 1" })).toBeVisible();

  // Unsaved edits to an existing draft are discarded when leaving.
  const before = market.writes.length;
  await field(page, "Title").fill("Changed but not saved");
  await page.getByRole("button", { name: "Remove photo 1" }).click();
  await page
    .getByLabel("Add photos")
    .setInputFiles([photo("a.png"), photo("b.png")]);
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: "My listings", exact: true }).click();
  await page
    .getByRole("button", { name: "Continue" })
    .or(page.getByRole("button", { name: "Edit" }))
    .first()
    .click();
  await expect(field(page, "Title")).toHaveValue("Desk lamp");
  await expect(field(page, "Description")).toHaveValue(
    "Warm light, works well.",
  );
  await expect(page.getByRole("img", { name: /^Photos \d$/ })).toHaveCount(1);
  expect(market.writes.length).toBe(before);
  expect(saved.photos).toHaveLength(1);
  expect(saved.proposed_fields.title).toBe("Desk lamp");

  // Saving explicitly stores the edits and the photo changes.
  await field(page, "Title").fill("Desk lamp, brass");
  await page.getByRole("button", { name: "Remove photo 1" }).click();
  await page
    .getByLabel("Add photos")
    .setInputFiles([photo("a.png"), photo("b.png")]);
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(field(page, "Title")).toHaveValue("Desk lamp, brass");
  await expect(page.getByRole("img", { name: /^Photos \d$/ })).toHaveCount(2);
  expect(market.drafts.size).toBe(1);
});

test("a failed save keeps the form and can be retried", async ({ page }) => {
  const market = await fakeMarketplace(page);
  market.failures.patch = 1;
  await openNewListing(page);
  await field(page, "Title").fill("Bike helmet");
  await page.getByLabel("Add photos").setInputFiles(photo("helmet.png"));
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Select Save draft to retry",
  );
  await expect(field(page, "Title")).toHaveValue("Bike helmet");
  await expect(page.getByRole("img", { name: "Photos 1" })).toBeVisible();
  await expect(
    page.getByText("Unsaved changes", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft saved", { exact: true })).toBeVisible();
  expect(market.drafts.size).toBe(1);
  const [saved] = market.drafts.values();
  expect(saved.proposed_fields.title).toBe("Bike helmet");
  expect(saved.photos).toHaveLength(1);
});

test("a new listing publishes without saving a draft first", async ({
  page,
}) => {
  const market = await fakeMarketplace(page);
  await openNewListing(page);
  await page.getByLabel("Add photos").setInputFiles(photo("chair.png"));
  await field(page, "Title").fill("Oak chair");
  await page
    .getByLabel("Category")
    .selectOption({ label: "Electronics & tech" });
  await page.getByRole("radio", { name: "Used" }).check();
  await field(page, "Description").fill("Solid oak, a few scratches.");
  await field(page, "Price").fill("25");
  await page.getByRole("checkbox", { name: "Local pickup" }).check();
  await field(page, "Location").fill("Bratislava");
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Your listing is live" }),
  ).toBeVisible();
  expect(market.drafts.size).toBe(1);
  const [published] = market.drafts.values();
  expect(published.proposed_fields.title).toBe("Oak chair");
  expect(published.photos.map((p) => p.state)).toEqual(["validated"]);
  expect(market.writes).toContain("POST submit");
});
