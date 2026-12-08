import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { accountCsrf } from './accounts';
import type { Favorite, FavoritePage } from './generated';

type Entry = Favorite & { category?: Record<string, string> | null };
async function collection(signal: AbortSignal) {
  const items: Entry[] = [];
  const url = new URL('/api/v1/favorites', location.origin);
  url.searchParams.set('limit', '100');
  for (;;) {
    const response = await fetch(url, { signal, cache: 'no-store' });
    if (!response.ok) throw new Error(String(response.status));
    const page: FavoritePage = await response.json();
    items.push(...page.items);
    if (!page.next_cursor) return { items };
    url.searchParams.set('cursor', page.next_cursor);
  }
}

export function useFavorites(
  owner: string | undefined,
  signIn: () => void,
  failure: () => void,
) {
  const client = useQueryClient();
  const key = ['favorites', owner];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => collection(signal),
    enabled: !!owner,
    retry: false,
    gcTime: 0,
  });
  const busy = useRef(new Set<string>());
  const [pending, setPending] = useState<ReadonlySet<string>>(busy.current);
  const pendingFor = (id: string) => pending.has(`${owner}/${id}`);
  async function toggle(id: string) {
    if (!owner || query.error?.message === '401') return signIn();
    if (!query.data) {
      failure();
      void query.refetch();
      return;
    }
    const operation = `${owner}/${id}`;
    if (busy.current.has(operation)) return;
    busy.current.add(operation);
    setPending(new Set(busy.current));
    try {
      const remove = query.data.items.some((row) => row.listing_id === id);
      const response = await fetch('/api/v1/favorites/' + id, {
        method: remove ? 'DELETE' : 'PUT',
        headers: { 'X-CSRF-Token': accountCsrf() },
      });
      if (response.status === 401) return signIn();
      if (!response.ok) throw new Error(String(response.status));
      const added: Entry | null = remove ? null : await response.json();
      await client.cancelQueries({ queryKey: key });
      client.setQueryData<Awaited<ReturnType<typeof collection>>>(
        key,
        (old) => {
          if (!old) return old;
          const items = old.items.filter((row) => row.listing_id !== id);
          return { ...old, items: added ? [added, ...items] : items };
        },
      );
    } catch {
      failure();
    } finally {
      busy.current.delete(operation);
      setPending(new Set(busy.current));
    }
  }
  return { query, toggle, pendingFor };
}
