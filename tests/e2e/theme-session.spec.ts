import { expect, test } from "../../frontend/node_modules/@playwright/test/index.mjs";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route(/\/api\/v1\/favorites\?/, route =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
});

test("guest choice is independent of account defaults and retried saves", async ({ page }) => {
  let email = "";
  let theme: string | undefined;
  let version = 0;
  let fail = true;
  await page.route("**/api/v1/me", route => email
    ? route.fulfill({ json: { email, preferences: { theme, version } } })
    : route.fulfill({ status: 401 }));
  await page.route("**/api/v1/me/preferences", route => {
    expect(route.request().method()).toBe("PATCH");
    expect(route.request().headers()["if-match"]).toBe(String(version));
    if (fail) return route.fulfill({ status: 503 });
    theme = route.request().postDataJSON().theme;
    return route.fulfill({ json: { version: ++version } });
  });
  const buttons = page.locator(".theme-preference button");
  const check = async (value: string) => {
    await expect(buttons.nth(Number(value === "light"))).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("html")).toHaveAttribute("data-theme", value);
  };
  await page.goto("/favorites");
  await check("dark");
  await buttons.nth(1).click();
  await page.reload();
  await check("light");
  email = "one@example.test";
  await page.reload();
  await check("dark");
  await buttons.nth(1).click();
  await check("light");
  await expect(page.getByText("Could not save theme.")).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect.poll(() => theme).toBe("light");
  await page.reload();
  await check("light");
  await buttons.first().click();
  await expect.poll(() => theme).toBe("dark");
  await page.reload();
  await check("dark");
  email = "";
  await page.reload();
  await check("light");
});

test("a session outage can recover, while expiry offers sign-in", async ({ page }) => {
  let status = 503;
  await page.route("**/api/v1/me", route => route.fulfill({
    status, json: { email: "one@example.test", preferences: { theme: "light" } },
  }));
  await page.goto("/favorites");
  await expect(page.getByText("Could not check sign-in.")).toBeVisible();
  await expect(page.locator('a[href="/sign-in"]')).toHaveCount(0);
  status = 200;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  status = 401;
  await page.reload();
  await expect(page.locator('a[href="/sign-in"]').first()).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});
