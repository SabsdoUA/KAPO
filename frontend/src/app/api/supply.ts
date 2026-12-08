import { accountCsrf } from './accounts';
import type { Draft, DraftPhoto, ListingFields, Operation } from './generated';

type DraftStatus = {
  revision_id: string;
  status:
    'pending' | 'review_required' | 'approved' | 'rejected' | 'unavailable';
  url: string;
};

export type SupplyDraft = Draft & {
  confirmation_hash: string;
  moderation?: DraftStatus;
  assistant?: {
    analysis_available: boolean;
    questions: string[];
    attributes: { attribute: string; value: unknown }[];
  };
};

export class SupplyError extends Error {
  constructor(
    public status: number,
    public code: string,
    public fields: string[] = [],
  ) {
    super(code);
  }
}

export async function supplyRequest<T>(
  url: string,
  options: {
    method?: string;
    body?: unknown;
    version?: number;
    operation?: string;
    locale?: string;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const { method = 'GET', body, version, operation, locale, signal } = options;
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (locale) headers['Accept-Language'] = locale;
  if (method !== 'GET') {
    headers['X-CSRF-Token'] = accountCsrf();
    headers['Idempotency-Key'] = operation ?? crypto.randomUUID();
  }
  if (version !== undefined) headers['If-Match'] = String(version);
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(url, {
    method,
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
    ...(signal ? { signal } : {}),
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    const fields = detail?.field_errors;
    throw new SupplyError(
      response.status,
      detail?.code ?? 'REQUEST_FAILED',
      fields && typeof fields === 'object' ? Object.keys(fields) : [],
    );
  }
  return response.json() as Promise<T>;
}

const collection = '/api/v1/listing-drafts';
const draftPath = (id: string) => `${collection}/${encodeURIComponent(id)}`;

export async function listDrafts(signal?: AbortSignal) {
  type Page = { items: SupplyDraft[]; next_cursor: string | null };
  const items: SupplyDraft[] = [];
  let cursor: string | null = null;
  do {
    const page: Page = await supplyRequest<Page>(
      cursor
        ? `${collection}?cursor=${encodeURIComponent(cursor)}`
        : collection,
      signal ? { signal } : {},
    );
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

export const createDraft = (operation?: string) =>
  supplyRequest<SupplyDraft>(collection, {
    method: 'POST',
    body: {},
    ...(operation ? { operation } : {}),
  });
export const readDraft = (id: string) =>
  supplyRequest<SupplyDraft>(draftPath(id));

export const removeDraftPhoto = (draft: SupplyDraft, photoId: string) =>
  supplyRequest<SupplyDraft>(
    `${draftPath(draft.id)}/images/${encodeURIComponent(photoId)}`,
    { method: 'DELETE', version: draft.version },
  );

export const saveDraft = (
  draft: SupplyDraft,
  fields: ListingFields,
  confirmedFields: string[],
) =>
  supplyRequest<SupplyDraft>(draftPath(draft.id), {
    method: 'PATCH',
    version: draft.version,
    body: { fields, confirmed_fields: confirmedFields },
  });

export const submitDraft = (draft: SupplyDraft, operation: string) =>
  supplyRequest<Operation>(`${draftPath(draft.id)}/submit`, {
    method: 'POST',
    version: draft.version,
    operation,
    body: {
      confirmed_revision_hash: draft.confirmation_hash,
      explicit_confirmation: true,
    },
  });

/**
 * Ask for suggestions using the values currently in the form. The edits are
 * sent along for the suggestion only: nothing is saved, and a form that has
 * not been saved yet (no draft id) is asked about without creating a draft.
 */
export const assistDraft = (
  draft: SupplyDraft | undefined,
  fields: ListingFields,
  message: string,
  locale: string,
) =>
  supplyRequest<Pick<SupplyDraft, 'assistant' | 'pricing_advice'>>(
    draft ? `${draftPath(draft.id)}/assist` : `${collection}/assist`,
    {
      method: 'POST',
      locale,
      body: {
        message,
        fields,
        draft_version: draft?.version ?? 0,
        photo_ids: (draft?.photos ?? [])
          .filter((photo) => photo.state === 'validated')
          .map((photo) => photo.id),
      },
    },
  );

export async function uploadDraftPhoto(id: string, file: File) {
  if (
    !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) ||
    file.size < 1 ||
    file.size > 10 * 1024 * 1024
  ) {
    throw new SupplyError(422, 'INVALID_UPLOAD');
  }
  const digest = new Uint8Array(
    await crypto.subtle.digest('SHA-256', await file.arrayBuffer()),
  );
  const checksum = Array.from(digest, (byte) =>
    byte.toString(16).padStart(2, '0'),
  ).join('');
  const path = `${draftPath(id)}/images`;
  const grant = await supplyRequest<{ image_id: string; upload_url: string }>(
    path,
    {
      method: 'POST',
      body: { bytes: file.size, checksum, mime: file.type },
    },
  );
  const response = await fetch(grant.upload_url, {
    method: 'PUT',
    body: file,
    credentials: 'omit',
    headers: {
      'Content-Type': file.type,
      'x-amz-checksum-sha256': btoa(String.fromCharCode(...digest)),
    },
  });
  if (!response.ok) throw new SupplyError(response.status, 'UPLOAD_FAILED');
  return supplyRequest<DraftPhoto>(
    `${path}/${encodeURIComponent(grant.image_id)}/complete`,
    {
      method: 'POST',
    },
  );
}
