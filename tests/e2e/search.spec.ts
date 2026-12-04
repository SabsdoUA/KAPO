import { expect, test } from "../../frontend/node_modules/@playwright/test/index.mjs";

const origin = process.env.KAPO_E2E_SEARCH_ORIGIN ?? "http://localhost:8080";
test.skip(process.env.KAPO_E2E_LIVE_SEARCH !== "1", "Requires the local Supply Alpha and its approved desk fixture.");

test("labels catalog examples as unavailable in search and on the detail page", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: "Hľadať v katalógu" });
  await input.fill("Canon G9");
  const pending = page.waitForResponse((response) =>
    response.url().endsWith("/turns") && response.request().method() === "POST",
  );
  await input.press("Enter");
  const response = await pending;
  expect(response.status()).toBe(200);
  const result = await response.json();
  expect(result.exact_matches).toEqual([]);
  expect(result.catalog_previews).toContainEqual(
    expect.objectContaining({ title: "Canon PowerShot G9 X", purchase_eligible: false }),
  );
  await expect(page.getByText("0 presných zhôd", { exact: true })).toBeVisible();
  await expect(page.getByText("Ukážka z katalógu · 1 · Nie je na predaj")).toBeVisible();
  const card = page.getByRole("article").filter({ hasText: "Canon PowerShot G9 X" });
  await expect(card.getByText("Nie je na predaj", { exact: true })).toBeVisible();
  await card.getByRole("link", { name: /Canon PowerShot G9 X/ }).click();
  await expect(page.getByRole("heading", { name: "Canon PowerShot G9 X" })).toBeVisible();
  await expect(page.getByText("Nie je na predaj", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Kontaktovať predajcu" })).toHaveCount(0);
});

test("summarizes the laptop example under the budget in one short reply", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: "Search catalog" });
  await input.fill("MacBook Air M1 up to 500 euros");
  const pending = page.waitForResponse((response) =>
    response.url().endsWith("/turns") && response.request().method() === "POST",
  );
  await input.press("Enter");
  const response = await pending;
  expect(response.status()).toBe(200);
  const result = await response.json();
  expect(result.criteria.max_cents).toBe(50000);
  expect(result.catalog_previews).toContainEqual(
    expect.objectContaining({ title: "MacBook Air M1", purchase_eligible: false }),
  );
  const reply = page.getByLabel("Conversation").getByRole("listitem").last();
  await expect(reply.locator(":scope > p")).toHaveText("Catalog example · 1 · Not for sale");
  await expect(page.getByText("MacBook Air M1", { exact: true })).toBeVisible();
});

test("searches approved inventory, refines strict budgets, and preserves results on outage", async ({ page }) => {
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: /search catalog|hľadať v katalógu/i });
  const ask = async (message: string) => {
    await input.fill(message);
    const settled = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
    await input.press("Enter");
    return settled;
  };
  const first = await ask("wooden desk up to €30");
  expect(first.status()).toBe(200);
  const result = await first.json();
  const desk = result.exact_matches.find((row: { title: string }) => row.title === "Fixture · wooden desk");
  expect(desk).toBeDefined();
  expect(result.exact_matches.every((row: { price: { amount_cents: number } }) => row.price.amount_cents <= 3000)).toBe(true);
  await expect(page.getByText("Fixture · wooden desk", { exact: true })).toBeVisible();

  const second = await ask("under €30");
  const refined = await second.json();
  expect(refined.session_id).toBe(result.session_id);
  expect(refined.criteria.max_cents).toBe(2999);
  expect(refined.exact_matches.some((row: { id: string }) => row.id === desk.id)).toBe(false);
  expect(refined.alternatives).toContainEqual(expect.objectContaining({
    listing: expect.objectContaining({ id: desk.id }),
    unmet_constraints: expect.arrayContaining(["max_cents"]),
  }));
  const alternatives = page.getByRole("region", { name: /alternatives|alternatívy/i });
  await expect(alternatives.getByText("Fixture · wooden desk", { exact: true })).toBeVisible();

  await page.route("**/api/v1/search/sessions/*/turns", (route) =>
    route.fulfill({ status: 503, json: { code: "SEARCH_UNAVAILABLE" } }),
  );
  expect((await ask("up to €40")).status()).toBe(503);
  await expect(alternatives.getByText("Fixture · wooden desk", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /try again|skúsiť znova/i })).toBeVisible();
  await expect(page.getByRole("button", { name: /search by title|hľadať podľa názvu/i })).toBeVisible();
});

test("guest search quota is shared across sessions and a different browser cannot reuse one", async ({ browser }) => {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(origin);
  const result = await page.evaluate(async () => {
    const csrf = document.cookie.split("; ").find((item) => item.startsWith("__Host-kapo_csrf="))?.split("=")[1] ?? "";
    const post = (path: string, body: object, version?: number) =>
      fetch("/api/v1/search/" + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          ...(version === undefined ? {} : { "If-Match": String(version) }),
        },
        body: JSON.stringify(body),
      });
    const created = await post("sessions", { locale: "en" });
    const record = await created.json();
    let status = 0;
    let failure = "";
    for (let index = 0; index <= 10; index++) {
      const response = await post("sessions/" + record.session_id + "/turns", { message: "wooden desk" }, index);
      status = response.status;
      if (!response.ok) {
        failure = (await response.json()).code;
        break;
      }
    }
    const another = await post("sessions", { locale: "en" });
    return { id: record.session_id as string, status, failure, remaining: (await another.json()).usage.remaining };
  });
  expect(result.status).toBe(429);
  expect(result.failure).toBe("GUEST_AI_LIMIT_REACHED");
  expect(result.remaining).toBe(0);
  await context.close();

  const stranger = await browser.newContext();
  const newPage = await stranger.newPage();
  await newPage.goto(origin);
  const denied = await newPage.evaluate(async (id) => {
    const csrf = document.cookie.split("; ").find((item) => item.startsWith("__Host-kapo_csrf="))?.split("=")[1] ?? "";
    const headers = { "Content-Type": "application/json", "X-CSRF-Token": csrf };
    await fetch("/api/v1/search/sessions", { method: "POST", headers, body: JSON.stringify({ locale: "en" }) });
    const response = await fetch("/api/v1/search/sessions/" + id + "/turns", {
      method: "POST",
      headers: { ...headers, "If-Match": "10" },
      body: JSON.stringify({ message: "wooden desk" }),
    });
    return response.status;
  }, result.id);
  expect(denied).toBe(404);
  await stranger.close();
});

test("finds catalog mice in both languages and accepts listing detail context", async ({ page }) => {
  await page.goto(origin);
  const previewTitle = "Logitech G305 Lilac";
  type Match = { id: string; title: string; purchase_eligible: boolean };
  const mouseTitle = /mouse|myš|steelseries/i;
  const input = page.getByRole("textbox", { name: /search catalog|hľadať v katalógu/i });
  const submit = async (message: string) => {
    await input.fill(message);
    const settled = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
    await input.press("Enter");
    const response = await settled;
    expect(response.status()).toBe(200);
    return response.json();
  };
  const initial = await submit("Find the same mouse");
  expect(initial.criteria.query).toBe("mouse");
  const exact = (initial.exact_matches as Match[]).find((row) => mouseTitle.test(row.title));
  const example = (initial.catalog_previews as Match[]).find((row) => row.title === previewTitle);
  expect(exact ?? example).toBeDefined();
  if (!exact) expect(example?.purchase_eligible).toBe(false);
  if (exact) expect(initial.catalog_previews).toHaveLength(0);
  expect(initial.exact_matches.some((row: Match) => row.title === previewTitle)).toBe(false);

  const slovak = await submit("Nájdi rovnakú hernú myš");
  expect(slovak.criteria.query).toBe("hernú myš");
  const slovakMatches: Match[] = [...slovak.exact_matches, ...slovak.catalog_previews];
  const match = slovakMatches.find((row) => row.title === previewTitle || mouseTitle.test(row.title));
  if (!match) throw new Error("The Slovak query returned no mouse listing.");
  await page.locator(`a[href="/listings/${match.id}"]`).first().click();
  await expect(page.getByRole("heading", { name: match.title, exact: true })).toBeVisible();
  const contextual = await submit("Find the mouse");
  expect([...contextual.exact_matches, ...contextual.catalog_previews].length).toBeGreaterThan(0);
  expect(contextual.session_id).toBe(initial.session_id);
});

test("finds the catalog guitar for a broad query and preserves the price ceiling", async ({ page }) => {
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: /search catalog|hľadať v katalógu/i });
  const ask = async (message: string) => {
    await input.fill(message);
    const result = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
    await input.press("Enter");
    const response = await result;
    expect(response.status()).toBe(200);
    return response.json();
  };
  for (const prompt of [
    "I want to buy my son a musical instrument for up to 50 euros",
    "Chcem kúpiť synovi hudobný nástroj do 50 eur",
  ]) {
    const result = await ask(prompt);
    expect(result.criteria.max_cents).toBe(5000);
    expect(result.exact_matches).toEqual([]);
    expect(result.catalog_previews).toEqual([]);
    expect(result.catalog_preview_alternatives).toContainEqual(expect.objectContaining({
      listing: expect.objectContaining({
        title: "Akustická gitara",
        price: { amount_cents: 9500, currency: "EUR" },
        purchase_eligible: false,
      }),
      unmet_constraints: ["max_cents"],
    }));
    const preview = page.getByRole("region", { name: /Alpha catalog examples|ukážky z katalógu Alpha/i });
    await expect(preview.getByText("Akustická gitara", { exact: true })).toBeVisible();
    await expect(preview.getByText(/above your budget of|nad rozpočet/i)).toBeVisible();
  }
  const refined = await ask("up to €95");
  expect(refined.criteria.max_cents).toBe(9500);
  expect(refined.catalog_previews).toContainEqual(expect.objectContaining({ title: "Akustická gitara" }));
  expect(refined.catalog_preview_alternatives).toEqual([]);
});

test("finds a reading chair from a use case without naming the product", async ({ page }) => {
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: /search catalog|hľadať v katalógu/i });
  await input.fill("Something for reading in the living room");
  const result = page.waitForResponse((res) => res.url().endsWith("/turns") && res.request().method() === "POST");
  await input.press("Enter");
  const response = await result;
  expect(response.status()).toBe(200);
  const data = await response.json();
  expect(data.exact_matches).toContainEqual(expect.objectContaining({ title: "Fixture · reading chair" }));
  await expect(page.getByText("Fixture · reading chair", { exact: true })).toBeVisible();
});

test("uses a product example in a conversational request", async ({ page }) => {
  await page.goto(origin);
  const input = page.getByRole("textbox", { name: /search catalog|hľadať v katalógu/i });
  for (const [message, query] of [
    ["I want to start running—find something that will help me. For example, running shoes.", "running shoes"],
    ["Chcem začať behať. Napríklad bežecké topánky do 55 eur.", "bežecké topánky"],
  ]) {
    await input.fill(message);
    const pending = page.waitForResponse((response) => response.url().endsWith("/turns"));
    await input.press("Enter");
    const response = await pending;
    expect(response.status()).toBe(200);
    const result = await response.json();
    expect(result.criteria.query).toBe(query);
    if (message.includes("55")) expect(result.criteria.max_cents).toBe(5500);
    expect(result.exact_matches).toEqual([]);
    expect(result.catalog_previews).toContainEqual(expect.objectContaining({
      title: "New Balance 530 · 42", purchase_eligible: false,
    }));
  }
});
