import {
  expect,
  test,
  type Page,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

// T155: Quick View and the full page offer the same listing actions.
const base = {
  price: { amount_cents: 4500, currency: "EUR" },
  condition: "used",
  location: "Košice",
  image_url: "/alpha/03cec.webp",
  seller: {
    id: "9b0d7c55-2f8e-4b7a-9a59-1c51c6f0a001",
    display_name: "Seller",
  },
  fulfillment_options: ["shipping"],
  shipping_available: true,
  gallery: [],
  attributes: {},
  description: "Fixture",
  category: { labels: { sk: "Nábytok", en: "Furniture" } },
};
const eligible = {
  ...base,
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b21",
  title: "Eligible desk",
  purchase_eligible: true,
};
const pending = {
  ...base,
  id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b22",
  title: "Desk under review",
  purchase_eligible: false,
  review_pending: true,
};

async function catalog(page: Page, locale = "en") {
  await page.addInitScript(
    (lang) => localStorage.setItem("kapo.lang", lang),
    locale,
  );
  await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
  await page.route(/\/api\/v1\/categories(\?|$)/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route(/\/api\/v1\/listings\?/, (route) =>
    route.fulfill({ json: { items: [eligible, pending], next_cursor: null } }),
  );
  for (const item of [eligible, pending]) {
    await page.route("**/api/v1/listings/" + item.id, (route) =>
      route.fulfill({ json: item }),
    );
  }
  await page.route("**/api/v1/conversations?listing_id=*", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.goto("/");
}

test("catalog starts during session lookup and waits to load distant photos", async ({
  page,
}) => {
  const items = Array.from({ length: 48 }, (_, index) => ({
    ...eligible,
    id: String(index),
    image_url: "/photo-" + index + ".webp",
  }));
  let requests = 0;
  const photos = new Set<string>();
  await page.route("**/photo-*.webp", (route) => {
    photos.add(new URL(route.request().url()).pathname);
    return route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
    });
  });
  await page.route(/\/api\/v1\/listings\?/, (route) => {
    requests++;
    return route.fulfill({ json: { items, next_cursor: null } });
  });
  let resume!: () => void;
  const session = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route("**/api/v1/me", async (route) => {
    await session;
    await route.fulfill({ status: 401 });
  });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  try {
    await expect.poll(() => requests).toBe(1);
  } finally {
    resume();
  }
  await page.locator(".card").first().scrollIntoViewIfNeeded();
  await expect.poll(() => photos.has("/photo-0.webp")).toBe(true);
  expect(photos.has("/photo-47.webp")).toBe(false);
  await page.locator(".card").last().scrollIntoViewIfNeeded();
  await expect.poll(() => photos.has("/photo-47.webp")).toBe(true);
  expect(requests).toBe(1);
});

test("quick view starts the listing request while its module is loading", async ({
  page,
}) => {
  const moduleUrl = /\/src\/app\/ListingDetailPage\.tsx(?:\?|$)/;
  const gate = Promise.withResolvers<void>();
  let requested = false;
  await page.route(moduleUrl, async (route) => {
    requested = true;
    await gate.promise;
    await route.continue();
  });
  await catalog(page);
  const card = page.locator(".card").filter({ hasText: eligible.title });
  await expect(card).toBeVisible();
  expect(requested).toBe(false);
  const data = page.waitForResponse("**/api/v1/listings/" + eligible.id);
  try {
    await card.getByRole("button", { name: "Quick view" }).click();
    await data;
    await expect.poll(() => requested).toBe(true);
    await expect(page.locator("dialog .detail-photo.skeleton")).toBeVisible();
  } finally {
    gate.resolve();
  }
  await expect(page.getByRole("link", { name: "Buy" })).toBeVisible();
});

test("quick view offers buy and contact, sends guests to sign-in with the listing and restores focus", async ({
  page,
}) => {
  await catalog(page);
  const card = page.locator(".card").filter({ hasText: eligible.title });
  const open = card.getByRole("button", { name: "Quick view" });
  await open.click();
  const dialog = page.getByRole("dialog", { name: eligible.title });
  const buy = dialog.getByRole("link", { name: "Buy" });
  await expect(buy).toHaveAttribute(
    "href",
    new RegExp(`next=checkout&listing=${eligible.id}`),
  );
  await expect(
    dialog.getByRole("button", { name: "Message the seller" }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(open).toBeFocused();
  await expect(page.locator(".card")).toHaveCount(2);
});

test("a listing with edits under review offers no purchase in quick view or on the full page", async ({
  page,
}) => {
  await catalog(page);
  const card = page.locator(".card").filter({ hasText: pending.title });
  await card.getByRole("button", { name: "Quick view" }).click();
  const dialog = page.getByRole("dialog", { name: pending.title });
  await expect(dialog.getByText("Edits are under review")).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Buy" })).toHaveCount(0);
  await page.goto("/listings/" + pending.id);
  await expect(
    page.getByRole("heading", { name: pending.title }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Buy" })).toHaveCount(0);
});

async function buyer(page: Page, id = "buyer") {
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { id, email: "buyer@example.test" } }),
  );
}

async function sellerCommand(page: Page, question: string) {
  const panel = page.locator(".assistant");
  await expect(panel.locator(".quick-actions")).toHaveCount(0);
  await panel.locator(".seller-prompt").click();
  const field = panel.locator(".search-composer textarea");
  await expect(field).toBeFocused();
  await expect(field).toHaveValue("/seller ");
  await expect(panel.locator(".seller-prompt")).toBeHidden();
  await expect(field).toBeFocused();
  await page.keyboard.insertText(question);
  await field.press("Enter");
  await expect(panel.locator(".seller-contact > .seller-request")).toHaveText(
    question,
  );
}

test("KAPO AI reviews before sending and retries the same edited message", async ({
  page,
}) => {
  await catalog(page);
  await buyer(page);
  const attempts: Record<string, string>[] = [];
  let starts = 0;
  await page.route("**/api/v1/conversations", (route) => {
    if (route.request().method() !== "POST")
      return route.fulfill({ json: { items: [], unread_total: 0 } });
    starts++;
    expect(route.request().postDataJSON()).toEqual({ listing_id: eligible.id });
    return route.fulfill({
      json: {
        id: "thread",
        role: "buyer",
        listing_id: eligible.id,
        counterpart_id: eligible.seller.id,
      },
    });
  });
  await page.route("**/api/v1/conversations/thread/messages", (route) => {
    attempts.push(route.request().postDataJSON());
    return attempts.length === 1
      ? route.abort()
      : route.fulfill({ json: { status: "sent" } });
  });
  await page.goto("/listings/" + eligible.id);
  const input = page.locator(".search-composer textarea");
  await expect(
    page.getByRole("heading", { name: eligible.title }),
  ).toBeVisible();
  await input.fill("Clarify whether the charger is included");
  await input.press("Enter");
  const thread = page.locator(".seller-contact");
  const editor = thread.getByRole("textbox");
  await expect(editor).toHaveValue(/confirm whether the charger is included\?/);
  await thread.getByRole("button", { name: "Cancel" }).click();
  expect(starts).toBe(0);
  await input.fill("Ask if they would take €40 if I collect tomorrow");
  await input.press("Enter");
  await expect(editor).toHaveValue(
    /Would you accept €40 if I collect tomorrow\?/,
  );
  await editor.fill("Could I collect for €40 on Friday?");
  await thread.getByText("Confirm and send").dblclick();
  await thread.getByRole("button", { name: "Retry" }).click();
  await expect(thread.getByText("Open conversation")).toHaveAttribute(
    "href",
    "/messages/thread",
  );
  expect(attempts).toHaveLength(2);
  expect(attempts[1]).toEqual(attempts[0]);
  expect(attempts[0]).toMatchObject({
    listing_id: eligible.id,
    explicit_confirmation: true,
    text: "Could I collect for €40 on Friday?",
  });
});

test("mobile Slovak draft stays on its listing", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 720 });
  await catalog(page, "sk");
  await buyer(page);
  await page.goto("/listings/" + eligible.id);
  const thread = page.locator(".seller-contact");
  await sellerCommand(page, "Opýtaj sa, či by vzali 40 € pri osobnom odbere");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(thread.getByRole("textbox")).toHaveValue(
    /Prijali by ste ponuku 40 € pri osobnom odbere/,
  );
  await expect(thread.getByText("Potvrdiť a odoslať")).toBeInViewport();
  const field = page.locator(".search-composer textarea");
  await expect(field).toBeInViewport();
  await expect(field).toHaveValue("/seller ");
  await field.fill("/seller Zmeň to na 45 €");
  await page.getByRole("button", { name: "Pripraviť správu" }).click();
  await expect(thread.getByRole("textbox")).toHaveValue(
    /45 € pri osobnom odbere/,
  );
  await expect(field).toBeFocused();
  await page.evaluate((id) => {
    history.pushState({}, "", "/listings/" + id);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, pending.id);
  await expect(
    page.getByRole("heading", { name: pending.title }),
  ).toBeVisible();
  await expect(thread).toHaveCount(0);
  await sellerCommand(page, "Zľava");
  await expect(thread).toContainText("Inzerát už nie je dostupný");
  await expect(thread.getByRole("textbox")).toHaveCount(0);
});

test("AI contact explains sign-in and own listings", async ({ page }) => {
  await catalog(page);
  await page.goto("/listings/" + eligible.id);
  await sellerCommand(page, "Ask about pickup");
  await expect(
    page.locator(".seller-contact").getByRole("link"),
  ).toHaveAttribute("href", new RegExp("listing=" + eligible.id));
  await buyer(page, eligible.seller.id);
  await page.reload();
  await sellerCommand(page, "Ask about pickup");
  await expect(page.locator(".seller-contact")).toContainText(
    "cannot message yourself",
  );
});

test("late chat creation cannot send from the next listing by the same seller", async ({
  page,
}) => {
  await catalog(page);
  await buyer(page);
  const second = { ...pending, purchase_eligible: true, review_pending: false };
  await page.route("**/api/v1/listings/" + second.id, (route) =>
    route.fulfill({ json: second }),
  );
  let release!: () => void;
  const wait = new Promise<void>((resolve) => {
    release = resolve;
  });
  const sent: string[] = [];
  await page.route("**/api/v1/conversations", async (route) => {
    if (route.request().method() !== "POST")
      return route.fulfill({ json: { items: [], unread_total: 0 } });
    const id = route.request().postDataJSON().listing_id;
    if (id === eligible.id) await wait;
    await route.fulfill({
      json: {
        id,
        role: "buyer",
        listing_id: id,
        counterpart_id: eligible.seller.id,
      },
    });
  });
  await page.route("**/api/v1/conversations/*/messages", (route) => {
    sent.push(route.request().postDataJSON().listing_id);
    return route.fulfill({ json: { status: "sent" } });
  });
  await page.goto("/listings/" + eligible.id);
  const thread = page.locator(".seller-contact");
  await sellerCommand(page, "Offer €35");
  const started = page.waitForRequest(
    (r) => r.method() === "POST" && r.url().endsWith("/conversations"),
  );
  await thread.getByText("Confirm and send").click();
  await started;
  await page.evaluate((id) => {
    history.pushState({}, "", "/listings/" + id);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, second.id);
  await expect(page.getByRole("heading", { name: second.title })).toBeVisible();
  release();
  await expect(thread).toHaveCount(0);
  await sellerCommand(page, "Ask about delivery on Tuesday");
  await expect(thread.getByRole("textbox")).toHaveValue(
    /Desk under review.+delivery on Tuesday/,
  );
  await thread.getByText("Confirm and send").click();
  await expect(thread.getByText("Open conversation")).toHaveAttribute(
    "href",
    "/messages/" + second.id,
  );
  expect(sent).toEqual([second.id]);
});

test("Ukrainian seller requests respect the requested draft language and price conditions", async ({
  page,
}) => {
  await catalog(page);
  await buyer(page);
  await page.goto("/listings/" + eligible.id);
  await expect(page.locator(".seller-prompt")).toBeVisible();
  const input = page.locator(".search-composer textarea");
  const thread = page.locator(".seller-contact");
  const editor = thread.getByRole("textbox");
  await input.fill(
    "запитай продавця, чи не може зробити знижку, напиши словацькою",
  );
  await input.press("Enter");
  await expect(editor).toHaveValue(
    "Dobrý deň, mám záujem o inzerát „Eligible desk“. Vedeli by ste trochu zľaviť?",
  );
  await page.keyboard.press("Escape");
  await input.fill(
    "Запитай про знижку 10%, якщо заберу завтра, напиши словацькою",
  );
  await input.press("Enter");
  await expect(editor).toHaveValue(
    /zľava vo výške 10%, ak si to vyzdvihnem osobne zajtra/,
  );
  await page.keyboard.press("Escape");
  await page.route("**/api/v1/conversations", (route) =>
    route.fulfill({
      json: {
        id: "thread",
        role: "buyer",
        listing_id: eligible.id,
        counterpart_id: eligible.seller.id,
      },
    }),
  );
  await page.route("**/api/v1/conversations/thread/assist", (route) => {
    expect(route.request().postDataJSON()).toEqual({
      draft: "Запитай про знижку 10% за умови обміну",
      consent: true,
      purpose: "translate",
      target_language: "sk",
    });
    return route.fulfill({
      json: { suggestion: "Bola by pri výmene možná zľava 10%?" },
    });
  });
  await input.fill("Запитай про знижку 10% за умови обміну");
  await input.press("Enter");
  await expect(editor).toHaveValue(/Bola by pri výmene možná zľava 10%/);
});

test("seller composer revises edits, preserves typed text and resumes the persisted listing chat", async ({
  page,
}) => {
  await catalog(page);
  await buyer(page);
  const sent: string[] = [];
  const chat = {
    id: "thread",
    role: "buyer",
    listing_id: eligible.id,
    buyer_id: "buyer",
    seller_id: eligible.seller.id,
    counterpart_id: eligible.seller.id,
  };
  await page.route("**/api/v1/conversations?listing_id=*", (route) =>
    route.fulfill({
      json: {
        items: sent.length
          ? [
              {
                ...chat,
                recent_greeting: true,
                recent_messages: sent
                  .map((text) => ({ text, mine: true }))
                  .reverse(),
              },
            ]
          : [],
        next_cursor: null,
      },
    }),
  );
  await page.route("**/api/v1/conversations", (route) =>
    route.fulfill({
      json:
        route.request().method() === "POST"
          ? chat
          : { items: [], unread_total: 0 },
    }),
  );
  await page.route("**/api/v1/conversations/thread/messages", (route) => {
    const body = route.request().postDataJSON();
    expect(body.automatic_greeting).toBe(true);
    sent.push(body.text);
    return route.fulfill({ json: { status: "sent", text: body.text } });
  });
  await page.goto("/listings/" + eligible.id);
  const composer = page.locator(".search-composer textarea");
  const editor = page.locator(".seller-reply textarea");
  await sellerCommand(page, "Offer €40");
  await expect(editor).toHaveValue(/^Hello, .*€40/);
  await expect(composer).toHaveValue("/seller ");
  await expect(composer).toBeFocused();
  await editor.fill((await editor.inputValue()).replace("accept", "consider"));
  await composer.press("End");
  await page.keyboard.insertText("Add that I can collect on Friday");
  await composer.press("Enter");
  await expect(editor).toHaveValue(/consider €40\? I can collect on Friday\./);
  expect(sent).toHaveLength(0);
  const final = await editor.inputValue();
  await page.getByText("Confirm and send").click();
  await expect(page.getByText("Message sent.")).toBeVisible();
  expect(sent).toEqual([final]);
  await expect(composer).toHaveValue("/seller ");
  await expect(composer).toBeFocused();
  await page.keyboard.insertText("Make it €45");
  await composer.press("Enter");
  await expect(editor).toHaveValue("Would you accept €45 instead?");
  await composer.fill("/seller Ask about delivery");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(composer).toHaveValue("/seller Ask about delivery");
  await composer.press("Enter");
  await expect(editor).toHaveValue(/^Could you tell me about delivery/);
  await page.reload();
  await sellerCommand(page, "Ask about pickup");
  await expect(editor).toHaveValue(/^Could you tell me about pickup/);
  await page.getByRole("button", { name: "Cancel" }).click();
  await composer.fill("/seller Hello! Ask about delivery");
  await composer.press("Enter");
  await expect(editor).toHaveValue(/^Hello! Could you tell me about delivery/);
  expect(sent).toHaveLength(1);
});

for (const width of [375, 1440]) {
  test(
    "seller history scrolls independently at " + width + "px",
    async ({ page }) => {
      await page.setViewportSize({ width, height: 720 });
      await catalog(page, "sk");
      await buyer(page);
      await page.goto("/listings/" + eligible.id);
      const composer = page.locator(".search-composer textarea");
      const editor = page.locator(".seller-reply textarea");
      const history = page.locator(".seller-history");
      const stage = page.locator(".seller-stage");
      await sellerCommand(page, "ще запитай, чи може знижку дати?");
      await expect(editor).toHaveValue(/Vedeli by ste trochu zľaviť\?$/);
      for (const amount of [50, 45, 40]) {
        await composer.fill("/seller Ponúkni " + amount + " €");
        await composer.press("Enter");
        await expect(editor).toHaveValue(new RegExp(amount + " €\\?$"));
      }
      await expect(history.locator("li")).toHaveCount(3);
      await expect(
        history.locator(".seller-request").first(),
      ).not.toBeInViewport();
      await stage.focus();
      await page.keyboard.press("Home");
      await expect(history.locator(".seller-request").first()).toBeInViewport();
      await expect(history).toContainText("ще запитай, чи може знижку дати?");
      await expect(history).toContainText("Vedeli by ste trochu zľaviť?");
      await expect(composer).toBeInViewport();
      await page.keyboard.press("End");
      await expect(editor).toBeInViewport();
      await expect(composer).toHaveValue("/seller ");
    },
  );
}
