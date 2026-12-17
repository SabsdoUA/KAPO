import {
  queryOptions,
  useQuery,
  type QueryClient,
} from '@tanstack/react-query';
import type { Category, ListingDetail, ListingSummary } from './generated';

async function read<T>(url: URL, signal: AbortSignal | null): Promise<T> {
  const response = await fetch(url, {
    signal,
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json() as Promise<T>;
}

async function pages<T>(url: URL, signal: AbortSignal | null) {
  const items: T[] = [];
  let cursor: string | null = null;
  do {
    if (cursor) url.searchParams.set('cursor', cursor);
    const page = await read<{ items: T[]; next_cursor: string | null }>(
      url,
      signal,
    );
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

// Reuse fresh public responses across startup and immediate Back/Forward visits.
const publicFreshness = 5_000;
function catalogOptions(
  category: string,
  sort: string,
  query: string,
  prefetch = false,
) {
  return queryOptions({
    queryKey: ['catalog', category, sort, query],
    staleTime: publicFreshness,
    queryFn: (context) => {
      const url = new URL('/api/v1/listings', location.origin);
      if (category) url.searchParams.set('category', category);
      if (query) url.searchParams.set('q', query);
      url.searchParams.set('sort', sort);
      // The document owns its initial request across mount/unmount cycles.
      // Later searches still cancel when their last observer leaves.
      return pages<ListingSummary>(url, prefetch ? null : context.signal);
    },
  });
}

export function useCatalog(
  category: string,
  sort: string,
  query: string,
  enabled: boolean,
) {
  return useQuery({
    enabled,
    ...catalogOptions(category, sort, query),
    // Only a sort change keeps the same result set.
    placeholderData: (previous, previousQuery) => {
      const key = previousQuery?.queryKey;
      return key?.[1] === category && key[3] === query ? previous : undefined;
    },
  });
}

export function useCategories(enabled = true) {
  return useQuery({
    queryKey: ['categories'],
    enabled,
    staleTime: 5 * 60_000,
    queryFn: ({ signal }) =>
      pages<Category>(new URL('/api/v1/categories', location.origin), signal),
  });
}

function listingOptions(id: string, prefetch = false) {
  return queryOptions({
    staleTime: publicFreshness,
    queryKey: ['listing', id],
    retry: false,
    queryFn: (context) =>
      read<ListingDetail>(
        new URL('/api/v1/listings/' + encodeURIComponent(id), location.origin),
        prefetch ? null : context.signal,
      ),
  });
}

export function useListing(id: string) {
  return useQuery(listingOptions(id));
}

// Public requests can overlap session resolution. Never prefetch private account data.
export function prefetchPublicRoute(client: QueryClient, location: Location) {
  const params = new URLSearchParams(location.search);
  if (location.pathname === '/' && !params.has('conversation')) {
    void client.prefetchQuery(
      catalogOptions(
        params.get('category') || '',
        params.get('sort') || 'relevance',
        (params.get('q') || '').trim(),
        true,
      ),
    );
  } else {
    const id = /^\/listings\/([a-f0-9-]{36})\/?$/i.exec(location.pathname)?.[1];
    if (id) void client.prefetchQuery(listingOptions(id, true));
  }
}
