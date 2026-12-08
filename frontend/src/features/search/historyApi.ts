import { accountCsrf } from '../../app/api/accounts';
import type {
  SearchHistoryDetail,
  SearchHistoryEntry,
  SearchHistoryPage,
  SearchHistoryRename,
} from '../../app/api/generated';

const path = '/api/v1/search/history';

async function read<T>(target: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(target, { cache: 'no-store', signal });
  if (!response.ok) throw new Error(String(response.status));
  return (await response.json()) as T;
}

export function listHistory(
  query: string,
  cursor: string,
  signal: AbortSignal,
) {
  return read<SearchHistoryPage>(
    path + '?' + new URLSearchParams({ q: query, cursor }),
    signal,
  );
}

export async function readHistory(id: string, signal: AbortSignal) {
  const target = path + '/' + encodeURIComponent(id);
  const detail = await read<SearchHistoryDetail>(target, signal);
  if (!detail.result) throw new Error('Incomplete history response');
  const turns = [...detail.turns];
  let cursor = detail.next_cursor;
  while (cursor) {
    const next = await read<SearchHistoryDetail>(
      target + '?' + new URLSearchParams({ cursor }),
      signal,
    );
    turns.push(...next.turns);
    cursor = next.next_cursor;
  }
  return { ...detail, turns, result: detail.result };
}

export async function renameHistory({
  id,
  title,
}: {
  id: string;
  title: string;
}) {
  const response = await fetch(path + '/' + encodeURIComponent(id), {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': accountCsrf(),
    },
    body: JSON.stringify({ title } satisfies SearchHistoryRename),
  });
  if (!response.ok) throw new Error(String(response.status));
  return (await response.json()) as SearchHistoryEntry;
}

export async function deleteHistory(id: string) {
  const response = await fetch(path + '/' + encodeURIComponent(id), {
    method: 'DELETE',
    headers: { 'X-CSRF-Token': accountCsrf() },
  });
  if (!response.ok) throw new Error(String(response.status));
}
