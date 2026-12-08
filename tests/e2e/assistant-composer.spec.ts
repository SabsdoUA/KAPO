import { expect, test, type Page } from "../../frontend/node_modules/@playwright/test/index.mjs";

const origin = "http://localhost:18080";
const photo = "frontend/public/alpha/03cec.webp";
const turnsUrl = "**/api/v1/search/sessions/*/turns";

function turnResponse(page: Page) {
  return page.waitForResponse(
    (response) => response.url().endsWith("/turns") && response.request().method() === "POST",
    { timeout: 115_000 },
  );
}

test.beforeEach(async ({ page }) => {
  test.skip(process.env.KAPO_E2E_LIVE_VISION !== "1", "Requires the local Supply Alpha and configured Ollama vision model.");
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.goto(origin);
});

test("keeps the compact mascot visible while typing", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 952 });
  await page.getByRole("button", { name: "slovenčina", exact: true }).click();
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const mascot = assistant.locator(".mascot");
  const greeting = assistant.locator(".discovery-greeting");
  const input = assistant.getByRole("textbox", { name: "Hľadať v katalógu" });
  const suggestions = assistant.getByRole("heading", { name: "S čím ti pomôžem?" });

  await expect(suggestions).toBeVisible();
  await input.fill("Bezdrôtová myš");
  await expect(suggestions).toBeHidden();
  await expect(assistant.getByText("KAPO AI", { exact: true })).toBeVisible();
  await expect(assistant.getByText("Pripravený", { exact: true })).toBeVisible();
  await expect(assistant.getByRole("button", { name: "Nové vyhľadávanie" })).toBeVisible();
  await expect(greeting).toHaveCount(0);
  await expect(mascot).toBeVisible();
  await expect
    .poll(() => mascot.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
  await input.fill("");
  await expect(suggestions).toBeVisible();
});

test("explains the hourly search limit and recovers on a later submission", async ({ page }) => {
  await page.getByRole("button", { name: "slovenčina", exact: true }).click();
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const input = assistant.getByRole("textbox", { name: "Hľadať v katalógu" });
  const resetAt = new Date(Date.now() + 30 * 60 * 1000).toISOString();
  await page.route(turnsUrl, (route) => route.fulfill({
    status: 429, json: { code: "AI_RATE_LIMITED", remaining: 0, reset_at: resetAt },
  }), { times: 1 });

  await input.fill("Nájdi hernú myš");
  const limited = turnResponse(page);
  await input.press("Enter");
  expect((await limited).status()).toBe(429);
  const status = assistant.getByRole("status");
  await expect(status).toContainText("Hodinový limit AI vyhľadávania bol dosiahnutý.");
  await expect(status.locator("time")).toHaveAttribute("datetime", resetAt);
  await expect(assistant.getByRole("button", { name: "Hľadať podľa názvu" })).toBeVisible();
  await expect(assistant.getByRole("button", { name: "Skúsiť znova" })).toHaveCount(0);

  await input.fill("Nájdi hernú myš");
  const later = turnResponse(page);
  await input.press("Enter");
  const response = await later;
  expect(response.status(), await response.text()).toBe(200);
  await expect(assistant.getByText("Nájdi hernú myš", { exact: true })).toBeVisible();
});

test("expands and resets a multiline composer, restoring welcome only before a conversation", async ({ page }) => {
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const input = assistant.getByRole("textbox", { name: "Search catalog" });
  const heading = assistant.getByRole("heading", { name: "How can I help?" });
  const send = assistant.getByRole("button", { name: "Search", exact: true });
  await expect(heading).toBeVisible();
  await expect(assistant.locator(".quick-actions").getByRole("button")).toHaveCount(3);
  await expect(assistant.locator(".quick-actions").getByRole("link")).toHaveCount(1);
  await expect(send).toBeDisabled();
  await input.fill("wooden desk");
  await expect(heading).toBeHidden();
  const single = await input.evaluate((node) => node.clientHeight);
  await input.press("End");
  await input.press("Shift+Enter");
  await input.pressSequentially("up to €50");
  expect(await input.evaluate((node) => node.clientHeight)).toBeGreaterThan(single);
  await input.fill("desk\n".repeat(30));
  expect(await input.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  await input.fill("");
  await expect(heading).toBeVisible();
  await expect(send).toBeDisabled();

  await input.fill("wooden desk\nup to €50");
  const first = turnResponse(page);
  await input.press("Enter");
  const reply = await first;
  expect(reply.status()).toBe(200);
  const firstResult = await reply.json();
  await expect(input).toHaveValue("");
  expect(await input.evaluate((node) => node.clientHeight)).toBe(single);
  await expect(heading).toBeHidden();

  await input.fill("under €30");
  const second = turnResponse(page);
  await send.click();
  const refined = await (await second).json();
  expect(refined.session_id).toBe(firstResult.session_id);
  expect(refined.criteria.max_cents).toBe(2999);
  await expect(assistant.getByText("wooden desk\nup to €50")).toBeVisible();
  await expect(assistant.getByText("under €30", { exact: true })).toBeVisible();
  await assistant.getByRole("button", { name: "New search" }).click();
  await expect(heading).toBeVisible();
});

test("accepts device, dropped and pasted images and reports upload and decoder failures", async ({ page }) => {
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const input = assistant.getByRole("textbox", { name: "Search catalog" });
  const heading = assistant.getByRole("heading", { name: "How can I help?" });
  const send = assistant.getByRole("button", { name: "Search", exact: true });
  const picker = assistant.locator('input[type=file]');
  const chooser = page.waitForEvent("filechooser");
  await assistant.getByRole("button", { name: "Attach image" }).click();
  await (await chooser).setFiles(photo);
  await expect(assistant.getByRole("img", { name: "03cec.webp" })).toBeVisible();
  await expect(heading).toBeHidden();
  await expect(send).toBeEnabled();
  await assistant.getByRole("button", { name: "Remove image 03cec.webp" }).click();
  await expect(heading).toBeVisible();
  await expect(send).toBeDisabled();

  const transfer = await page.evaluateHandle(async () => {
    const image = await (await fetch("/alpha/03cec.webp")).blob();
    const data = new DataTransfer();
    data.items.add(new File([image], "mouse.webp", { type: "image/webp" }));
    return data;
  });
  await assistant.locator("form.search-composer").dispatchEvent("drop", { dataTransfer: transfer });
  await expect(assistant.getByRole("img", { name: "mouse.webp" })).toBeVisible();
  await assistant.getByRole("button", { name: "Remove image mouse.webp" }).click();
  await input.evaluate((node, clipboardData) => node.dispatchEvent(new ClipboardEvent("paste", {
    bubbles: true, cancelable: true, clipboardData,
  })), transfer);
  await expect(assistant.getByRole("img", { name: "mouse.webp" })).toBeVisible();
  await assistant.getByRole("button", { name: "Remove image mouse.webp" }).click();

  await picker.setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("text") });
  await expect(assistant.getByRole("alert")).toContainText("Use a JPEG, PNG or WebP");
  await expect(send).toBeDisabled();
  await picker.setInputFiles({ name: "broken.png", mimeType: "image/png", buffer: Buffer.from("not an image") });
  const invalid = turnResponse(page);
  await send.click();
  expect((await invalid).status()).toBe(422);
  await expect(assistant.getByText("Use a valid JPEG, PNG or WebP image.")).toBeVisible();

  await page.route(turnsUrl, (route) => route.abort("internetdisconnected"), { times: 1 });
  await picker.setInputFiles(photo);
  await send.click();
  await expect(assistant.getByText("Upload failed. Check your connection.")).toBeVisible();

  await page.route(turnsUrl, (route) => route.fulfill({
    status: 503, json: { code: "VISUAL_SEARCH_UNAVAILABLE" },
  }), { times: 1 });
  await assistant.getByRole("button", { name: "Try again" }).click();
  await expect(assistant.getByText("Image analysis is temporarily unavailable.")).toBeVisible();
});

test("uses real photo analysis and applies budget and brand in the same conversation", async ({ page }) => {
  test.setTimeout(240_000);
  const assistant = page.getByRole("complementary", { name: "KAPO AI" });
  const input = assistant.getByRole("textbox", { name: "Search catalog" });
  const picker = assistant.locator('input[type=file]');
  const send = assistant.getByRole("button", { name: "Search", exact: true });
  let posted = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/turns") && request.method() === "POST") posted++;
  });
  await picker.setInputFiles(photo);
  const first = turnResponse(page);
  await send.click();
  await expect(send).toBeDisabled();
  await input.press("Enter");
  const response = await first;
  expect(response.status(), await response.text()).toBe(200);
  const result = await response.json();
  expect(posted).toBe(1);
  expect(result.visual_search).toBe(true);
  expect(result.criteria.query).toMatch(/mouse/i);
  const examples = [...result.catalog_previews, ...result.catalog_preview_similar];
  expect(examples).toContainEqual(expect.objectContaining({ title: "Logitech G305 Lilac", purchase_eligible: false }));
  await expect(page.getByRole("heading", { name: "Alpha catalog examples" })).toBeVisible();

  await input.fill("Find the same mouse");
  const followUp = turnResponse(page);
  await input.press("Enter");
  const followUpResponse = await followUp;
  expect(followUpResponse.status(), await followUpResponse.text()).toBe(200);
  const similar = await followUpResponse.json();
  expect(similar.session_id).toBe(result.session_id);
  expect(similar.visual_search).toBe(true);
  expect(similar.criteria.query).toBe(result.criteria.query);
  await expect(page.getByText("Logitech G305 Lilac", { exact: true })).toBeVisible();

  await picker.setInputFiles(photo);
  await input.fill("Find a similar mouse, Logitech up to €1");
  const second = turnResponse(page);
  await send.click();
  const combined = await second;
  expect(combined.status(), await combined.text()).toBe(200);
  const constrained = await combined.json();
  expect(constrained.session_id).toBe(result.session_id);
  expect(constrained.criteria.max_cents).toBe(100);
  expect(constrained.criteria.brand ?? constrained.criteria.query).toMatch(/logitech/i);
  expect(constrained.criteria.query.match(/\bmouse\b/gi)).toHaveLength(1);
  expect(constrained.criteria.query).not.toMatch(/\bsimilar\b/i);
  expect(constrained.exact_matches).toEqual([]);
  expect(constrained.alternatives).toEqual([]);
  expect(constrained.catalog_previews).toEqual([]);
  expect(constrained.catalog_preview_alternatives).toEqual([]);
  expect(constrained.similar_matches).toEqual([]);
  expect(constrained.catalog_preview_similar).toEqual([]);

  await input.fill("up to €40");
  const third = turnResponse(page);
  await input.press("Enter");
  const refined = await (await third).json();
  expect(refined.session_id).toBe(result.session_id);
  expect(refined.visual_search).toBe(true);
  expect(refined.criteria.max_cents).toBe(4000);
  expect(refined.criteria.query).toBe(constrained.criteria.query);
  await expect(page.getByText("Logitech G305 Lilac", { exact: true })).toBeVisible();

  await picker.setInputFiles(photo);
  await input.fill("Where can I find something similar to this photo?");
  const fromPhoto = turnResponse(page);
  await send.click();
  const photoResponse = await fromPhoto;
  expect(photoResponse.status(), await photoResponse.text()).toBe(200);
  const photoMatch = await photoResponse.json();
  expect(photoMatch.visual_search).toBe(true);
  expect(photoMatch.criteria.query).toBe(result.criteria.query);
  expect([...photoMatch.catalog_previews, ...photoMatch.catalog_preview_similar]).toContainEqual(
    expect.objectContaining({ title: "Logitech G305 Lilac", purchase_eligible: false }),
  );
});
