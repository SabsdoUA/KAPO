import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

test("notification preferences save, recover from a failed save and keep the card size fixed", async ({
  page,
}) => {
  let preferences = {
    saved_search_email_enabled: false,
    match_frequency: "instant",
    match_interval_minutes: 60,
    match_time: "08:00",
    in_app_enabled: true,
    version: 1,
  };
  let fail = false;
  let savedSearchRequests = 0;
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (r) =>
    r.fulfill({
      json: {
        email: "buyer@kapo.invalid",
        preferences: {
          version: 1,
          personalization_enabled: false,
          conversation_opt_in: false,
        },
      },
    }),
  );
  await page.route("**/api/v1/me/notification-preferences", (r) => {
    if (r.request().method() === "PATCH") {
      if (fail) return r.fulfill({ status: 412 });
      expect(r.request().headers()["if-match"]).toBe(
        String(preferences.version),
      );
      preferences = {
        ...preferences,
        ...r.request().postDataJSON(),
        version: preferences.version + 1,
      };
    }
    return r.fulfill({ json: preferences });
  });
  await page.route("**/api/v1/search/models", (r) =>
    r.fulfill({
      json: { assistant: null, catalog: null, vision: "model".repeat(18) },
    }),
  );
  const watch = {
    id: "1",
    criteria: { query: "Bicycle" },
    state: "active",
    version: 1,
  };
  await page.route("**/api/v1/saved-searches/1", (r) => {
    expect(r.request().method()).toBe("PATCH");
    expect(r.request().headers()["if-match"]).toBe(String(watch.version));
    watch.state = r.request().postDataJSON().state;
    watch.version++;
    return r.fulfill({ json: watch });
  });
  await page.route("**/api/v1/saved-searches", (r) => {
    savedSearchRequests += 1;
    return r.fulfill({ json: { items: [watch], next_cursor: null } });
  });
  await page.goto("/account/settings");
  const email = page.getByRole("checkbox", {
    name: "Email for older searches",
  });
  const inApp = page.getByRole("checkbox", { name: "KAPO messages" });
  const interval = page.getByRole("radio", { name: "At intervals" });
  const daily = page.getByRole("radio", { name: "Once a day" });
  await expect(inApp).toBeChecked();
  await expect(page.getByRole("radio", { name: "Instant" })).toBeChecked();
  await expect(page.getByText("Alerts by saved search")).toHaveCount(0);
  // Measure the control relative to the panel, independent of scrolling.
  const controlTop = () =>
    inApp.evaluate((el) => {
      const main = el.closest("main")!;
      return el.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
    });
  const top = await controlTop();
  await inApp.focus();
  await page.keyboard.press("Tab");
  await expect(email).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(inApp).toBeFocused();
  await page.keyboard.press("Space");
  await expect(inApp).not.toBeChecked();
  await interval.click();
  const amount = page.getByRole("spinbutton", { name: "Interval" });
  await expect(amount).toBeEnabled();
  expect(await controlTop()).toBeCloseTo(top, 2);
  await expect(amount).toHaveValue("60");
  await amount.fill("4");
  await amount.press("Enter");
  await expect(page.getByText("from 5 to 1440 minutes")).toBeVisible();
  expect(preferences.match_interval_minutes).toBe(60);
  await amount.fill("25");
  await amount.press("Enter");
  await expect.poll(() => preferences.match_interval_minutes).toBe(25);
  await expect(page.getByRole("alert")).toHaveCount(0);
  // Leaving the field by clicking a switch saves both changes.
  await amount.fill("45");
  await email.click();
  await expect(email).toBeChecked();
  expect(preferences.match_interval_minutes).toBe(45);
  await daily.click();
  const time = page.getByLabel("Delivery time");
  await expect(time).toBeEnabled();
  await expect(time).toHaveValue("08:00");
  await time.fill("18:30");
  await time.blur();
  await expect.poll(() => preferences.match_time).toBe("18:30");
  expect(preferences).toEqual({
    saved_search_email_enabled: true,
    match_frequency: "daily",
    match_interval_minutes: 45,
    match_time: "18:30",
    in_app_enabled: false,
    version: 8,
  });
  await page.reload();
  await expect(daily).toBeChecked();
  await expect(inApp).not.toBeChecked();
  expect(savedSearchRequests).toBe(0);
  await page.getByRole("button", { name: "Saved searches" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText("Pause", { exact: true }).click();
  await dialog.getByText("Resume", { exact: true }).click();
  await expect(dialog.getByText("Pause", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  fail = true;
  await interval.click();
  await expect(page.getByRole("alert")).toContainText("Could not save");
  await expect(daily).toBeChecked();
  fail = false;

  await interval.click();
  await expect(interval).toBeChecked();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.setViewportSize({ width: 1440, height: 960 });
  const sidebar = page.locator("#sidebar-preferences");
  await expect(sidebar.locator(".theme-preference")).toBeVisible();
  for (const lang of ["en", "sk"]) {
    if (lang === "sk")
      await sidebar
        .locator(".preference")
        .first()
        .getByRole("button")
        .first()
        .click();
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    for (const theme of ["dark", "light"]) {
      await sidebar
        .locator(".theme-preference button")
        .nth(theme === "dark" ? 0 : 1)
        .click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await page.setViewportSize({ width: 3400, height: 1280 });
      const grid = page.locator(".settings-grid");

      for (const selector of ["strong", "small", ".alert-instant, .input"]) {
        const positions = await grid.locator(".alert-mode").evaluateAll(
          (cards, query) =>
            cards.map((card) => {
              const box = card.querySelector(query)!.getBoundingClientRect();
              return [
                box.top,
                box.height,
                box.left - card.getBoundingClientRect().left,
              ];
            }),
          selector,
        );
        expect(positions).toEqual([positions[0], positions[0], positions[0]]);
      }
      const remaining = await grid.evaluate((el) => {
        const panel = el.parentElement!.parentElement!;
        const style = getComputedStyle(panel);
        return (
          panel.clientHeight -
          parseFloat(style.paddingTop) -
          parseFloat(style.paddingBottom) -
          el.parentElement!.clientHeight
        );
      });
      expect(Math.abs(remaining)).toBeLessThan(2);
      for (const width of [320, 390, 1440, 1800, 2000, 2840]) {
        await page.setViewportSize({ width, height: 960 });
        await expect(page.locator(".privacy-settings h1")).toHaveText(
          lang === "en" ? "Account settings" : "Nastavenia účtu",
        );
        const layout = await page
          .locator(".privacy-settings")
          .evaluate((el) => {
            const box = el.getBoundingClientRect();
            const title = el.querySelector("h1")!.getBoundingClientRect();
            const ai = el.querySelector("[aria-labelledby=settings-ai]")!;
            const height = ai.getBoundingClientRect().height;
            const columns = getComputedStyle(
              el.querySelector(".settings-grid")!,
            ).gridTemplateColumns.split(" ").length;
            const alerts = el.querySelector<HTMLElement>(
              "[aria-labelledby=settings-notifications]",
            )!;
            alerts.style.paddingBottom = "900px";
            const stretched = ai.getBoundingClientRect().height - height;
            alerts.style.paddingBottom = "";
            return {
              uneven:
                columns === 2
                  ? Math.abs(
                      alerts.getBoundingClientRect().top -
                        ai.getBoundingClientRect().top,
                    )
                  : 0,
              stretched,
              offset: Math.abs(
                title.x + title.width / 2 - box.x - box.width / 2,
              ),
              overflow: [
                ...el.querySelectorAll(".settings-card,.settings-row"),
                el,
                document.documentElement,
              ]
                .filter((e) => e.scrollWidth > e.clientWidth + 1)
                .map((e) => e.className),
            };
          });
        expect(layout.uneven).toBeLessThan(1);
        if (width >= 1440)
          expect(
            await page
              .locator(".privacy-settings")
              .evaluate(
                (e) =>
                  e.parentElement!.scrollHeight - e.parentElement!.clientHeight,
              ),
            lang + width,
          ).toBeLessThan(2);
        expect(layout.stretched).toBe(0);
        expect(layout.offset).toBeLessThan(2);
        expect(layout.overflow).toEqual([]);
      }
    }
  }
});
