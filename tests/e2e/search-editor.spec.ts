import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

test("creates a text-only alert after a photo failure without losing its budget", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 840 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (r) =>
    r.fulfill({
      json: {
        email: "fixture@kapo.invalid",
        status: "active",
        email_verified_at: null,
      },
    }),
  );
  await page.route("**/api/v1/me/notification-preferences", (r) =>
    r.fulfill({
      json: { saved_search_email_enabled: true, version: 1 },
    }),
  );
  await page.route("**/api/v1/notifications", (r) =>
    r.fulfill({ json: { items: [], next_cursor: null } }),
  );
  const items: object[] = [];
  await page.route("**/api/v1/saved-searches", async (r) => {
    if (r.request().method() === "GET")
      return r.fulfill({ json: { items, next_cursor: null } });
    const data = r.request().postDataJSON();
    expect(data.channels).toEqual(["kapo"]);
    expect(data.criteria).toMatchObject({
      query: "oak desk",
      min_cents: 1299,
      max_cents: 2040,
    });
    if (data.reference_image)
      return r.fulfill({
        status: 503,
        json: { code: "VISUAL_SEARCH_UNAVAILABLE" },
      });
    items.push({ ...data, id: "one", state: "active", version: 1 });
    await r.fulfill({ status: 201, json: items[0] });
  });
  await page.route("**/api/v1/saved-searches/one", async (r) => {
    expect(r.request().method()).toBe("PATCH");
    items[0] = { ...items[0], ...r.request().postDataJSON(), version: 2 };
    await r.fulfill({ json: items[0] });
  });
  await page.goto("/saved-searches/alerts");
  const area = page.locator(".watches");
  await expect(area.getByText(/No alerts yet/)).toBeVisible();
  await expect(area.getByText(/Create a search to follow/)).toBeVisible();
  await area.getByRole("button", { name: "Create search" }).click();
  const field = area.getByLabel("What are you looking for?");
  await expect(field).toBeFocused();
  await field.fill("oak desk");
  await page.keyboard.press("Tab");
  const low = area.getByLabel(/Minimum price/);
  const high = area.getByLabel(/Maximum price/);
  await expect(low).toBeFocused();
  await low.fill("12,99");
  await high.fill("10");
  const save = area.getByRole("button", { name: "Save search" });
  await save.click();
  await expect(low).toHaveAccessibleDescription(/Minimum price cannot/);
  await high.fill("20.40");
  await expect(area.getByLabel("By email")).toBeDisabled();
  await area
    .locator("input[type=file]")
    .setInputFiles("frontend/public/alpha/03cec.webp");
  await expect(
    area.getByRole("img", { name: "Reference image" }),
  ).toBeVisible();
  await save.click();
  await expect(area.getByRole("alert")).toContainText("Could not process");
  await expect(field).toHaveValue("oak desk");
  expect(await area.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
  await area.getByRole("button", { name: "Save without image" }).click();
  await expect(area.getByRole("heading", { name: "oak desk" })).toBeVisible();
  await expect(area.getByText("Search saved.")).toHaveCount(0);
  items.push({
    ...items[0],
    id: "two",
    criteria: {
      ...(items[0] as { criteria: object }).criteria,
      query: "second desk",
    },
  });
  await page.reload();
  const card = area.locator(".watch-card").filter({ hasText: "oak desk" });
  await expect(card.getByText(/We’ll notify you/)).toBeVisible();
  await card.getByRole("button", { name: "Edit" }).click();
  await expect(low).toHaveValue("12.99");
  await expect(high).toHaveValue("20.4");
  await high.fill("30");
  await save.click();
  await expect(card.locator(".watch-actions").getByRole("status")).toHaveText(
    "Search saved.",
  );
  await expect(area.getByText("Search saved.")).toHaveCount(1);
  for (const width of [360, 2400]) {
    await page.setViewportSize({ width, height: 900 });
    const actions = (await card.locator(".watch-actions").boundingBox())!;
    const status = (await card.getByRole("status").boundingBox())!;
    expect(
      Math.abs(actions.x + actions.width - status.x - status.width),
    ).toBeLessThan(1);
  }
});
