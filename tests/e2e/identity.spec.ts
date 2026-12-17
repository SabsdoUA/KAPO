import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";
import { randomUUID } from "node:crypto";

test("deployed account supports registration, recovery, profile and favorites", async ({
  page,
  request,
}) => {
  test.skip(process.env.KAPO_E2E_LIVE_IDENTITY !== "1", "Requires local Identity and Mailpit");
  test.setTimeout(90000);
  const origin = "http://localhost:18080";
  const mailpit = "http://localhost:18025";
  const address = `identity-e2e-${randomUUID()}@kapo.invalid`;
  const password = randomUUID();
  const replacement = randomUUID();

  async function openMessage(subject: string, path: string) {
    let messageId: string | undefined;
    await expect.poll(async () => {
      const result = await request.get(`${mailpit}/api/v1/search`, {
        params: { query: `to:${address}` },
      });
      if (!result.ok()) return false;
      const matches = (await result.json()).messages.filter(
        (message: { Subject: string }) => message.Subject === subject,
      );
      messageId = matches[0]?.ID;
      return matches.length === 1;
    }, { timeout: 20000 }).toBe(true);
    const message = await request.get(`${mailpit}/api/v1/message/${messageId}`);
    expect(message.ok()).toBe(true);
    const text: string = (await message.json()).Text;
    const link = text.split(/\r?\n/).find((line) =>
      line.startsWith(`${origin}${path}#token=`),
    );
    expect(Boolean(link)).toBe(true);
    await page.goto(link!);
  }

  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.goto(`${origin}/sign-up`);
  await page.getByLabel("Email", { exact: true }).fill(address);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(address, { exact: true })).toBeVisible();
  await openMessage("Verify your KAPO email", "/verify-email");
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(page.getByText(/You can now sign in/)).toBeVisible();

  await page.goto(`${origin}/recover-account`);
  await page.getByLabel("Email", { exact: true }).fill(address);
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByText(/If an account uses this address/)).toBeVisible();
  await openMessage("Reset your KAPO password", "/reset-password");
  await page.getByLabel("New password", { exact: true }).fill(replacement);
  await page.getByRole("button", { name: "Set a new password" }).click();
  await expect(page.getByText(/Your password is changed/)).toBeVisible();

  await page.goto(`${origin}/sign-in`);
  await page.getByLabel("Email", { exact: true }).fill(address);
  await page.getByLabel("Password", { exact: true }).fill(replacement);
  const login = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/auth/login",
  );
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  expect((await login).status()).toBe(200);
  await page.waitForURL(`${origin}/`);
  expect(await page.evaluate(async () => (await fetch("/api/v1/me")).status)).toBe(200);

  await page.goto(`${origin}/profile`);
  await page.getByLabel("First name", { exact: true }).fill("Alpha test");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved.", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("First name", { exact: true })).toHaveValue("Alpha test");

  const image = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 8;
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await page.getByLabel("Upload picture", { exact: true }).setInputFiles({
    name: "avatar.png",
    mimeType: "image/png",
    buffer: Buffer.from(image, "base64"),
  });
  await expect(page.getByRole("button", { name: "Remove picture", exact: true })).toBeVisible();
  const avatar = await page.evaluate(async () => {
    const response = await fetch("/api/v1/me/profile/avatar");
    return { status: response.status, type: response.headers.get("content-type") };
  });
  expect(avatar).toEqual({ status: 200, type: "image/jpeg" });
  await page.getByRole("button", { name: "Remove picture", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove picture", exact: true })).toHaveCount(0);
  expect(await page.evaluate(async () => (await fetch("/api/v1/me/profile/avatar")).status))
    .toBe(404);

  const title = "Sony WH-1000XM4";
  await page.goto(origin);
  const heart = page.locator("article.card").filter({ hasText: title }).locator("button.heart");
  await expect(heart).toBeEnabled();
  await heart.click();
  await expect(heart).toHaveAttribute("aria-pressed", "true");
  await page.goto(`${origin}/favorites`);
  await expect(page.getByText(title, { exact: true }).first()).toBeVisible();
  await page.goto(origin);
  await expect(heart).toBeEnabled();
  await heart.click();
  await expect(heart).toHaveAttribute("aria-pressed", "false");
});

test("account forms report generic recovery and accept a verification link", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  let respondToAccount = () => {};
  const accountReady = new Promise<void>((resolve) => {
    respondToAccount = resolve;
  });
  await page.route("**/api/v1/me", async (route) => {
    await accountReady;
    await route.fulfill({ status: 401, json: {} });
  });
  const commands: string[] = [];
  await page.route("**/api/v1/auth/**", (route) => {
    const command = new URL(route.request().url()).pathname.split("/").at(-1)!;
    commands.push(command);
    if (command === "verify-email" || command === "reset-password") {
      const { token } = route.request().postDataJSON();
      if (token !== "fixture-email-token") {
        return route.fulfill({ status: 400, json: { code: "INVALID_CHALLENGE" } });
      }
      return route.fulfill({ json: { status: "verified" } });
    }
    return route.fulfill({ status: 202, json: { message: "Generic notice" } });
  });
  await page.goto("/sign-up");
  await page.getByLabel("Email", { exact: true }).fill("buyer@kapo.invalid");
  await page
    .getByLabel("Password", { exact: true })
    .fill("disposable fixture password");
  const register = page.getByRole("button", { name: "Create account" });
  await expect(register).toBeDisabled();
  await expect(page.getByRole("button", { name: /google/i })).toBeDisabled();
  expect(commands).toEqual([]);
  respondToAccount();
  await register.click();
  await expect(page.getByText("buyer@kapo.invalid", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Send the email again" }).click();
  await expect(page.getByRole("status")).toContainText("We sent a new email");
  await page.goto("/recover-account");
  await page
    .getByLabel("Email", { exact: true })
    .fill("recipient@kapo.invalid");
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByText(/If an account uses this address/)).toBeVisible();
  await expect(page.getByText("recipient@kapo.invalid", { exact: true })).toBeVisible();
  await page.goto("/verify-email#token=used-or-expired");
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(page.getByText(/has expired or was already used/)).toBeVisible();
  await page.getByLabel("Email", { exact: true }).fill("buyer@kapo.invalid");
  await page.getByRole("button", { name: "Send a new link" }).click();
  await expect(page.getByText("buyer@kapo.invalid", { exact: true })).toBeVisible();
  await page.goto("/reset-password#token=used-or-expired");
  await page.getByLabel("New password", { exact: true }).fill("disposable fixture password");
  await page.getByRole("button", { name: "Set a new password" }).click();
  await expect(page.getByRole("link", { name: "Send a new link" })).toBeVisible();
  await page.goto("/verify-email#token=fixture-email-token");
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(page.getByText(/Your email is verified/)).toBeVisible();
  await expect(page).toHaveURL(/\/verify-email$/);
  expect(commands).toEqual([
    "register",
    "resend",
    "recovery",
    "verify-email",
    "resend",
    "reset-password",
    "verify-email",
  ]);
});

test("privacy changes send distinct consent and preference commands", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  const values = {
    locale: "en",
    theme: "dark",
    personalization_enabled: false,
    conversation_opt_in: false,
    version: 0,
  };
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      json: { email: "buyer@kapo.invalid", preferences: values },
    }),
  );
  const updates: Record<string, unknown>[] = [];
  await page.route("**/api/v1/me/preferences", (route) => {
    expect(route.request().headers()["if-match"]).toBe(String(values.version));
    const change = route.request().postDataJSON();
    updates.push(change);
    Object.assign(values, change);
    values.version += 1;
    return route.fulfill({ json: { version: values.version } });
  });
  await page.route("**/api/v1/me/recommendation-history", (route) => {
    expect(route.request().method()).toBe("DELETE");
    return route.fulfill({ status: 202, json: { state: "pending" } });
  });
  await page.route("**/api/v1/search/models", (route) =>
    route.fulfill({
      json: { assistant: "qwen3.5:9b", catalog: null, vision: null },
    }),
  );
  let emailPreference = {
    saved_search_email_enabled: false, match_frequency: "instant", match_interval_minutes: 60,
    match_time: "08:00", in_app_enabled: true, version: 0,
  };
  await page.route("**/api/v1/me/notification-preferences", (route) => {
    if (route.request().method() === "PATCH") {
      expect(route.request().headers()["if-match"]).toBe(String(emailPreference.version));
      emailPreference = {
        ...emailPreference,
        ...route.request().postDataJSON(),
        version: emailPreference.version + 1,
      };
    }
    return route.fulfill({ json: emailPreference });
  });
  await page.goto("/account/settings");
  const settings = page.getByRole("main");
  await expect(settings.getByRole("link", { name: "My profile" })).toHaveCount(0);
  // Models are read-only: the only choice is when matches arrive.
  await expect(settings.getByRole("radio")).toHaveCount(3);
  await expect(settings.getByText("qwen3.5:9b", { exact: true })).toBeVisible();
  await expect(settings.getByText("Local processing", { exact: true })).toBeVisible();
  const emailMatches = settings.getByRole("checkbox", { name: "Email for older searches" });
  await emailMatches.click();
  await expect(emailMatches).toBeChecked();
  expect(emailPreference.saved_search_email_enabled).toBe(true);
  const personalization = page.getByRole("checkbox", {
    name: "Allow personalized recommendations",
  });
  const consent = page.getByRole("checkbox", {
    name: "Allow conversations to inform future recommendations",
  });
  await expect(consent).not.toBeChecked();
  await personalization.click();
  await expect(personalization).toBeChecked();
  await expect(consent).not.toBeChecked();
  await consent.click();
  await expect(consent).toBeChecked();
  await consent.click();
  await expect(consent).not.toBeChecked();
  await page
    .getByRole("button", { name: "Clear recommendation history" })
    .click();
  await expect(page.getByRole("main").getByRole("status")).toContainText(
    "History deletion was requested",
  );
  expect(updates).toEqual([
    { personalization_enabled: true },
    { conversation_opt_in: true },
    { conversation_opt_in: false },
  ]);
});
