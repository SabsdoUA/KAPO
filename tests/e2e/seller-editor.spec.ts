import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

test("seller recovery preserves local text after a stale autosave", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const id = "45ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const path = "/api/v1/listing-drafts";
  const draft = {
    id,
    version: 0,
    photos: [],
    proposed_fields: { title: "Saved lamp" },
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
      return route.fulfill({ status: 412, json: { code: "STALE_VERSION" } });
    }
    expect(version).toBe("1");
    draft.version = 2;
    draft.proposed_fields.title = route.request().postDataJSON().fields.title;
    saved = true;
    return route.fulfill({ json: draft });
  });
  await page.goto("/sell");
  await page.getByRole("button", { name: "Saved lamp" }).click();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toHaveValue("Saved lamp");
  await title.fill("My local title");
  await expect(page.getByRole("alert")).toContainText("This draft changed");
  await expect(title).toHaveValue("My local title");
  await page.getByRole("button", { name: "Load latest version" }).click();
  await expect.poll(() => saved).toBe(true);
  await expect(title).toHaveValue("My local title");
});
