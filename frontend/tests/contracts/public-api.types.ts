import type {
  ApiOperations,
  PaymentConfirmation,
} from '../../src/app/api/generated';

type RequirePayment<T extends PaymentConfirmation> = T;
export type ValidToken = RequirePayment<{
  explicit_payment_confirmation: true;
  provider_token: string;
}>;
export type ValidReference = RequirePayment<{
  explicit_payment_confirmation: true;
  provider_reference: string;
}>;

type Both = ValidToken & ValidReference;
type RequireAvatarUpload<
  T extends ApiOperations['putPrivateProfileAvatar']['body'],
> = T;
type RequireAvatarResponse<
  T extends ApiOperations['getPrivateProfileAvatar']['responses'][200],
> = T;
export type AvatarUpload = RequireAvatarUpload<File>;
export type AvatarResponse = RequireAvatarResponse<Blob>;
// @ts-expect-error Exactly one provider credential is allowed.
export type AmbiguousPayment = RequirePayment<Both>;
// @ts-expect-error Internal APIs are not browser operations.
export type InternalAccess = ApiOperations['reserveBatch'];
// @ts-expect-error Webhook receivers are not browser operations.
export type ProviderCallback = ApiOperations['receivePaymentsEvent'];
