import { readFile } from "node:fs/promises";
import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const origin = "http://localhost:18080";
type Credentials = { role: string; email: string; password: string };

test("keeps the history filter focused while clearing a search", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 850 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { username: "fixture", email: "fixture@kapo.invalid" } }),
  );
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  const entry = {
    id: "45ccda0e-8f52-40d9-8417-55edbb3c0bbb",
    title: "Wooden desk",
    updated_at: new Date().toISOString(),
  };
  let releaseReload = () => {};
  const reload = new Promise<void>((resolve) => {
    releaseReload = resolve;
  });
  let searched = false;
  await page.route("**/api/v1/search/history**", async (route) => {
    const hasQuery = Boolean(new URL(route.request().url()).searchParams.get("q"));
    if (hasQuery) searched = true;
    else if (searched) await reload;
    await route.fulfill({
      json: { items: hasQuery ? [] : [entry], next_cursor: null },
    });
  });

  await page.goto("/saved-searches");
  const row = page.getByRole("link", { name: /Wooden desk/ });
  await expect(row).toBeVisible();
  const menu = page.getByRole("button", { name: /More options · Wooden desk/ });
  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    await row.hover();
    const bounds = await menu.boundingBox();
    expect(bounds?.width).toBeGreaterThanOrEqual(44);
    expect(bounds?.height).toBeGreaterThanOrEqual(44);
    expect(await page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
  }
  await page.setViewportSize({ width: 390, height: 850 });
  const filter = page.getByRole("searchbox", { name: "Filter conversations" });
  await filter.fill("no match");
  await expect(page.getByRole("heading", { name: "No results" })).toBeVisible();
  try {
    await page.getByRole("button", { name: "Clear filter", exact: true }).click();
    await expect(filter).toBeFocused();
    await expect(filter).toHaveValue("");
  } finally {
    releaseReload();
  }
  await expect(row).toBeVisible();
  await expect(filter).toBeFocused();
});

test("renames inline and deletes after confirmation", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 850 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { username: "fixture", email: "fixture@kapo.invalid" } }),
  );
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  let items = [
    { id: "45ccda0e-8f52-40d9-8417-55edbb3c0bbb", title: "Gaming mouse", updated_at: new Date().toISOString() },
    { id: "9b6f2f5e-1e0f-4c55-9a43-7a3c2c1d0e11", title: "Laptop to 800 €", updated_at: new Date(Date.now() - 864e5).toISOString() },
  ];
  const calls: string[] = [];
  await page.route("**/api/v1/search/history**", async (route) => {
    const request = route.request();
    const id = new URL(request.url()).pathname.split("/").pop()!;
    if (request.method() === "PATCH") {
      calls.push("PATCH " + request.postDataJSON().title);
      items = items.map((row) => (row.id === id ? { ...row, ...request.postDataJSON() } : row));
      return route.fulfill({ json: items.find((row) => row.id === id) });
    }
    if (request.method() === "DELETE") {
      calls.push("DELETE");
      items = items.filter((row) => row.id !== id);
      return route.fulfill({ status: 204 });
    }
    await route.fulfill({ json: { items, next_cursor: null } });
  });

  await page.goto("/saved-searches");
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Yesterday" })).toBeVisible();
  await expect(page.getByText("2 conversations")).toBeVisible();

  await page.getByRole("link", { name: /Gaming mouse/ }).hover();
  await page.getByRole("button", { name: "More options · Gaming mouse" }).click();
  await expect(page.getByRole("menuitem", { name: "Open" })).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  const field = page.getByRole("textbox", { name: "New conversation name" });
  await expect(field).toBeFocused();
  await field.fill("Wireless gaming mouse");
  await field.press("Enter");
  await expect(page.getByRole("link", { name: /Wireless gaming mouse/ })).toBeFocused();

  await page.keyboard.press("Delete");
  const dialog = page.getByRole("dialog", { name: "Delete conversation?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("link", { name: /Wireless gaming mouse/ }).press("Delete");
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("link", { name: /Wireless gaming mouse/ })).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Conversation deleted." })).toBeVisible();
  expect(calls).toEqual(["PATCH Wireless gaming mouse", "DELETE"]);
});

async function authentication(page: Page, credentials?: Credentials) {
  return page.evaluate(async (user) => {
    const name = "__Host-kapo_csrf=";
    const csrf = document.cookie
      .split("; ")
      .find((item) => item.startsWith(name))
      ?.slice(name.length);
    return (
      await fetch(user ? "/api/v1/auth/login" : "/api/v1/auth/logout", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf ?? "",
        },
        body: user
          ? JSON.stringify({ email: user.email, password: user.password })
          : "{}",
      })
    ).status;
  }, credentials);
}

test("shares collection typography and side panels with Favorites", async ({ page }) => {
  test.skip(
    process.env.KAPO_E2E_LIVE_SEARCH_HISTORY !== "1",
    "Requires the live Alpha",
  );
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));

  async function measure(path: string, heading: string) {
    await page.goto(origin + path);
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    return page.evaluate(() => {
      const style = (selector: string, ...properties: string[]) => {
        const computed = getComputedStyle(document.querySelector(selector)!);
        return properties.map((property) => computed.getPropertyValue(property));
      };
      return {
        shell: style(".shell", "grid-template-columns", "gap", "padding"),
        sidebar: style(".sidebar", "width", "padding"),
        sidebarLink: style(".sidebar nav a", "font-size", "line-height"),
        assistant: style(".assistant", "width"),
        assistantTitle: style(".assistant-title strong", "font-size", "font-weight"),
        assistantStatus: style(".assistant-title small", "font-size"),
        greeting: style(".mascot-scene .mascot-headline", "font-size", "line-height"),
        composer: style(".assistant-footer form", "min-height", "padding"),
        main: style("main", "padding"),
        heading: style("main h1", "font-weight"),
      };
    });
  }

  for (const width of [1920, 1440, 768, 390]) {
    await page.setViewportSize({ width, height: 952 });
    const favorites = await measure("/favorites", "Obľúbené");
    const history = await measure("/saved-searches", "Moje vyhľadávania");
    expect(history).toEqual(favorites);
  }
});

test("loads the three history states, restores real turns and isolates accounts", async ({
  browser,
  page,
}) => {
  test.skip(
    process.env.KAPO_E2E_LIVE_SEARCH_HISTORY !== "1",
    "Requires the live Alpha",
  );
  test.setTimeout(90000);
  await page.setViewportSize({ width: 1440, height: 952 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));
  await page.goto(origin + "/saved-searches");
  await expect(
    page.getByRole("heading", { name: "Čo chceš nájsť ako prvé?" }),
  ).toBeVisible();
  expect(
    (await page.request.get(origin + "/api/v1/search/history")).status(),
  ).toBe(401);
  await page.screenshot({ path: "artifacts/search-history-empty.png" });
  const light = page.getByRole("button", { name: "Svetlá", exact: true });
  await light.click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(
    page.getByRole("heading", { name: "Čo chceš nájsť ako prvé?" }),
  ).toBeVisible();
  await page.screenshot({ path: "artifacts/search-history-empty-light.png" });
  await page.getByRole("button", { name: "Tmavá", exact: true }).click();
  await page.getByRole("button", { name: "Začať hľadať" }).click();
  const composer = page.getByRole("textbox", { name: "Hľadať v katalógu" });
  await expect(composer).toBeFocused();

  const users = JSON.parse(
    await readFile("artifacts/test-stack/identity-fixture-credentials.json", "utf8"),
  ) as Credentials[];
  const owner = users.find((user) => user.role === "seller-two")!;
  const stranger = users.find((user) => user.role === "buyer")!;
  expect(await authentication(page, owner)).toBe(200);
  const historyLoaded = page.waitForResponse(
    (res) =>
      new URL(res.url()).pathname === "/api/v1/search/history" && res.ok(),
  );
  await page.reload();
  await historyLoaded;
  const ask = async (message: string) => {
    await composer.fill(message);
    const pending = page.waitForResponse(
      (res) =>
        res.url().endsWith("/turns") && res.request().method() === "POST",
      { timeout: 20000 },
    );
    await composer.press("Enter");
    const response = await pending;
    expect(response.status()).toBe(200);
    return response.json();
  };
  const first = await ask("wooden desk up to €30");
  await expect(page).toHaveURL(origin + "/");
  const second = await ask("under €35");
  expect(second.session_id).toBe(first.session_id);
  expect(second.criteria.max_cents).toBe(3499);
  await page
    .getByRole("link", { name: "Moje vyhľadávania", exact: true })
    .click();
  await expect(page.getByRole("heading", { name: "Dnes" })).toBeVisible();
  const entry = page
    .locator(`a[href="/?conversation=${first.session_id}"]`)
    .first();
  await expect(entry).toContainText("wooden desk up to €30");
  await page.screenshot({ path: "artifacts/search-history-default.png" });
  const filter = page.getByRole("searchbox", { name: "Filtrovať konverzácie" });
  await filter.fill("under €35");
  await expect(entry).toBeVisible();
  await filter.fill("Monitor-no-history-" + Date.now());
  await expect(
    page.getByRole("heading", { name: "Žiadne výsledky" }),
  ).toBeVisible();
  await filter.fill("Monitor");
  await expect(
    page.getByRole("heading", { name: "Žiadne výsledky" }),
  ).toBeVisible();
  await filter.blur();
  await page.screenshot({ path: "artifacts/search-history-filter.png" });
  await light.click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(
    page.getByRole("heading", { name: "Žiadne výsledky" }),
  ).toBeVisible();
  await page.screenshot({ path: "artifacts/search-history-filter-light.png" });
  await page.getByRole("button", { name: "Vymazať filter" }).click();
  await expect(entry).toBeVisible();
  await page.screenshot({ path: "artifacts/search-history-light.png" });

  const center = page.locator(".search-history");
  for (const width of [768, 390]) {
    await page.setViewportSize({ width, height: 850 });
    await expect(filter).toBeVisible();
    await expect(entry.locator("time")).toBeVisible();
    expect(await center.evaluate((el) => el.scrollWidth)).toBeLessThanOrEqual(
      await center.evaluate((el) => el.clientWidth),
    );
  }
  const options = entry.locator("..").locator(".history-menu-button");
  await entry.focus();
  await page.keyboard.press("Tab");
  await expect(options).toBeFocused();
  await expect(options).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Enter");
  const menu = page.getByRole("menu", { name: "Ďalšie možnosti" });
  await expect(menu).toBeInViewport({ ratio: 1 });
  await expect(
    menu.getByRole("menuitem", { name: "Otvoriť" }),
  ).toBeVisible();
  await page.screenshot({ path: "artifacts/search-history-mobile.png" });
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 1440, height: 952 });

  await entry.click();
  const thread = page.getByLabel("Konverzácia", { exact: true });
  await expect(
    thread.getByText("wooden desk up to €30", { exact: true }),
  ).toBeVisible();
  await expect(thread.getByText("under €35", { exact: true })).toBeVisible();
  const resumed = await ask("up to €30");
  expect(resumed.session_id).toBe(first.session_id);
  expect(resumed.criteria.query).toBe(second.criteria.query);
  await page.reload();
  await expect(thread.getByText("up to €30", { exact: true })).toBeVisible();

  const other = await browser.newPage();
  await other.goto(origin);
  expect(await authentication(other, stranger)).toBe(200);
  expect(
    (
      await other.request.get(
        origin + "/api/v1/search/history/" + first.session_id,
      )
    ).status(),
  ).toBe(404);
  const list = await (
    await other.request.get(
      origin + "/api/v1/search/history?q=under%20%E2%82%AC35",
    )
  ).json();
  expect(
    list.items.some((item: { id: string }) => item.id === first.session_id),
  ).toBe(false);
  await other.close();

  expect(await authentication(page)).toBe(204);
  await page.goto(origin + "/saved-searches");
  await expect(
    page.getByRole("heading", { name: "Čo chceš nájsť ako prvé?" }),
  ).toBeVisible();
  expect(await authentication(page, owner)).toBe(200);
  await page.reload();
  await expect(entry).toBeVisible();
  await entry.locator("..").locator(".history-menu-button").click();
  await page.getByRole("menuitem", { name: "Odstrániť" }).click();
  // The row disappears optimistically, before the server commits the deletion.
  const deleted = page.waitForResponse(
    (response) =>
      response.request().method() === "DELETE" &&
      response.url() === origin + "/api/v1/search/history/" + first.session_id,
  );
  await page.getByRole("dialog").getByRole("button", { name: "Odstrániť" }).click();
  await expect(entry).toHaveCount(0);
  expect((await deleted).ok()).toBe(true);
  expect(
    (
      await page.request.get(
        origin + "/api/v1/search/history/" + first.session_id,
      )
    ).status(),
  ).toBe(404);
});
test("retries history, loads older conversations and starts a new search", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (r) =>
    r.fulfill({ json: { username: "fixture", email: "fixture@kapo.invalid" } }),
  );
  let release!: () => void;
  const loading = new Promise<void>((resolve) => {
    release = resolve;
  });
  let first = true;
  await page.route("**/api/v1/search/history**", async (route) => {
    if (first) {
      await loading;
      return route.fulfill({ status: 503 });
    }
    const older =
      new URL(route.request().url()).searchParams.get("cursor") === "older";
    return route.fulfill({
      json: {
        items: [
          {
            id: older
              ? "9b6f2f5e-1e0f-4c55-9a43-7a3c2c1d0e11"
              : "45ccda0e-8f52-40d9-8417-55edbb3c0bbb",
            title: older ? "Older conversation" : "Travel backpack",
            updated_at: new Date(
              Date.now() - (older ? 86400000 : 0),
            ).toISOString(),
          },
        ],
        next_cursor: older ? null : "older",
      },
    });
  });
  await page.goto("/saved-searches");
  await expect(page.locator(".history-skeleton")).toBeVisible();
  release();
  await expect(page.getByText("Could not load search history.")).toBeVisible();
  first = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await page.getByRole("button", { name: "Load older conversations" }).click();
  await expect(
    page.getByRole("link", { name: /Older conversation/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Travel backpack/ }),
  ).toBeVisible();
  await page.locator(".history-new").click();
  await expect(page).toHaveURL(/\/$/);
});
