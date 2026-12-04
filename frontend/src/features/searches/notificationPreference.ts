import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { accountCsrf } from '../../app/api/accounts';
import type { NotificationPreferences } from '../../app/api/generated';

const endpoint = '/api/v1/me/notification-preferences';

async function readPreference(response: Response) {
  if (!response.ok) throw new Error(String(response.status));
  return (await response.json()) as NotificationPreferences;
}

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
    mutationFn: async (enabled: boolean) => {
      if (!preference.data) throw new Error('Missing notification preferences');
      return readPreference(
        await fetch(endpoint, {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            'If-Match': String(preference.data.version),
            'X-CSRF-Token': accountCsrf(),
          },
          body: JSON.stringify({ saved_search_email_enabled: enabled }),
        }),
      );
    },
    onSuccess: (updated) => client.setQueryData(key, updated),
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  return { preference, update };
}
