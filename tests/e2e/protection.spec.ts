import { expect, test, type Page } from "../../frontend/node_modules/@playwright/test/index.mjs";

// T085/T086: receipt starts inspection, the buyer opens a dispute, staff resolve it.
const orderId = "7c1e0f4e-2b8a-4c55-9d0e-3f1a2b3c4d01";

function order(protection: Record<string, unknown>) {
  return {
    id: orderId,
    number: "KP-TEST01",
    role: "buyer",
    status: "accepted",
    status_reason: "",
    version: 3,
    created_at: "2026-12-10T10:00:00Z",
    decided_at: "2026-12-10T11:00:00Z",
    listing: { id: "l1", title: "Lamp", image_url: "" },
    buyer_name: "buyer",
    seller_name: "Anna",
    item_cents: 12000,
    shipping_cents: 500,
    fee_cents: 0,
    total_cents: 12500,
    currency: "EUR",
    fee_policy_version: "v1",
    simulated: true,
    delivery: {
      carrier: "packeta",
      service: "pickup_point",
      point_id: "1",
      point_name: "Point",
      point_address: "Hlavna 1, Kosice",
    },
    shipment: {
      registration: "registered",
      handover: "seller_reported",
      tracking_number: "Z123",
      carrier_status: "",
      carrier_confirmed_at: null,
      registered_at: "2026-12-10T11:00:00Z",
      simulated: true,
    },
    payment: { paid: true, refund_pending: false, refunded_at: null },
    protection: {
      delivered_at: null,
      inspection_ends_at: null,
      buyer_accepted_at: null,
      paid_out_at: null,
      dispute: null,
      ...protection,
    },
  };
}

async function signedIn(page: Page) {
  await page.addInitScript(() => localStorage.setItem("kapo.lang", "en"));
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({ json: { email: "buyer@example.test", username: "buyer" } }),
  );
}

test("the buyer confirms receipt and opens a dispute within the inspection window", async ({
  page,
}) => {
  await signedIn(page);
  const received = {
    delivered_at: new Date().toISOString(),
    inspection_ends_at: new Date(Date.now() + 86_400_000).toISOString(),
  };
  await page.route(`**/api/v1/orders/${orderId}`, (route) =>
    route.fulfill({ json: order({}) }),
  );
  await page.route(`**/api/v1/orders/${orderId}/receipt`, (route) =>
    route.fulfill({ json: order(received) }),
  );
  let sent: Record<string, string> = {};
  await page.route(`**/api/v1/orders/${orderId}/disputes`, (route) => {
    sent = route.request().postDataJSON();
    route.fulfill({
      json: order({
        ...received,
        dispute: {
          reason: "damaged",
          details: sent.details,
          status: "open",
          opened_at: new Date().toISOString(),
          resolved_at: null,
          resolution_note: "",
        },
      }),
    });
  });

  await page.goto(`/orders/${orderId}`);
  const panel = page.getByRole("region", { name: "Buyer protection" });
  await expect(panel.getByText("Your statutory rights are not limited")).toBeVisible();
  await panel.getByRole("button", { name: "I received the item" }).click();
  await expect(panel.getByText("Inspection until")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Everything is fine" })).toBeVisible();

  await panel.getByRole("button", { name: "Report a problem" }).click();
  await panel.getByLabel("What happened?").selectOption("damaged");
  await panel.getByLabel(/Details/).fill("The lid is cracked.");
  await panel.getByRole("button", { name: "Send the dispute" }).click();
  await expect(panel.getByText("Dispute: Damaged · under review")).toBeVisible();
  expect(sent).toEqual({ reason: "damaged", details: "The lid is cracked." });
  await expect(panel.getByRole("button", { name: "Everything is fine" })).toHaveCount(0);
});

test("staff resolve a dispute only with a written reason", async ({ page }) => {
  await signedIn(page);
  const open = {
    order_id: orderId,
    number: "KP-TEST01",
    title: "Lamp",
    total_cents: 12500,
    reason: "damaged",
    details: "The lid is cracked.",
    opened_at: "2026-12-11T09:00:00Z",
    delivered_at: "2026-12-11T08:00:00Z",
    inspection_ends_at: "2026-12-12T08:00:00Z",
  };
  await page.route("**/api/v1/ops/disputes", (route) =>
    route.fulfill({ json: { items: [open] } }),
  );
  let resolution: Record<string, string> = {};
  await page.route(`**/api/v1/ops/disputes/${orderId}/resolution`, (route) => {
    resolution = route.request().postDataJSON();
    route.fulfill({ json: { items: [] } });
  });

  await page.goto("/operations/disputes"); // the gateway keeps /ops/ for services
  const card = page.getByRole("article", { name: "KP-TEST01 Lamp" });
  const refund = card.getByRole("button", { name: "Refund the buyer" });
  await expect(refund).toBeDisabled();
  await card.getByLabel("Reason for the decision").fill("Photos show damage.");
  await refund.click();
  await expect(page.getByText("No open disputes.")).toBeVisible();
  expect(resolution).toEqual({ outcome: "refunded", note: "Photos show damage." });
});
