export type AccountCommand =
  | 'login'
  | 'register'
  | 'recovery'
  | 'verify-email'
  | 'verify-email/resend'
  | 'reset-password';

export function accountCsrf(cookie = document.cookie) {
  const prefix = '__Host-kapo_csrf=';
  return (
    cookie
      .split(';')
      .map((part) => part.trim())
      .find((part) => part.startsWith(prefix))
      ?.slice(prefix.length) ?? ''
  );
}

export async function sendAccountCommand(
  command: AccountCommand,
  data: Record<string, string>,
) {
  return fetch(`/api/v1/auth/${command}`, {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': accountCsrf(),
    },
    body: JSON.stringify(data),
  });
}

export function accountGooglePath(
  purpose: 'login' | 'link',
  returnPath: string,
) {
  const params = new URLSearchParams({ purpose, return_path: returnPath });
  return `/api/v1/auth/google/start?${params}`;
}
