import { expect, test } from "../../frontend/node_modules/@playwright/test/index.mjs";

test("the seller route recovers from a failed module load on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 664 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route(/\/api\/v1\/(me|listing-drafts)$/, (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.route(
    /\/src\/app\/SellPage\.tsx(?:\?|$)/,
    async (route) => {
      await expect(page.getByRole("main").getByRole("status")).toHaveText(
        "Loading…",
      );
      await route.fulfill({ status: 503 });
    },
    { times: 1 },
  );

  await page.goto("/my-listings");
  const main = page.getByRole("main");
  await expect(main.getByRole("alert")).toContainText(
    "Could not load this page.",
  );
  const retry = main.getByRole("button", { name: "Try again" });
  await retry.focus();
  await page.keyboard.press("Enter");
  await expect(main.getByRole("link", { name: "Sign in to sell" })).toBeVisible();
});
