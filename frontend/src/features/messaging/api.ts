import { accountCsrf } from '../../app/api/accounts';
import {
  OrderError,
  orderRequest,
  type OrderCardSnapshot,
} from '../orders/api';

export { OrderError as ChatError };

export type DeliveryState = 'sent' | 'delivered' | 'read' | 'rejected';

export type Attachment = {
  id: string;
  kind: 'image' | 'file';
  name: string;
  content_type: string;
  size: number;
  width: number | null;
  height: number | null;
  url: string;
  preview_url: string | null;
};

export type ChatMessage = {
  id: string;
  sequence: number;
  kind:
    | 'text'
    | 'sticker'
    | 'order_request'
    | 'order_sent'
    | 'order_outcome'
    | 'notice'
    | 'saved_match';
  system: boolean;
  mine: boolean;
  status: DeliveryState | null;
  /** Moderation rule codes of the sender's own blocked message. */
  violations?: string[];
  text: string;
  sticker: string | null;
  card: OrderCardSnapshot & {
    listing_id?: string;
    listing_version?: number;
    saved_search_ids?: string[];
  };
  card_revision: number;
  attachments: Attachment[];
  created_at: string;
  updated_at: string;
};

export type ChatSummary = {
  id: string;
  kind: 'direct' | 'system';
  /** The account's own settings; the KAPO chat is always pinned. */
  pinned?: boolean;
  muted?: boolean;
  /** This account blocked the counterpart. */
  blocked?: boolean;
  counterpart_id?: string;
  listing_id: string | null;
  listing_title: string;
  listing_image_url: string;
  listing_price_cents: number | null;
  role: 'buyer' | 'seller' | null;
  counterpart_name: string;
  unread_count: number;
  last_message: ChatMessage | null;
  updated_at: string | null;
};

export type ChatList = {
  system: ChatSummary;
  items: ChatSummary[];
  unread_total: number;
};

export type ChatPage = {
  conversation: ChatSummary;
  items: ChatMessage[];
  has_more: boolean | null;
  read_sequence: number;
  counterpart_read_sequence: number;
};

export const SYSTEM_CHAT = 'system';
const id = encodeURIComponent;
const base = (chat: string) =>
  chat === SYSTEM_CHAT
    ? '/api/v1/conversations/system'
    : `/api/v1/conversations/${id(chat)}`;

export const listChats = (signal?: AbortSignal) =>
  orderRequest<ChatList>('/api/v1/conversations', signal ? { signal } : {});

export const startChat = (listingId: string) =>
  orderRequest<ChatSummary>('/api/v1/conversations', {
    method: 'POST',
    body: { listing_id: listingId },
  });

export function loadMessages(
  chat: string,
  query: { before?: number; limit?: number } = {},
  signal?: AbortSignal,
) {
  const params = new URLSearchParams();
  if (query.before !== undefined) params.set('before', String(query.before));
  params.set('limit', String(query.limit ?? 40));
  return orderRequest<ChatPage>(
    `${base(chat)}/messages?${params}`,
    signal ? { signal } : {},
  );
}

export const markChatRead = (chat: string, sequence: number) =>
  orderRequest<{ last_read_sequence: number }>(`${base(chat)}/read`, {
    method: 'PUT',
    body: { last_read_sequence: sequence },
  });

export const updateChatPreferences = (
  chat: string,
  body: { pinned?: boolean; muted?: boolean; blocked?: boolean },
) =>
  orderRequest<ChatSummary>(`${base(chat)}/preferences`, {
    method: 'PUT',
    body,
  });

export const sendMessage = (
  chat: string,
  body: {
    client_id: string;
    text?: string;
    sticker?: string;
    attachment_ids?: string[];
  },
) =>
  orderRequest<ChatMessage>(`${base(chat)}/messages`, {
    method: 'POST',
    key: body.client_id,
    body,
  });

export const discardUpload = (chat: string, attachmentId: string) =>
  orderRequest<Record<string, never>>(
    `${base(chat)}/attachments/${id(attachmentId)}`,
    { method: 'DELETE' },
  );

/** Upload one file with progress; XHR is the browser API that reports it. */
export function uploadAttachment(
  chat: string,
  file: File,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<Attachment> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open('POST', `${base(chat)}/attachments`);
    request.responseType = 'json';
    request.setRequestHeader('Accept', 'application/json');
    request.setRequestHeader('X-CSRF-Token', accountCsrf());
    request.setRequestHeader('Idempotency-Key', crypto.randomUUID());
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => {
      const body = request.response as (Attachment & { code?: string }) | null;
      if (request.status >= 200 && request.status < 300 && body) {
        onProgress(1);
        resolve(body);
      } else {
        reject(
          new OrderError(
            request.status,
            body?.code ??
              (request.status === 413 ? 'FILE_TOO_LARGE' : 'UPLOAD_FAILED'),
          ),
        );
      }
    };
    request.onerror = () => reject(new OrderError(0, 'NETWORK'));
    request.onabort = () => reject(new OrderError(0, 'ABORTED'));
    signal?.addEventListener('abort', () => request.abort(), { once: true });
    const form = new FormData();
    form.append('file', file, file.name);
    request.send(form);
  });
}
