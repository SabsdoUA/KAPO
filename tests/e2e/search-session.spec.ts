import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const sessionId = "a160a582-457e-49d5-8860-cc10bda8d8bc";
const message = "A private search from the first account";
const criteria = {
  condition: [],
  fulfillment: [],
  attributes: {},
  sort: "relevance",
};
const history = {
  result: {
    session_id: sessionId,
    version: 1,
    criteria,
    exact_matches: [],
    alternatives: [],
  },
  turns: [
    {
      id: "turn-1",
      message,
      reply: {
        criteria,
        match_count: 0,
        alternative_count: 0,
        preview_count: 0,
      },
    },
  ],
  next_cursor: null,
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route(
    /\/api\/v1\/(favorites|categories|listings)(\?|$)/,
    (route) => route.fulfill({ json: { items: [], next_cursor: null } }),
  );
});

test("returning to an account does not revive its previous assistant session", async ({
  page,
}) => {
  let username = "FirstAccount";
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { username, email: username + "@example.test" } }),
  );
  await page.route("**/api/v1/search/history/" + sessionId, (route) =>
    route.fulfill({ json: history }),
  );
  await page.goto("/?conversation=" + sessionId);
  const transcript = page.getByLabel("Conversation", { exact: true });
  await expect(transcript.getByText(message)).toBeVisible();
  await page.getByRole("link", { name: "KAPO", exact: true }).click();
  await expect(transcript.getByText(message)).toBeVisible();

  for (const account of ["SecondAccount", "FirstAccount"]) {
    username = account;
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await expect(page.getByText(account, { exact: true })).toBeVisible();
    await expect(transcript).toHaveCount(0);
  }
});

test("a history load failure offers a single working retry", async ({
  page,
}) => {
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "owner@example.test" } }),
  );
  const url = "**/api/v1/search/history/" + sessionId;
  await page.route(url, (route) => route.fulfill({ json: history }));
  await page.route(url, (route) => route.fulfill({ status: 503 }), {
    times: 1,
  });
  const turns = "**/api/v1/search/sessions/" + sessionId + "/turns";
  await page.route(turns, (route) =>
    route.fulfill({ json: { ...history.result, version: 2 } }),
  );
  await page.goto("/?conversation=" + sessionId);
  const retry = page.getByRole("button", { name: "Try again", exact: true });
  await expect(retry).toHaveCount(1);
  await retry.click();
  const transcript = page.getByLabel("Conversation");
  await expect(transcript.getByText(message)).toBeVisible();

  const composer = page.getByRole("textbox", { name: "Search catalog" });
  await composer.fill("Under €30");
  const request = page.waitForRequest(turns);
  await composer.press("Enter");
  expect((await request).headers()["if-match"]).toBe("1");
  await expect(transcript.getByText("Under €30")).toBeVisible();
  await expect(page).toHaveURL(new RegExp("conversation=" + sessionId + "$"));
});

test("a guest can start fresh from a private conversation link", async ({
  page,
}) => {
  await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
  await page.goto("/?conversation=" + sessionId);
  await expect(
    page.getByText("This conversation is unavailable."),
  ).toBeVisible();
  const composer = page.getByRole("textbox", { name: "Search catalog" });
  const send = page.getByRole("button", { name: "Search", exact: true });
  await composer.fill("A new guest search");
  await expect(send).toBeDisabled();
  await page.getByRole("button", { name: "New search" }).click();
  await expect(page).toHaveURL(/\/$/);
  await composer.fill("A new guest search");
  await expect(send).toBeEnabled();
});

test("indexed results appear at once and the model review replaces them", async ({
  page,
}) => {
  await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
  const usage = { remaining: 5, reset_at: "2026-12-06T00:00:00Z" };
  await page.route("**/api/v1/search/sessions", (route) =>
    route.fulfill({
      status: 201,
      json: { session_id: sessionId, version: 0, usage },
    }),
  );
  const listing = {
    id: "5f0c3a1e-9a51-4c34-8c55-1a0a7f9f3b21",
    revision_id: "0e7cb0b4-2a7f-4a0e-9d1c-6d3c2b8a1f10",
    version: 1,
    title: "Leather motorcycle jacket",
    price: { amount_cents: 12000, currency: "EUR" },
    condition: "used",
    location: "Nitra",
    image_url: "/alpha/03cec.webp",
    seller: {
      id: "7b1d2c3e-4f50-4a61-8b72-9c83d4e5f601",
      display_name: "Seller",
    },
    review_pending: false,
    purchase_eligible: true,
    fulfillment_options: [],
  };
  const indexed = {
    session_id: sessionId,
    version: 1,
    criteria,
    exact_matches: [],
    alternatives: [],
    usage,
    model_review_pending: true,
  };
  const turnBody = page.waitForRequest("**/sessions/" + sessionId + "/turns");
  await page.route(
    "**/api/v1/search/sessions/" + sessionId + "/turns",
    (route) => route.fulfill({ json: indexed }),
  );
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const review = page.waitForRequest("**/sessions/" + sessionId + "/review");
  await page.route(
    "**/api/v1/search/sessions/" + sessionId + "/review",
    async (route) => {
      await held;
      await route.fulfill({
        json: {
          ...indexed,
          model_review_pending: undefined,
          exact_matches: [listing],
        },
      });
    },
  );
  await page.goto("/");
  const composer = page.getByRole("textbox", { name: "Search catalog" });
  await composer.fill("A gift for my dad who rides motorcycles");
  await composer.press("Enter");
  expect((await turnBody).postDataJSON()).toMatchObject({ defer_review: true });
  expect((await review).headers()["if-match"]).toBe("1");
  const searchStatus = page.locator(".search-feedback").getByRole("status");
  await expect(searchStatus).toHaveText("AI is still checking which listings fit.");
  release();
  await expect(page.getByText("Leather motorcycle jacket")).toBeVisible();
  await expect(searchStatus).toHaveText("Search results are ready.");
});

for (const answer of ["button", "áno"]) {
  test(`raising the price limit recovers an empty search by ${answer}`, async ({
    page,
  }) => {
    await page.addInitScript(() => localStorage.setItem("kapo.lang", "sk"));
    await page.setViewportSize({ width: 390, height: 844 });
    const listing = {
      id: "0c5b3f0e-6f0f-4f3a-9d58-0d6c3b1f7a11",
      title: "Turistický batoh",
      price: { currency: "EUR", amount_cents: 4500 },
      location: "Košice",
      condition: "used",
      image_url: "/alpha/50d6e.webp",
      purchase_eligible: true,
    };
    const limited = { ...criteria, query: "batoh", max_cents: 2000 };
    const messages: string[] = [];
    await page.route("**/api/v1/me", (route) => route.fulfill({ status: 401 }));
    await page.route("**/api/v1/search/sessions", (route) =>
      route.fulfill({ status: 201, json: { session_id: sessionId, version: 0 } }),
    );
    await page.route("**/search/sessions/*/turns", (route) => {
      messages.push(route.request().postDataJSON().message);
      return route.fulfill({
        json:
          messages.length === 1
            ? {
                ...history.result,
                criteria: limited,
                suggestion: "Chceš zvýšiť limit na 45 €?",
                alternatives: [
                  { listing, unmet_constraints: ["max_cents"] },
                  {
                    listing: {
                      ...listing,
                      id: "1c5b3f0e-6f0f-4f3a-9d58-0d6c3b1f7a11",
                      price: { currency: "EUR", amount_cents: 3000 },
                    },
                    unmet_constraints: ["max_cents", "geography"],
                  },
                ],
              }
            : {
                ...history.result,
                version: 2,
                criteria: { ...limited, max_cents: 4500 },
                exact_matches: [listing],
              },
      });
    });
    await page.goto("/");
    const input = page.getByRole("textbox", { name: "Hľadať v katalógu" });
    await input.fill("batoh do 20 €");
    await input.press("Enter");
    const raise = page.getByRole("button", { name: /^Zvýšiť limit na 45\s€$/ });
    await expect(raise).toBeVisible();
    await expect(page.locator(".mascot-scene")).toBeHidden();
    if (answer === "button") {
      await raise.focus();
      await page.keyboard.press("Enter");
    } else {
      await input.fill(answer);
      await input.press("Enter");
    }
    await expect(page.getByText("1 presná zhoda", { exact: true })).toBeVisible();
    expect(messages[1]?.replace(/\s/g, " ")).toBe("do 45 €");
    await expect(raise).toHaveCount(0);
    await expect(input).toBeFocused();
  });
}
