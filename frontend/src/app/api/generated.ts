// Generated from packages/contracts/http/openapi.yaml by npm run api:generate.
export type Id = string;
export type Version = number;
export type Money = { currency: 'EUR'; amount_cents: number };
export type Operation = {
  id: Id;
  state: 'pending' | 'succeeded' | 'failed' | 'unknown';
  resource_id?: Id;
  status_url: string;
  retryable: boolean;
};
export type Error = {
  code: string;
  message: string;
  field_errors?: Record<string, unknown>;
  retryable: boolean;
  correlation_id: Id;
  current_version?: Version;
  action?: Record<string, unknown>;
};
export type CheckoutConfirmation = {
  quote_id: Id;
  quote_hash: string;
  confirmed_cart_version: Version;
  explicit_confirmation: true;
};
export type PaymentConfirmation =
  | {
      explicit_payment_confirmation: true;
      provider_token: string;
      provider_reference?: never;
    }
  | {
      explicit_payment_confirmation: true;
      provider_reference: string;
      provider_token?: never;
    };
export type PaymentOperation = Operation & {
  client_action?: Record<string, unknown>;
};
export type QuoteItem = {
  listing_id: Id;
  revision_id: Id;
  offer_id?: Id;
  seller_id: Id;
  amount: Money;
};
export type Quote = {
  id: Id;
  version: Version;
  hash: string;
  cart_version: Version;
  expires_at: string;
  items: Array<QuoteItem>;
  fulfillment_groups: Array<Fulfillment>;
  shipping_total: Money;
  fees: Array<Fee>;
  total: Money;
  policy_version: string;
  requires_confirmation: boolean;
};
export type ChangedQuoteError = Error & {
  code: 'QUOTE_CHANGED';
  unavailable_items: Array<{ listing_id: Id; reason: string }>;
  proposed_quote: Quote & { requires_confirmation: true };
};
export type VersionView = { version: number };
export type Notice = { message: string };
export type SessionView = { user_id: Id; locale: 'sk' | 'en' };
export type Preferences = {
  locale: 'sk' | 'en';
  theme: 'dark' | 'light';
  personalization_enabled: boolean;
  conversation_opt_in: boolean;
  version: number;
};
export type Account = {
  id: Id;
  email: string;
  status: 'active' | 'restricted' | 'closed';
  email_verified_at: string | null;
  preferences: Preferences;
  restrictions: Array<string>;
  username?: string;
  avatar_url?: string | null;
};
export type PublicProfile = {
  id: Id;
  registered_at: string;
  verification_status: string;
  reputation: Reputation;
};
export type Reputation = {
  review_count: number;
  completed_sales: number;
  average_rating?: number | null;
};
export type Review = {
  id: Id;
  transaction_item_id: Id;
  author_id: Id;
  recipient_id: Id;
  rating: Rating;
  text: string;
  created_at: string;
  author_name?: string;
};
export type Category = {
  id: Id;
  parent_id: Id | null;
  labels: Labels;
  attribute_schema_version: number;
  attributes: Record<string, unknown>;
  fulfillment_options: Array<string>;
};
export type Labels = { sk: string; en: string };
export type SellerSummary = { id: Id; display_name: string };
export type ListingSummary = {
  id: Id;
  revision_id: Id;
  version: number;
  title: string;
  price: Money;
  condition: 'new' | 'used';
  location: string;
  image_url: string;
  seller: SellerSummary;
  review_pending: boolean;
  purchase_eligible: boolean;
  fulfillment_options: Array<string>;
};
export type Image = { id: Id; url: string; position: number };
export type SearchCriteria = {
  query?: string;
  category_id?: Id;
  min_cents?: number;
  max_cents?: number;
  condition: Array<'new' | 'used'>;
  brand?: string;
  color?: string;
  geography?: string;
  fulfillment: Array<string>;
  attributes: Record<string, unknown>;
  sort: 'relevance' | 'newest' | 'views' | 'for_you';
  published_within_days?: number;
};
export type Alternative = {
  listing: ListingSummary;
  unmet_constraints: Array<string>;
};
export type Usage = { remaining: number; reset_at: string };
export type SearchHistoryEntry = { id: Id; title: string; updated_at: string };
export type SearchHistoryRename = { title: string };
export type SearchModels = {
  assistant: string | null;
  catalog: string | null;
  vision: string | null;
};
export type SearchHistoryPage = {
  items: Array<SearchHistoryEntry>;
  next_cursor: string | null;
};
export type SearchHistoryTurn = {
  id: string;
  message: string;
  created_at: string;
  reply: {
    criteria: SearchCriteria;
    match_count: number;
    alternative_count: number;
    preview_count: number;
    suggestion?: string;
    answer?: string;
    clarification?: string;
  };
};
export type SearchHistoryDetail = {
  turns: Array<SearchHistoryTurn>;
  next_cursor: string | null;
  result?: SearchResult;
  catalog_unavailable?: boolean;
};
export type SearchResult = {
  model_review_pending?: boolean;
  reasons?: Record<string, unknown>;
  visual_search?: boolean;
  similar_matches?: Array<ListingSummary>;
  catalog_preview_similar?: Array<ListingSummary>;
  history_turn?: SearchHistoryTurn;
  session_id: Id;
  version: number;
  criteria: SearchCriteria;
  exact_matches: Array<ListingSummary>;
  alternatives: Array<Alternative>;
  catalog_previews?: Array<ListingSummary>;
  catalog_preview_alternatives?: Array<Alternative>;
  suggestion?: string;
  answer?: string;
  clarification?: string;
  saved_search_offer?: SearchCriteria;
  usage: Usage;
};
export type PriceEvidence = {
  kind: 'asking' | 'verified_sold';
  listing_id: Id;
  amount: Money;
};
export type PriceStrategy = { label: string; price: Money; rationale: string };
export type PriceAdvice = {
  strategies: Array<PriceStrategy>;
  confidence: 'low' | 'normal';
  evidence: Array<PriceEvidence>;
};
export type DraftPhoto = {
  id: Id;
  state: 'pending' | 'validated' | 'rejected';
  derivative_url?: string;
};
export type Draft = {
  id: Id;
  version: number;
  photos: Array<DraftPhoto>;
  proposed_fields: ListingFields;
  confirmed_fields: Array<string>;
  missing_required: Array<string>;
  pricing_advice: Array<PriceAdvice>;
  updated_at: string;
};
export type ListingFields = {
  category_id?: Id;
  title?: string;
  description?: string;
  price?: Money;
  condition?: 'new' | 'used';
  location?: string;
  attributes?: Record<string, unknown>;
  fulfillment_options?: Array<string>;
};
export type UploadGrant = {
  image_id: Id;
  upload_url: string;
  expires_at: string;
};
export type Favorite = {
  listing_id: Id;
  saved_at: string;
  listing: ListingSummary | null;
};
export type SearchSession = { session_id: Id; version: number; usage: Usage };
export type Comparison = {
  listing_id: Id;
  facts: Record<string, unknown>;
  unknown_fields: Array<string>;
};
export type SavedSearch = {
  id: Id;
  criteria: SearchCriteria;
  state: 'active' | 'paused' | 'deleted';
  version: number;
  channels?: Array<'kapo' | 'email'>;
  reference_image?: string;
  image_term?: string;
  has_matches?: boolean;
};
export type Conversation = {
  recent_greeting?: boolean;
  recent_messages?: Array<{ mine: boolean; text: string }>;
  id: Id;
  listing_id: Id;
  buyer_id: Id;
  seller_id: Id;
  created_at: string;
};
export type MessageReceipt = {
  id: Id;
  status: 'sent' | 'delivered' | 'read' | 'rejected';
  text: string;
};
export type Message = {
  id: Id;
  conversation_id: Id;
  sender_id: Id;
  client_message_id: Id;
  sequence: number;
  original_text: string;
  created_at: string;
};
export type Acceptance = { actor_id: Id; accepted_at: string; version: number };
export type Offer = {
  id: Id;
  version: number;
  listing_revision_id: Id;
  buyer_id: Id;
  seller_id: Id;
  proposer_id: Id;
  price: Money;
  expires_at: string;
  status:
    'open' | 'accepted' | 'rejected' | 'withdrawn' | 'expired' | 'invalidated';
  acceptance_evidence: Array<Acceptance>;
};
export type CartItem = {
  listing_id: Id;
  revision_id: Id;
  offer_id?: Id;
  eligible: boolean;
};
export type Cart = { version: number; items: Array<CartItem> };
export type Fulfillment = {
  seller_id: Id;
  mode: 'shipping' | 'pickup';
  service_ref?: string;
  destination_ref?: string;
};
export type Fee = { kind: string; amount: Money };
export type Suborder = {
  id: Id;
  seller_id: Id;
  items: Array<QuoteItem>;
  fulfillment: Fulfillment;
  status: string;
  inspection_deadline?: string;
  dispute_status: string;
  transfer_status: string;
  bank_payout_status?: string;
};
export type OrderView = {
  id: Id;
  total: Money;
  payment_state:
    | 'pending'
    | 'action_required'
    | 'succeeded'
    | 'failed'
    | 'canceled'
    | 'unknown';
  suborders: Array<Suborder>;
};
export type Shipment = {
  id: Id;
  suborder_id: Id;
  status: string;
  tracking_url?: string;
  label_url?: string;
};
export type Pickup = {
  id: Id;
  buyer_confirmed_at: string | null;
  seller_confirmed_at: string | null;
  received_at: string | null;
};
export type Dispute = {
  id: Id;
  suborder_id: Id;
  affected_item_ids: Array<Id>;
  status: 'open' | 'review' | 'resolved';
  reason: string;
  evidence_refs: Array<string>;
  outcome?: string;
};
export type Allocation = {
  id: Id;
  suborder_id: Id;
  item_value: Money;
  shipping: Money;
  fee: Money;
  seller_net: Money;
  transfer_status: string;
  bank_payout_status?: string;
};
export type Notification = {
  id: Id;
  kind: string;
  subject_ref: string;
  message: string;
  read_at: string | null;
};
export type ModerationCase = {
  id: Id;
  revision_id: Id;
  status:
    | 'pending'
    | 'review_required'
    | 'approved'
    | 'rejected'
    | 'prohibited'
    | 'unavailable';
  reason?: string;
  violations?: Array<string>;
  suggested_changes?: Array<string>;
  appeal_url?: string;
  prohibition?: {
    rule:
      | 'controlled_drugs'
      | 'weapons'
      | 'explosives'
      | 'stolen_or_counterfeit'
      | 'forged_documents';
    basis: 'law' | 'platform';
    matched: Array<string>;
    automated: boolean;
    decided_at: string;
  };
  version: number;
};
export type Decision = {
  id: Id;
  outcome: string;
  reason: string;
  version: number;
};
export type Appeal = { id: Id; case_id: Id; status: string };
export type Adjustment = { allocation_id: Id; amount: Money };
export type Parcel = {
  weight_grams: number;
  length_mm: number;
  width_mm: number;
  height_mm: number;
};
export type Eligibility = {
  listing_id: Id;
  revision_id: Id;
  version: number;
  visible: boolean;
  purchase_eligible: boolean;
};
export type Rating = number;
export type ListingDetail = ListingSummary & {
  description: string;
  attributes: Record<string, unknown>;
  gallery: Array<Image>;
  category: Category;
  seller_reputation: Reputation;
  shipping_available: boolean;
  pickup_available: boolean;
};
export type Verification = { status: 'pending' | 'verified' };
export type OAuthResult = { status: 'signed_in' | 'ownership_link_required' };
export type ReadCursor = { last_read_sequence: number };
export type Suggestion = { suggestion: string };
export type OwnListing = {
  listing_id: Id;
  state: string;
  version: number;
  draft_id?: Id;
  published_revision_id?: Id;
};
export type AppealDecision = { id: Id; outcome: string; reason: string };
export type Inspection = {
  received_at: string;
  deadline_at: string;
  eligible: boolean;
};
export type NotificationPreferences = {
  saved_search_email_enabled: boolean;
  match_frequency: 'instant' | 'interval' | 'daily';
  match_interval_minutes: number;
  match_time: string;
  in_app_enabled: boolean;
  version: number;
};
export type ReviewDispute = { id: Id; review_id: Id; status: string };
export type Restriction = {
  id: Id;
  scope: string;
  effective_until: string | null;
};
export type CategoryPage = {
  items: Array<Category>;
  next_cursor: string | null;
};
export type ListingSummaryPage = {
  items: Array<ListingSummary>;
  next_cursor: string | null;
};
export type DraftPage = { items: Array<Draft>; next_cursor: string | null };
export type SellerListing = {
  id: Id;
  version: number;
  state:
    | 'draft'
    | 'in_review'
    | 'needs_changes'
    | 'active'
    | 'paused'
    | 'sold'
    | 'withdrawn'
    | 'hidden';
  title: string;
  price_cents: number | null;
  category_id: string | null;
  condition: 'new' | 'used' | null;
  location: string;
  image_url: string | null;
  photo_count: number;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  review_pending: boolean;
  moderation_status:
    | 'unreviewed'
    | 'pending'
    | 'review_required'
    | 'approved'
    | 'rejected'
    | 'prohibited'
    | 'unavailable'
    | null;
  unpublished_changes: boolean;
  seller_marked_sold: boolean;
  views_total: number;
  views: Array<number>;
  favorites_total: number;
  favorites: Array<number>;
};
export type SellerDashboardPage = {
  days: Array<string>;
  items: Array<SellerListing>;
  next_cursor: string | null;
};
export type ListingVersion = { id: Id; version: number };
export type OwnListingPage = {
  items: Array<OwnListing>;
  next_cursor: string | null;
};
export type FavoritePage = {
  items: Array<Favorite>;
  next_cursor: string | null;
};
export type SavedSearchPage = {
  items: Array<SavedSearch>;
  next_cursor: string | null;
};
export type ConversationPage = {
  items: Array<Conversation>;
  next_cursor: string | null;
};
export type MessagePage = { items: Array<Message>; next_cursor: string | null };
export type OfferPage = { items: Array<Offer>; next_cursor: string | null };
export type OrderViewPage = {
  items: Array<OrderView>;
  next_cursor: string | null;
};
export type AllocationPage = {
  items: Array<Allocation>;
  next_cursor: string | null;
};
export type ReviewPage = {
  items: Array<Review>;
  next_cursor: string | null;
  profile_name?: string;
  reputation?: Reputation;
};
export type NotificationPage = {
  items: Array<Notification>;
  next_cursor: string | null;
};
export type ModerationCasePage = {
  items: Array<ModerationCase>;
  next_cursor: string | null;
};
export type Comparisons = { items: Array<Comparison> };
export type GuestQuotaError = Error & {
  code: 'GUEST_AI_LIMIT_REACHED';
  remaining: 0;
  reset_at: string;
  action: Record<string, unknown>;
};
export type PrivateProfileUpdate = {
  username: string;
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
  city: string;
  shipping_address: string;
  postal_code: string;
  revision: number;
};
export type PrivateProfile = {
  username: string;
  first_name: string;
  last_name: string;
  phone: string;
  country: string;
  city: string;
  shipping_address: string;
  postal_code: string;
  revision: number;
  email: string;
  avatar_url: string | null;
};
export interface ApiOperations {
  confirmCheckout: {
    method: 'POST';
    path: '/checkout/attempts';
    body: CheckoutConfirmation;
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': ChangedQuoteError | (Error & unknown);
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getCheckoutAttempt: {
    method: 'GET';
    path: '/checkout/attempts/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  confirmPayment: {
    method: 'POST';
    path: '/checkout/attempts/{id}/payment';
    body: PaymentConfirmation;
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': PaymentOperation;
      '202': PaymentOperation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  cancelCheckoutAttempt: {
    method: 'POST';
    path: '/checkout/attempts/{id}/cancel';
    body: never;
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  register: {
    method: 'POST';
    path: '/auth/register';
    body: { email: string; password: string; locale: 'sk' | 'en' };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '202': Notice;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  verifyEmail: {
    method: 'POST';
    path: '/auth/verify-email';
    body: { token: string };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Verification;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  login: {
    method: 'POST';
    path: '/auth/login';
    body: { email: string; password: string };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': SessionView;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  logout: {
    method: 'POST';
    path: '/auth/logout';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  requestRecovery: {
    method: 'POST';
    path: '/auth/recovery';
    body: { email: string };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '202': Notice;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  resendVerification: {
    method: 'POST';
    path: '/auth/verify-email/resend';
    body: { email: string };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '202': Notice;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  resetPassword: {
    method: 'POST';
    path: '/auth/reset-password';
    body: { token: string; new_password: string };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Notice;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  startGoogleLogin: {
    method: 'GET';
    path: '/auth/google/start';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { purpose: 'login' | 'link'; return_path?: string };
    responses: {
      '302': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  finishGoogleLogin: {
    method: 'GET';
    path: '/auth/google/callback';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { code: string; state: string };
    responses: {
      '200': OAuthResult;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getAccount: {
    method: 'GET';
    path: '/me';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Account;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  updatePreferences: {
    method: 'PATCH';
    path: '/me/preferences';
    body: {
      locale?: 'sk' | 'en';
      theme?: 'dark' | 'light';
      personalization_enabled?: boolean;
      conversation_opt_in?: boolean;
    };
    pathParameters: never;
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': VersionView;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  deleteRecommendationHistory: {
    method: 'DELETE';
    path: '/me/recommendation-history';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getProfile: {
    method: 'GET';
    path: '/profiles/{user_id}';
    body: never;
    pathParameters: { user_id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': PublicProfile;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  requestProfileVerification: {
    method: 'POST';
    path: '/me/profile-verification';
    body: { kind: string; evidence_refs: Array<string> };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Verification;
      '201': Verification;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listCategories: {
    method: 'GET';
    path: '/categories';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': CategoryPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listListings: {
    method: 'GET';
    path: '/listings';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: {
      category?: Id;
      q?: string;
      sort?: 'relevance' | 'newest' | 'views' | 'for_you';
      cursor?: string;
      limit?: number;
    };
    responses: {
      '200': ListingSummaryPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getListing: {
    method: 'GET';
    path: '/listings/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': ListingDetail;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  createDraft: {
    method: 'POST';
    path: '/listing-drafts';
    body: { category?: Id; description?: string };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Draft;
      '201': Draft;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listDrafts: {
    method: 'GET';
    path: '/listing-drafts';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': DraftPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getDraft: {
    method: 'GET';
    path: '/listing-drafts/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Draft;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  updateDraft: {
    method: 'PATCH';
    path: '/listing-drafts/{id}';
    body: { fields?: ListingFields; confirmed_fields?: Array<string> };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': Draft;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  listOwnListings: {
    method: 'GET';
    path: '/me/listings';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { state?: string; cursor?: string; limit?: number };
    responses: {
      '200': OwnListingPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listSellerDashboard: {
    method: 'GET';
    path: '/me/listings/dashboard';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': SellerDashboardPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  deleteOwnListing: {
    method: 'DELETE';
    path: '/me/listings/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  changeOwnListingStatus: {
    method: 'POST';
    path: '/me/listings/{id}/status';
    body: { action: 'pause' | 'resume' | 'mark_sold' | 'mark_available' };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': ListingVersion;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  recordListingView: {
    method: 'POST';
    path: '/listings/{id}/views';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '429': Error;
      '503': Error;
    };
  };
  grantDraftUpload: {
    method: 'POST';
    path: '/listing-drafts/{id}/images';
    body: { mime: string; bytes: number; checksum: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': UploadGrant;
      '201': UploadGrant;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  removeDraftPhoto: {
    method: 'DELETE';
    path: '/listing-drafts/{id}/images/{image_id}';
    body: never;
    pathParameters: { id: Id; image_id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': Draft;
      '401': Error;
      '403': Error;
      '404': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '503': Error;
    };
  };
  completeDraftUpload: {
    method: 'POST';
    path: '/listing-drafts/{id}/images/{image_id}/complete';
    body: never;
    pathParameters: { id: Id; image_id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': DraftPhoto;
      '202': DraftPhoto | Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  assistDraft: {
    method: 'POST';
    path: '/listing-drafts/{id}/assist';
    body: { message: string; photo_ids: Array<Id>; draft_version: number };
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Draft;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  submitDraft: {
    method: 'POST';
    path: '/listing-drafts/{id}/submit';
    body: { confirmed_revision_hash: string; explicit_confirmation: true };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': ModerationCase;
      '201': ModerationCase;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  withdrawListing: {
    method: 'POST';
    path: '/listings/{id}/withdraw';
    body: { reason: string };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  saveFavorite: {
    method: 'PUT';
    path: '/favorites/{listing_id}';
    body: never;
    pathParameters: { listing_id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Favorite;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  removeFavorite: {
    method: 'DELETE';
    path: '/favorites/{listing_id}';
    body: never;
    pathParameters: { listing_id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listFavorites: {
    method: 'GET';
    path: '/favorites';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': FavoritePage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getSearchModels: {
    method: 'GET';
    path: '/search/models';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: { '200': SearchModels; '401': Error; '503': Error };
  };
  listSearchHistory: {
    method: 'GET';
    path: '/search/history';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { q?: string; cursor?: string };
    responses: {
      '200': SearchHistoryPage;
      '400': Error;
      '401': Error;
      '404': Error;
      '422': Error;
      '503': Error;
    };
  };
  getSearchHistory: {
    method: 'GET';
    path: '/search/history/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: { cursor?: string };
    responses: {
      '200': SearchHistoryDetail;
      '400': Error;
      '401': Error;
      '404': Error;
      '422': Error;
      '503': Error;
    };
  };
  renameSearchHistory: {
    method: 'PATCH';
    path: '/search/history/{id}';
    body: SearchHistoryRename;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': SearchHistoryEntry;
      '400': Error;
      '401': Error;
      '404': Error;
      '422': Error;
      '503': Error;
    };
  };
  deleteSearchHistory: {
    method: 'DELETE';
    path: '/search/history/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '404': Error;
      '422': Error;
      '503': Error;
    };
  };
  createSearchSession: {
    method: 'POST';
    path: '/search/sessions';
    body: { locale: 'sk' | 'en' };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '201': SearchSession;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
      '504': Error;
    };
  };
  submitSearchTurn: {
    method: 'POST';
    path: '/search/sessions/{id}/turns';
    body: { message: string; active_listing_id?: Id; defer_review?: boolean };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': SearchResult;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '413': { code: 'PAYLOAD_TOO_LARGE' };
      '422': Error;
      '428': Error;
      '429': GuestQuotaError;
      '503': Error;
      '504': Error;
    };
  };
  reviewSearchTurn: {
    method: 'POST';
    path: '/search/sessions/{id}/review';
    body: never;
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': SearchResult;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '503': Error;
      '504': Error;
    };
  };
  compareListings: {
    method: 'POST';
    path: '/search/comparisons';
    body: { listing_ids: Array<Id>; session_id?: Id };
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Comparisons;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
      '504': Error;
    };
  };
  createSavedSearch: {
    method: 'POST';
    path: '/saved-searches';
    body: {
      criteria: SearchCriteria;
      explicit_confirmation: true;
      channels?: Array<'kapo' | 'email'>;
      reference_image?: string;
    };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': SavedSearch;
      '201': SavedSearch;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listSavedSearches: {
    method: 'GET';
    path: '/saved-searches';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': SavedSearchPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  updateSavedSearch: {
    method: 'PATCH';
    path: '/saved-searches/{id}';
    body: {
      criteria?: SearchCriteria;
      state?: 'active' | 'paused';
      channels?: Array<'kapo' | 'email'>;
      reference_image?: string | null;
    };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': SavedSearch;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  deleteSavedSearch: {
    method: 'DELETE';
    path: '/saved-searches/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '204': void;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  createConversation: {
    method: 'POST';
    path: '/conversations';
    body: { listing_id: Id };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Conversation;
      '201': Conversation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listConversations: {
    method: 'GET';
    path: '/conversations';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { listing_id?: Id; cursor?: string; limit?: number };
    responses: {
      '200': ConversationPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listMessages: {
    method: 'GET';
    path: '/conversations/{id}/messages';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: {
      after_sequence?: number;
      cursor?: string;
      limit?: number;
    };
    responses: {
      '200': MessagePage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  sendMessage: {
    method: 'POST';
    path: '/conversations/{id}/messages';
    body: {
      buyer_id: Id;
      listing_id: Id;
      client_id: Id;
      text: string;
      automatic_greeting?: boolean;
      explicit_confirmation: true;
    };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': MessageReceipt;
      '201': MessageReceipt;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  assistMessage: {
    method: 'POST';
    path: '/conversations/{id}/assist';
    body: {
      draft: string;
      previous_draft?: string;
      recent_messages?: Array<{ mine: boolean; text: string }>;
      purpose: 'write' | 'translate';
      target_language?: 'sk' | 'en';
      consent: true;
    };
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Suggestion;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  markConversationRead: {
    method: 'PUT';
    path: '/conversations/{id}/read';
    body: { last_read_sequence: number };
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': ReadCursor;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  createOffer: {
    method: 'POST';
    path: '/conversations/{id}/offers';
    body: {
      listing_revision_id: Id;
      price: Money;
      expires_at: string;
      explicit_confirmation: true;
    };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Offer;
      '201': Offer;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listOffers: {
    method: 'GET';
    path: '/conversations/{id}/offers';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': OfferPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  acceptOffer: {
    method: 'POST';
    path: '/offers/{id}/accept';
    body: { explicit_confirmation: true };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Offer;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  rejectOffer: {
    method: 'POST';
    path: '/offers/{id}/reject';
    body: never;
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Offer;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  withdrawOffer: {
    method: 'POST';
    path: '/offers/{id}/withdraw';
    body: never;
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Offer;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  getCart: {
    method: 'GET';
    path: '/cart';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Cart;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  putCartItem: {
    method: 'PUT';
    path: '/cart/items/{listing_id}';
    body: { offer_id?: Id };
    pathParameters: { listing_id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': VersionView;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  deleteCartItem: {
    method: 'DELETE';
    path: '/cart/items/{listing_id}';
    body: never;
    pathParameters: { listing_id: Id };
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': VersionView;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  createCheckoutQuote: {
    method: 'POST';
    path: '/checkout/quotes';
    body: { cart_version: number; fulfillment_groups: Array<Fulfillment> };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Quote;
      '201': Quote;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': ChangedQuoteError | (Error & unknown);
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listOrders: {
    method: 'GET';
    path: '/orders';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: {
      role?: 'buyer' | 'seller';
      cursor?: string;
      limit?: number;
    };
    responses: {
      '200': OrderViewPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getOrder: {
    method: 'GET';
    path: '/orders/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': OrderView;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  createShipment: {
    method: 'POST';
    path: '/suborders/{id}/shipments';
    body: { carrier: string; service: string; parcel: Parcel };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getShipment: {
    method: 'GET';
    path: '/shipments/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Shipment;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  confirmPickup: {
    method: 'POST';
    path: '/suborders/{id}/pickup-confirmations';
    body: { explicit_confirmation: true };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Pickup;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  acceptInspection: {
    method: 'POST';
    path: '/suborders/{id}/inspection-acceptance';
    body: { explicit_early_acceptance: true };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Inspection;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  openDispute: {
    method: 'POST';
    path: '/suborders/{id}/disputes';
    body: {
      affected_item_ids: Array<Id>;
      reason: string;
      evidence_refs: Array<string>;
    };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Dispute;
      '201': Dispute;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getDispute: {
    method: 'GET';
    path: '/disputes/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Dispute;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getFinances: {
    method: 'GET';
    path: '/me/finances';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': AllocationPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  createReview: {
    method: 'POST';
    path: '/order-items/{id}/reviews';
    body: { rating: Rating; text: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Review;
      '201': Review;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listReviews: {
    method: 'GET';
    path: '/profiles/{id}/reviews';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': ReviewPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  disputeReview: {
    method: 'POST';
    path: '/reviews/{id}/disputes';
    body: { reason: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': ReviewDispute;
      '201': ReviewDispute;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listNotifications: {
    method: 'GET';
    path: '/notifications';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { cursor?: string; limit?: number };
    responses: {
      '200': NotificationPage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  markNotificationRead: {
    method: 'PUT';
    path: '/notifications/{id}/read';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': Notification;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getNotificationPreferences: {
    method: 'GET';
    path: '/me/notification-preferences';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: { '200': NotificationPreferences; '401': Error };
  };
  updateNotificationPreferences: {
    method: 'PATCH';
    path: '/me/notification-preferences';
    body: {
      saved_search_email_enabled?: boolean;
      match_frequency?: 'instant' | 'interval' | 'daily';
      match_interval_minutes?: number;
      match_time?: string;
      in_app_enabled?: boolean;
    };
    pathParameters: never;
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': NotificationPreferences;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  getModerationCase: {
    method: 'GET';
    path: '/moderation/cases/{id}';
    body: never;
    pathParameters: { id: Id };
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': ModerationCase;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  appealModeration: {
    method: 'POST';
    path: '/moderation/cases/{id}/appeals';
    body: { grounds: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Appeal;
      '201': Appeal;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  listModerationQueue: {
    method: 'GET';
    path: '/ops/moderation/cases';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: { state?: string; cursor?: string; limit?: number };
    responses: {
      '200': ModerationCasePage;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  decideModeration: {
    method: 'POST';
    path: '/ops/moderation/cases/{id}/decisions';
    body: {
      revision_id: Id;
      outcome: 'approved' | 'rejected' | 'review_required';
      reason: string;
      rule_version: number;
    };
    pathParameters: { id: Id };
    headerParameters: { 'If-Match': string; 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Decision;
      '201': Decision;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '412': Error;
      '422': Error;
      '428': Error;
      '429': Error;
      '503': Error;
    };
  };
  decideAppeal: {
    method: 'POST';
    path: '/ops/appeals/{id}/decisions';
    body: { outcome: string; reason: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': AppealDecision;
      '201': AppealDecision;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  resolveDispute: {
    method: 'POST';
    path: '/ops/disputes/{id}/resolution';
    body: {
      decision: string;
      policy_version: string;
      allocation_adjustments: Array<Adjustment>;
    };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  resolveReviewDispute: {
    method: 'POST';
    path: '/ops/review-disputes/{id}/resolution';
    body: { outcome: string; reason: string };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Decision;
      '201': Decision;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  restrictUser: {
    method: 'POST';
    path: '/ops/users/{id}/restrictions';
    body: { scope: string; reason: string; expiry: string | null };
    pathParameters: { id: Id };
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Restriction;
      '201': Restriction;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  requestRefund: {
    method: 'POST';
    path: '/ops/refunds';
    body: {
      allocation_amounts: Array<Adjustment>;
      reason: string;
      policy_version: string;
    };
    pathParameters: never;
    headerParameters: { 'Idempotency-Key': string };
    queryParameters: never;
    responses: {
      '200': Operation;
      '202': Operation;
      '400': Error;
      '401': Error;
      '403': Error;
      '404': Error;
      '409': Error;
      '422': Error;
      '429': Error;
      '503': Error;
    };
  };
  getPrivateProfile: {
    method: 'GET';
    path: '/me/profile';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: { '200': PrivateProfile; '401': void };
  };
  updatePrivateProfile: {
    method: 'PATCH';
    path: '/me/profile';
    body: PrivateProfileUpdate;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: {
      '200': PrivateProfile;
      '400': void;
      '401': void;
      '403': void;
      '409': void;
      '413': void;
      '415': void;
    };
  };
  getPrivateProfileAvatar: {
    method: 'GET';
    path: '/me/profile/avatar';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: { '200': Blob; '401': void; '404': void };
  };
  headPrivateProfileAvatar: {
    method: 'HEAD';
    path: '/me/profile/avatar';
    body: never;
    pathParameters: never;
    headerParameters: never;
    queryParameters: never;
    responses: { '200': void; '401': void; '404': void };
  };
  putPrivateProfileAvatar: {
    method: 'PUT';
    path: '/me/profile/avatar';
    body: Blob;
    pathParameters: never;
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: {
      '200': PrivateProfile;
      '400': void;
      '401': void;
      '403': void;
      '409': void;
      '413': void;
    };
  };
  deletePrivateProfileAvatar: {
    method: 'DELETE';
    path: '/me/profile/avatar';
    body: never;
    pathParameters: never;
    headerParameters: { 'If-Match': string };
    queryParameters: never;
    responses: { '200': PrivateProfile; '401': void; '403': void; '409': void };
  };
}
