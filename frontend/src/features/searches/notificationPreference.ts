import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { accountCsrf } from '../../app/api/accounts';
import type { NotificationPreferences } from '../../app/api/generated';

const endpoint = '/api/v1/me/notification-preferences';

async function readPreference(response: Response) {
  if (!response.ok) throw new Error(String(response.status));
  return (await response.json()) as NotificationPreferences;
}

type NotificationChange = Partial<Omit<NotificationPreferences, 'version'>>;

export function useNotificationPreference(owner: string | undefined) {
  const client = useQueryClient();
  const key = ['match-preference', owner];
  const preference = useQuery({
    queryKey: key,
    enabled: !!owner,
    queryFn: async ({ signal }) =>
      readPreference(await fetch(endpoint, { cache: 'no-store', signal })),
  });
  const update = useMutation({
    // One save at a time, each with the version the previous one returned.
    scope: { id: 'match-preference' },
    mutationFn: async (change: NotificationChange) => {
      const current = client.getQueryData<NotificationPreferences>(key);
      if (!current) throw new Error('Missing notification preferences');
      return readPreference(
        await fetch(endpoint, {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            'If-Match': String(current.version),
            'X-CSRF-Token': accountCsrf(),
          },
          body: JSON.stringify(change),
        }),
      );
    },
    onSuccess: (updated) => client.setQueryData(key, updated),
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  return { preference, update };
}
