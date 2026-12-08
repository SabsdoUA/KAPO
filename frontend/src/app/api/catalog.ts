import { useQuery } from '@tanstack/react-query';
import type { Category, ListingDetail, ListingSummary } from './generated';

async function read<T>(url: URL, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    signal,
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json() as Promise<T>;
}

async function pages<T>(url: URL, signal: AbortSignal) {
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

export function useCatalog(category: string, sort: string, query = '') {
  return useQuery({
    queryKey: ['catalog', category, sort, query],
    queryFn: ({ signal }) => {
      const url = new URL('/api/v1/listings', location.origin);
      if (category) url.searchParams.set('category', category);
      if (query) url.searchParams.set('q', query);
      url.searchParams.set('sort', sort);
      return pages<ListingSummary>(url, signal);
    },
  });
}

export function useCategories() {
  return useQuery({
    queryKey: ['categories'],
    queryFn: ({ signal }) =>
      pages<Category>(new URL('/api/v1/categories', location.origin), signal),
  });
}

export function useListing(id: string) {
  return useQuery({
    queryKey: ['listing', id],
    retry: false,
    queryFn: ({ signal }) =>
      read<ListingDetail>(
        new URL('/api/v1/listings/' + encodeURIComponent(id), location.origin),
        signal,
      ),
  });
}
