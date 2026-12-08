import { accountCsrf } from './accounts';
import type {
  ListingVersion,
  SellerDashboardPage,
  SellerListing,
} from './generated';
import { supplyRequest } from './supply';

export type SellerAction = 'pause' | 'resume' | 'mark_sold' | 'mark_available';
export type SellerDashboard = { days: string[]; items: SellerListing[] };

const base = '/api/v1/me/listings';

/** Every listing the signed-in seller owns, with 30 days of daily stats. */
export async function loadSellerDashboard(
  signal?: AbortSignal,
): Promise<SellerDashboard> {
  const items: SellerListing[] = [];
  let days: string[];
  let cursor: string | null = null;
  do {
    const url: string =
      `${base}/dashboard?limit=100` +
      (cursor ? `&cursor=${encodeURIComponent(cursor)}` : '');
    const page: SellerDashboardPage = await supplyRequest<SellerDashboardPage>(
      url,
      signal ? { signal } : {},
    );
    days = page.days;
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return { days, items };
}

export const changeListingStatus = (
  listing: Pick<SellerListing, 'id' | 'version'>,
  action: SellerAction,
) =>
  supplyRequest<ListingVersion>(
    `${base}/${encodeURIComponent(listing.id)}/status`,
    { method: 'POST', version: listing.version, body: { action } },
  );

export async function deleteListing(id: string) {
  const response = await fetch(`${base}/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    credentials: 'same-origin',
    headers: { 'X-CSRF-Token': accountCsrf() },
  });
  if (!response.ok && response.status !== 404) {
    throw new Error(String(response.status));
  }
}

const reported = new Set<string>();

/** Report one listing view per page load; Marketplace deduplicates per day. */
export function recordListingView(id: string) {
  if (reported.has(id)) return;
  reported.add(id);
  void fetch(`/api/v1/listings/${encodeURIComponent(id)}/views`, {
    method: 'POST',
    credentials: 'same-origin',
    keepalive: true,
    headers: { 'X-CSRF-Token': accountCsrf() },
  }).catch(() => undefined);
}
