"""Provider boundaries shared by the services that own external operations."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from .observability import code_is_safe
from .types import Money, utc_timestamp

type Json = str | int | float | bool | None | list[Json] | dict[str, Json]
type Payload = Mapping[str, Json]


class Outcome(StrEnum):
    SUCCEEDED = "succeeded"
    PENDING = "pending"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ProviderResult[T]:
    outcome: Outcome
    observed_at: datetime
    reference: str | None = None
    value: T | None = None
    error_code: str | None = None
    retryable: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "observed_at", utc_timestamp(self.observed_at))
        if self.error_code is not None and not code_is_safe(self.error_code):
            raise ValueError("Provider errors must use normalized codes")
        if self.retryable and self.outcome != Outcome.FAILED:
            raise ValueError("Retry requires a definite failure")


type Result = ProviderResult[Payload]


class PaymentProvider(Protocol):
    def create_payment(
        self,
        operation_id: UUID,
        amount: Money,
        currency: str,
        allocation_refs: Sequence[UUID],
        return_context: Payload,
    ) -> Result: ...
    def get_payment(self, reference: str | UUID) -> Result: ...
    def cancel_payment(self, operation_id: UUID, payment_ref: str) -> Result: ...
    def refund(
        self,
        operation_id: UUID,
        payment_ref: str,
        allocation_amounts: Mapping[UUID, Money],
        policy_version: str,
    ) -> Result: ...
    def create_transfer(
        self,
        operation_id: UUID,
        payment_ref: str,
        seller_account_ref: str,
        amount: Money,
        allocation_refs: Sequence[UUID],
    ) -> Result: ...
    def reverse_transfer(
        self,
        operation_id: UUID,
        transfer_ref: str,
        amount: Money,
        reason: str,
    ) -> Result: ...
    def get_transfer(self, reference: str | UUID) -> Result: ...
    def get_refund(self, reference: str | UUID) -> Result: ...
    def get_bank_payout(self, reference: str | UUID) -> Result: ...
    def verify_webhook(self, raw_body: bytes, headers: Mapping[str, str]) -> Result: ...
    def capabilities(
        self, seller: UUID, category: UUID, fulfillment: str, currency: str
    ) -> Result: ...


class CarrierProvider(Protocol):
    def list_services(self, origin: Payload, destination: Payload, parcel: Payload) -> Result: ...
    def quote(self, service: str, parcel: Payload, address_or_pickup_ref: str) -> Result: ...
    def create_shipment(
        self,
        operation_id: UUID,
        quote_ref: str,
        addresses: Payload,
        parcel: Payload,
    ) -> Result: ...
    def track(self, shipment_ref: str) -> Result: ...
    def cancel_shipment(self, operation_id: UUID, shipment_ref: str) -> Result: ...
    def verify_callback(self, raw_body: bytes, headers: Mapping[str, str]) -> Result: ...


class AIProvider(Protocol):
    def interpret_search(self, message: str, prior_criteria: Payload, locale: str) -> Result: ...
    def analyze_listing(
        self,
        images: Sequence[str],
        seller_text: str,
        category_schema: Payload,
    ) -> Result: ...
    def advise_price(self, comparables: Sequence[Payload]) -> Result: ...
    def assist_message(self, draft: str, locale: str, purpose: str) -> Result: ...
    def embed(self, approved_content: str, model_version: str) -> Result: ...
    def moderate(self, content: Payload, policy_version: str) -> Result: ...


class EmailProvider(Protocol):
    def submit(
        self,
        notification_id: UUID,
        message_id: str,
        locale: str,
        recipient: str,
        template: str,
        payload: Payload,
    ) -> Result: ...
    def lookup_submission(self, message_id: str) -> Result: ...
