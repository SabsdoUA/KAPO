import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

test("the reviewer sees the immutable submission and records its exact revision", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const id = "63ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const revision = "44ccda0e-8f52-40d9-8417-55edbb3c0bbb";
  const queue = "/api/v1/ops/moderation/cases";
  const row = {
    id,
    revision_id: revision,
    status: "pending",
    version: 2,
    rule_version: 3,
    reason: "",
  };
  await page.route(`**${queue}`, (route) =>
    route.fulfill({ json: { items: [row], next_cursor: null } }),
  );
  await page.route(`**/api/v1/moderation/cases/${id}?view=review`, (route) =>
    route.fulfill({
      json: { ...row, review: { fields: { title: "Oak desk" }, photos: [] } },
    }),
  );
  await page.route(`**${queue}/${id}/decisions`, (route) => {
    expect(route.request().headers()["if-match"]).toBe("2");
    expect(route.request().postDataJSON()).toEqual({
      revision_id: revision,
      rule_version: 3,
      outcome: "rejected",
      reason: "Photo does not match.",
    });
    row.status = "rejected";
    row.reason = "Photo does not match.";
    return route.fulfill({ status: 201, json: { id, outcome: "rejected" } });
  });
  await page.goto("/review-queue");
  await page.getByRole("button", { name: /Pending/ }).click();
  await expect(page.getByRole("heading", { name: "Oak desk" })).toBeVisible();
  await page
    .getByRole("combobox", { name: "Decision" })
    .selectOption("rejected");
  await page
    .getByRole("textbox", { name: "Reason for the seller" })
    .fill("Photo does not match.");
  await page.getByRole("button", { name: "Record decision" }).click();
  await expect(page.getByRole("main").getByRole("status")).toContainText("Decision recorded");
  await expect(page.getByText("Photo does not match.")).toBeVisible();
});

test("a seller has no reviewer controls", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/ops/moderation/cases", (route) =>
    route.fulfill({ status: 403, json: { code: "NOT_AUTHORIZED" } }),
  );
  await page.goto("/review-queue");
  await expect(page.getByRole("alert")).toContainText("does not have access");
  await expect(
    page.getByRole("button", { name: "Record decision" }),
  ).toHaveCount(0);
});
