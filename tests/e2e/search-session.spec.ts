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
