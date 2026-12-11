import { accountCsrf } from '../../app/api/accounts';

export type Carrier = 'packeta' | 'gls';
export type Service = 'pickup_point' | 'locker' | 'address';
export type RecipientField =
  | 'first_name'
  | 'last_name'
  | 'phone'
  | 'email'
  | 'street'
  | 'house_number'
  | 'city'
  | 'postal_code';

export type DeliveryOffer = {
  carrier: Carrier;
  service: Service;
  price_cents: number;
  required_fields: RecipientField[];
  needs_point: boolean;
};

export type UnavailableReason =
  | 'OWN_LISTING'
  | 'RESERVED'
  | 'SOLD'
  | 'REVIEW_PENDING'
  | 'UNAVAILABLE'
  | 'NO_SHIPPING'
  | 'NO_DELIVERY_SERVICE';

export type CheckoutOptions = {
  listing: {
    id: string;
    revision_id: string;
    title: string;
    image_url: string;
    location: string;
    price_cents: number;
    availability: string;
  };
  seller_name: string;
  purchase_possible: boolean;
  unavailable_reason: UnavailableReason | null;
  services: DeliveryOffer[];
  fee_cents: number;
  fee_policy_version: string;
  rate_card: { version: string; label: string; test: boolean } | null;
  max_parcel: { weight_g: number; dims_cm: number[] } | null;
  simulated_carriers: boolean;
  open_order: { id: string; number: string } | null;
};

export type Quote = {
  listing_id: string;
  revision_id: string;
  item_cents: number;
  carrier: Carrier;
  service: Service;
  shipping_cents: number;
  fee_cents: number;
  total_cents: number;
  currency: 'EUR';
  fee_policy_version: string;
  rate_card_version: string;
  quote_hash: string;
};

export type DeliveryPoint = {
  id: string;
  name: string;
  street: string;
  city: string;
  zip: string;
  kind: 'pickup_point' | 'locker';
  address: string;
};

export type OrderStatus =
  'awaiting_seller' | 'accepted' | 'declined' | 'unavailable' | 'cancelled';
export type Registration =
  | 'not_started'
  | 'submitting'
  | 'registered'
  | 'failed'
  | 'unknown'
  | 'cancelled';
export type Handover =
  'not_ready' | 'awaiting_handover' | 'seller_reported' | 'carrier_confirmed';

export type Order = {
  id: string;
  number: string;
  role: 'buyer' | 'seller';
  status: OrderStatus;
  status_reason: string;
  version: number;
  created_at: string;
  decided_at: string | null;
  listing: { id: string; title: string; image_url: string };
  buyer_name: string;
  seller_name: string;
  item_cents: number;
  shipping_cents: number;
  fee_cents: number;
  total_cents: number;
  currency: 'EUR';
  fee_policy_version: string;
  simulated: boolean;
  delivery: {
    carrier: Carrier;
    service: Service;
    point_id: string;
    point_name: string;
    point_address: string;
  };
  recipient?: Partial<Record<RecipientField, string>>;
  seller_amounts?: { commission_cents: number; net_cents: number };
  payment?: {
    paid: boolean;
    refund_pending: boolean;
    refunded_at: string | null;
  };
  protection?: Protection | null;
  received_at: string | null;
  /** Received, not cancelled or refunded and past any inspection: reviewable. */
  completed: boolean;
  review: Review | null;
  shipment?: {
    registration: Registration;
    handover: Handover;
    tracking_number: string;
    carrier_status: string;
    carrier_confirmed_at: string | null;
    registered_at: string | null;
    simulated: boolean;
    drop_off_code?: string;
    label_available?: boolean;
    instructions?: 'packeta_app' | 'gls_courier_pickup';
    parcel?: {
      weight_g: number;
      length_cm: number;
      width_cm: number;
      height_cm: number;
    };
    sender?: Record<string, string>;
    attempts?: number;
    last_error?: string;
    handover_reported_at?: string | null;
    history?: { number: number; action: string; outcome: string; at: string }[];
  };
};

export type ConversationSummary = {
  id: string;
  listing_id: string;
  listing_title: string;
  role: 'buyer' | 'seller';
  counterpart_name: string;
  unread_count: number;
  last_message: ConversationMessage | null;
  updated_at: string;
};

export type OrderCardSnapshot = {
  order_id: string;
  number: string;
  status: OrderStatus;
  status_reason: string;
  title: string;
  image_url: string;
  buyer_name: string;
  seller_name: string;
  item_cents: number;
  shipping_cents: number;
  total_cents: number;
  carrier: Carrier;
  service: Service;
  point_name: string;
  point_city: string;
  simulated: boolean;
};

export type ConversationMessage = {
  id: string;
  sequence: number;
  kind: 'text' | 'order_request' | 'order_sent' | 'order_outcome';
  system: boolean;
  text: string;
  card: OrderCardSnapshot;
  card_revision: number;
  created_at: string;
  updated_at: string;
};

export class OrderError extends Error {
  constructor(
    public status: number,
    public code: string,
    public fields: Record<string, string> = {},
    public action: Record<string, unknown> | null = null,
  ) {
    super(code);
  }
}

export async function orderRequest<T>(
  url: string,
  options: {
    method?: string;
    body?: unknown;
    key?: string;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const { method = 'GET', body, key, signal } = options;
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') {
    headers['X-CSRF-Token'] = accountCsrf();
    headers['Idempotency-Key'] = key ?? crypto.randomUUID();
  }
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      ...(signal ? { signal } : {}),
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new OrderError(0, 'NETWORK');
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    const fields: Record<string, string> = {};
    if (detail?.field_errors && typeof detail.field_errors === 'object') {
      for (const [name, codes] of Object.entries(detail.field_errors)) {
        fields[name] = Array.isArray(codes) ? String(codes[0]) : String(codes);
      }
    }
    throw new OrderError(
      response.status,
      detail?.code ?? 'REQUEST_FAILED',
      fields,
      detail?.action && typeof detail.action === 'object'
        ? detail.action
        : null,
    );
  }
  return response.json() as Promise<T>;
}

const id = encodeURIComponent;

export const loadCheckout = (listingId: string, signal?: AbortSignal) =>
  orderRequest<CheckoutOptions>(
    `/api/v1/checkout/${id(listingId)}`,
    signal ? { signal } : {},
  );

export const requestQuote = (
  listingId: string,
  carrier: Carrier,
  service: Service,
) =>
  orderRequest<Quote>(`/api/v1/checkout/${id(listingId)}/quote`, {
    method: 'POST',
    body: { carrier, service },
  });

export const searchPoints = (
  carrier: Carrier,
  service: Service,
  query: string,
  signal?: AbortSignal,
) =>
  orderRequest<{ items: DeliveryPoint[]; source: string }>(
    `/api/v1/delivery-points?${new URLSearchParams({ carrier, service, q: query })}`,
    signal ? { signal } : {},
  );

export const submitOrder = (key: string, body: unknown) =>
  orderRequest<Order>('/api/v1/orders', { method: 'POST', key, body });

export const loadOrder = (orderId: string, signal?: AbortSignal) =>
  orderRequest<Order>(
    `/api/v1/orders/${id(orderId)}`,
    signal ? { signal } : {},
  );

export const listOrders = (role: 'buyer' | 'seller', signal?: AbortSignal) =>
  orderRequest<{ items: Order[] }>(
    `/api/v1/orders?role=${role}`,
    signal ? { signal } : {},
  );

export const decideOrder = (orderId: string, body: unknown) =>
  orderRequest<Order>(`/api/v1/orders/${id(orderId)}/decision`, {
    method: 'POST',
    body,
  });

export const cancelOrder = (orderId: string) =>
  orderRequest<Order>(`/api/v1/orders/${id(orderId)}/cancel`, {
    method: 'POST',
    body: {},
  });

export const shipmentAction = (
  orderId: string,
  action: 'retry' | 'handover' | 'refresh',
  body: Record<string, string> = {},
) =>
  orderRequest<Order>(
    `/api/v1/orders/${id(orderId)}/shipment${action === 'retry' ? '' : '/' + action}`,
    { method: 'POST', body },
  );

/** Packeta's own pages: where a private sender creates a parcel, and public tracking. */
export const packetaSendUrl = (lang: 'sk' | 'en') =>
  lang === 'sk'
    ? 'https://www.packeta.sk/odoslanie'
    : 'https://www.packeta.sk/en/sending';
export const packetaTrackingUrl = (lang: 'sk' | 'en', number: string) =>
  `https://tracking.packeta.com/${lang}/?id=${encodeURIComponent(number)}`;

export const labelUrl = (orderId: string) =>
  `/api/v1/orders/${id(orderId)}/shipment/label`;

export const listConversations = (signal?: AbortSignal) =>
  orderRequest<{ items: ConversationSummary[]; unread_total: number }>(
    '/api/v1/conversations',
    signal ? { signal } : {},
  );

export const loadConversation = (
  conversationId: string,
  signal?: AbortSignal,
) =>
  orderRequest<{
    conversation: ConversationSummary;
    items: ConversationMessage[];
  }>(
    `/api/v1/conversations/${id(conversationId)}/messages`,
    signal ? { signal } : {},
  );

export const markRead = (conversationId: string, sequence: number) =>
  orderRequest<{ last_read_sequence: number }>(
    `/api/v1/conversations/${id(conversationId)}/read`,
    { method: 'PUT', body: { last_read_sequence: sequence } },
  );

export type DisputeReason =
  'not_received' | 'not_as_described' | 'damaged' | 'other';

export type Protection = {
  delivered_at: string | null;
  inspection_ends_at: string | null;
  buyer_accepted_at: string | null;
  paid_out_at: string | null;
  dispute: {
    reason: DisputeReason;
    details: string;
    status: 'open' | 'refunded' | 'released';
    opened_at: string;
    resolved_at: string | null;
    resolution_note: string;
  } | null;
};

export const protectionAction = (
  orderId: string,
  action: 'receipt' | 'inspection-acceptance',
) =>
  orderRequest<Order>(`/api/v1/orders/${id(orderId)}/${action}`, {
    method: 'POST',
    body: {},
  });

export const openDispute = (
  orderId: string,
  reason: DisputeReason,
  details: string,
) =>
  orderRequest<Order>(`/api/v1/orders/${id(orderId)}/disputes`, {
    method: 'POST',
    body: { reason, details },
  });

export type OpenDispute = {
  order_id: string;
  number: string;
  title: string;
  total_cents: number;
  reason: DisputeReason;
  details: string;
  opened_at: string;
  delivered_at: string | null;
  inspection_ends_at: string | null;
};

export const listOpenDisputes = (signal?: AbortSignal) =>
  orderRequest<{ items: OpenDispute[] }>(
    '/api/v1/ops/disputes',
    signal ? { signal } : {},
  );

export const resolveDispute = (
  orderId: string,
  outcome: 'refunded' | 'released',
  note: string,
) =>
  orderRequest<{ items: OpenDispute[] }>(
    `/api/v1/ops/disputes/${id(orderId)}/resolution`,
    { method: 'POST', body: { outcome, note } },
  );

export type Reputation = {
  review_count: number;
  completed_sales: number;
  average_rating: number | null;
};

export type Review = {
  id: string;
  /** Null for an in-person pickup without an online order. */
  transaction_item_id: string | null;
  source?: 'order' | 'pickup';
  author_id: string;
  recipient_id: string;
  author_name: string;
  rating: number;
  text: string;
  created_at: string;
};

export type ReviewPage = {
  items: Review[];
  next_cursor: string | null;
  profile_name: string;
  reputation: Reputation;
};

export const loadReviews = (
  userId: string,
  cursor: string,
  signal?: AbortSignal,
) =>
  orderRequest<ReviewPage>(
    `/api/v1/profiles/${id(userId)}/reviews?${new URLSearchParams(cursor ? { cursor } : {})}`,
    signal ? { signal } : {},
  );

/** What the signed-in buyer may review for this seller now. */
export type ReviewOptions = {
  orders: { order_id: string; number: string; listing_title: string }[];
  pickups: { conversation_id: string; listing_title: string }[];
};

export const loadReviewOptions = (sellerId: string, signal?: AbortSignal) =>
  orderRequest<ReviewOptions>(
    `/api/v1/profiles/${id(sellerId)}/review-options`,
    signal ? { signal } : {},
  );

export const submitPickupReview = (
  sellerId: string,
  conversationId: string,
  key: string,
  rating: number,
  text: string,
) =>
  orderRequest<Review>(`/api/v1/profiles/${id(sellerId)}/pickup-reviews`, {
    method: 'POST',
    key,
    body: {
      conversation_id: conversationId,
      picked_up_in_person: true,
      rating,
      text,
    },
  });

export const submitReview = (
  orderId: string,
  key: string,
  rating: number,
  text: string,
) =>
  orderRequest<Review>(`/api/v1/order-items/${id(orderId)}/reviews`, {
    method: 'POST',
    key,
    body: { rating, text },
  });
