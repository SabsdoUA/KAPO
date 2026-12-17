import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { expect, test } from "../../frontend/node_modules/@playwright/test/index.mjs";

test.skip(process.env.KAPO_E2E_LIVE_MONITORS !== "1", "Requires the full local Supply stack and its synthetic identity.");

test("publishes only eligible confirmed matches into the owner inbox and Mailpit", async ({ page }) => {
  test.setTimeout(150_000);
  const credentials = JSON.parse(await readFile("artifacts/test-stack/identity-fixture-credentials.json", "utf8")) as {
    role: string; email: string; password: string;
  }[];
  const owner = credentials.find((item) => item.role === "seller-one")!;
  const origin = "http://localhost:18080";
  await page.goto(origin);
  const command = (path: string, method: string, data?: object, version?: number, key?: string) =>
    page.evaluate(async ({ path, method, data, version, key }) => {
      const csrf = document.cookie.split("; ").find((item) => item.startsWith("__Host-kapo_csrf="))?.split("=")[1] ?? "";
      const res = await fetch("/api/v1/" + path, {
        method,
        headers: {
          ...(method === "GET" ? {} : { "X-CSRF-Token": csrf }),
          ...(data === undefined ? {} : { "Content-Type": "application/json" }),
          ...(version === undefined ? {} : { "If-Match": String(version) }),
          ...(key ? { "Idempotency-Key": key } : {}),
        },
        ...(data === undefined ? {} : { body: JSON.stringify(data) }),
      });
      const body = await res.json().catch(() => null);
      return { status: res.status, body };
    }, { path, method, data, version, key });
  expect((await command("auth/login", "POST", { email: owner.email, password: owner.password })).status).toBe(200);
  const preferences = await command("me/notification-preferences", "GET");
  expect(preferences.status).toBe(200);
  const original = preferences.body.saved_search_email_enabled as boolean;
  const extra: string[] = [];
  let monitorId: string | undefined;
  let fixtureIds: string[] = [];
  try {
    expect((await command(
      "me/notification-preferences", "PATCH", { saved_search_email_enabled: true }, preferences.body.version,
    )).status).toBe(200);
    const label = "monitorprobe" + Date.now();
    const criteria = { query: label, max_cents: 30000, attributes: {}, condition: [], fulfillment: [], sort: "relevance" };
    expect((await command("saved-searches", "POST", { criteria, explicit_confirmation: false }, undefined, label)).status).toBe(422);
    const created = await command("saved-searches", "POST", { criteria, explicit_confirmation: true }, undefined, label);
    expect(created.status).toBe(201);
    monitorId = created.body.id;
    const duplicate = await command("saved-searches", "POST", { criteria, explicit_confirmation: true }, undefined, label);
    expect(duplicate.status).toBe(200);
    expect(duplicate.body.id).toBe(monitorId);

    const titles = ["folding bike", "oak desk with drawers", "foot pedal for a vintage sewing machine", "ceramic vase"]
      .map((name) => name + " " + label + "extra");
    const channels = [["kapo"], ["email"], ["kapo", "email"], ["kapo", "email"]];
    for (const [i, query] of titles.entries()) {
      const row = await command("saved-searches", "POST", {
        criteria: { ...criteria, query, max_cents: undefined }, channels: channels[i], explicit_confirmation: true,
      }, undefined, label + i);
      expect(row.status).toBe(201);
      extra.push(row.body.id);
      if (i === 0 || i === 2 || i === 3) {
        const change = i === 3 ? { state: "paused" } : {
          criteria: { ...criteria, query, min_cents: 10000, max_cents: i === 2 ? 30000 : undefined },
        };
        expect((await command("saved-searches/" + row.body.id, "PATCH", change, row.body.version)).status).toBe(200);
      }
    }
    const fixture = String.raw`
import json
import sys
from uuid import uuid4
import django
django.setup()
from django.db import transaction
from kapo.models import Category, Listing, ListingRevision
from kapo.publication import _event

ids = []
category = Category.objects.first()
with transaction.atomic():
    for title, price in json.loads(sys.argv[1]):
        row = Listing.objects.create(seller_id=uuid4(), category=category)
        revision = ListingRevision.objects.create(
            listing=row, revision_number=1, title=title, description="Synthetic local test",
            price_cents=price, condition="used", location="Bratislava",
            fulfillment_options=["pickup"], moderation_state="approved",
        )
        row.visibility = "public"
        row.inventory_state = "available"
        row.version = 1
        row.published_revision = revision
        row.save(update_fields=["visibility", "inventory_state", "version", "published_revision"])
        ids.append(str(row.pk))
        for _ in range(2):
            _event("listing.published", row.pk, row.version, {
                "listing_id": str(row.pk), "revision_id": str(revision.pk),
                "category_id": str(category.pk), "version": row.version,
            })
print(json.dumps(ids))
`;
    fixtureIds = JSON.parse(execFileSync(
      "docker", ["exec", "kapo-test-marketplace-1", "python", "-c", fixture, JSON.stringify([
        [label, 40000], [label, 29999], [titles[0], 10000], [titles[1], 23000],
        [titles[2], 30000], [titles[2], 9999], [titles[2], 30001], [titles[3], 20000],
      ])],
      { encoding: "utf8", timeout: 10_000 },
    )) as string[];
    const [, matches, kapo, email, both] = fixtureIds;

    await expect.poll(async () => {
      const response = await command("notifications?limit=100", "GET");
      expect(response.status).toBe(200);
      const items = response.body.items as { subject_ref: string }[];
      return items.filter((notice) => fixtureIds.includes(notice.subject_ref))
        .map((notice) => notice.subject_ref).sort();
    }, { timeout: 60_000 }).toEqual([matches, kapo, both].sort());

    await expect.poll(async () => {
      const query = encodeURIComponent("to:" + owner.email);
      const res = await fetch("http://127.0.0.1:18025/api/v1/search?query=" + query);
      const data = await res.json() as { messages: { ID: string; Subject: string }[] };
      const delivered: string[] = [];
      for (const message of data.messages.filter((item) => /saved search|zhoda vyhľadávania/i.test(item.Subject))) {
        const detail = await fetch("http://127.0.0.1:18025/api/v1/message/" + message.ID);
        const payload = await detail.json() as { Text: string };
        delivered.push(...fixtureIds.filter((id) => payload.Text.includes(id)));
      }
      return delivered.sort();
    }, { timeout: 60_000 }).toEqual([matches, email, both].sort());

    await page.goto(origin + "/saved-searches/alerts");
    await expect(page.getByRole("heading", { name: /my searches|moje vyhľadávania/i })).toBeVisible();
    await expect(page.getByRole("link", { name: /a listing matched|našli sme inzerát/i }).first()).toBeVisible();
    expect((await command("saved-searches/" + monitorId, "PATCH", { state: "paused" }, created.body.version)).status).toBe(200);
  } finally {
    for (const id of extra) await command("saved-searches/" + id, "DELETE");
    if (monitorId) await command("saved-searches/" + monitorId, "DELETE");
    const current = await command("me/notification-preferences", "GET");
    if (current.status === 200) {
      await command("me/notification-preferences", "PATCH", { saved_search_email_enabled: original }, current.body.version);
    }
    if (fixtureIds.length) {
      const cleanup = String.raw`
import sys
from uuid import UUID
import django
django.setup()
from kapo.models import Listing
from kapo.publication import withdraw_listing
for raw in sys.argv[1:]:
    listing = Listing.objects.get(pk=UUID(raw))
    withdraw_listing(listing.seller_id, listing.pk, str(listing.version), reason="Synthetic monitor test cleanup")
`;
      execFileSync("docker", ["exec", "kapo-test-marketplace-1", "python", "-c", cleanup, ...fixtureIds], {
        encoding: "utf8", timeout: 10_000,
      });
    }
  }
});
