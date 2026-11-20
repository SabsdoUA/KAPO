type PublicationResult = { id: string };

export class PublicationError extends Error {
  constructor(
    public readonly fields: string[],
    code: string,
  ) {
    super(code);
  }
}

export async function publishListing(
  data: FormData,
): Promise<PublicationResult> {
  const endpoint = '/api/alpha/listings';
  const session = await fetch(endpoint, {
    headers: { Accept: 'application/json' },
  });
  if (!session.ok) throw new PublicationError([], 'UNAVAILABLE');
  const { csrf_token } = (await session.json().catch(() => ({}))) as {
    csrf_token?: string;
  };
  if (!csrf_token) throw new PublicationError([], 'UNAVAILABLE');

  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { Accept: 'application/json', 'X-CSRFToken': csrf_token },
    body: data,
  });
  if (!response.ok) {
    if (response.status === 403)
      throw new PublicationError([], 'SESSION_REJECTED');
    const problem = (await response.json().catch(() => ({}))) as {
      fields?: string[];
      code?: string;
    };
    throw new PublicationError(problem.fields ?? [], problem.code ?? 'UNKNOWN');
  }
  return response.json() as Promise<PublicationResult>;
}
