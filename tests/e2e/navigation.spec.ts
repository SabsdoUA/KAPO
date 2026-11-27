import {
  expect,
  test,
} from "../../frontend/node_modules/@playwright/test/index.mjs";

const profile = {
  username: "audit_member",
  email: "audit@kapo.invalid",
  avatar_url: null,
  revision: 1,
  first_name: "Private first name",
  last_name: "",
  phone: "",
  country: "",
  city: "",
  shipping_address: "",
  postal_code: "",
};
const preferences = {
  locale: "en",
  theme: "dark",
  version: 0,
  personalization_enabled: false,
  conversation_opt_in: false,
};

for (const width of [1440, 1280, 1024, 768, 390]) {
  for (const locale of ["sk", "en"]) {
    for (const theme of ["dark", "light"]) {
      test(`profile and settings navigation at ${width}px in ${locale}/${theme}`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height: 952 });
        await page.emulateMedia({ reducedMotion: "reduce" });
        await page.addInitScript(
          ({ locale, theme }) => {
            localStorage.setItem("kapo.lang", locale);
            localStorage.setItem("kapo.theme", theme);
          },
          { locale, theme },
        );
        await page.route("**/api/v1/me", (route) =>
          route.fulfill({
            json: {
              ...profile,
              preferences: { ...preferences, locale, theme },
            },
          }),
        );
        await page.route("**/api/v1/me/profile", (route) =>
          route.fulfill({ json: profile }),
        );
        await page.route("**/api/v1/favorites**", (route) =>
          route.fulfill({
            json: { items: [], next_cursor: null },
          }),
        );
        await page.goto("/profile");
        await expect(
          page.getByLabel(locale === "sk" ? "Meno" : "First name", {
            exact: true,
          }),
        ).toHaveValue(profile.first_name);
        const navigation = page.getByRole("navigation", {
          name: locale === "sk" ? "Hlavné menu" : "Main menu",
        });
        await navigation
          .getByRole("link", {
            name: locale === "sk" ? "Nastavenia" : "Settings",
            exact: true,
          })
          .click();
        await expect(page).toHaveURL(/\/account\/settings$/);
        const link = page.getByRole("link", {
          name:
            locale === "sk"
              ? "Prepojiť účet Google"
              : "Link your Google account",
        });
        await expect(link).toBeVisible();
        expect(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        ).toBe(true);
        await link.click();
        await expect(page).toHaveURL(/\/link-google$/);
        await expect(
          page.getByRole("button", { name: /Google/ }),
        ).toBeEnabled();
        await expect(page.locator("html")).toHaveAttribute("lang", locale);
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      });
    }
  }
}

test("profile data resets when the active account changes or expires", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  let account: typeof profile | null = { ...profile };
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      status: account ? 200 : 401,
      json: account ? { ...account, preferences } : {},
    }),
  );
  await page.route("**/api/v1/me/profile", (route) =>
    route.fulfill({
      status: account ? 200 : 401,
      json: account ?? {},
    }),
  );
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({
      json: { items: [], next_cursor: null },
    }),
  );
  await page.goto("/profile");
  const firstName = page.getByLabel("First name", { exact: true });
  await expect(firstName).toHaveValue(profile.first_name);
  account = {
    ...profile,
    email: "second@kapo.invalid",
    first_name: "Second account",
  };
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(firstName).toHaveValue("Second account");
  account = null;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(firstName).toHaveCount(0);
  await expect(
    page.getByRole("main").getByRole("link", { name: "Sign in" }),
  ).toBeVisible();
});

test("existing selling shortcuts open the seller page", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 952 });
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.route("**/api/v1/listing-drafts", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: /Help me sell/ }).click();
  await expect(page).toHaveURL(/\/sell\?new=/);
  await expect(
    page.getByRole("link", { name: "Sign in to sell" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "KAPO", exact: true }).click();
  await page.getByRole("link", { name: "My listings", exact: true }).click();
  await expect(page).toHaveURL(/\/my-listings$/);
});

test("private profile waits for session resolution before accepting an avatar", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  let resolveSession = () => {};
  const session = new Promise<void>((resolve) => {
    resolveSession = resolve;
  });
  let profileReads = 0;
  await page.route("**/api/v1/me", async (route) => {
    await session;
    await route.fulfill({ json: { ...profile, preferences } });
  });
  await page.route("**/api/v1/me/profile", (route) => {
    profileReads += 1;
    return route.fulfill({ json: profile });
  });
  await page.route("**/api/v1/favorites**", (route) =>
    route.fulfill({
      json: { items: [], next_cursor: null },
    }),
  );
  await page.route("**/api/v1/me/profile/avatar", (route) =>
    route.fulfill({
      json: {
        ...profile,
        revision: 2,
        avatar_url: "/api/v1/me/profile/avatar?v=2",
      },
    }),
  );
  await page.goto("/profile");
  await expect(page.getByLabel("First name", { exact: true })).toHaveCount(0);
  expect(profileReads).toBe(0);
  resolveSession();
  await expect(page.getByLabel("First name", { exact: true })).toHaveValue(
    profile.first_name,
  );
  const readsBeforeUpload = profileReads;
  await page.locator('input[type="file"]').setInputFiles({
    name: "avatar.png",
    mimeType: "image/png",
    buffer: Buffer.from("synthetic upload"),
  });
  await expect(
    page.getByRole("button", { name: "Remove", exact: true }),
  ).toBeVisible();
  expect(profileReads).toBe(readsBeforeUpload);
});
