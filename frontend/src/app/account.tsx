/* The signed-in account as the shell shows it, and its avatar. Kept apart
   from the profile page so the shell does not load the editor. */
export type Account = {
  id?: string;
  username: string;
  email: string;
  avatar_url: string | null;
};
export function sessionAccount(value: unknown): Account | null {
  if (
    !value ||
    typeof value !== 'object' ||
    !('email' in value) ||
    typeof value.email !== 'string' ||
    !value.email
  )
    return null;
  return {
    ...('id' in value && typeof value.id === 'string' ? { id: value.id } : {}),
    email: value.email,
    username:
      'username' in value &&
      typeof value.username === 'string' &&
      value.username.trim()
        ? value.username
        : value.email.split('@')[0] || 'KAPO',
    avatar_url:
      'avatar_url' in value && typeof value.avatar_url === 'string'
        ? value.avatar_url
        : null,
  };
}

export function Avatar({ account }: { account: Account }) {
  return (
    <span className="profile-avatar" aria-hidden="true">
      {account.avatar_url ? (
        <img src={account.avatar_url} alt="" />
      ) : (
        account.username.slice(0, 1).toUpperCase()
      )}
    </span>
  );
}
